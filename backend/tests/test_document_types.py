"""Document types: what a resident can file, and what a scheme asks for.

A resident was told "Girl's birth certificate — not uploaded" on a scheme, and
the upload form offered her an income certificate, an Aadhaar card or a 7/12
extract. The schemes ask for sixty-eight differently worded documents between
them; the form knew three.

What is pinned down here:

  * **The list is the schemes' own.** Every requirement in the seed names a
    type, and every type is asked for by some scheme. Nothing is on the list
    because it seemed useful.
  * **One document answers every scheme that asks for it.** A bank passbook is
    one booklet however four schemes phrase it. Matching is by type, and by
    name only where a type is missing on one side.
  * **A type is not proof of another type.** An Aadhaar card is not age proof
    because both are "ID". Only what a requirement lists satisfies it.
  * **The server names a typed document, not the screen.** And an unknown type
    is refused rather than stored as something that will never match.
"""

import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import select

from app import models
from app import seed as seeder
from app.db.session import SessionLocal
from app.models import CitizenDocument, Scheme
from app.services import doctypes, eligibility

API = "/api/v1"
SAVITA = "cit_102"
LEK_LADKI = "scheme_lek_ladki"

SEED = json.loads(
    (Path(models.__file__).parent / "seed_data.json").read_text(encoding="utf-8")
)
REQUIREMENTS = [
    (scheme["id"], requirement)
    for scheme in SEED["schemes"]
    for requirement in scheme.get("required_documents") or []
]

PDF = b"%PDF-1.4 a test file"


# ── The list ────────────────────────────────────────────────────────────────

def test_every_requirement_in_the_seed_names_a_type_that_exists():
    untyped = [(sid, r["name"]) for sid, r in REQUIREMENTS if not r.get("types")]
    unknown = [
        (sid, r["name"], code)
        for sid, r in REQUIREMENTS
        for code in r.get("types") or []
        if not doctypes.is_type(code)
    ]
    assert untyped == []
    assert unknown == []


def test_every_type_is_one_some_scheme_asks_for():
    """The claim behind "according to the schemes": the list was read off the
    requirements, not written from memory of what offices usually want."""
    asked_for = {code for _, r in REQUIREMENTS for code in r["types"]}
    assert set(doctypes.BY_CODE) - asked_for == set()


def test_types_have_two_names_and_no_two_share_one():
    seen: dict[str, str] = {}
    for doc_type in doctypes.TYPES:
        assert doc_type.label.strip() and doc_type.label_mr.strip()
        assert doc_type.group in doctypes.GROUPS
        for name in (doc_type.label, doc_type.label_mr, *doc_type.also):
            plain = doctypes._plain(name)
            assert seen.setdefault(plain, doc_type.code) == doc_type.code, name
    assert not doctypes.is_type(doctypes.OTHER)
    assert not doctypes.is_type(None)


def test_the_form_is_sent_the_list_grouped_with_other_last(client, citizen):
    rows = client.get(f"{API}/documents/types", headers=citizen).json()

    assert [row["code"] for row in rows[:-1]] == [
        t.code for group in doctypes.GROUPS for t in doctypes.TYPES if t.group == group
    ]
    assert rows[-1]["code"] == "other"
    ration = next(row for row in rows if row["code"] == "ration_card")
    assert ration == {
        "code": "ration_card", "label": "Ration card", "labelMr": "शिधापत्रिका (रेशन कार्ड)",
        "group": "entitlement", "groupLabel": "Income, category and entitlement",
        "groupLabelMr": "उत्पन्न, प्रवर्ग व पात्रता",
    }
    # Everything the schemes screen can say is "not uploaded" can be chosen here.
    offered = {row["code"] for row in rows}
    assert {code for _, r in REQUIREMENTS for code in r["types"]} <= offered

    assert client.get(f"{API}/documents/types").status_code == 401


@pytest.mark.parametrize("name, expected", [
    ("Aadhaar Card", "aadhaar"),
    ("aadhaar  card", "aadhaar"),
    ("आधार कार्ड", "aadhaar"),
    ("Income Certificate", "income_certificate"),
    # What the locker's three-item list called the land record.
    ("Land ownership 7/12 Extract", "land_record"),
    ("Bank passbook", "bank_passbook"),
    # Near a name is not a name. These are matched as text instead.
    ("Aadhaar-linked bank passbook", None),
    ("Certificate", None),
    ("", None),
    (None, None),
])
def test_a_name_is_recognised_only_when_it_is_exactly_a_types_name(name, expected):
    assert doctypes.recognise(name) == expected


# ── Matching ────────────────────────────────────────────────────────────────

def _scheme(*requirements: dict) -> SimpleNamespace:
    return SimpleNamespace(required_documents=list(requirements))


