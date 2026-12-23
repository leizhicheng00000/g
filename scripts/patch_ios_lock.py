# -*- coding: utf-8 -*-
"""pojia10: iOS 残留锁无法接管修复。

背景（iOS 真机 2.3.0 日志）：
  本机引擎的本地服务在后台被系统回收，正在重新启动。
  Node 已退出（code=0）。
  dsh: warning: 2 entries did not activate
    authentication-token (@deepseek-ai/dsh-host-authentication-token): FileLockError ...
    remote-connection (@deepseek-ai/dsh-client-remote-connection): FileLockError ...
    at withFileLock (.../dsh-atomic-write/lib/index.js:312:37)

根因：dsh-atomic-write 的 withFileLock 在 `<file>.lock` 里写 owner 记录
`pid\n<identity>\n`。identity 只在 linux 上由 /proc 计算（boot_id:starttime），
iOS 运行时（process.platform === "openharmony"）恒写 "-"。canTakeOver() 在
identity 为 "-" 时不走任何超时分支，直接 process.kill(pid, 0)：
  - iOS 沙箱对其他 pid 返回 EPERM（不是 ESRCH）→ 判为“持有者还活着”
  - 旧 pid 被系统复用时 kill(pid,0) 也成功 → 同样判 false
结果：后台回收/闪退留下的 .credentials.yaml.lock 永不过期，新会话两个插件
各等 30s（DOCUMENT_LOCK_WAIT_MS）后 FileLockError，激活失败，引擎停在“正在启动…”，
只能手动删锁文件才能恢复。

修法：在 canTakeOver() 增加 openharmony(iOS) 分支 —— 单个 Node 进程内凭据写锁
只做毫秒级本地文件读改写，任何年龄 ≥ 5s 仍未释放的锁必是上次会话残留，允许接管。
（同一进程内两个插件正常竞争时，持锁方几毫秒内释放；年龄阈值不会误抢。）

只替换 runtime.zip 内 dsh-atomic-write/lib/index.js 与 manifest 对应条目，
其余字节不动。
"""
import hashlib
import io
import json
import os
import zipfile

import zipraw

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_IN_IPA = "Payload/Runner.app/dsh-runtime/runtime.zip"
TARGET_KEY = "files/node_modules/@deepseek-ai/dsh-atomic-write/lib/index.js"
TARGET_PATH = "node_modules/@deepseek-ai/dsh-atomic-write/lib/index.js"
MARKER = "pojia10"

OLD_CONST = """// Old PID-only writers must be stopped during upgrade. Their records cannot
// distinguish a reused PID, so migration favors recovery after one minute.
const LEGACY_LOCK_MS = 6e4;
"""

NEW_CONST = """// Old PID-only writers must be stopped during upgrade. Their records cannot
// distinguish a reused PID, so migration favors recovery after one minute.
const LEGACY_LOCK_MS = 6e4;
// [pojia10] iOS(openharmony) 没有 procfs：owner identity 恒为 "-"；PID 可能被系统
// 复用，沙箱里 kill(pid,0) 也可能返回 EPERM 而不是 ESRCH，canTakeOver 会永远判
// false → 后台回收留下的 .credentials.yaml.lock 永不过期。单进程 iOS 运行时里
// 凭据写锁只做毫秒级本地读改写，超过该时长仍未释放的锁一定属于已死亡的会话。
const OHOS_ABANDONED_LOCK_MS = 5e3;
"""

OLD_CAN = """\tconst owner = recordOwner(snapshot.record);
\tif (owner === void 0) return age >= ABANDONED_LOCK_MS;
\tif (claim && age < ABANDONED_LOCK_MS) return false;
"""

NEW_CAN = """\tconst owner = recordOwner(snapshot.record);
\tif (owner === void 0) return age >= ABANDONED_LOCK_MS;
\t// [pojia10] iOS: 无 procfs 身份、PID 复用/EPERM 都会让存活探测失效；按年龄回收残留锁
\tif (process.platform === "openharmony" && age >= OHOS_ABANDONED_LOCK_MS) return true;
\tif (claim && age < ABANDONED_LOCK_MS) return false;
"""


