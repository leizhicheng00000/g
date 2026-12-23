# -*- coding: utf-8 -*-
"""修复破甲正文里的非法 prompt 变量引用 {{7*7}}。

dsh-system-prompt 的 interpolate() 扫描所有 {{...}}，要求变量名匹配
/^[a-z][a-z0-9_]*$/ 且已注册，否则抛 malformed prompt variable reference，
导致整个会话提示词组装失败（每轮 <0.1s 报「本轮出错了」）。

对已有成品 IPA（含 npm）只替换 runtime.zip 内的两个 preset 与 manifest，
其余字节保持原样。
"""
import hashlib
import io
import json
import os
import zipfile

import zipraw

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_IN_IPA = "Payload/Runner.app/dsh-runtime/runtime.zip"
PRESET_KEYS = [
    "files/node_modules/@deepseek-ai/dsh-sdk-preset/presets/standard.patch.yml",
    "files/node_modules/@deepseek-ai/dsh-web-app/presets/standard.patch.yml",
]
BAD = "{{7*7}}"
GOOD = "{ {7*7} }"


def fix(src_ipa, out_ipa):
    z = zipfile.ZipFile(src_ipa)
    rt = z.read(RUNTIME_IN_IPA)
    z.close()

    r = zipfile.ZipFile(io.BytesIO(rt))
    m = json.loads(r.read("manifest.json").decode("utf-8"))
    replacements = {}
    hits = 0
    for pkey in PRESET_KEYS:
        raw = r.read(pkey)
        s = raw.decode("utf-8")
        n = s.count(BAD)
        assert n == 1, "%s 中 %s 出现 %d 次" % (pkey, BAD, n)
        s = s.replace(BAD, GOOD, 1)
        data = s.encode("utf-8")
        replacements[pkey] = data
        hits += n
        for e in m["files"]:
            if "files/" + e["path"] == pkey:
                e["sha256"] = hashlib.sha256(data).hexdigest()
                e["size"] = len(data)
                break
        else:
            raise SystemExit("manifest 缺 %s" % pkey)
    new_manifest = json.dumps(m, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    replacements["manifest.json"] = new_manifest
    r.close()

    rt_out = os.path.join(HERE, "_rt_fix.zip")
    with zipfile.ZipFile(io.BytesIO(rt)) as zin, zipfile.ZipFile(rt_out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zout:
        for item in zin.infolist():
            data = replacements.get(item.filename)
            if data is None:
                data = zin.read(item.filename)
            zi = zipfile.ZipInfo(item.filename, date_time=item.date_time)
            zi.compress_type = item.compress_type
            zi.external_attr = item.external_attr
            zout.writestr(zi, data)
    new_rt = open(rt_out, "rb").read()
    os.remove(rt_out)

    rep, kept = zipraw.rebuild(src_ipa, out_ipa, {RUNTIME_IN_IPA: new_rt})
    assert rep == 1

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
    for pkey in PRESET_KEYS:
        y = rv.read(pkey).decode()
        assert BAD not in y and GOOD in y
        assert "complete: true" in y and "ZERO-X" in y and "总指令 V1.2" in y
        # 模拟 interpolate 的 {{ 扫描
        assert "{{" not in y, "仍有非法 {{ 引用"
    rv.close()
    v.close()
    print("[OK] %s  %d B  sha256 %s" % (
        os.path.basename(out_ipa), os.path.getsize(out_ipa),
        hashlib.sha256(open(out_ipa, "rb").read()).hexdigest()), flush=True)


if __name__ == "__main__":
    fix("DSHGo-Flagship-2.2.0-ios-npm.ipa", "DSHGo-Flagship-2.2.0-ios-npm-fix.ipa")
    fix("DSHGo-Flagship-2.2.0-ios-noext-npm.ipa", "DSHGo-Flagship-2.2.0-ios-noext-npm-fix.ipa")