def _doc(kind: str | None, name: str, status: str = "Verified") -> CitizenDocument:
    return CitizenDocument(doc_kind=kind, doc_type=name, doc_type_mr=name, status=status)


def _gaps(scheme, *documents) -> tuple[list[str], list[str]]:
    missing, unverified = eligibility.check_documents(scheme, list(documents))
    return [g.name for g in missing], [g.name for g in unverified]


PASSBOOK_WORDINGS = [
    "Bank passbook", "Bank account passbook", "Aadhaar-linked bank passbook",
    "Bank or post office passbook", "Bank passbook (Aadhaar-linked)",
]


def test_one_passbook_answers_every_scheme_that_asks_for_one():
    scheme = _scheme(*({"name": name, "types": ["bank_passbook"]} for name in PASSBOOK_WORDINGS))
    passbook = _doc("bank_passbook", "Bank or post office passbook")

    assert _gaps(scheme, passbook) == ([], [])
    # Without it, all five are asked for.
    assert _gaps(scheme)[0] == PASSBOOK_WORDINGS


def test_the_seeded_wordings_of_one_document_all_name_the_same_type():
    for wording in PASSBOOK_WORDINGS:
        matches = [r for _, r in REQUIREMENTS if r["name"] == wording]
        assert matches, wording
        assert all(r["types"] == ["bank_passbook"] for r in matches), wording


def test_two_documents_are_not_the_same_because_their_names_share_a_word():
    """The old matcher compared names, so anything with "Aadhaar" in it was at
    risk of answering for anything else with "Aadhaar" in it."""
    scheme = _scheme({"name": "Aadhaar-linked bank passbook", "types": ["bank_passbook"]})

    assert _gaps(scheme, _doc("aadhaar", "Aadhaar card")) == (["Aadhaar-linked bank passbook"], [])
    assert _gaps(scheme, _doc("bank_passbook", "Bank or post office passbook")) == ([], [])


def test_a_requirement_that_offers_a_choice_is_met_by_either():
    scheme = _scheme({"name": "BPL certificate / Ration card", "types": ["bpl_certificate", "ration_card"]})

    assert _gaps(scheme, _doc("ration_card", "Ration card")) == ([], [])
    assert _gaps(scheme, _doc("bpl_certificate", "BPL certificate")) == ([], [])
    assert _gaps(scheme, _doc("income_certificate", "Income certificate"))[0] == [
        "BPL certificate / Ration card"
    ]


def test_only_what_a_requirement_lists_is_accepted_for_it():
    """A birth certificate states a date of birth, so the seed lists it under
    "Age proof". An Aadhaar card is not listed there, and is not accepted."""
    age_proof = next(r for _, r in REQUIREMENTS if r["name"] == "Age proof")
    scheme = _scheme(age_proof)

    assert _gaps(scheme, _doc("birth_certificate", "Birth certificate")) == ([], [])
    assert _gaps(scheme, _doc("school_certificate", "School leaving certificate")) == ([], [])
    assert _gaps(scheme, _doc("aadhaar", "Aadhaar card")) == (["Age proof"], [])
    assert _gaps(scheme, _doc("ration_card", "Ration card")) == (["Age proof"], [])


def test_a_document_filed_before_types_existed_is_read_from_its_name():
    scheme = _scheme(
        {"name": "Income certificate", "types": ["income_certificate"]},
        {"name": "7/12 land extract", "types": ["land_record"]},
    )

    assert _gaps(
        scheme,
        _doc(None, "Income Certificate"),
        _doc(None, "Land ownership 7/12 Extract"),
    ) == ([], [])


def test_something_filed_as_other_is_matched_by_what_it_was_called():
    typed = _scheme({"name": "Ration card", "types": ["ration_card"]})
    by_hand = _scheme({"name": "Farmer producer company share certificate", "name_mr": ""})

    # "Other" says it is none of the types, so its name is all there is.
    assert _gaps(typed, _doc("other", "Ration card")) == ([], [])
    assert _gaps(typed, _doc("other", "Tenancy agreement")) == (["Ration card"], [])
    assert _gaps(by_hand, _doc("other", "Farmer producer company share certificate")) == ([], [])


def test_a_requirement_typed_by_hand_is_recognised_when_it_uses_a_types_name():
    """A scheme an officer adds has no types on its requirements. One called
    "Voter ID" still means the voter ID."""
    scheme = _scheme({"name": "Voter ID", "name_mr": "मतदार ओळखपत्र"})

    assert _gaps(scheme, _doc("voter_id", "Voter ID")) == ([], [])
    assert _gaps(scheme, _doc("aadhaar", "Aadhaar card")) == (["Voter ID"], [])


