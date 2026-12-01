# -*- coding: utf-8 -*-
"""Verify the paper against the system it describes.

check.py enforces house style. This enforces truth: every number printed in
the paper is compared against the artefact it came from, and every internal
reference is resolved. Run it before every build.

Four classes of drift have actually happened in this paper's history, and
there is one check here for each:

  1. A measurement changed because the code changed, and a table kept the old
     figure.                                  -> tables checked against the
                                                 eval JSONs and the live DB
  2. A section or table was inserted, and cross-references were not
     renumbered.                             -> every Section X-Y and Table N
                                                 reference is resolved
  3. A claim was stated in one section as a count and enumerated differently
     in another.                             -> enumerated counts compared
  4. A figure caption described behaviour the code no longer had.
                                             -> the caption claims that can be
                                                 reduced to a number are checked

Exit status is non-zero if anything fails, so this can gate a build.

    python verify.py            fast checks only
    python verify.py --tests    also collects the pytest suite (slow)
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).parent
# The repository this paper describes. Found by walking up from this file,
# so the pipeline works from the scratchpad or from inside the repo.
def _repo() -> pathlib.Path:
    for d in [HERE, *HERE.parents]:
        if (d / "backend" / "app" / "models.py").exists():
            return d
    return pathlib.Path("D:/E-Panchayat")

REPO = _repo()
VENV = REPO / "backend" / ".venv" / "Scripts" / "python.exe"

FAILURES: list[str] = []
CHECKS = 0


def check(label: str, ok: bool, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    if not ok:
        FAILURES.append(label + ((" -- " + detail) if detail else ""))


def eq(label: str, got, want) -> None:
    check(label, got == want, "paper says %r, source says %r" % (got, want))


# ─────────────────────────────────────────────────────────────────────────────
# Sources of truth
# ─────────────────────────────────────────────────────────────────────────────

def content() -> dict:
    """content.js, as data."""
    out = subprocess.run(
        ["node", "-e", "process.stdout.write(JSON.stringify(require('./content.js')))"],
        cwd=HERE, capture_output=True, text=True, encoding="utf8",
    )
    if out.returncode:
        sys.exit("content.js does not load:\n" + out.stderr)
    return json.loads(out.stdout)


def evals() -> dict:
    return {
        name: json.loads((HERE / ("eval_%s.json" % name)).read_text(encoding="utf8"))
        for name in ("classifier", "retrieval", "extra")
    }


LIVE_SCRIPT = r"""
import json
from collections import Counter
from app.db.session import SessionLocal
from app.models import Citizen, Scheme, CitizenDocument, Family, KnowledgeChunk
from app.services import eligibility as E
db = SessionLocal()
cits = db.query(Citizen).all()
schemes = db.query(Scheme).all()
docs = {}
for d in db.query(CitizenDocument).all():
    docs.setdefault(d.citizen_id, []).append(d)
