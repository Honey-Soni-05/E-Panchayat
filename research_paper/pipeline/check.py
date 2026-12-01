# -*- coding: utf-8 -*-
"""Enforces the house rules: no dash punctuation, abstract limits, and a
reference list in which every entry is cited and every citation resolves."""
import re, pathlib, sys

p = pathlib.Path(__file__).parent / "content.js"
s = p.read_text(encoding="utf8")
fail = []

# ── 1. Dash punctuation anywhere in the prose ───────────────────────────────
prose = s[: s.index("exports.REFERENCES")]   # page ranges in refs legitimately use en-dashes
for sym, name in [("—", "em-dash"), ("–", "en-dash")]:
    hits = []
    for i, line in enumerate(prose.splitlines(), 1):
        if sym in line and not line.strip().startswith("//"):
            hits.append((i, line.strip()[:95]))
    if hits:
        fail.append(f"{name} found in {len(hits)} line(s)")
        for ln, txt in hits[:12]:
            print(f"   {name} line {ln}: {txt}")
    else:
        print(f"OK  no {name} in prose")

# ── 2. Abstract constraints (ICTCS: <=250 words, no citations, no 1st person)
abs_m = re.search(r"exports\.ABSTRACT =(.*?);\n", s, re.S)
abstract = " ".join(re.findall(r'"((?:[^"\\]|\\.)*)"', abs_m.group(1)))
n = len(abstract.split())
print(f"OK  abstract {n} words" if n <= 250 else f"ERR abstract {n} words (limit 250)")
if n > 250:
    fail.append("abstract too long")
if "[" in abstract:
    fail.append("abstract contains a citation")
low = " " + abstract.lower() + " "
for w in (" we ", " our ", " us ", " i "):
    if w in low:
        fail.append(f"abstract uses first person ({w.strip()})")
# results must not be pre-empted in the abstract
for leak in ("260", "290", "67 chunks", "179", "automated test"):
    if leak in abstract:
        fail.append(f"abstract leaks a result: {leak}")
print("OK  abstract free of first person, citations and results"
      if not any("abstract" in f for f in fail) else "ERR abstract constraint violated")

# ── 3. Keywords count (4-6 required) ───────────────────────────────────────
kw = re.search(r'exports\.KEYWORDS =\s*"([^"]*)"', s).group(1)
k = len([x for x in kw.split("·") if x.strip()])
print(f"OK  {k} keywords" if 4 <= k <= 6 else f"ERR {k} keywords (need 4-6)")
if not 4 <= k <= 6:
    fail.append("keyword count")

# ── 4. References: all cited, all citations resolve, ascending order ────────
body = s[: s.index("exports.REFERENCES")]
refs = re.findall(r'"((?:[^"\\]|\\.)*)"', s[s.index("exports.REFERENCES"):])
cited = [int(x) for x in re.findall(r"\[(\d+)\]", body)]
order, seen = [], set()
for c in cited:
    if c not in seen:
        seen.add(c); order.append(c)
uncited = set(range(1, len(refs) + 1)) - set(cited)
dangling = set(cited) - set(range(1, len(refs) + 1))
print(f"OK  {len(refs)} references, {len(set(cited))} cited")
if uncited:
    fail.append(f"uncited references: {sorted(uncited)}")
    print("   uncited:", sorted(uncited))
if dangling:
    fail.append(f"citations with no reference: {sorted(dangling)}")
    print("   dangling:", sorted(dangling))
print("OK  citations ascending by first use" if order == list(range(1, len(refs) + 1))
      else f"NOTE first-use order is {order} (build step renumbers)")

print()
if fail:
    print("FAILED:")
    for f in fail:
        print("  -", f)
    sys.exit(1)
print("ALL CHECKS PASSED")