def test_a_verified_copy_counts_ahead_of_one_still_waiting():
    scheme = _scheme({"name": "Aadhaar Card", "types": ["aadhaar"]})
    waiting = _doc("aadhaar", "Aadhaar card", "Pending Verification")
    verified = _doc("aadhaar", "Aadhaar card", "Verified")

    assert _gaps(scheme, waiting) == ([], ["Aadhaar Card"])
    assert _gaps(scheme, waiting, verified) == ([], [])


def test_what_is_missing_says_which_types_would_do():
    scheme = _scheme(
        {"name": "BPL certificate / Ration card", "types": ["bpl_certificate", "ration_card"]},
        {"name": "Voter ID"},
        {"name": "Letter from the Sarpanch"},
    )
    missing, _ = eligibility.check_documents(scheme, [])

    # In the requirement's own order; recognised from the name; or none at all.
    assert [gap.types for gap in missing] == [
        ["bpl_certificate", "ration_card"], ["voter_id"], [],
    ]


# ── Filing a document ───────────────────────────────────────────────────────

@pytest.fixture
def upload(client, citizen):
    """File a document as Savita. Whatever is filed is removed afterwards,
    from the database and from disk."""
    made: list[str] = []

    def _upload(expect=201, headers=None, citizen_id=SAVITA, **fields):
        resp = client.post(
            f"{API}/documents", headers=headers or citizen,
            data={"citizenId": citizen_id, **fields},
            files={"file": ("paper.pdf", PDF, "application/pdf")},
        )
        assert resp.status_code == expect, resp.text
        body = resp.json()
        if resp.status_code == 201:
            made.append(body["id"])
        return body

    yield _upload
    with SessionLocal() as db:
        for doc_id in made:
            row = db.get(CitizenDocument, doc_id)
            if row is None:
                continue
            if row.storage_path:
                Path(row.storage_path).unlink(missing_ok=True)
            db.delete(row)
        db.commit()


def test_a_document_filed_under_a_type_is_named_by_the_server(upload):
    """The screen sends a code. What the document is called is not its to say:
    a ration card filed as "Income certificate" would sit in an officer's queue
    under the wrong name."""
    filed = upload(docKind="ration_card", docType="Income certificate", docTypeMr="काहीही")

    assert filed["docKind"] == "ration_card"
    assert (filed["docType"], filed["docTypeMr"]) == ("Ration card", "शिधापत्रिका (रेशन कार्ड)")
    assert filed["status"] == "Pending Verification"


@pytest.mark.parametrize("code", [t.code for t in doctypes.TYPES])
def test_every_type_on_the_list_can_be_filed(upload, code):
    assert upload(docKind=code)["docKind"] == code


def test_a_type_that_does_not_exist_is_refused(client, citizen, upload):
    before = len(client.get(f"{API}/documents", headers=citizen).json())

    assert upload(expect=422, docKind="pan_card")["detail"] == "That is not a document type."
    assert len(client.get(f"{API}/documents", headers=citizen).json()) == before


def test_other_is_named_by_whoever_files_it(upload):
    assert upload(expect=422, docKind="other")["detail"] == "Say what the document is."
    assert upload(expect=422, docKind="other", docType="   ")["detail"] == "Say what the document is."
    assert "120 characters" in upload(expect=422, docKind="other", docType="x" * 121)["detail"]

    filed = upload(docKind="other", docType=" Tenancy agreement ")
    assert (filed["docKind"], filed["docType"], filed["docTypeMr"]) == (
        "other", "Tenancy agreement", "Tenancy agreement",
    )
    # Even when the name happens to be a type's: they said it was none of them.
    assert upload(docKind="other", docType="Ration card")["docKind"] == "other"


def test_the_form_as_it_used_to_be_still_files_and_is_typed_where_it_can_be(upload):
    """A request with a name and no type — what the three-item list sent."""
    assert upload(docType="Aadhaar Card", docTypeMr="आधार कार्ड")["docKind"] == "aadhaar"
    kept = upload(docType="Land ownership 7/12 Extract", docTypeMr="७/१२ उतारा")
    assert (kept["docKind"], kept["docType"]) == ("land_record", "Land ownership 7/12 Extract")
    assert upload(docType="Letter from the Sarpanch")["docKind"] is None
    assert upload(expect=422)["detail"] == "Choose what kind of document this is."


def test_a_resident_can_only_file_for_themselves(upload):
    upload(expect=403, citizen_id="cit_104", docKind="aadhaar")


# ── What the resident in the screenshot can now do ──────────────────────────

def _lek_ladki(client, headers) -> dict:
    rows = client.get(f"{API}/citizens/{SAVITA}/eligibility", headers=headers).json()
    return next(row for row in rows if row["schemeId"] == LEK_LADKI)


