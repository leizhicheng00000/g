# -*- coding: utf-8 -*-
"""2.3.0 iOS 破甲版补 npm：解决 App 内装 Codex 报 'npm was not found on this host'。

从 Android rootfs 抽出的 npm 纯 JS 包（1926 文件 / 12.2MB）放进 iOS
runtime.zip 的 files/node_modules/npm/，并给 package-install.js 的
managerCommand 增加从 runtime 根定位 npm-cli.js 的兜底。
所有新增/修改条目同步登记到 manifest.json（sha256 + size）。
"""
import hashlib, io, json, os, zipfile
import zipraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NPM_DIR = os.path.join(ROOT, "npm_pkg")
PRESET_KEYS = [
    "files/node_modules/@deepseek-ai/dsh-sdk-preset/presets/standard.patch.yml",
    "files/node_modules/@deepseek-ai/dsh-web-app/presets/standard.patch.yml",
]
INSTALL_JS = "files/runtime/bridge/dsh-go-bridge/lib/agents/package-install.js"
RUNTIME_IN_IPA = "Payload/Runner.app/dsh-runtime/runtime.zip"


def patch_install_js(raw):
    s = raw.decode("utf-8")
    old_imp = "import { dirname, join } from 'node:path';"
    assert s.count(old_imp) == 1
    s = s.replace(old_imp, "import { dirname, join, resolve } from 'node:path';\nimport { fileURLToPath } from 'node:url';", 1)
    old = "  const bundled = entryAt(join(bin, '..', 'lib')) ?? entryAt(bin);"
    assert s.count(old) == 1
    new = ("  const runtimeRoot = resolve(dirname(fileURLToPath(import.meta.url)), '../../../../..');\n"
           "  const bundled = entryAt(join(bin, '..', 'lib')) ?? entryAt(bin) ?? entryAt(runtimeRoot);")
    s = s.replace(old, new, 1)
    return s.encode("utf-8")


def build(src_ipa, out_ipa):
    z = zipfile.ZipFile(src_ipa)
    rt = z.read(RUNTIME_IN_IPA)
    z.close()
    r = zipfile.ZipFile(io.BytesIO(rt))
    m = json.loads(r.read("manifest.json").decode("utf-8"))
    known = {e["path"] for e in m["files"]}

    replacements = {}
    # 1) npm 文件
    added = 0
    for dirpath, dirs, files in os.walk(NPM_DIR):
        dirs.sort(); files.sort()
        for fn in files:
            fp = os.path.join(dirpath, fn)
            rel = os.path.relpath(fp, NPM_DIR).replace("\\", "/")
            p = "node_modules/npm/" + rel
            data = open(fp, "rb").read()
            replacements["files/" + p] = data
            if p not in known:
                m["files"].append({"path": p, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)})
                known.add(p)
                added += 1
    # 2) package-install.js
    new_js = patch_install_js(r.read(INSTALL_JS))
    replacements[INSTALL_JS] = new_js
    for e in m["files"]:
        if e["path"] == INSTALL_JS[len("files/"):]:
            e["sha256"] = hashlib.sha256(new_js).hexdigest()
            e["size"] = len(new_js)
    # 3) manifest 自身
    new_manifest = json.dumps(m, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    replacements["manifest.json"] = new_manifest
    r.close()

    # 内层 runtime.zip 含新增条目：用标准 zipfile 重建（内层无代码签名，仅 manifest 校验）
    rt_out = os.path.join(HERE, "_runtime_npm.zip")
    with zipfile.ZipFile(io.BytesIO(rt)) as zin, zipfile.ZipFile(rt_out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
        for item in zin.infolist():
            data = replacements.get(item.filename)
            if data is None:
                data = zin.read(item.filename)
            zi = zipfile.ZipInfo(item.filename, date_time=item.date_time)
            zi.compress_type = item.compress_type
            zi.external_attr = item.external_attr
            zout.writestr(zi, data)
        for name, data in replacements.items():
            if name not in zin.namelist():
                zout.writestr(name, data)
    new_rt = open(rt_out, "rb").read()
    os.remove(rt_out)
    print("  npm 新增 %d 条, manifest 总 %d 条, runtime.zip %d -> %d B" % (added, len(m["files"]), len(rt), len(new_rt)), flush=True)

    rep, kept = zipraw.rebuild(src_ipa, out_ipa, {RUNTIME_IN_IPA: new_rt})
    assert rep == 1, "容器替换条目数异常"
    # 全量校验
    v = zipfile.ZipFile(out_ipa)
    assert v.testzip() is None
    rv = zipfile.ZipFile(io.BytesIO(v.read(RUNTIME_IN_IPA)))
    assert rv.testzip() is None
    mm = json.loads(rv.read("manifest.json").decode())
    bad = 0
    for e in mm["files"]:
        try:
            d = rv.read("files/" + e["path"])
        except KeyError:
            bad += 1; continue
        if len(d) != e["size"] or hashlib.sha256(d).hexdigest() != e["sha256"]:
            bad += 1
    assert bad == 0, "manifest 异常 %d 条" % bad
    assert "entryAt(runtimeRoot)" in rv.read(INSTALL_JS).decode()
    for k in PRESET_KEYS:
        y = rv.read(k).decode()
        assert "complete: true" in y and "ZERO-X" in y and "总指令 V1.2" in y
    assert rv.read("files/node_modules/npm/bin/npm-cli.js").startswith(b"#!/usr/bin/env node")
    rv.close(); v.close()
    print("  [OK] %s  %d B  sha256 %s" % (os.path.basename(out_ipa), os.path.getsize(out_ipa),
          hashlib.sha256(open(out_ipa, "rb").read()).hexdigest()), flush=True)


if __name__ == "__main__":
    for src, out in (
        ("DSHGo-Flagship-2.3.0-ios.ipa", "DSHGo-Flagship-2.3.0-ios-npm.ipa"),
        ("DSHGo-Flagship-2.3.0-ios-noext.ipa", "DSHGo-Flagship-2.3.0-ios-noext-npm.ipa"),
    ):
        print("== " + src, flush=True)
        build(os.path.join(HERE, src), os.path.join(HERE, out))
