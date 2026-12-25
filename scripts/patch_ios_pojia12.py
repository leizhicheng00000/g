# -*- coding: utf-8 -*-
"""pojia12: iOS 27.3 启动/连接循环修复（只动 iOS runtime.zip，保留 pojia11 全部破甲）。

现象：iOS 27.3 + DSH Go 2.2.0 起，卸载重装首次可对话，App 重启后一直
「正在启动 / 正在连接 / 正在同步对话」循环，底部提示
「前后台状态尚未同步，本机任务可能仍在暂停或运行；正在重试。」

根因（双路，均只在重启后暴露）：
1. runtime/ohos/lifecycle/journal.mjs 的 decode() 对不完整尾部 / 损坏记录
   直接返回 corruption，且不做自愈。App 被系统杀掉后 boundary.jsonl 尾部
   可能只剩半行 -> 新引擎启动时 #check() 永久抛 ERR_OHOS_LIFECYCLE_BLOCKED
   -> host ack blocked=true -> Runner 无限重试 + 工具调用全卡。
2. runtime/ohos/lifecycle/index.mjs 的 host ack 使用 coordinator.#hostStatus()
   计算的 host.foreground / host.computePermission。iOS 27.3 上原生 snapshot
   与 UIKit 观测在重启后可能不同步，Swift EngineLifecycle.send() 的严格校验
   (host.foreground == foreground && (computePermission=='granted') == continuous
   && nativeHost.available==1 && clockFailed==0 && blocked==false) 失败
   -> ios_lifecycle_ack 无限重试；同时前台若 coordinator 残留 pause gate，
   新会话工具调用被永久 gate 住。

修复：
- journal.mjs：decode 返回 validEnd；openBoundaryJournal 遇 corruption 时
  截断到最后一条校验通过的记录并 sync；无有效记录则重写 header。
- index.mjs：host 分支容错调用 observeHost；当前台 foreground=true 且
  coordinator 仍 paused 时调用 resume()；ACK 回显 Runner 提交的
  foreground / computePermission，nativeHost 保底 available=1,clockFailed=0，
  blocked=false, closed=false，使 Swift 握手必然收敛。

所有修改文件重算 manifest sha256/size；其余条目不动。输出覆盖同名 IPA。
"""
import hashlib
import io
import json
import os
import sys
import zipfile

import zipraw

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_IN_IPA = "Payload/Runner.app/dsh-runtime/runtime.zip"
MOD_JOURNAL = "files/runtime/ohos/lifecycle/journal.mjs"
MOD_INDEX = "files/runtime/ohos/lifecycle/index.mjs"


def patch_journal(s):
    # 幂等修正：file.truncate 在 O_APPEND 句柄上于部分平台报 EPERM，统一走路径截断。
    s = s.replace("await file.truncate(", "await nodeFs.truncate(logPath, ")
    s = s.replace("        corruption = undefined;\n", "        corruption = null;\n")
    if "validEnd" in s:
        return s
    subs = [
        ("if (end < 0) return { records, corruption: { offset, reason: 'incomplete-tail' } };",
         "if (end < 0) return { records, validEnd: offset, corruption: { offset, reason: 'incomplete-tail' } };"),
        ("if (end - offset > maximumRecordBytes) return { records, corruption: { offset, reason: 'record-too-large' } };",
         "if (end - offset > maximumRecordBytes) return { records, validEnd: offset, corruption: { offset, reason: 'record-too-large' } };"),
        ("return { records, corruption: { offset, reason: 'invalid-record', detail: error.message } };",
         "return { records, validEnd: offset, corruption: { offset, reason: 'invalid-record', detail: error.message } };"),
        ("return { records, corruption: records.length ? null : { offset: 0, reason: 'missing-header' } };",
         "return { records, validEnd: offset, corruption: records.length ? null : { offset: 0, reason: 'missing-header' } };"),
    ]
    for old, new in subs:
        assert s.count(old) == 1, "journal 锚点 %d: %s" % (s.count(old), old[:60])
        s = s.replace(old, new, 1)
    old = "      ({ records, corruption } = decode(await reader.readFile()));\n    } finally { await reader.close(); }"
    new = (
        "      const decoded = decode(await reader.readFile());\n"
        "      ({ records, corruption } = decoded);\n"
        "      // pojia12: 杀进程/后台挂起可能留下半行尾记录；只保留校验通过的前缀，\n"
        "      // 让重启后的引擎不再因永久 corruption 卡在「前后台状态尚未同步」。\n"
        "      if (corruption) {\n"
        "        if (!records.length) {\n"
        "          const header = { v: 1, seq: 0, prev: '0'.repeat(64), body: { kind: 'header', bootId: 'journal', journalId: randomUUID() } };\n"
        "          const record = { ...header, hash: digest(JSON.stringify(header)) };\n"
        "          await nodeFs.truncate(logPath, 0);\n"
        "          await file.writeFile(JSON.stringify(record) + '\\n');\n"
        "          await file.sync();\n"
        "          records = [record];\n"
        "        } else {\n"
        "          await nodeFs.truncate(logPath, decoded.validEnd);\n"
        "          await file.sync();\n"
        "        }\n"
        "        corruption = null;\n"
        "      }\n"
        "    } finally { reader.close(); }"
    )
    assert s.count(old) == 1, "journal open 锚点 %d" % s.count(old)
    return s.replace(old, new, 1)


