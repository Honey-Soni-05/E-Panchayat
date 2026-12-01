"""Where a work's money came from, when the record never said.

The budget screen has a table headed "Where the money came from", and its
first row read "Source not recorded — 4 works — Rs 34,50,000". That was true.
The four original works were carried into the ledger as an approval, a receipt
and what had been spent, and the record they came from held no source. It was
also a gap nobody could close: a source could only be given while making an
entry, and nobody made these.

An officer can now say where that money came from. What is pinned down here is
how little that is allowed to do: it fills entries that name no source, and
leaves alone every entry that does, every amount and every date.
"""

from datetime import date
from uuid import uuid4

import pytest
from app import seed as seeder
from app.db.session import SessionLocal
from app.models import Project
from app.services import works

API = "/api/v1"
HOME = "vil_loni_kalbhor"

SEEDED_SOURCES = {
    "proj_301": "cfc",
    "proj_302": "own",
    "proj_303": "scheme",
    "proj_304": "zp",
}


@pytest.fixture
def carried_over():
    """A work as the ledger inherited it: two totals, no source, nobody's entry."""
    project_id = f"proj_src_{uuid4().hex[:8]}"
    with SessionLocal() as db:
        project = Project(
            id=project_id, name="Community Hall Roof Repair", name_mr="समाज मंदिर छत दुरुस्ती",
            description="d", description_mr="d", progress=40, budget=500_000,
            utilized=200_000, status="Ongoing", status_mr="सुरू", ward=5,
            location="Ward 5", location_mr="वॉर्ड ५", latitude=18.48, longitude=74.02,
            village_id=HOME,
        )
        db.add(project)
        works.open_ledger(db, project, on=date(2026, 4, 1))
        db.commit()
    yield project_id
    with SessionLocal() as db:
        row = db.get(Project, project_id)
        if row is not None:
            db.delete(row)
            db.commit()


