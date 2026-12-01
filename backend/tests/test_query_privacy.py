"""A question naming a resident must not be sent out to be embedded.

Resident records are kept out of the index, and personal facts are kept out of
the prompt. Both are tested elsewhere. The gap those two leave is the question
itself: the asker types it, so it can carry a name the database never supplied.

The last two tests assert the screen runs *before* the embedding call, by
sabotaging the embedder. If a question ever reaches it, the test fails rather
than quietly passing.
"""
import asyncio

import pytest

from app.db.session import SessionLocal
from app.models import Citizen, User
from app.services import retrieval
from app.services.retrieval import question_names_a_resident


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def resident(db):
    person = db.query(Citizen).first()
    assert person is not None, "seed data should contain residents"
    return person


@pytest.fixture()
def officer_user(db):
    user = db.query(User).filter(User.email == "officer@panchayat.gov.in").one()
    return user


# ── The screen itself ───────────────────────────────────────────────────────

def test_full_name_is_recognised(db, resident):
    assert question_names_a_resident(db, f"Is {resident.name} eligible for a pension?")


def test_name_is_recognised_whatever_the_case(db, resident):
    assert question_names_a_resident(db, f"what about {resident.name.upper()}")
    assert question_names_a_resident(db, f"what about {resident.name.lower()}")


def test_first_and_last_name_apart_are_recognised(db, resident):
    parts = resident.name.split()
    if len(parts) < 2:
        pytest.skip("this resident is recorded under a single name")
    assert question_names_a_resident(db, f"{parts[-1]}, {parts[0]}, which schemes apply?")


def test_marathi_spelling_is_recognised(db, resident):
    if not resident.name_mr:
        pytest.skip("no Devanagari spelling recorded")
    assert question_names_a_resident(db, f"{resident.name_mr} यांना कोणती योजना?")


def test_a_lone_given_name_is_not_treated_as_a_name(db, resident):
    parts = resident.name.split()
    if len(parts) < 2:
        pytest.skip("this resident is recorded under a single name")
    # Too weak to act on: a common given name would push ordinary questions
    # down the local path for no reason.
    assert not question_names_a_resident(db, f"what does {parts[0]} mean")


def test_ordinary_questions_are_not_flagged(db):
    for question in (
        "which wards have the most water complaints",
        "how much of the streetlight budget has been spent",
        "what did the last Gram Sabha decide",
    ):
        assert not question_names_a_resident(db, question)


# ── The screen runs before the embedder ─────────────────────────────────────

def test_named_question_never_reaches_the_embedder(db, resident, officer_user, monkeypatch):
    async def explode(_texts):
        raise AssertionError("the question was sent away to be embedded")

    monkeypatch.setattr(retrieval, "embed", explode)
    monkeypatch.setattr(retrieval.graph, "index_is_ready", lambda _db: True)

    out = asyncio.run(retrieval.gather_semantic(
        db, f"Is {resident.name} eligible for the widow pension?",
        officer_user, officer_user.village_id,
    ))
    assert out.mode == "local_named_resident"


def test_unnamed_question_still_uses_the_semantic_path(db, officer_user, monkeypatch):
    """The screen must not quietly disable semantic search for everything."""
    seen = {}

    async def fake_embed(texts):
        seen["texts"] = texts
        return [[0.0] * 768]

    monkeypatch.setattr(retrieval, "embed", fake_embed)
    monkeypatch.setattr(retrieval.graph, "index_is_ready", lambda _db: True)
    monkeypatch.setattr(retrieval.graph, "semantic_search", lambda *a, **k: [])

    asyncio.run(retrieval.gather_semantic(
        db, "which ward reports the most broken streetlights",
        officer_user, officer_user.village_id,
    ))
    assert "texts" in seen, "an unnamed question should still be embedded"
