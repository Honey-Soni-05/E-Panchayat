# -*- coding: utf-8 -*-
"""Collects every quantitative fact the paper reports, from the real code and
the real seed data. Nothing here is estimated or typed in by hand."""
import os, sys, tempfile, json
from pathlib import Path
from collections import Counter

REPO = Path(r"D:/E-Panchayat/backend")
sys.path.insert(0, str(REPO))

_TMP = Path(tempfile.gettempdir()) / "epan_measure.db"
_TMP.unlink(missing_ok=True)
os.environ.update(
    DATABASE_URL=f"sqlite:///{_TMP}", SECRET_KEY="measure-only",
    GEMINI_API_KEY="", SEED_DEFAULT_PASSWORD="Measure@12345",
)

from app.db.base import Base
from app.db.session import SessionLocal, engine
from app import seed as seeder
from app.models import (Citizen, Scheme, Grievance, Project, BudgetEntry,
                        Village, Facility, SabhaMeeting, CitizenDocument,
                        GrievanceEvent, ProjectEvent)
from app.services import eligibility as elig, indexer, classifier

Base.metadata.create_all(engine)
data = seeder.load_data()
with SessionLocal() as db:
    for fn in ("seed_hierarchy", "seed_villages"):
        getattr(seeder, fn)(db)
    for fn in ("seed_families", "seed_citizens", "seed_schemes", "seed_grievances",
               "seed_projects", "seed_documents", "seed_sabha", "seed_facilities"):
        try:
            getattr(seeder, fn)(db, data)
        except Exception as e:
            print(f"  (skip {fn}: {e})")
    for fn in ("seed_grievance_history", "assign_home_village", "seed_users",
               "seed_neighbour_officer", "seed_works_demo"):
        try:
            getattr(seeder, fn)(db)
        except Exception as e:
            print(f"  (skip {fn}: {e})")
    db.commit()

out = {}
with SessionLocal() as db:
    cits = db.query(Citizen).all()
    schemes = db.query(Scheme).all()
    grievs = db.query(Grievance).all()
    projs = db.query(Project).all()
    entries = db.query(BudgetEntry).all()

    out["dataset"] = {
        "villages": db.query(Village).count(),
        "villages_with_coords": db.query(Village).filter(Village.latitude.isnot(None)).count(),
        "citizens": len(cits), "schemes": len(schemes), "grievances": len(grievs),
        "projects": len(projs), "budget_entries": len(entries),
        "facilities": db.query(Facility).count(),
        "documents": db.query(CitizenDocument).count(),
        "sabha_meetings": db.query(SabhaMeeting).count(),
    }

    # ── Eligibility sweep ───────────────────────────────────────────────────
    verdicts = Counter()
    for s in schemes:
        for c in cits:
            a = elig.assess(c, s, list(c.documents))
            verdicts[a.status] += 1
    out["eligibility"] = {"pairs": len(cits) * len(schemes), "verdicts": dict(verdicts)}
    keys = Counter()
    for s in schemes:
        keys.update((s.criteria or {}).keys())
    out["criteria_keys"] = dict(keys.most_common())
    out["schemes_manual_review"] = sum(1 for s in schemes if (s.criteria or {}).get("manual_review"))
    out["schemes_any_of"] = sum(1 for s in schemes if "any_of" in (s.criteria or {}))

    # ── Retrieval index composition ─────────────────────────────────────────
    drafts = indexer.build_drafts(db)
    out["index"] = {
        "total_chunks": len(drafts),
        "by_type": dict(Counter(d.entity_type for d in drafts)),
        "resident_chunks": sum(1 for d in drafts if d.entity_type == "citizen"),
    }

    # ── Grievance classifier against the seeded labels ─────────────────────
    correct_cat = 0
    conf = Counter()
    kinds = Counter()
    for g in grievs:
        text = f"{g.title} {g.description}"
        try:
            res = classifier.classify(text)
            pred = getattr(res, "category", None)
        except Exception:
            pred = None
        if pred is not None:
            conf[(g.category, pred)] += 1
            if pred == g.category:
                correct_cat += 1
        kinds[getattr(g, "request_type", "?")] += 1
    out["classifier"] = {
        "grievances": len(grievs),
        "category_correct": correct_cat,
        "confusion": {f"{a}->{b}": n for (a, b), n in conf.items()},
    }
    out["request_types"] = dict(kinds)

    # ── Works lifecycle and money ───────────────────────────────────────────
    out["project_stages"] = dict(Counter(getattr(p, "stage", "?") for p in projs))
    out["entry_kinds"] = dict(Counter(getattr(e, "kind", "?") for e in entries))
    out["funding_sources"] = dict(Counter(
        getattr(e, "funding_source", None) or "unset" for e in entries))
    linked = sum(1 for g in grievs if getattr(g, "project_id", None))
    out["grievances_linked_to_project"] = linked
    out["projects_with_units"] = sum(1 for p in projs if getattr(p, "units_planned", None))
    out["events"] = {
        "grievance_events": db.query(GrievanceEvent).count(),
        "project_events": db.query(ProjectEvent).count(),
    }

print(json.dumps(out, indent=1, default=str))