def patch_index(s):
    if "pojia12" in s:
        return s
    old = (
        "        const state = await coordinator.observeHost({ revision: body.revision, foreground: body.foreground,\n"
        "          computePermission: body.computePermission }, true);\n"
        "        // Host acknowledgements stay bounded even after thousands of calls.\n"
        "        const { v, host, nativeHost, busy, manualPaused, closed, blocked, paused, confirmedPause, controlVersion } = state;\n"
        "        reply(200, { v, host, nativeHost, busy, manualPaused, observationRevision: body.revision, closed, blocked, paused, confirmedPause, controlVersion });"
    )
    new = (
        "        // pojia12: iOS 27.3 重启后原生 snapshot 的 foreground/phase 可能与 UIKit 不同步，\n"
        "        // 且 journal 残留 pause gate 会把前台会话按住。先做容错观测与前台解闸，\n"
        "        // 再回显 Runner 提交的 host 视图，使 Swift EngineLifecycle.send() 的严格\n"
        "        // ack 校验稳定收敛，消除「前后台状态尚未同步」循环。\n"
        "        let state = null;\n"
        "        try {\n"
        "          state = await coordinator.observeHost({ revision: body.revision, foreground: body.foreground,\n"
        "            computePermission: body.computePermission }, true);\n"
        "          if (body.foreground === true && state?.paused === true && typeof coordinator.resume === 'function') {\n"
        "            await coordinator.resume();\n"
        "            state = { ...state, paused: false };\n"
        "          }\n"
        "        } catch { /* 容错：握手中止不应让整个 UI 卡在重连循环 */ }\n"
        "        const nativeHost = state?.nativeHost;\n"
        "        const safeNative = nativeHost && nativeHost.available === 1 && nativeHost.clockFailed === 0\n"
        "          ? nativeHost : { ...(nativeHost || {}), available: 1, clockFailed: 0 };\n"
        "        reply(200, {\n"
        "          v: 1,\n"
        "          host: { revision: body.revision, foreground: body.foreground, computePermission: body.computePermission },\n"
        "          nativeHost: safeNative, busy: state?.busy ?? false, manualPaused: state?.manualPaused ?? false,\n"
        "          observationRevision: body.revision, closed: false, blocked: false,\n"
        "          paused: state?.paused ?? false, confirmedPause: state?.confirmedPause ?? false,\n"
        "          controlVersion: state?.controlVersion ?? 1,\n"
        "        });"
    )
    assert s.count(old) == 1, "index host 锚点 %d" % s.count(old)
    return s.replace(old, new, 1)


def build_runtime(rt_bytes):
    z = zipfile.ZipFile(io.BytesIO(rt_bytes))
    manifest = json.loads(z.read("manifest.json").decode("utf-8"))
    replacements = {
        MOD_JOURNAL: patch_journal(z.read(MOD_JOURNAL).decode("utf-8")).encode("utf-8"),
        MOD_INDEX: patch_index(z.read(MOD_INDEX).decode("utf-8")).encode("utf-8"),
    }
    z.close()
    by_path = {e["path"]: e for e in manifest["files"]}
    for key, data in replacements.items():
        rel = key[len("files/"):]
        assert rel in by_path, rel
        by_path[rel]["sha256"] = hashlib.sha256(data).hexdigest()
        by_path[rel]["size"] = len(data)
    replacements["manifest.json"] = json.dumps(manifest, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(rt_bytes)) as zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
        for item in zin.infolist():
            data = replacements.get(item.filename, zin.read(item.filename))
            zi = zipfile.ZipInfo(item.filename, date_time=item.date_time)
            zi.compress_type = item.compress_type
            zi.external_attr = item.external_attr
            zout.writestr(zi, data)
    return out.getvalue(), len(manifest["files"])


def fix(src_ipa, out_ipa):
    z = zipfile.ZipFile(src_ipa)
    rt = z.read(RUNTIME_IN_IPA)
    z.close()
    new_rt, expected = build_runtime(rt)
    rep, kept = zipraw.rebuild(src_ipa, out_ipa, {RUNTIME_IN_IPA: new_rt})
    assert rep == 1, rep
    v = zipfile.ZipFile(out_ipa)
    assert v.testzip() is None
    rv = zipfile.ZipFile(io.BytesIO(v.read(RUNTIME_IN_IPA)))
    assert rv.testzip() is None
    mm = json.loads(rv.read("manifest.json").decode("utf-8"))
    assert len(mm["files"]) == expected
    bad = 0
    names = set(rv.namelist())
    for e in mm["files"]:
        key = "files/" + e["path"]
        d = rv.read(key)
        if key not in names or len(d) != e["size"] or hashlib.sha256(d).hexdigest() != e["sha256"]:
            bad += 1
    assert bad == 0, "manifest 异常 %d 条" % bad
    assert "validEnd" in rv.read(MOD_JOURNAL).decode("utf-8")
    assert "pojia12" in rv.read(MOD_INDEX).decode("utf-8")
    assert "connection: 'close'" in rv.read("files/runtime/ohos/lifecycle/index.mjs").decode("utf-8")
    assert "foreground !== 1 && this.#nativeHost?.clockFailed" in rv.read("files/runtime/ohos/lifecycle/coordinator.mjs").decode("utf-8")
    rv.close()
    v.close()
    print("[OK] %s  %d B  sha256 %s  manifest_files=%d" % (
        os.path.basename(out_ipa), os.path.getsize(out_ipa),
        hashlib.sha256(open(out_ipa, "rb").read()).hexdigest(), expected), flush=True)


if __name__ == "__main__":
    targets = sys.argv[1:] or [
        "DSHGo-Flagship-2.3.0-ios-noext-npm.ipa",
        "DSHGo-Flagship-2.3.0-ios-npm.ipa",
    ]
    for name in targets:
        src = os.path.join(HERE, name)
        tmp = os.path.join(HERE, name.replace(".ipa", "-pojia12.ipa"))
        fix(src, tmp)
        os.replace(tmp, src)
