# -*- coding: utf-8 -*-
"""Remaining measurements: routing accuracy, per-role access control, latency,
physical against financial progress, and the end-to-end case study record.

All figures come from the running system. Nothing is estimated.
"""
import os, sys, re, json, time, tempfile, statistics
from pathlib import Path
from collections import Counter

sys.path.insert(0, r"D:/E-Panchayat/backend")
sys.path.insert(0, str(Path(__file__).parent))
DB = Path(tempfile.gettempdir()) / "epan_eval.db"
env = Path(r"D:/E-Panchayat/backend/.env").read_text(encoding="utf8")
def _env(k, d=""):
    m = re.search(rf"^{k}=(.*)$", env, re.M); return m.group(1).strip() if m else d

os.environ.update(DATABASE_URL=f"sqlite:///{DB}", SECRET_KEY="eval-only",
                  SEED_DEFAULT_PASSWORD="Eval@12345",
                  GEMINI_API_KEY=_env("GEMINI_API_KEY"),
                  GEMINI_EMBED_MODEL=_env("GEMINI_EMBED_MODEL"))

from app.db.session import SessionLocal
from app.models import KnowledgeChunk, User, Project, Grievance, BudgetEntry
from app.services import graph, works
from app.services.classifier import classify, DEPARTMENTS
from app.services import eligibility as elig
from app.models import Citizen, Scheme
from bench_grievances import CORPUS

OUT = {}

# ── 1. Routing: does the complaint reach the right responsible function? ────
dept_ok = 0
dept_conf = Counter()
for title, desc, gold_cat, gold_rt, _q in CORPUS:
    r = classify(title, desc)
    gold_dept = DEPARTMENTS[gold_cat][0]
    if r.department == gold_dept:
        dept_ok += 1
    dept_conf[(gold_dept, r.department)] += 1
n = len(CORPUS)
OUT["routing"] = {"n": n, "correct": dept_ok, "incorrect": n - dept_ok,
                  "accuracy": round(dept_ok / n, 4)}
print(f"routing accuracy: {dept_ok}/{n} = {dept_ok/n:.3f}")

# ── 2. Per-role access control over the judged query set ────────────────────
qvecs = json.loads((Path(__file__).parent / "query_vectors.json").read_text(encoding="utf8"))

