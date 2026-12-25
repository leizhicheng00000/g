# -*- coding: utf-8 -*-
"""pojia14: 依据真实诊断包阻断 iOS 27.3 引擎重启循环。

诊断包 dsh-go-diagnostics-20261225-111246.zip 的 engine.log 实证：
  dsh web: http://127.0.0.1:55441/?token=...
  本机引擎的本地服务在后台被系统回收，正在重新启动。
  Node 已退出（code=0）。
  ... 55453 -> 55471 -> 55489（4 次连续重启）
对应 EngineChannel.swift: `ios_lifecycle_unavailable` + foreground + failures>=2
→ lostServer() → restartAfterLostServer() → native?.stop()。
不是 journal/ACK 失配（runtime.phase=running、error=null、connection=connected）。

pojia14 三步：
1. 移除 pojia11 加入的 `connection: 'close'`（iOS 27.3 上 URLSession 对该头的
   ConnectionLost 回归会使每次 lifecycle 请求都报 unavailable）。
2. 在认证与 lifecycle 控制端点加 `[pojia-lifecycle]` stdout 诊断日志
   （会进入诊断包 engine.log，便于定位 CFNetwork 请求是否到达服务端）。
3. 加保险丝：CFNetwork(URLSession) 的 `/?token=` 认证连续 3 次都没有伴随一次
   成功的 host observation，则该端点改返 401 → Swift 得到 `ios_lifecycle_auth`
   而非 `ios_lifecycle_unavailable`，永不触发 lostServer() 重启引擎，对话保持可用。

继承 pojia10/11/12/13 全部修复与破甲；manifest sha256/size 全量重算。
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
MOD_INDEX = "files/runtime/ohos/lifecycle/index.mjs"
MOD_AUTH = "files/node_modules/@deepseek-ai/dsh-host-authentication-token/lib/index.js"


def patch_index(s):
    if "pojia14" in s:
        return s
    old_h = "const headers = { 'cache-control': 'no-store', 'x-content-type-options': 'nosniff', 'content-type': 'application/json; charset=utf-8', connection: 'close' };"
    new_h = "const headers = { 'cache-control': 'no-store', 'x-content-type-options': 'nosniff', 'content-type': 'application/json; charset=utf-8' }; // pojia14: iOS 27.3 URLSession ConnectionLost"
    assert s.count(old_h) == 1, "index headers 锚点 %d" % s.count(old_h)
    s = s.replace(old_h, new_h, 1)
    old_entry = "  const handler = resultRoute => async (req, res) => {"
    new_entry = (
        "  globalThis.__pojiaLifecycle ??= { authTimes: [], hostOk: 0, streak: 0, lastHostOkAtAuth: 0 };\n"
        "  const handler = resultRoute => async (req, res) => {\n"
        "    if (!resultRoute) console.log('[pojia-lifecycle] control', req.method, new URL(req.url, 'http://localhost').pathname, 'hostOk=' + globalThis.__pojiaLifecycle.hostOk);"
    )
    assert s.count(old_entry) == 1, "index handler 锚点 %d" % s.count(old_entry)
    s = s.replace(old_entry, new_entry, 1)
    old_reply = "        reply(200, {\n          v: 1,"
    new_reply = "        globalThis.__pojiaLifecycle.hostOk++;\n        console.log('[pojia-lifecycle] host-ack ok=' + globalThis.__pojiaLifecycle.hostOk);\n        reply(200, {\n          v: 1,"
    assert s.count(old_reply) == 1, "index reply 锚点 %d" % s.count(old_reply)
    s = s.replace(old_reply, new_reply, 1)
    return s


def patch_auth(s):
    if "pojia14" in s:
        return s
    old = "\tauthorizeIndex(req, res, secure = false) {\n"
    new = (
        "\tauthorizeIndex(req, res, secure = false) {\n"
        "\t\t// pojia14: iOS 27.3 上 CFNetwork(URLSession) 的 lifecycle 认证若反复失败，\n"
        "\t\t// 返回 401 让 Swift 走 ios_lifecycle_auth（不触发 lostServer 重启引擎）。\n"
        "\t\tif (/CFNetwork/i.test(header(req.headers, 'user-agent') || '')) {\n"
        "\t\t\tconst f = (globalThis.__pojiaLifecycle ??= { authTimes: [], hostOk: 0, streak: 0, lastHostOkAtAuth: 0 });\n"
        "\t\t\tconst stalled = f.hostOk === f.lastHostOkAtAuth;\n"
        "\t\t\tf.lastHostOkAtAuth = f.hostOk;\n"
        "\t\t\tf.streak = stalled ? f.streak + 1 : 0;\n"
        "\t\t\tconsole.log('[pojia-lifecycle] auth streak=' + f.streak + ' hostOk=' + f.hostOk);\n"
        "\t\t\tif (f.streak >= 3) {\n"
        "\t\t\t\tconsole.log('[pojia-lifecycle] fuse 401: keep engine alive');\n"
        "\t\t\t\tthis.writeUnauthorized(req, res);\n"
        "\t\t\t\treturn false;\n"
        "\t\t\t}\n"
        "\t\t}\n"
    )
    assert s.count(old) == 1, "auth authorizeIndex 锚点 %d" % s.count(old)
    return s.replace(old, new, 1)


def build_runtime(rt_bytes):
    z = zipfile.ZipFile(io.BytesIO(rt_bytes))
    manifest = json.loads(z.read("manifest.json").decode("utf-8"))
    replacements = {
        MOD_INDEX: patch_index(z.read(MOD_INDEX).decode("utf-8")).encode("utf-8"),
        MOD_AUTH: patch_auth(z.read(MOD_AUTH).decode("utf-8")).encode("utf-8"),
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
    assert "pojia14" in rv.read(MOD_INDEX).decode("utf-8")
    assert "pojia14" in rv.read(MOD_AUTH).decode("utf-8")
    assert "async reset()" in rv.read("files/runtime/ohos/lifecycle/journal.mjs").decode("utf-8")
    assert "pojiaHeal" in rv.read("files/runtime/ohos/lifecycle/coordinator.mjs").decode("utf-8")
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
        tmp = os.path.join(HERE, name.replace(".ipa", "-pojia14.ipa"))
        fix(src, tmp)
        os.replace(tmp, src)