def _detail(client, headers, project_id: str) -> dict:
    resp = client.get(f"{API}/projects/{project_id}", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _record(client, headers, project_id: str, source: str):
    return client.post(
        f"{API}/projects/{project_id}/funding-source", headers=headers, json={"source": source}
    )


def _source_row(client, headers, code: str | None) -> dict:
    rows = client.get(f"{API}/budget/overview", headers=headers).json()["sources"]
    return next(
        (row for row in rows if row["code"] == code),
        {"approved": 0, "received": 0, "spent": 0, "projects": 0},
    )


def _money_sources(detail: dict) -> list[str | None]:
    return [e["fundingSource"] for e in detail["entries"] if e["kind"] != "estimate"]


# ── The seeded works ────────────────────────────────────────────────────────

@pytest.mark.parametrize("project_id, source", sorted(SEEDED_SOURCES.items()))
def test_the_original_works_say_where_their_money_came_from(client, officer, project_id, source):
    detail = _detail(client, officer, project_id)

    assert detail["fundingSource"] == source
    assert detail["sourceMissing"] == 0
    opening = [e for e in detail["entries"] if e["createdByName"] == "Carried over"]
    assert opening and {e["fundingSource"] for e in opening} == {source}


def test_reseeding_fills_the_source_on_a_database_seeded_before_it_was_recorded(client, officer):
    """Seeding leaves a work that already exists alone, so the sources in the
    seed file would never reach a database that was built without them."""
    with SessionLocal() as db:
        project = db.get(Project, "proj_304")
        for entry in project.entries:
            entry.funding_source = None
        project.funding_source = None
        db.commit()
    assert _detail(client, officer, "proj_304")["sourceMissing"] > 0

    with SessionLocal() as db:
        seeder.seed_projects(db, seeder.load_data())

    detail = _detail(client, officer, "proj_304")
    assert detail["sourceMissing"] == 0
    assert set(_money_sources(detail)) == {"zp"}
    # Said in the work's own history, attributed to what did it.
    last = detail["events"][-1]
    assert "Zilla Parishad" in last["note"]
    assert last["actorName"] == "Demo data"

    # Running it again finds nothing to do and writes nothing.
    events_before = len(detail["events"])
    with SessionLocal() as db:
        seeder.seed_projects(db, seeder.load_data())
    assert len(_detail(client, officer, "proj_304")["events"]) == events_before


# ── Recording a source ──────────────────────────────────────────────────────

def test_a_carried_over_work_is_counted_under_source_not_recorded(client, officer, carried_over):
    detail = _detail(client, officer, carried_over)
    assert detail["sourceMissing"] == 3
    assert _money_sources(detail) == [None, None, None]

    overview = client.get(f"{API}/budget/overview", headers=officer).json()
    row = next(r for r in overview["projects"] if r["id"] == carried_over)
    assert row["sourceMissing"] == 3
    unrecorded = next(s for s in overview["sources"] if s["code"] is None)
    assert unrecorded["label"] == "Source not recorded"
    assert unrecorded["approved"] >= 500_000


def test_an_officer_can_say_where_that_money_came_from(client, officer, carried_over):
    unrecorded_before = _source_row(client, officer, None)
    zp_before = _source_row(client, officer, "zp")
    before = _detail(client, officer, carried_over)

    resp = _record(client, officer, carried_over, "zp")

    assert resp.status_code == 200, resp.text
    after = resp.json()
    assert after["sourceMissing"] == 0
    assert after["fundingSource"] == "zp"
    assert _money_sources(after) == ["zp", "zp", "zp"]
    assert {e["fundingSourceLabel"] for e in after["entries"]} == {
        "Zilla Parishad / Panchayat Samiti grant"
    }

    # Nothing about the money itself moved: same entries, amounts and dates.
    def figures(detail):
        return [(e["id"], e["kind"], e["amount"], e["entryDate"]) for e in detail["entries"]]
    assert figures(after) == figures(before)
    assert after["finance"] == before["finance"]

    # It is in the work's history, with who did it.
    last = after["events"][-1]
    assert "Source of funds recorded as Zilla Parishad / Panchayat Samiti grant" in last["note"]
    assert "3 entries" in last["note"]
    assert last["actorName"] == "Panchayat Officer"

    # And the budget moved it from one line to the other, to the rupee.
    unrecorded_after = _source_row(client, officer, None)
    zp_after = _source_row(client, officer, "zp")
    for column, amount in (("approved", 500_000), ("received", 500_000), ("spent", 200_000)):
        assert unrecorded_before[column] - unrecorded_after[column] == amount
        assert zp_after[column] - zp_before[column] == amount


def test_a_source_already_recorded_is_not_overwritten(client, officer, carried_over):
    """This fills a blank. It is not a way to move money from one fund to
    another after the fact, which would be a different act."""
    # One payment made later, and attributed when it was made.
    paid = client.post(
        f"{API}/projects/{carried_over}/budget-entries", headers=officer,
        json={"kind": "spent", "amount": 50_000, "fundingSource": "cfc"},
    )
    assert paid.status_code == 201, paid.text

    after = _record(client, officer, carried_over, "own").json()
    by_kind = [(e["kind"], e["amount"], e["fundingSource"]) for e in after["entries"]]
    assert ("spent", 50_000, "cfc") in by_kind
    assert sorted(s for _, _, s in by_kind) == ["cfc", "own", "own", "own"]

    # With nothing left blank there is nothing to record, and nothing changes.
    again = _record(client, officer, carried_over, "state")
    assert again.status_code == 409
    assert "already says where its money came from" in again.json()["detail"]
    assert _money_sources(_detail(client, officer, carried_over)).count("own") == 3


def test_a_source_the_system_does_not_know_is_refused(client, officer, carried_over):
    resp = _record(client, officer, carried_over, "lottery")

    assert resp.status_code == 400
    assert _detail(client, officer, carried_over)["sourceMissing"] == 3


def test_an_estimate_and_a_request_are_not_asked_for_a_source(client, officer):
    """Neither is money from anywhere yet. A proposal that has been costed and
    sent up for sanction has nothing to answer for."""
    created = client.post(f"{API}/projects/proposals", headers=officer, json={
        "name": "Bus shelter at the weekly market", "description": "A covered shelter.",
        "ward": 6, "location": "Ward 6, market road", "grievanceIds": [], "estimate": 80_000,
    })
    assert created.status_code == 201, created.text
    project_id = created.json()["id"]
    try:
        for action in ("verify", "approve"):
            assert client.post(
                f"{API}/projects/{project_id}/decisions", headers=officer,
                json={"action": action, "note": "Checked."},
            ).status_code == 200
        asked = client.post(
            f"{API}/projects/{project_id}/budget-entries", headers=officer,
            json={"kind": "requested", "amount": 80_000},
        )
        assert asked.status_code == 201, asked.text

        detail = asked.json()
        assert [e["kind"] for e in detail["entries"]] == ["estimate", "requested"]
        assert detail["sourceMissing"] == 0
        assert _record(client, officer, project_id, "zp").status_code == 409
    finally:
        with SessionLocal() as db:
            db.delete(db.get(Project, project_id))
            db.commit()


# ── Who may ─────────────────────────────────────────────────────────────────

def test_only_this_villages_officer_can_record_a_source(
    client, officer, neighbour_officer, citizen, carried_over
):
    assert _record(client, neighbour_officer, carried_over, "zp").status_code == 403
    assert _record(client, citizen, carried_over, "zp").status_code == 403
    assert client.post(
        f"{API}/projects/{carried_over}/funding-source", json={"source": "zp"}
    ).status_code == 401

    assert _detail(client, officer, carried_over)["sourceMissing"] == 3