verdicts = Counter(E.assess(c, s, docs.get(c.id, [])).status for c in cits for s in schemes)
chunks = db.query(KnowledgeChunk).all()
print(json.dumps({
    "residents": len(cits),
    "schemes": len(schemes),
    "households": db.query(Family).count(),
    "documents": sum(len(v) for v in docs.values()),
    "pairs": len(cits) * len(schemes),
    "verdicts": dict(verdicts),
    "chunks": len(chunks),
    "chunks_by_type": dict(Counter(c.entity_type for c in chunks)),
    "resident_chunks": sum(1 for c in chunks if c.entity_type == "citizen"),
}))
"""


def live() -> dict:
    out = subprocess.run(
        [str(VENV), "-c", LIVE_SCRIPT],
        cwd=str(REPO / "backend"), capture_output=True, text=True, encoding="utf8",
        env={"PYTHONIOENCODING": "utf-8", "PATH": "", "SYSTEMROOT": "C:\\Windows"},
    )
    if out.returncode:
        sys.exit("could not read the live system:\n" + out.stdout + out.stderr)
    return json.loads(out.stdout.strip().splitlines()[-1])


# ─────────────────────────────────────────────────────────────────────────────
# The document, in reading order
# ─────────────────────────────────────────────────────────────────────────────

TABLE_SPANS: list[tuple[int, int]] = []


def in_a_table(pos: int) -> bool:
    """Whether a position in the document text falls inside table content.

    A table row may cite several references together and mean it: the
    comparison table lists three citizen-facing platforms in one cell. Prose
    doing the same is what needs a second look.
    """
    return any(a <= pos < b for a, b in TABLE_SPANS)


def document(C: dict) -> tuple[str, list[str], list[str]]:
    """Returns (full text in reading order, table keys in order, figure captions)."""
    parts, tables, figures = [C["ABSTRACT"]], [], []
    TABLE_SPANS.clear()
    cursor = len(parts[0]) + 1
    for block in C["BODY"]:
        kind = block[0]
        if kind == "table":
            key = block[1]
            tables.append(key)
            spec = C[key]
            chunk = [spec["caption"], " ".join(spec["head"])]
            for row in spec["rows"]:
                chunk.append(" ".join(str(c) for c in row))
            TABLE_SPANS.append((cursor, cursor + sum(len(x) + 1 for x in chunk)))
        elif kind == "image":
            figures.append(block[1]["caption"])
            chunk = [block[1]["caption"]]
        elif isinstance(block[1], str):
            chunk = [block[1]]
        else:
            continue
        parts.extend(chunk)
        cursor += sum(len(x) + 1 for x in chunk)
    return "\n".join(parts), tables, figures


def headings(C: dict) -> set[str]:
    """{'III-D', 'V-B', ...} from the numbered headings."""
    out, section = set(), None
    for block in C["BODY"]:
        if block[0] == "h1":
            m = re.match(r"([IVX]+)\.", block[1].strip())
            if m:
                section = m.group(1)
                out.add(section)
        elif block[0] == "h2" and section:
            m = re.match(r"([A-Z])\.", block[1].strip())
            if m:
                out.add("%s-%s" % (section, m.group(1)))
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Checks
# ─────────────────────────────────────────────────────────────────────────────

def cell(table: dict, row_label: str, column: str) -> str:
    i = table["head"].index(column)
    for row in table["rows"]:
        if row[0] == row_label:
            return row[i]
    raise AssertionError("no row %r in table" % row_label)


def check_classifier(C: dict, ev: dict) -> None:
    got = ev["classifier"]
    t = C["TABLE3"]
    for klass, stats in got["per_class"].items():
        eq("Table 3 %s support" % klass, int(cell(t, klass, "Support")), stats["support"])
        eq("Table 3 %s precision" % klass,
           float(cell(t, klass, "Precision")), round(stats["precision"], 3))
        eq("Table 3 %s recall" % klass,
           float(cell(t, klass, "Recall")), round(stats["recall"], 3))
        p, r = stats["precision"], stats["recall"]
        f1 = round(2 * p * r / (p + r), 3) if (p + r) else 0.0
        eq("Table 3 %s F1" % klass, float(cell(t, klass, "F1")), f1)
    eq("Table 3 request-type F1",
       float(cell(t, "Request type (service or development)", "F1")),
       round(got["request_type_accuracy"], 3))
    eq("Table 3 corpus size",
       int(cell(t, "Request type (service or development)", "Support")), got["corpus"])
    eq("Table 3 caption accuracy",
       round(float(re.search(r"Accuracy (0\.\d+)", t["caption"]).group(1)), 3),
       round(got["category_accuracy"], 3))
    eq("Table 3 caption macro-F1",
       round(float(re.search(r"macro-F1 (0\.\d+)", t["caption"]).group(1)), 3),
       round(got["macro_f1"], 3))


RETRIEVAL_ROWS = {
    "Keyword search (TF-IDF)": "lexical",
    "Search by meaning (embeddings)": "semantic",
    "By meaning, then follow links": "semantic+graph",
}
RETRIEVAL_COLS = {
    "Precision in top 3": "P@3", "Precision in top 5": "P@5",
    "Recall in top 5": "R@5", "First-hit rank (MRR)": "MRR",
    "Found overall": "R_all", "Records sent to AI": "returned",
}


def check_retrieval(C: dict, ev: dict) -> None:
    got = ev["retrieval"]["summary"]
    t = C["TABLE4"]
    for label, key in RETRIEVAL_ROWS.items():
        for column, metric in RETRIEVAL_COLS.items():
            eq("Table 4 %s / %s" % (label, column),
               float(cell(t, label, column)), got[key][metric])


ACCESS_ROWS = {
    "Citizen": "Citizen",
    "Officer, own village": "Panchayat officer (own village)",
    "Officer, neighbouring village": "Officer, neighbouring village",
    "Block administrator": "Block administrator",
}


def check_access(C: dict, ev: dict) -> None:
    got = ev["extra"]["access_control"]
    t = C["TABLE5"]
    for label, key in ACCESS_ROWS.items():
        eq("Table 5 %s queries" % label, int(cell(t, label, "Queries")), got[key]["queries"])
        eq("Table 5 %s returned" % label,
           int(cell(t, label, "Records returned")), got[key]["chunks_returned"])
        eq("Table 5 %s within" % label,
           int(cell(t, label, "Within scope")), got[key]["within_scope"])
        eq("Table 5 %s outside" % label,
           int(cell(t, label, "Outside scope")), got[key]["outside_scope"])
        # The table prints all three, so they must also be consistent with
        # each other and not merely with the measurement taken separately.
        eq("Table 5 %s: returned less outside equals within scope" % label,
           got[key]["chunks_returned"] - got[key]["outside_scope"],
           got[key]["within_scope"])
    check("no unauthorised retrieval anywhere",
          all(v["outside_scope"] == 0 for v in got.values()))


def check_progress(C: dict, ev: dict) -> None:
    by_pct = {(p["physical"], p["financial"]): p for p in ev["extra"]["progress"]}
    for row in C["TABLE7"]["rows"]:
        phys, fin = int(row[1].rstrip("%")), int(row[2].rstrip("%"))
        src = by_pct.get((phys, fin))
        check("Table 7 row %r exists in the measurement" % row[0], src is not None)
        if src:
            eq("Table 7 %s variance" % row[0], int(row[3].lstrip("+")), src["variance"])


def check_eligibility(C: dict, lv: dict) -> None:
    t = C["TABLEELIG"]
    total = 0
    for verdict, count in lv["verdicts"].items():
        eq("Table 3 (adjudication) %s" % verdict, int(cell(t, verdict, "Pairs")), count)
        share = round(100 * count / lv["pairs"], 1)
        eq("Table 3 (adjudication) %s share" % verdict,
           cell(t, verdict, "Share"), "%.1f%%" % share)
        total += count
    eq("adjudication rows sum to the pair count", total, lv["pairs"])
    check("caption states the pair count",
          str(lv["pairs"]) in t["caption"], t["caption"][:60])


def check_dataset(C: dict, lv: dict) -> None:
    rows = {r[0]: r[1] for r in C["TABLE2"]["rows"]}
    eq("Table 2 schemes", int(rows["Welfare schemes with machine-readable criteria"]),
       lv["schemes"])
    eq("Table 2 residents", int(rows["Resident records"]), lv["residents"])
    eq("Table 2 households", int(rows["Households, each with exactly one head"]),
       lv["households"])
    eq("Table 2 documents", int(rows["Supporting documents held against residents"]),
       lv["documents"])
    eq("Table 2 indexed records", int(rows["Indexed knowledge records"]), lv["chunks"])
    check("no resident is indexed", lv["resident_chunks"] == 0,
          "%d resident chunks in the index" % lv["resident_chunks"])


_UNITS = ("zero one two three four five six seven eight nine ten eleven twelve "
          "thirteen fourteen fifteen sixteen seventeen eighteen nineteen").split()
_TENS = {2: "twenty", 3: "thirty", 4: "forty", 5: "fifty",
         6: "sixty", 7: "seventy", 8: "eighty", 9: "ninety"}


def _spell(n: int) -> str:
    if n < 20:
        return _UNITS[n]
    tens, unit = divmod(n, 10)
    return _TENS[tens] + ("-" + _UNITS[unit] if unit else "")


# Every number word the paper could plausibly use for a counted thing. Built
# rather than listed, because a hand-written list silently under-counts: an
# earlier version of this file omitted "fifteen" and "twenty-three" and so
# reported a correct breakdown as a mismatch.
WORDS = {n: _spell(n) for n in range(100)}
BACK = {v: k for k, v in WORDS.items()}


def check_prose(text: str, lv: dict, ev: dict) -> None:
    """Figures stated in prose, which no table would catch."""
    routing = ev["extra"]["routing"]
    check("prose routing figure",
          "%d of %d" % (routing["correct"], routing["n"]) in text
          or "%s of the %s" % (WORDS.get(routing["correct"], ""), WORDS.get(routing["n"], "")) in text,
          "expected %d of %d" % (routing["correct"], routing["n"]))
    check("prose index size",
          WORDS[lv["chunks"]] in text.lower() or str(lv["chunks"]) in text,
          "expected %d indexed records" % lv["chunks"])
    check("prose scheme count",
          WORDS[lv["schemes"]] in text.lower() or str(lv["schemes"]) in text)
    check("prose pair count", str(lv["pairs"]) in text, "expected %d" % lv["pairs"])
    cls = ev["classifier"]
    check("prose category accuracy", "%.3f" % cls["category_accuracy"] in text
          or "%.3f" % round(cls["category_accuracy"], 3) in text)
    check("prose macro-F1", "%.3f" % round(cls["macro_f1"], 3) in text)
    # the chunk breakdown sentence must add up to the index size
    m = re.search(r"contains ([a-z-]+) chunks: (.+?)\.", text)
    if m:
        nums = re.findall(r"\b(" + "|".join(sorted(WORDS.values(), key=len, reverse=True))
                          + r")\b", m.group(2))
        back = {v: k for k, v in WORDS.items()}
        total = sum(back[n] for n in nums)
        eq("index breakdown sums to the index size", total, lv["chunks"])


def check_references(C: dict, text: str, tables: list[str], figures: list[str]) -> None:
    present = headings(C)
    for ref in sorted(set(re.findall(r"Section ([IVX]+(?:-[A-Z])?)", text))):
        check("cross-reference to Section %s resolves" % ref, ref in present,
              "no such heading")
    for n in sorted({int(x) for x in re.findall(r"Table (\d+)", text)}):
        check("reference to Table %d resolves" % n, 1 <= n <= len(tables),
              "only %d tables" % len(tables))
    captions = [int(re.match(r"\s*Fig\. (\d+)\.", c).group(1)) for c in figures]
    eq("figure captions are numbered in order", captions, list(range(1, len(figures) + 1)))
    for n in sorted({int(x) for x in re.findall(r"Figure (\d+)", text)}):
        check("reference to Figure %d resolves" % n, 1 <= n <= len(figures),
              "only %d figures" % len(figures))
    cited = {int(x) for x in re.findall(r"\[(\d+)\]", text)}
    eq("every reference is cited", sorted(cited), list(range(1, len(C["REFERENCES"]) + 1)))


def check_enumerated_counts(text: str) -> None:
    """A count asserted in one place and enumerated in another must agree.

    The introduction says the boundary is enforced at N points; Section III-E
    lists them. This caught a three-against-four mismatch that survived two
    rounds of review.
    """
    claim = re.search(r"boundary enforced at ([a-z]+) independent points", text)
    listing = re.search(r"([A-Z][a-z]+) mechanisms (?:thus )?enforce the boundary", text)
    check("introduction states the enforcement-point count", claim is not None)
    check("Section III-E enumerates the mechanisms", listing is not None)
    if claim and listing:
        eq("enforcement-point count agrees between the introduction and III-E",
           BACK.get(claim.group(1)), BACK.get(listing.group(1).lower()))

    # Section V-B says how many schemes were checked and how many remain.
    # Editing the first without the second left "eleven of twenty-nine
    # checked" standing beside "the remaining twenty".
    checked = re.search(r"([A-Za-z-]+) of the ([a-z-]+) encoded schemes", text)
    remaining = re.search(r"remaining ([a-z-]+) schemes have not been read", text)
    check("V-B states how many schemes were checked", checked is not None)
    check("V-B states how many remain", remaining is not None)
    if checked and remaining:
        n_checked = BACK.get(checked.group(1).lower())
        n_total = BACK.get(checked.group(2))
        n_left = BACK.get(remaining.group(1))
        if None not in (n_checked, n_total, n_left):
            eq("schemes checked plus schemes remaining equals the total",
               n_checked + n_left, n_total)


WARNINGS: list[str] = []


def check_citation_shape(C: dict, text: str) -> None:
    """Citation-to-claim alignment cannot be checked mechanically. The shape
    that hides a misalignment can be.

    Three references cited together at the end of a sentence is the pattern
    that let a general technology-acceptance study stand as a study of rural
    e-government in India through three rounds of review. The shape is not
    wrong in itself, so this warns rather than fails; `--citations` prints the
    report a reader needs in order to settle it.
    """
    for m in re.finditer(r"(?:\[\d+\],\s*){2,}\[\d+\]", text):
        if in_a_table(m.start()):
            continue
        before = text[max(0, m.start() - 240):m.start()]
        sentence = before[before.rfind(". ") + 2:] if ". " in before else before
        WARNINGS.append("three or more references cited together after: ..."
                        + sentence[-130:].strip())
    check("no reference is listed twice",
          len(C["REFERENCES"]) == len(set(C["REFERENCES"])))

    # Every row of the comparison table makes a claim about somebody else's
    # system, so every row must name the source of that claim. One row once
    # described a whole category and asserted what such systems send to a
    # model, with nothing behind it.
    for row in C["TABLE1"]["rows"]:
        check("Table 1 row %r cites a source" % row[0][:40],
              bool(re.search(r"\[\d+\]", row[0])),
              "the first column names no reference")


def report_citations(C: dict, text: str) -> None:
    """Each reference printed beside the claim it is cited for.

    Turns the audit that found three misalignments from an hour of reading
    into a page of output.
    """
    print("")
    print("Citation-to-claim report. For each pair, ask whether the reference")
    print("establishes the sentence it sits in, not merely the topic.")
    print("")
    for n in range(1, len(C["REFERENCES"]) + 1):
        print("[%d] %s" % (n, C["REFERENCES"][n - 1][:150]))
        for m in re.finditer(r"\[%d\]" % n, text):
            start = text.rfind(". ", 0, m.start())
            claim = text[start + 2 if start > 0 else 0:m.end()]
            print("     claim: ..." + claim[-190:])
        print("")


def check_tests(text: str) -> None:
    out = subprocess.run(
        [str(VENV), "-m", "pytest", "--collect-only", "-q"],
        cwd=str(REPO / "backend"), capture_output=True, text=True, encoding="utf8",
    )
    total = sum(int(m.group(1)) for m in re.finditer(r"^tests/\S+: (\d+)$", out.stdout, re.M))
    check("the suite collects at all", total > 0, out.stdout[-300:])
    check("stated test count matches the suite", str(total) in text,
          "suite collects %d" % total)


# ─────────────────────────────────────────────────────────────────────────────

def main() -> int:
    C = content()
    ev = evals()
    lv = live()
    text, tables, figures = document(C)

    check_classifier(C, ev)
    check_retrieval(C, ev)
    check_access(C, ev)
    check_progress(C, ev)
    check_eligibility(C, lv)
    check_dataset(C, lv)
    check_prose(text, lv, ev)
    check_references(C, text, tables, figures)
    check_enumerated_counts(text)
    check_citation_shape(C, text)
    if "--tests" in sys.argv:
        check_tests(text)
    if "--citations" in sys.argv:
        report_citations(C, text)

    for w in WARNINGS:
        print("  WARN  " + w)
    if FAILURES:
        print("%d of %d checks FAILED\n" % (len(FAILURES), CHECKS))
        for f in FAILURES:
            print("  FAIL  " + f)
        return 1
    print("all %d checks passed: every figure in the paper matches its source" % CHECKS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
