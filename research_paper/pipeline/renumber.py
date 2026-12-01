# -*- coding: utf-8 -*-
"""Renumbers references into order of first appearance in the rendered document.

File order is not document order: the table definitions sit after exports.BODY
but their content appears wherever a ["table", KEY] block occurs. This walks the
body in document order, splicing each table's text in at its own position.
"""
import pathlib, re, json

p = pathlib.Path(__file__).parent / "content.js"
s = p.read_text(encoding="utf8")

body_start = s.index("exports.BODY = [")
body_end = s.index("// ───", body_start)          # the TABLES banner
body_src = s[body_start:body_end]

# Pull each table's full text so citations inside it can be placed in order.
tables = {}
for m in re.finditer(r"exports\.(TABLE\w+) = \{(.*?)\n\};", s, re.S):
    tables[m.group(1)] = m.group(2)

# Walk the body, substituting table text at the point the table is used.
doc_order_text = []
for chunk in re.split(r'(\["table", "TABLE\w+"\])', body_src):
    m = re.fullmatch(r'\["table", "(TABLE\w+)"\]', chunk.strip())
    if m:
        doc_order_text.append(tables.get(m.group(1), ""))
    else:
        doc_order_text.append(chunk)
doc_text = "".join(doc_order_text)

order, seen = [], set()
for m in re.finditer(r"\[(\d+)\]", doc_text):
    n = int(m.group(1))
    if n not in seen:
        seen.add(n)
        order.append(n)

refs = re.findall(r'"((?:[^"\\]|\\.)*)"', s[s.index("exports.REFERENCES"):])
assert len(order) == len(refs), f"cited {len(order)} but {len(refs)} refs listed"

old_to_new = {old: i + 1 for i, old in enumerate(order)}
print("mapping:", json.dumps({str(k): v for k, v in sorted(old_to_new.items())}))

# Renumber every citation in everything before the reference list.
head = s[: s.index("exports.REFERENCES")]
tail = s[s.index("exports.REFERENCES"):]
head = re.sub(r"\[(\d+)\]", lambda m: "[@%d@]" % old_to_new[int(m.group(1))], head)
head = re.sub(r"\[@(\d+)@\]", r"[\1]", head)

# Reorder the reference list to match.
new_refs = [None] * len(refs)
for old, new in old_to_new.items():
    new_refs[new - 1] = refs[old - 1]
tail = "exports.REFERENCES = [\n" + "".join(
    "  " + json.dumps(r, ensure_ascii=False) + ",\n" for r in new_refs) + "];\n"

p.write_text(head + tail, encoding="utf8")
print("renumbered", len(new_refs), "references into document order")