with SessionLocal() as db:
    roles = {}
    admin = db.query(User).filter(User.role == "admin").first()
    officer = db.query(User).filter(User.email == "officer@panchayat.gov.in").one()
    theur = db.query(User).filter(User.email == "officer.theur@panchayat.gov.in").one()
    citizen = db.query(User).filter(User.role == "citizen").first()

    home = officer.village_id
    for label, u in (("Citizen", citizen), ("Panchayat officer (own village)", officer),
                     ("Officer, neighbouring village", theur), ("Block administrator", admin)):
        allowed = foreign = 0
        for q, qv in qvecs.items():
            scope = u.village_id
            if u.role == "citizen":
                scope = u.village_id
            hits = graph.semantic_search(db, qv, u, scope, limit=5, expand=True)
            for h in hits:
                vid = h.chunk.village_id
                if vid is None:
                    allowed += 1                      # scheme or other global record
                elif u.role == "admin" or vid == u.village_id:
                    allowed += 1
                else:
                    foreign += 1
        roles[label] = {"queries": len(qvecs), "chunks_returned": allowed + foreign,
                        "within_scope": allowed, "outside_scope": foreign}
        print(f"{label:<34} returned={allowed+foreign:>4} in-scope={allowed:>4} out-of-scope={foreign}")
    OUT["access_control"] = roles

    # ── 3. Latency of the local operations ─────────────────────────────────
    cits = db.query(Citizen).all(); schemes = db.query(Scheme).all()
    t = []
    for _ in range(5):
        s = time.perf_counter()
        for c in cits:
            for sc in schemes:
                elig.assess(c, sc, list(c.documents))
        t.append((time.perf_counter() - s) * 1000 / (len(cits) * len(schemes)))
    OUT.setdefault("latency_ms", {})["Eligibility adjudication (per pair)"] = \
        (round(statistics.mean(t), 3), round(statistics.pstdev(t), 3))

    t = []
    for _ in range(200):
        s = time.perf_counter(); classify("Streetlight near the school is off",
                                          "It has not come on for two weeks.")
        t.append((time.perf_counter() - s) * 1000)
    OUT["latency_ms"]["Complaint classification"] = \
        (round(statistics.mean(t), 3), round(statistics.pstdev(t), 3))

    first = next(iter(qvecs.values()))
    t = []
    for _ in range(20):
        s = time.perf_counter()
        graph.semantic_search(db, first, officer, home, limit=5, expand=False)
        t.append((time.perf_counter() - s) * 1000)
    OUT["latency_ms"]["Semantic ranking over 79 chunks"] = \
        (round(statistics.mean(t), 3), round(statistics.pstdev(t), 3))

    t = []
    for _ in range(20):
        s = time.perf_counter()
        graph.semantic_search(db, first, officer, home, limit=5, expand=True)
        t.append((time.perf_counter() - s) * 1000)
    OUT["latency_ms"]["Ranking with graph expansion"] = \
        (round(statistics.mean(t), 3), round(statistics.pstdev(t), 3))

    for k, (m, sd) in OUT["latency_ms"].items():
        print(f"latency {k:<38} {m:>8.3f} ms  (sd {sd:.3f})")

    # ── 4. Physical against financial progress ─────────────────────────────
    rows = []
    for p in db.query(Project).order_by(Project.name).all():
        m = works.money(p.entries)
        approved = float(getattr(m, "approved", 0) or 0)
        spent = float(getattr(m, "spent", 0) or 0)
        phys = works.physical_percent(p)
        fin = round(spent / approved * 100) if approved else 0
        rows.append({"project": p.name, "stage": p.stage, "physical": phys,
                     "financial": fin, "variance": fin - phys,
                     "approved": approved, "spent": spent,
                     "units": f"{p.units_done}/{p.units_planned}" if p.units_planned else None})
    OUT["progress"] = rows
    print("\nphysical vs financial progress")
    for r in rows:
        print(f"  {r['project'][:46]:<48} phys={r['physical']:>3}%  fin={r['financial']:>3}%  "
              f"var={r['variance']:+d}  units={r['units']}")

    # ── 5. End-to-end case study ───────────────────────────────────────────
    sl = db.get(Project, "proj_demo_streetlights")
    if sl:
        m = works.money(sl.entries)
        linked = db.query(Grievance).filter(Grievance.project_id == sl.id).all()
        OUT["case_study"] = {
            "project_id": sl.id, "name": sl.name, "stage": sl.stage,
            "ward": sl.ward, "units_planned": sl.units_planned,
            "units_done": sl.units_done, "unit_label": sl.unit_label,
            "asset_type": sl.asset_type, "funding_source": sl.funding_source,
            "linked_grievances": len(linked),
            "distinct_residents": len({g.citizen_id for g in linked if g.citizen_id}),
            "requested_quantity": [g.requested_quantity for g in linked if g.requested_quantity],
            "priority": sorted({g.priority for g in linked}),
            "entries": [{"kind": e.kind, "amount": float(e.amount),
                         "date": str(e.entry_date), "source": e.funding_source}
                        for e in works.in_order(sl.entries)],
            "physical_percent": works.physical_percent(sl),
            "money": {k: float(getattr(m, k, 0) or 0)
                      for k in ("estimate", "requested", "approved", "received", "spent")},
        }
        print("\ncase study:", json.dumps(OUT["case_study"], indent=1, default=str)[:1200])

Path(Path(__file__).parent / "eval_extra.json").write_text(
    json.dumps(OUT, indent=1, default=str), encoding="utf8")
print("\nwritten eval_extra.json")