def test_a_document_a_scheme_says_is_not_uploaded_can_be_uploaded(client, citizen, officer, upload):
    wanted = "Girl's birth certificate"
    before = _lek_ladki(client, citizen)
    gap = next(g for g in before["missingDocuments"] if g["name"] == wanted)
    assert gap["types"] == ["birth_certificate"]

    filed = upload(docKind=gap["types"][0])

    # Filed and waiting: no longer "not uploaded".
    waiting = _lek_ladki(client, citizen)
    assert wanted not in [g["name"] for g in waiting["missingDocuments"]]
    assert (wanted, "Pending Verification") in [
        (g["name"], g["fileStatus"]) for g in waiting["unverifiedDocuments"]
    ]

    reviewed = client.post(
        f"{API}/documents/{filed['id']}/review", headers=officer, json={"status": "Verified"}
    )
    assert reviewed.status_code == 200, reviewed.text
    done = _lek_ladki(client, citizen)
    assert wanted not in [g["name"] for g in done["missingDocuments"] + done["unverifiedDocuments"]]


def test_every_document_the_schemes_list_as_missing_can_be_filed(client, officer):
    """Across every resident and scheme: nothing reads "not uploaded" without a
    type to upload it under."""
    with SessionLocal() as db:
        scheme_ids = [s.id for s in db.scalars(select(Scheme).where(Scheme.status == "active"))]
    untyped = set()
    for scheme_id in scheme_ids:
        rows = client.get(f"{API}/schemes/{scheme_id}/eligibility", headers=officer).json()
        for row in rows:
            for gap in row["missingDocuments"] + row["unverifiedDocuments"]:
                if not gap["types"]:
                    untyped.add((scheme_id, gap["name"]))
    assert untyped == set()


# ── A scheme's own list ─────────────────────────────────────────────────────

def _new_scheme(**over) -> dict:
    return {
        "id": f"scheme_test_{uuid4().hex[:8]}", "name": "Test Grant", "nameMr": "चाचणी अनुदान",
        "description": "d", "descriptionMr": "d", "benefit": "b", "benefitMr": "b",
        "criteria": {}, "status": "pending", **over,
    }


def test_a_scheme_cannot_ask_for_a_type_that_does_not_exist(client, officer):
    resp = client.post(f"{API}/schemes", headers=officer, json=_new_scheme(
        requiredDocuments=[{"name": "PAN card", "nameMr": "पॅन कार्ड", "types": ["pan_card"]}],
    ))

    assert resp.status_code == 422
    assert "not a document type: pan_card" in resp.text


def test_a_schemes_requirements_keep_their_types_and_a_typed_one_has_none(client, officer):
    body = _new_scheme(requiredDocuments=[
        {"name": "Ration card", "nameMr": "रेशन कार्ड", "types": ["ration_card"]},
        {"name": "Letter from the Sarpanch", "nameMr": "सरपंचांचे पत्र"},
    ])
    created = client.post(f"{API}/schemes", headers=officer, json=body)
    assert created.status_code == 201, created.text
    try:
        assert created.json()["requiredDocuments"] == [
            {"name": "Ration card", "nameMr": "रेशन कार्ड", "types": ["ration_card"]},
            {"name": "Letter from the Sarpanch", "nameMr": "सरपंचांचे पत्र", "types": []},
        ]
        with SessionLocal() as db:
            stored = db.get(Scheme, body["id"]).required_documents
        assert stored[1] == {"name": "Letter from the Sarpanch", "name_mr": "सरपंचांचे पत्र"}
    finally:
        with SessionLocal() as db:
            db.delete(db.get(Scheme, body["id"]))
            db.commit()


def test_reseeding_types_the_requirements_of_a_scheme_seeded_before_types(client, officer):
    """Seeding leaves a scheme that exists alone, so the types in the seed file
    would never reach a database that was built without them."""
    with SessionLocal() as db:
        scheme = db.get(Scheme, LEK_LADKI)
        original = scheme.required_documents
        try:
            untyped = [{"name": r["name"], "name_mr": r["name_mr"]} for r in original]
            # One requirement an officer has reworded since, and one they added.
            untyped[0] = {"name": "Birth certificate of the girl", "name_mr": untyped[0]["name_mr"]}
            untyped.append({"name": "Letter from the Sarpanch", "name_mr": "सरपंचांचे पत्र"})
            scheme.required_documents = untyped
            db.commit()

            seeder.seed_schemes(db, seeder.load_data())
            db.refresh(scheme)

            after = {r["name"]: r.get("types") for r in scheme.required_documents}
            assert after["Bank passbook"] == ["bank_passbook"]
            assert after["Voter ID (for final installment)"] == ["voter_id"]
            # Theirs, and left as they wrote it.
            assert after["Birth certificate of the girl"] is None
            assert after["Letter from the Sarpanch"] is None
            assert len(after) == len(untyped)
        finally:
            scheme.required_documents = original
            db.commit()
