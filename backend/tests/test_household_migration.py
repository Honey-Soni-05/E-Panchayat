"""The migration that gives a household one head.

The rest of the suite builds its tables straight from the models, so it never
runs a migration. This one is worth running: it does not only change columns,
it decides what to keep of rows that were wrong, and the deployed container
applies it by itself on start with nobody watching.

What it must not do is choose. Where the old data named several heads for one
household it has no way to know which was meant, and picking one — the eldest,
the first, the man — is the assumption the change exists to remove. Those
households come out with no head on record, to be recorded by a person.
"""

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.core.config import settings

BACKEND = Path(__file__).resolve().parents[1]
BEFORE, AFTER = "f5d2c9a41b78", "a3c7e91d5b24"
NOW = "2026-08-20 09:00:00.000000"

# id, household, gender, the old word, the old flag
LEGACY = [
    # Everyone flagged, as the seed left the Patils: no head can be told apart.
    ("a1", "fam_a", "Male", "Father", 1),
    ("a2", "fam_a", "Female", "Mother", 1),
    ("a3", "fam_a", "Male", "Son", 1),
    # Alone in the household and not flagged, as the seed left Sunil Ghadge.
    ("b1", "fam_b", "Male", "Household Head", 0),
    # One real head, a woman, and a member whose word can be trusted.
    ("c1", "fam_c", "Female", "Household Head", 1),
    ("c2", "fam_c", "Female", "Daughter", 0),
    # Two members and nobody flagged.
    ("d1", "fam_d", "Male", "Brother", 0),
    ("d2", "fam_d", "Female", "Sister", 0),
    # One head, one recognised word, one that is not.
    ("e1", "fam_e", "Male", "Household Head", 1),
    ("e2", "fam_e", "Female", "Wife", 0),
    ("e3", "fam_e", "Male", "Tenant", 0),
    # Flagged as a head while in no household at all.
    ("n1", None, "Female", None, 1),
]

EXPECTED = {
    "a1": None, "a2": None, "a3": None,
    "b1": "self",
    "c1": "self", "c2": "child",
    "d1": None, "d2": None,
    "e1": "self", "e2": "spouse", "e3": None,
    "n1": None,
}


@pytest.fixture
def alembic_config(tmp_path, monkeypatch):
    """Alembic pointed at a database of its own, at the revision before this one.

    No ini file is given. `alembic/env.py` hands one to `logging.fileConfig`,
    which would switch off every logger the rest of the suite is listening to.
    """
    path = tmp_path / "households.db"
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{path.as_posix()}")
    config = Config()
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(config, BEFORE)

    con = sqlite3.connect(path)
    for family in sorted({row[1] for row in LEGACY if row[1]}):
        con.execute(
            "INSERT INTO families (id, name, name_mr, ward, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?)",
            (family, family, family, 1, NOW, NOW),
        )
    for citizen_id, family, gender, word, flagged in LEGACY:
        con.execute(
            "INSERT INTO citizens (id, name, name_mr, age, gender, gender_mr, occupation,"
            " occupation_mr, income, ward, family_id, relation, relation_mr, is_head,"
            " is_bpl, secc_listed, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (citizen_id, citizen_id, citizen_id, 40, gender, gender, "o", "o", 1000, 1,
             family, word, word, flagged, 0, 0, NOW, NOW),
        )
    con.commit()
    con.close()
    return config, path


def _rows(path: Path, columns: str) -> dict[str, tuple]:
    con = sqlite3.connect(path)
    try:
        return {row[0]: row[1:] for row in con.execute(f"SELECT id, {columns} FROM citizens")}
    finally:
        con.close()


def _columns(path: Path) -> set[str]:
    con = sqlite3.connect(path)
    try:
        return {row[1] for row in con.execute("PRAGMA table_info(citizens)")}
    finally:
        con.close()


def test_it_keeps_what_can_be_trusted_and_chooses_nothing(alembic_config):
    config, path = alembic_config

    command.upgrade(config, AFTER)

    assert {cid: row[0] for cid, row in _rows(path, "relation_to_head").items()} == EXPECTED
    assert _columns(path).isdisjoint({"relation", "relation_mr", "is_head"})
    assert len(_rows(path, "name")) == len(LEGACY)


def test_afterwards_the_database_itself_refuses_a_second_head(alembic_config):
    config, path = alembic_config
    command.upgrade(config, AFTER)

    con = sqlite3.connect(path)
    try:
        with pytest.raises(sqlite3.IntegrityError):
            con.execute("UPDATE citizens SET relation_to_head = 'self' WHERE id = 'c2'")
        # A household with no head on record can be given one.
        con.execute("UPDATE citizens SET relation_to_head = 'self' WHERE id = 'a2'")
        # And two people in no household are not each other's rivals.
        con.execute("UPDATE citizens SET family_id = NULL WHERE id IN ('d1', 'd2')")
        con.execute("UPDATE citizens SET relation_to_head = 'self' WHERE id IN ('d1', 'd2')")
    finally:
        con.close()


def test_it_goes_back_without_bringing_the_extra_heads_back(alembic_config):
    config, path = alembic_config
    command.upgrade(config, AFTER)

    command.downgrade(config, BEFORE)

    old = _rows(path, "is_head, relation, relation_mr")
    assert "relation_to_head" not in _columns(path)
    assert {cid for cid, row in old.items() if row[0]} == {"b1", "c1", "e1"}
    assert old["c1"][1:] == ("Household Head", "कुटुंब प्रमुख")
    # The word written back is the one for the person's own gender.
    assert old["c2"][1:] == ("Daughter", "मुलगी")
    assert old["e2"][1:] == ("Wife", "पत्नी")
    assert old["a1"] == (0, None, None)

    # And forward again lands in the same place.
    command.upgrade(config, AFTER)
    assert {cid: row[0] for cid, row in _rows(path, "relation_to_head").items()} == EXPECTED


def test_the_models_and_the_migrations_describe_the_same_tables(alembic_config):
    """`alembic check`: a column or index declared on a model and missing from
    the migrations would exist in the tests and not in the deployed database."""
    config, _ = alembic_config
    command.upgrade(config, "head")

    command.check(config)
