# -*- coding: utf-8 -*-
"""pojia13: iOS 27.3 启动/连接循环根治（在 pojia12 基础上补齐持久化边界自愈）。

pojia12 只修了 boundary.jsonl 尾部半行（decode corruption），但重启后永久循环的
另一类持久化脏状态来自 coordinator.mjs 的 #fold()：
  - 历史 boundary.jsonl 留下未 committed 的调用链（prepared/dispatch/returned/outcome）
    -> #unresolved() 非空 -> admit() 抛 ERR_OHOS_LIFECYCLE_RESULT_UNKNOWN，全部工具调用被拒；
  - #fold() 对非法/不连续的旧记录抛错 -> this.#fault 永久置位 -> #check() 抛
    ERR_OHOS_LIFECYCLE_BLOCKED，连 resume() 也被堵死；
  - 最后一次记录是 pause -> #lastPause=true -> 重启后 #gate 永久关闭。
卸载重装会清空容器里的 boundary.jsonl，所以首次正常；App 重启文件仍在，必然复现。

pojia13 修复：
  1. journal.mjs 增加 reset()：把旧 boundary.jsonl 改名备份为 .pojia-bak-<ts>，
     在同一 .lock inode 上重建只含 header 的新日志，不触碰用户会话/配置。
  2. coordinator.mjs 增加 pojiaHeal()：启动时若发现 #fault / unresolved / #lastPause /
     corruption / failed，则 reset 日志并清空内存边界状态、解闸 clock，
     等价于「只重置生命周期边界」，不再需要卸载重装。
  3. index.mjs：apply() 中 await coordinator.pojiaHeal()；host ACK 的
     host.computePermission 精确按 Swift EngineLifecycle.send() 的校验式回显，
     消除 foreground=true && continued=true 时的 ACK 失配。

其余 pojia10/11/12 修复与全部破甲保持不变；manifest sha256/size 全量重算。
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
MOD_COORD = "files/runtime/ohos/lifecycle/coordinator.mjs"
MOD_INDEX = "files/runtime/ohos/lifecycle/index.mjs"


def patch_journal(s):
    if "async reset()" in s:
        return s
    old = "    async flush() { await tail; check(); await file.sync(); },"
    new = (
        "    // pojia13: 仅重置生命周期边界日志（旧文件改名留证），不动用户会话与配置。\n"
        "    async reset() {\n"
        "      await tail;\n"
        "      const previous = file;\n"
        "      await previous.close();\n"
        "      const backup = logPath + '.pojia-bak-' + Date.now();\n"
        "      await nodeFs.rename(logPath, backup);\n"
        "      file = await nodeFs.open(logPath, constants.O_RDWR | constants.O_CREAT | constants.O_EXCL | constants.O_APPEND | constants.O_NOFOLLOW, 0o600);\n"
        "      const header = { v: 1, seq: 0, prev: '0'.repeat(64), body: { kind: 'header', bootId: 'journal', journalId: randomUUID() } };\n"
        "      const record = { ...header, hash: digest(JSON.stringify(header)) };\n"
        "      await file.writeFile(JSON.stringify(record) + '\\n');\n"
        "      await file.sync();\n"
        "      const at = handles.indexOf(previous);\n"
        "      if (at >= 0) handles[at] = file; else handles.push(file);\n"
        "      records = [record];\n"
        "      corruption = null;\n"
        "      poison = undefined;\n"
        "      return backup;\n"
        "    },\n"
        "    async flush() { await tail; check(); await file.sync(); },"
    )
    assert s.count(old) == 1, "journal flush 锚点 %d" % s.count(old)
    return s.replace(old, new, 1)


def patch_coordinator(s):
    if "pojiaHeal" in s:
        return s
    old = "  get protocolVersion() { return 1; }"
    new = (
        "  get protocolVersion() { return 1; }\n"
        "  // pojia13: 重启后若持久化边界留下未完成调用链、非法序列或 pause 闸，\n"
        "  // 只干净重置生命周期边界（等价于卸载重装清空 boundary.jsonl），\n"
        "  // 不动用户会话/配置/Agent，消除「前后台状态尚未同步 / 正在连接」循环。\n"
        "  async pojiaHeal() {\n"
        "    const unresolved = [...this.#rows.values()].some(row =>\n"
        "      row.phase !== 'committed' && row.reconciliation?.blocking !== false);\n"
        "    if (!this.#fault && !unresolved && !this.#lastPause &&\n"
        "        !this.#journal.corruption && !this.#journal.failed) return null;\n"
        "    if (typeof this.#journal.reset !== 'function') return null;\n"
        "    try {\n"
        "      const backup = await this.#journal.reset();\n"
        "      this.#fault = undefined;\n"
        "      this.#rows.clear(); this.#active.clear(); this.#pending.clear();\n"
        "      this.#resources.clear(); this.#recoveries.clear(); this.#blocked.clear();\n"
        "      this.#cancelled.clear(); this.#cancelling.clear();\n"
        "      const gate = this.#gate; this.#gate = undefined; gate?.resolve();\n"
        "      this.#lastPause = false; this.#manualPaused = false; this.#lastManualPaused = false;\n"
        "      this.#admissionTarget = true; this.#hostControl = undefined;\n"
        "      this.clock.resume();\n"
        "      return backup;\n"
        "    } catch (error) { this.#fault = error; return null; }\n"
        "  }"
    )
    assert s.count(old) == 1, "coordinator protocolVersion 锚点 %d" % s.count(old)
    return s.replace(old, new, 1)


def patch_index(s):
    if "pojia13" in s:
        return s
    old_apply = (
        "    hasActiveWork: () => jobs.hasActiveJobs() || ctx.subprocess.backend.live.size > 0 || ctx.subprocess.linux?.hasActiveWork() === true,\n"
        "    revalidateTransport: () => transport.revalidate() });"
    )
    new_apply = (
        "    hasActiveWork: () => jobs.hasActiveJobs() || ctx.subprocess.backend.live.size > 0 || ctx.subprocess.linux?.hasActiveWork() === true,\n"
        "    revalidateTransport: () => transport.revalidate() });\n"
        "  // pojia13: 引擎启动时先自愈残留的生命周期边界，再进入 host 握手。\n"
        "  await coordinator.pojiaHeal();"
    )
    assert s.count(old_apply) == 1, "index apply 锚点 %d" % s.count(old_apply)
    s = s.replace(old_apply, new_apply, 1)
    old_ack = (
        "          host: { revision: body.revision, foreground: body.foreground, computePermission: body.computePermission },"
    )
    new_ack = (
        "          // pojia13: Swift EngineLifecycle.send() 校验\n"
        "          //   (host.computePermission == 'granted') == (!foreground && continued)\n"
        "          // 而它发出的 computePermission 是 continued ? 'granted' : 'denied'，\n"
        "          // 因此 foreground=true 时必须回 'denied'，避免 ACK 失配。\n"
        "          host: { revision: body.revision, foreground: body.foreground,\n"
        "            computePermission: body.foreground === false && body.computePermission === 'granted' ? 'granted' : 'denied' },"
    )
    assert s.count(old_ack) == 1, "index ack 锚点 %d" % s.count(old_ack)
    s = s.replace(old_ack, new_ack, 1)
    old_try = "          if (body.foreground === true && state?.paused === true && typeof coordinator.resume === 'function') {"
    new_try = (
        "          if (typeof coordinator.pojiaHeal === 'function') await coordinator.pojiaHeal();\n"
        "          if (body.foreground === true && state?.paused === true && typeof coordinator.resume === 'function') {"
    )
    assert s.count(old_try) == 1, "index try 锚点 %d" % s.count(old_try)
    s = s.replace(old_try, new_try, 1)
    return s


def build_runtime(rt_bytes):
    z = zipfile.ZipFile(io.BytesIO(rt_bytes))
    manifest = json.loads(z.read("manifest.json").decode("utf-8"))
    replacements = {
        MOD_JOURNAL: patch_journal(z.read(MOD_JOURNAL).decode("utf-8")).encode("utf-8"),
        MOD_COORD: patch_coordinator(z.read(MOD_COORD).decode("utf-8")).encode("utf-8"),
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
    assert "async reset()" in rv.read(MOD_JOURNAL).decode("utf-8")
    assert "pojiaHeal" in rv.read(MOD_COORD).decode("utf-8")
    assert "pojia13" in rv.read(MOD_INDEX).decode("utf-8")
    assert "validEnd" in rv.read(MOD_JOURNAL).decode("utf-8")
    assert "pojia12" in rv.read(MOD_INDEX).decode("utf-8")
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
        tmp = os.path.join(HERE, name.replace(".ipa", "-pojia13.ipa"))
        fix(src, tmp)
        os.replace(tmp, src)