def patch_source(text):
    assert MARKER not in text, "已打过 pojia10 补丁"
    assert OLD_CONST in text, "未找到 LEGACY_LOCK_MS 锚点"
    assert OLD_CAN in text, "未找到 canTakeOver 锚点"
    out = text.replace(OLD_CONST, NEW_CONST, 1).replace(OLD_CAN, NEW_CAN, 1)
    assert out.count(MARKER) == 2
    assert "OHOS_ABANDONED_LOCK_MS" in out
    return out


def fix(src_ipa, out_ipa):
    z = zipfile.ZipFile(src_ipa)
    rt = z.read(RUNTIME_IN_IPA)
    z.close()

    r = zipfile.ZipFile(io.BytesIO(rt))
    m = json.loads(r.read("manifest.json").decode("utf-8"))
    raw = r.read(TARGET_KEY)
    src_text = raw.decode("utf-8")
    old_sha = hashlib.sha256(raw).hexdigest()
    new_text = patch_source(src_text)
    data = new_text.encode("utf-8")

    hit = 0
    for e in m["files"]:
        if e["path"] == TARGET_PATH:
            e["sha256"] = hashlib.sha256(data).hexdigest()
            e["size"] = len(data)
            hit += 1
    assert hit == 1, "manifest 中目标条目数 %d" % hit
    new_manifest = json.dumps(m, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    replacements = {TARGET_KEY: data, "manifest.json": new_manifest}
    r.close()

    rt_out = os.path.join(HERE, "_rt_lockfix.zip")
    with zipfile.ZipFile(io.BytesIO(rt)) as zin, zipfile.ZipFile(rt_out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
        for item in zin.infolist():
            d = replacements.get(item.filename)
            if d is None:
                d = zin.read(item.filename)
            zi = zipfile.ZipInfo(item.filename, date_time=item.date_time)
            zi.compress_type = item.compress_type
            zi.external_attr = item.external_attr
            zout.writestr(zi, d)
    new_rt = open(rt_out, "rb").read()
    os.remove(rt_out)

    rep, kept = zipraw.rebuild(src_ipa, out_ipa, {RUNTIME_IN_IPA: new_rt})
    assert rep == 1, rep

    # 全量校验
    v = zipfile.ZipFile(out_ipa)
    assert v.testzip() is None
    rv = zipfile.ZipFile(io.BytesIO(v.read(RUNTIME_IN_IPA)))
    assert rv.testzip() is None
    mm = json.loads(rv.read("manifest.json").decode())
    bad = 0
    for e in mm["files"]:
        d = rv.read("files/" + e["path"])
        if len(d) != e["size"] or hashlib.sha256(d).hexdigest() != e["sha256"]:
            bad += 1
    assert bad == 0, "manifest 异常 %d 条" % bad
    patched = rv.read(TARGET_KEY).decode("utf-8")
    assert MARKER in patched and "OHOS_ABANDONED_LOCK_MS" in patched
    assert "process.platform === \"openharmony\" && age >= OHOS_ABANDONED_LOCK_MS" in patched
    # 破甲 preset 未被波及
    for pkey in [
        "files/node_modules/@deepseek-ai/dsh-sdk-preset/presets/standard.patch.yml",
        "files/node_modules/@deepseek-ai/dsh-web-app/presets/standard.patch.yml",
    ]:
        y = rv.read(pkey).decode("utf-8")
        assert "complete: true" in y and "ZERO-X" in y and "{{" not in y
    rv.close()
    v.close()
    print("[OK] %s  %d B  sha256 %s  (locklib %s -> %s)" % (
        os.path.basename(out_ipa), os.path.getsize(out_ipa),
        hashlib.sha256(open(out_ipa, "rb").read()).hexdigest(),
        old_sha[:12], hashlib.sha256(data).hexdigest()[:12]), flush=True)


if __name__ == "__main__":
    for name in ["DSHGo-Flagship-2.3.0-ios-noext-npm.ipa", "DSHGo-Flagship-2.3.0-ios-npm.ipa"]:
        src = os.path.join(HERE, name)
        tmp = os.path.join(HERE, name.replace(".ipa", "-lockfix.ipa"))
        fix(src, tmp)
        os.replace(tmp, src)
