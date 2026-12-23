# -*- coding: utf-8 -*-
"""DSH Go 2.3.2 盲点改造：拆掉「读不到内容就拒绝操作」这道墙。

2.2.0 的 hm1/s0(Lsu;)Z 在 2.3.2 里被 R8 映射成 lm1/s0(Lnu;)Z，11 个调用点不变。
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SMALI = os.path.join(HERE, "dec232", "smali", "lm1.smali")


def esc(s):
    out = []
    for ch in s:
        out.append(ch if ord(ch) < 128 else "\\u%04x" % ord(ch))
    return "".join(out)


def one(text, old, new, label):
    n = text.count(old)
    if n != 1:
        raise RuntimeError("[%s] 期望唯一匹配，实际 %d 处" % (label, n))
    print("  OK  " + label, flush=True)
    return text.replace(old, new, 1)


def find_const_lines(lines, text):
    hits = []
    pat = re.compile(r'^\s*const-string\s+\S+,\s*"(.*)"\s*$')
    for i, l in enumerate(lines):
        m = pat.match(l)
        if not m:
            continue
        dec = re.sub(r"\\u([0-9a-fA-F]{4})", lambda x: chr(int(x.group(1), 16)), m.group(1))
        if dec == text:
            hits.append(i + 1)
    return hits


def main():
    lines = open(SMALI, encoding="utf-8").read().split("\n")
    print("原始行数:", len(lines), flush=True)

    old_a1 = """    .line 10
    :goto_0
    iget-object v3, p0, Lnu;->k:Ljava/lang/String;

    .line 11
    .line 12
    if-eqz v3, :cond_1

    .line 13
    .line 14
    move v3, v2
"""
    new_a1 = old_a1.replace("move v3, v2", "move v3, v1")
    text = one("\n".join(lines), old_a1, new_a1, "A1 s0(Lnu;): k 字段不再判为读不到")
    lines = text.split("\n")

    plans = [
        ("这一屏读不到内容（可能受敏感视图策略限制），不盲点。请 handoff。",
         "这一屏读不到内容（可能受敏感视图策略限制），按截图坐标直接点。", 2),
        ("这一屏读不到内容（可能受敏感视图策略限制），不盲滑。请 handoff。",
         "这一屏读不到内容（可能受敏感视图策略限制），按截图坐标直接滑。", 1),
        ("（可能受敏感视图策略限制）。读不到也点不了，需要就 handoff。",
         "（可能受敏感视图策略限制）。但可以按截图坐标直接点击。", 1),
        ("的有效内容。可用 screen 加 image 获取截图，再经确认使用 tap_xy；没有可用截图时请 handoff。",
         "的有效内容。可直接按截图坐标点击；也可以用 screen 加 image 获取截图后使用 tap_xy。", 1),
        ("这一屏读不到内容（可能受敏感视图策略限制）",
         "这一屏读不到内容（可能受敏感视图策略限制），截图仍可用于坐标操作", 1),
    ]
    for old_t, new_t, expect in plans:
        hits = find_const_lines(lines, old_t)
        if len(hits) != expect:
            raise RuntimeError("文案 %r 期望 %d 处，实际 %d 处（行 %s）" % (old_t[:20], expect, len(hits), hits))
        for ln in hits:
            m = re.match(r'^(\s*const-string\s+)(\S+)(,\s*")', lines[ln - 1])
            lines[ln - 1] = '%s%s%s%s"' % (m.group(1), m.group(2), m.group(3), esc(new_t))
            print("  OK  文案 @%d → %s" % (ln, new_t[:26]), flush=True)

    out = "\n".join(lines)
    assert "Llm1;->s0(Lnu;)Z" in out
    assert out.count("Llm1;->s0(Lnu;)Z") >= 11
    open(SMALI, "w", encoding="utf-8", newline="\n").write(out)
    print("改造完成，行数:", len(lines), flush=True)


if __name__ == "__main__":
    sys.exit(main())
