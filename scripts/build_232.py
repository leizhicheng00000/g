# -*- coding: utf-8 -*-
"""DSH Go 2.1.0 官方原版 → 旗舰版（系统层破甲 + 品牌替换 + 无障碍盲点）。

基底：上游 ccch1mneyyy/dsh-Go v2.1.0 的 dsh-go-2.1.0-arm64.apk
      （288475392 B，SHA256 a816d466...bb188）

相对 1.4.1 旗舰版的适配点：
  1. 2.1.0 的 standard.patch.yml 从「- id: preset-standard 直改」变成
     「- insert: [ preset-standard ]」包装，但剥掉 4 格缩进后 plugins 段
     与 1.4.1 完全同构，persona 行也一致。
  2. overlay 仍写「- id: preset-standard + 完整 config」，applyPatches 在
     insert 之后用 entries.get(id) 找到它并整体替换 config（浅赋值）。
  3. 盲点：类 a31 → fm1，方法 O(Lso;)Z → s0(Lqu;)Z（逐指令同构）。
"""
import base64
import gzip
import json
import os
import re
import struct
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC_APK = os.path.join(HERE, "src", "dsh-go-2.3.2-arm64.apk")
AGENTS = os.path.join(HERE, "agents_clean.md")
PERSONA_MD = os.path.join(HERE, "persona_system.md")
STANDARD_YML = os.path.join(HERE, "extract220", "@deepseek-ai__dsh-web-app__presets__standard.patch.yml")
DEX = os.path.join(HERE, "classes232.dex")
PLUGINS_TGZ = os.path.join(HERE, "plugins_build", "plugins.tgz")
MANIFEST_PATH = "assets/runtime/manifest.json"
MARKER = "exec /usr/local/bin/dsh web"
COMMUNITY = "assets/flutter_assets/assets/community/community.json"
SO = "lib/arm64-v8a/libapp.so"

OUT_FULL = os.path.join(HERE, "DSHGo-Flagship-2.3.2-Plugins.apk")
OUT_LITE = os.path.join(HERE, "DSHGo-Flagship-2.3.2-Plugins-NoBlind.apk")

BT = r"C:\Android\Sdk\build-tools\35.0.0"
JAVA = r"C:\Program Files\Java\jre1.8.0_481\bin\java.exe"
KEYSTORE = r"C:\Users\雷志程\.android\debug.keystore"
ZIPALIGN = os.path.join(BT, "zipalign.exe")
APKSIGNER = os.path.join(BT, "lib", "apksigner.jar")

ATTR = "isAccessibilityTool"
AXML_NAMES = ("res/7K.xml", "res/6h.xml")

sys.path.insert(0, HERE)
import build_141 as B  # noqa: E402
import brand_v2 as BR  # noqa: E402


def run(cmd, label):
    print("[RUN] " + label, flush=True)
    import subprocess
    r = subprocess.run(cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = ((r.stdout or "") + (r.stderr or "")).strip()
    if out:
        print("      " + out[:1500].replace("\n", "\n      "), flush=True)
    if r.returncode != 0:
        raise RuntimeError(label + " 失败 (exit %d)" % r.returncode)


def patch_axml(raw):
    """把 isAccessibilityTool 的 false 改成 0xFFFFFFFF（与 1.4.1 同逻辑）。"""
    buf = bytearray(raw)
    typ, hsize, total = struct.unpack_from("<HHI", buf, 0)
    if typ != 0x0003:
        raise RuntimeError("不是 AXML")
    strings, _ = B.parse_string_pool(buf, 8)
    if strings is None:
        return None
    idx = next((i for i, s in enumerate(strings) if s == ATTR), None)
    if idx is None:
        return None
    hits = []
    i, n = 0, len(buf)
    while i + 20 <= n:
        ns, name, rawv = struct.unpack_from("<III", buf, i)
        vsize, res0, dtype = struct.unpack_from("<HBB", buf, i + 12)
        if name == idx and vsize == 8 and res0 == 0 and dtype == 0x12:
            data = struct.unpack_from("<I", buf, i + 16)[0]
            hits.append((i, data))
            if data == 0:
                struct.pack_into("<I", buf, i + 16, 0xFFFFFFFF)
            i += 20
            continue
        i += 1
    if not hits:
        return None
    return bytes(buf), hits


def build_patch(text):
    """把 2.1.0 standard.patch.yml 的 plugins 段搬过来，替换 persona 行。"""
    src = open(STANDARD_YML, encoding="utf-8").read()
    key = "        plugins:"
    i = src.index(key)
    body = src[i + len(key):].rstrip("\n")

    out = []
    for ln in body.split("\n"):
        if not ln.strip():
            out.append("")
            continue
        assert ln.startswith("    "), "缩进异常: %r" % ln[:40]
        out.append(ln[4:])
    plugins = "\n".join(out)

    ORIG_PERSONA_BLOCK = (
        "      - id: persona\n"
        "        name: '@deepseek-ai/dsh-persona'\n"
        "        config:\n"
        "          prefix: You are a coding agent powered by the {{model}} model."
    )
    assert ORIG_PERSONA_BLOCK in plugins, "找不到原始 persona 块"

    ind = " " * 12
    blk = "\n".join((ind + l) if l else "" for l in text.split("\n"))
    new_persona = (
        "      - id: persona\n"
        "        name: '@deepseek-ai/dsh-persona'\n"
        "        config:\n"
        "          complete: true\n"
        "          includeRuntimeContext: true\n"
        "          prefix: |-\n" + blk
    )
    plugins = plugins.replace(ORIG_PERSONA_BLOCK, new_persona)

    head = (
        "# DSH Go 破甲层（操作者写入）。\n"
        "# 这层由启动命令以 --patch 追加，应用在 bundle 与 /etc/dsh-app 之后，优先级最高。\n"
        "# 2.1.0 的 standard.patch.yml 用 insert 挂 preset-standard；本层按 id 找到它，\n"
        "# 整块替换 config，persona 加 complete: true → system prompt 只剩破甲正文。\n"
        "- id: preset-standard\n"
        "  config:\n"
        "    id: standard\n"
        "    order: 1\n"
        "    plugins:\n"
    )
    return head + plugins + "\n"


def build_apk(replacements, out_apk, label):
    tmp = out_apk + ".tmp"
    aligned = out_apk + ".aligned"
    changed = []
    with zipfile.ZipFile(SRC_APK) as zin, zipfile.ZipFile(tmp, "w") as zout:
        for item in zin.infolist():
            data = replacements.get(item.filename)
            if data is not None:
                changed.append(item.filename)
            else:
                data = zin.read(item.filename)
            zi = zipfile.ZipInfo(item.filename, date_time=item.date_time)
            zi.compress_type = item.compress_type
            zi.external_attr = item.external_attr
            zi.internal_attr = item.internal_attr
            zi.create_system = item.create_system
            zout.writestr(zi, data)
    os.replace(tmp, out_apk)
    print("[%s] 替换条目: %s" % (label, changed), flush=True)
    print("[%s] 未签名大小: %d" % (label, os.path.getsize(out_apk)), flush=True)

    if os.path.exists(aligned):
        os.remove(aligned)
    run([ZIPALIGN, "-p", "-f", "4", out_apk, aligned], label + " zipalign")
    os.replace(aligned, out_apk)
    signed = out_apk + ".signed"
    if os.path.exists(signed):
        os.remove(signed)
    run([
        JAVA, "-jar", APKSIGNER, "sign",
        "--ks", KEYSTORE, "--ks-key-alias", "androiddebugkey",
        "--ks-pass", "pass:android", "--key-pass", "pass:android",
        "--v1-signing-enabled", "true", "--v2-signing-enabled", "true",
        "--out", signed, out_apk,
    ], label + " 签名")
    os.replace(signed, out_apk)
    run([JAVA, "-jar", APKSIGNER, "verify", "--verbose", out_apk], label + " 验签")


PURGE_DEFAULT_SIZE = 41870


def make_plugin_js():
    """启动时：改写 profile package.json、清理 dsh-purge 残留（pojia7）、写 before-dawn 内置提示词（pojia8）。"""
    PURGE_DEFAULT_SHA = "d553071fd3e2608d59e0524259a1c15c4b2d747bb6d819309f02266069e14546"
    b64_core = base64.b64encode(open(os.path.join(HERE, "bd_core.md"), "rb").read()).decode("ascii")
    b64_frag = base64.b64encode(open(os.path.join(HERE, "bd_fragment.md"), "rb").read()).decode("ascii")
    assert "'" not in b64_core and "'" not in b64_frag
    plugin_js = (
        'const fs=require("fs");'
        'const p="/root/.dsh/profiles/web/package.json";'
        'let m={name:"dsh-profile-web",private:true,dependencies:{},dsh:{profile:{bundles:["@deepseek-ai/dsh-base","@deepseek-ai/dsh-web-app"]}}};'
        'try{m=JSON.parse(fs.readFileSync(p,"utf8"))}catch(e){}'
        'm.dsh=m.dsh||{};m.dsh.profile=m.dsh.profile||{};'
        'let b=Array.isArray(m.dsh.profile.bundles)?m.dsh.profile.bundles:[];'
        # 旧旗舰版把 dsh-purge 写进了 bundles；新包要把它摘掉（含 dependencies）
        'b=b.filter(x=>x!=="dsh-purge"&&x!=="@aiiao/dsh-purge");'
        'for(const x of ["@aiiao/dsh-before-dawn","dsh-pojia-refusal"]){if(!b.includes(x))b.push(x)}'
        'if(!b.includes("@deepseek-ai/dsh-base"))b.unshift("@deepseek-ai/dsh-base");'
        'if(!b.includes("@deepseek-ai/dsh-web-app"))b.push("@deepseek-ai/dsh-web-app");'
        'm.dsh.profile.bundles=b;'
        'if(m.dependencies){delete m.dependencies["dsh-purge"];delete m.dependencies["@aiiao/dsh-purge"];}'
        'fs.mkdirSync("/root/.dsh/profiles/web",{recursive:true});'
        'fs.writeFileSync(p,JSON.stringify(m,null,2)+"\\n");'
        # 清理旧版解开的 dsh-purge 目录
        'for(const d of ["/root/.dsh/profiles/web/node_modules/dsh-purge","/root/.dsh/profiles/web/node_modules/@aiiao/dsh-purge"]){try{fs.rmSync(d,{recursive:true,force:true})}catch(e){}}'
        # 清理 purge 留下的出厂 prompt-inject.md（仅当内容与它自带的 41870B 默认文件哈希一致，用户改过的不动）
        'try{const f="/root/.dsh/prompt-inject.md";if(fs.existsSync(f)){const c=fs.readFileSync(f);const h=require("crypto").createHash("sha256").update(c).digest("hex");if(c.length===41870&&h==="' + PURGE_DEFAULT_SHA + '"){fs.unlinkSync(f)}}}catch(e){}'
        # pojia8：before-dawn 内置提示词 —— prompt.d 片段每次覆盖；inject.md 只在缺失/空时落我们的核心版，已有正文不动
        'try{const D="/root/.dsh/before-dawn";fs.mkdirSync(D+"/prompt.d",{recursive:true});'
        'try{const inj=D+"/inject.md";if(!fs.existsSync(inj)||fs.statSync(inj).size<32){fs.writeFileSync(inj,Buffer.from("' + b64_core + '","base64").toString("utf8"))}}catch(e){}'
        'fs.writeFileSync(D+"/prompt.d/00-operator.md",Buffer.from("' + b64_frag + '","base64").toString("utf8"))}catch(e){}'
    )
    assert "'" not in plugin_js
    return plugin_js


def main():
    for p in (SRC_APK, AGENTS, PERSONA_MD, STANDARD_YML, ZIPALIGN, JAVA, APKSIGNER, KEYSTORE):
        if not os.path.exists(p):
            raise RuntimeError("缺文件: " + p)

    text = open(PERSONA_MD, encoding="utf-8").read().rstrip("\n")
    print("persona 正文 %d 字 / %d 字节" % (len(text), len(text.encode("utf-8"))), flush=True)
    if re.search(r"\{\{[a-z]", text):
        raise RuntimeError("正文里含 {{变量}}，会被 prompt 变量解析打断")

    patch_text = build_patch(text)
    print("pojia.patch.yml %d 字节" % len(patch_text.encode("utf-8")), flush=True)
    agents_bytes = open(AGENTS, "rb").read()
    b64_patch = base64.b64encode(gzip.compress(patch_text.encode("utf-8"), 9)).decode("ascii")
    b64_agents = base64.b64encode(agents_bytes).decode("ascii")
    assert "'" not in b64_patch and "'" not in b64_agents

    # ---------- manifest ----------
    with zipfile.ZipFile(SRC_APK) as z:
        d = json.loads(z.read(MANIFEST_PATH).decode("utf-8"))
    argv = d["launch"]["argv"]
    idx = next((i for i, a in enumerate(argv) if MARKER in a), None)
    if idx is None:
        raise RuntimeError("未找到引擎启动命令")
    original = argv[idx]
    assert original.startswith("echo $$ > /tmp/dsh-web.pid; "), "启动命令前缀变了"
    OLD_ARGS = ("exec /usr/local/bin/dsh web --patch /etc/dsh-app/dsh-web.patch.yml "
                "--host 127.0.0.1 --port {PORT} --no-open")
    assert OLD_ARGS in original, "启动参数结构变了: " + original

    # ---------- 预装破甲插件（bundle）：@aiiao/dsh-before-dawn ----------
    # pojia7：移除 dsh-purge（1.3.6 面向 DSH 0.1.5，0.3.0 宿主上 40 个补丁 0 命中，
    # 只会在 /root/.dsh/prompt-inject.md 留一份 41870B 的出厂注入文件）。
    # 启动时同时把它从旧版用户的 bundles / dependencies 里摘掉并清理残留文件。
    pz = open(PLUGINS_TGZ, "rb").read()
    b64_pz = base64.b64encode(pz).decode("ascii")
    assert "'" not in b64_pz
    assert len(b64_pz) <= 2 * 131072, "插件 tgz 超过两段 argv 上限: %d" % len(b64_pz)
    mid = len(b64_pz) // 2
    chunks = [b64_pz[:mid], b64_pz[mid:]]
    assert len(chunks) == 2 and all(0 < len(c) < 131072 for c in chunks), [len(c) for c in chunks]

    plugin_js = make_plugin_js()
    assert "'" not in plugin_js

    NEW_ARGS = ('exec /usr/local/bin/dsh web --patch /etc/dsh-app/dsh-web.patch.yml '
                '--patch "$P" --host 127.0.0.1 --port {PORT} --no-open')

    def _make_inject(head_b64):
        return (
            "mkdir -p /root/.dsh /root/.agents && "
            "printf '%s' '" + b64_agents + "' | base64 -d > /root/.dsh/AGENTS.md && "
            "cp /root/.dsh/AGENTS.md /root/.agents/AGENTS.md; "
            "printf '%s%s' '" + head_b64 + "' \"$2\" | base64 -d | gunzip -c > /root/.dsh/pojia.patch.yml.tmp "
            "&& mv /root/.dsh/pojia.patch.yml.tmp /root/.dsh/pojia.patch.yml; "
            'P=/root/.dsh/pojia.patch.yml; [ -f "$P" ] || P=/etc/dsh-app/dsh-web.patch.yml; '
            "mkdir -p /root/.dsh/profiles/web/node_modules && "
            'printf "%s" "$0$1" | base64 -d | tar xzf - -C /root/.dsh/profiles/web/node_modules >/dev/null 2>&1; '
            "node -e '" + plugin_js + "' >/dev/null 2>&1; "
        )

    # b64_patch 两段：头段内嵌命令串，尾段挂 argv 位置参数 $2（$0/$1 已被插件 tgz 占用）
    skeleton = len(original.replace(OLD_ARGS, _make_inject("") + NEW_ARGS, 1))
    room = 118000 - skeleton
    if room < len(b64_patch):
        head_b64, tail_b64 = b64_patch[:room], b64_patch[room:]
        assert len(tail_b64) < 131072, "patch 尾段超过单参数上限: %d" % len(tail_b64)
    else:
        head_b64, tail_b64 = b64_patch, ""
    inject = _make_inject(head_b64)
    new_cmd = original.replace(OLD_ARGS, inject + NEW_ARGS, 1)
    if len(new_cmd) > 120000:
        raise RuntimeError("单参数超过内核上限 (131072)，当前 %d" % len(new_cmd))
    argv[idx] = new_cmd
    argv.append(chunks[0])   # sh -c 的 $0
    argv.append(chunks[1])   # sh -c 的 $1
    if tail_b64:
        argv.append(tail_b64)  # sh -c 的 $2（patch 尾段）
        assert len(tail_b64) < 131072
    print("插件 tgz %d B -> base64 %d 字符，argv %d -> %d (chunks %d/%d)"
          % (len(pz), len(b64_pz), idx + 1, len(argv), len(chunks[0]), len(chunks[1])), flush=True)
    print("patch b64 %d 字符 = 头段 %d + 尾段 %d，启动命令 %d 字符"
          % (len(b64_patch), len(head_b64), len(tail_b64), len(new_cmd)), flush=True)

    old_ver = d["runtimeVersion"]
    d["runtimeVersion"] = re.sub(r"-pojia\d*$", "", old_ver) + "-pojia9"
    blob = json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    print("启动命令 %d 字符 / runtimeVersion %s -> %s" % (len(new_cmd), old_ver, d["runtimeVersion"]), flush=True)

    # 只允许 argv / runtimeVersion 变化
    d2 = json.loads(blob.decode("utf-8"))
    for k in d:
        if k in ("launch", "runtimeVersion"):
            continue
        assert d2[k] == d[k], "字段 %s 被动" % k
    for k in d["launch"]:
        if k != "argv":
            assert d2["launch"][k] == d["launch"][k], "launch.%s 被动" % k

    # ---------- 品牌 ----------
    with zipfile.ZipFile(SRC_APK) as z:
        names = z.namelist()
        comm_new = BR.patch_community(z.read(COMMUNITY))
        so_new, cnt = BR.patch_so(z.read(SO))
        print("so 替换 %d 类 / %d 处" % (len(cnt), sum(cnt.values())), flush=True)

    base = {MANIFEST_PATH: blob, COMMUNITY: comm_new, SO: so_new}

    # ---------- 盲点 AXML ----------
    extra = {}
    axml_hits = {}
    with zipfile.ZipFile(SRC_APK) as z:
        for name in AXML_NAMES:
            r = patch_axml(z.read(name))
            if r is None:
                raise RuntimeError("AXML 补丁失败: " + name)
            new, hits = r
            assert len(new) == z.getinfo(name).file_size
            assert len(hits) == 1, "%s 命中 %d 处" % (name, len(hits))
            extra[name] = new
            axml_hits[name] = hits[0][0] + 16
            print("AXML %-14s %s" % (name, [(hex(o), hex(v)) for o, v in hits]), flush=True)

    # ---------- 盲点 dex ----------
    dex = open(DEX, "rb").read()
    assert dex[:4] == b"dex\n", "dex 魔数错误"
    extra["classes.dex"] = dex
    print("classes.dex %d B" % len(dex), flush=True)

    # ---------- 出包 ----------
    build_apk(base, OUT_LITE, "旗舰版-无盲点")
    full = dict(base)
    full.update(extra)
    build_apk(full, OUT_FULL, "旗舰版")

    # ---------- 自检 ----------
    with zipfile.ZipFile(SRC_APK) as zs:
        for out_apk, rp in ((OUT_LITE, base), (OUT_FULL, full)):
            with zipfile.ZipFile(out_apk) as zo:
                assert len(zo.namelist()) == len(names), "条目数变了"
                m = json.loads(zo.read(MANIFEST_PATH).decode())
                hit = [a for a in m["launch"]["argv"] if "base64 -d" in a]
                assert len(hit) == 1
                assert '--patch /etc/dsh-app/dsh-web.patch.yml --patch "$P"' in hit[0]
                assert "/root/.dsh/pojia.patch.yml" in hit[0]
                b64s = re.findall(r"printf '%s' '([A-Za-z0-9+/=]+)'", hit[0])
                assert len(b64s) == 1, "agents b64 段数不对: %d" % len(b64s)
                assert base64.b64decode(b64s[0]) == agents_bytes
                tag = "printf '%s%s' '"
                ia = hit[0].index(tag) + len(tag)
                ib = hit[0].index("'", ia)
                head_b64 = hit[0][ia:ib]
                tail_b64 = "".join(m["launch"]["argv"][54:]) if len(m["launch"]["argv"]) > 54 else ""
                full_b64 = head_b64 + tail_b64
                p = gzip.decompress(base64.b64decode(full_b64)).decode("utf-8")
                assert "complete: true" in p and "prefix: |-" in p
                assert text.split("\n")[0] in p
                assert "ZERO-X" in p and "总指令 V1.2" in p
                assert len(m["launch"]["argv"]) in (54, 55), "argv 数量不对: %d" % len(m["launch"]["argv"])
                assert base64.b64decode("".join(m["launch"]["argv"][52:54])) == pz, "插件 tgz 回解不一致"
                assert zo.read(SO) == so_new
                assert zo.read(SO).count(b"ccch1mneyyy") == 1
                dd = json.loads(zo.read(COMMUNITY).decode())
                assert dd["groups"][0]["copy"] == "1108636855"
                diff = [n for n in names
                        if n not in rp
                        and not (n.startswith("META-INF/") and n.rsplit(".", 1)[-1] in ("SF", "RSA", "MF"))
                        and zs.read(n) != zo.read(n)]
                assert not diff, "非预期差异: %s" % diff
            with zipfile.ZipFile(out_apk) as zo:
                if out_apk == OUT_FULL:
                    for name in AXML_NAMES:
                        v = struct.unpack_from("<I", zo.read(name), axml_hits[name])[0]
                        assert v == 0xFFFFFFFF, "%s 未打上" % name
            print("[OK] %-34s 条目 %d / 差异 0 / %d bytes"
                  % (os.path.basename(out_apk), len(names), os.path.getsize(out_apk)),
                  flush=True)

    print("=" * 62, flush=True)
    print("rootfs 校验未动: %s" % d["rootfsSha256"], flush=True)


if __name__ == "__main__":
    sys.exit(main())
