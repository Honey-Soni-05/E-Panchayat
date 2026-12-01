"""Households: one head each, whoever the household names.

These exist because a resident opened her own record and was shown two heads of
her household, both of them men, one of them labelled "Father". The cause was
ordinary: the seed marked every resident who had a relative as a head, and
stored each person's relation as whatever the last relative to mention them had
called them. Nothing in the schema, the API or the suite objected.

What is pinned down here:

  * **A household has one head.** The routes refuse a second, and so does the
    database when the routes are bypassed.
  * **Nothing chooses the head.** No rule looks at gender, age, marital status
    or income; a mother with her children is a household and she heads it. A
    head is only ever replaced by an officer saying who the new one is.
  * **A relation is to the head.** It is stored without a gender in it, and the
    word shown follows the person's own gender.
  * **Nobody is left related to someone who is gone.** A head cannot be moved
    out or removed while others remain.

Anything that changes a seeded household puts it back, and every resident added
here is removed again, so the counts other files assert on still hold.
"""

from typing import get_args
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app import schemas
from app import seed as seeder
from app.db.session import SessionLocal
from app.models import Citizen, Family
from app.services import audit, eligibility, household

API = "/api/v1"
HOME = "vil_loni_kalbhor"
SAVITA, SANJAY, ANANDRAO = "cit_102", "cit_103", "cit_101"
SEEDED_FAMILIES = {"fam_patil", "fam_shinde", "fam_deshmukh", "fam_jadhav", "fam_ghadge"}
TOILET_INCENTIVE = "scheme_sbm_g"


# ── Scratch residents ───────────────────────────────────────────────────────

def _person(**over) -> dict:
    body = {
        "name": "Meera Kamble", "nameMr": "मीरा कांबळे", "age": 32,
        "gender": "Female", "genderMr": "महिला",
        "occupation": "Tailor", "occupationMr": "शिंपी",
        "income": 60000, "ward": 3,
    }
    body.update(over)
    return body


def _sweep(citizen_ids: list[str]) -> None:
    """Remove the residents a test added, and any household left with nobody."""
    with SessionLocal() as db:
        for citizen_id in citizen_ids:
            row = db.get(Citizen, citizen_id)
            if row is not None:
                db.delete(row)
        db.flush()
        for family in db.scalars(select(Family).where(Family.id.notin_(SEEDED_FAMILIES))):
            occupied = db.scalar(
                select(Citizen.id).where(Citizen.family_id == family.id).limit(1)
            )
            if occupied is None:
                db.delete(family)
        db.commit()


@pytest.fixture
def add(client, officer):
    """Add a resident for one test. Everything added is taken out afterwards."""
    made: list[str] = []

    def _add(*, headers=None, expect=201, **body):
        payload = _person(**body)
        payload.setdefault("id", f"cit_hh_{uuid4().hex[:8]}")
        made.append(payload["id"])
        resp = client.post(f"{API}/citizens", headers=headers or officer, json=payload)
        assert resp.status_code == expect, resp.text
        return resp.json()

    yield _add
    _sweep(made)


@pytest.fixture
def seeded_households():
    """For a test that rearranges a seeded household: put it back afterwards."""
    yield
    with SessionLocal() as db:
        seeder.reset_households(db, seeder.load_data())


def _resident(client, headers, citizen_id: str) -> dict:
    resp = client.get(f"{API}/citizens/{citizen_id}", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _household(client, headers, family_id: str) -> dict:
    rows = client.get(f"{API}/families", headers=headers).json()
    return next(row for row in rows if row["id"] == family_id)


def _heads(household_row: dict) -> list[str]:
    return [m["id"] for m in household_row["members"] if m["isHead"]]


# ── The seeded register ─────────────────────────────────────────────────────

def test_every_seeded_household_has_exactly_one_head(client, officer):
    rows = client.get(f"{API}/families", headers=officer).json()
    assert {row["id"] for row in rows} == SEEDED_FAMILIES
    for row in rows:
        assert len(_heads(row)) == 1, f"{row['name']} has heads {_heads(row)}"
        assert row["headId"] == _heads(row)[0]
        # The head is listed first, so a reader meets them before the relations.
        assert row["members"][0]["id"] == row["headId"]


def test_a_resident_is_not_shown_two_heads_of_her_own_household(client, citizen):
    """The screen that started this: Savita's record listed Anandrao and Sanjay
    as heads, and called Anandrao "Father"."""
    me = _resident(client, citizen, SAVITA)

    assert me["isHead"] is True
    assert me["relationToHead"] == "self"
    assert [m for m in me["familyMembers"] if m["isHead"]] == []

    members = {m["id"]: m for m in me["familyMembers"]}
    assert (members[SANJAY]["relation"], members[SANJAY]["relationMr"]) == ("Son", "मुलगा")
    assert (members[ANANDRAO]["relation"], members[ANANDRAO]["relationMr"]) == ("Brother", "भाऊ")


def test_a_member_is_shown_the_one_head_and_relations_to_that_head(client, officer):
    sanjay = _resident(client, officer, SANJAY)

    assert sanjay["isHead"] is False
    assert (sanjay["relationToHead"], sanjay["relation"]) == ("child", "Son")

    heads = [m for m in sanjay["familyMembers"] if m["isHead"]]
    assert [m["id"] for m in heads] == [SAVITA]
    assert heads[0]["relation"] == "Head of household"
    # Anandrao is Savita's brother. The word is his relation to her, the head —
    # not to Sanjay, whose record this is.
    anandrao = next(m for m in sanjay["familyMembers"] if m["id"] == ANANDRAO)
    assert anandrao["relationToHead"] == "sibling"


def test_seeded_heads_are_not_the_eldest_man_of_each_household(client, officer):
    """Not a rule being checked — the absence of one. A widow heads a household
    that has two grown men in it, a wife heads one her husband belongs to, and
    men head others."""
    rows = {r["id"]: r for r in client.get(f"{API}/families", headers=officer).json()}

    patil = rows["fam_patil"]
    head = patil["members"][0]
    assert (head["id"], head["gender"]) == (SAVITA, "Female")
    assert any(m["gender"] == "Male" and m["age"] > head["age"] for m in patil["members"])

    jadhav = rows["fam_jadhav"]
    assert jadhav["members"][0]["gender"] == "Female"
    assert [m["relation"] for m in jadhav["members"][1:]] == ["Husband"]

    genders = {row["members"][0]["gender"] for row in rows.values()}
    assert genders == {"Female", "Male"}


# ── Words ───────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("relation, gender, expected", [
    ("child", "Female", ("Daughter", "मुलगी")),
    ("child", "Male", ("Son", "मुलगा")),
    ("child", "Other", ("Child", "अपत्य")),
    ("spouse", "Male", ("Husband", "पती")),
    ("spouse", "Female", ("Wife", "पत्नी")),
    ("spouse", "Other", ("Spouse", "जोडीदार")),
    ("parent", "Female", ("Mother", "आई")),
    ("self", "Female", ("Head of household", "कुटुंब प्रमुख")),
    ("self", "Male", ("Head of household", "कुटुंब प्रमुख")),
    ("other_relative", "Male", ("Other relative", "इतर नातेवाईक")),
    (None, "Female", (None, None)),
    ("patriarch", "Male", (None, None)),
])
def test_the_word_follows_the_persons_own_gender(relation, gender, expected):
    assert household.words(relation, gender) == expected


def test_the_api_accepts_exactly_the_relations_the_service_knows():
    """The schema's Literal cannot be built from the service's table, so the
    two are written out twice. This is what stops them drifting."""
    assert get_args(schemas.MemberRelation) == household.MEMBER_RELATIONS


def test_the_form_is_sent_its_choices_and_the_head_is_not_one_of_them(client, officer, citizen):
    options = client.get(f"{API}/families/relations", headers=officer).json()

    codes = [option["code"] for option in options]
    assert codes == list(household.MEMBER_RELATIONS)
    assert "self" not in codes
    child = next(option for option in options if option["code"] == "child")
    assert child["byGender"]["Female"] == {"label": "Daughter", "labelMr": "मुलगी"}
    assert (child["label"], child["labelMr"]) == ("Child", "अपत्य")

    assert client.get(f"{API}/families/relations", headers=citizen).status_code == 403


# ── A mother and her children ───────────────────────────────────────────────

def test_a_mother_and_her_children_are_a_household_and_she_heads_it(client, officer, add):
    mother = add(maritalStatus="Single", newFamily={"name": "Kamble Family", "nameMr": "कांबळे कुटुंब"})

    assert mother["isHead"] is True
    assert mother["relationToHead"] == "self"
    assert (mother["familyName"], mother["familyNameMr"]) == ("Kamble Family", "कांबळे कुटुंब")
    assert mother["familyMembers"] == []

    daughter = add(
        name="Asha Kamble", nameMr="आशा कांबळे", age=9, occupation="Student",
        occupationMr="विद्यार्थी", income=0,
        familyId=mother["familyId"], relationToHead="child",
    )
    son = add(
        name="Rohan Kamble", nameMr="रोहन कांबळे", age=6, gender="Male", genderMr="पुरुष",
        occupation="Student", occupationMr="विद्यार्थी", income=0,
        familyId=mother["familyId"], relationToHead="child",
    )
    assert (daughter["relation"], daughter["relationMr"]) == ("Daughter", "मुलगी")
    assert (son["relation"], son["relationMr"]) == ("Son", "मुलगा")

    row = _household(client, officer, mother["familyId"])
    assert row["headId"] == mother["id"]
    assert _heads(row) == [mother["id"]]
    assert len(row["members"]) == 3
    # Nobody had to be entered as a husband for any of that to be accepted.
    assert "spouse" not in {m["relationToHead"] for m in row["members"]}
    # The household sits where she does.
    assert row["ward"] == mother["ward"]
    with SessionLocal() as db:
        assert db.get(Family, mother["familyId"]).village_id == HOME


@pytest.mark.parametrize("gender, age, marital_status", [
    ("Female", 32, "Single"),
    ("Female", 45, "Divorced"),
    ("Female", 28, "Abandoned"),
    ("Female", 61, "Widowed"),
    ("Female", 40, "Married"),
    ("Male", 40, "Married"),
    ("Male", 35, "Single"),
    ("Other", 30, None),
    # A household of orphaned children exists, and somebody in it is the one
    # the Panchayat deals with. The register records that; it does not veto it.
    ("Female", 16, None),
])
def test_starting_a_household_asks_nothing_about_who_its_head_is(add, gender, age, marital_status):
    body = {"gender": gender, "age": age, "newFamily": {"name": "Scratch Household"}}
    if marital_status:
        body["maritalStatus"] = marital_status
    head = add(**body)

    assert head["isHead"] is True
    assert head["relation"] == "Head of household"


def test_a_new_household_takes_its_marathi_name_from_the_english_one_if_none_is_given(add):
    head = add(newFamily={"name": "  Kamble Family  "})
    assert (head["familyName"], head["familyNameMr"]) == ("Kamble Family", "Kamble Family")


# ── One head ────────────────────────────────────────────────────────────────

def test_a_resident_cannot_be_added_as_a_second_head(client, officer, add):
    refused = add(expect=409, familyId="fam_patil", relationToHead="self")

    assert "Savita Patil" in refused["detail"]
    assert _heads(_household(client, officer, "fam_patil")) == [SAVITA]
    # Refused whole: no resident was left behind outside the household either.
    assert len(client.get(f"{API}/citizens", headers=officer).json()) == 10


def test_a_member_cannot_be_made_a_second_head_by_editing_them(client, officer):
    resp = client.patch(
        f"{API}/citizens/{SANJAY}", headers=officer, json={"relationToHead": "self"}
    )

    assert resp.status_code == 409
    assert "Savita Patil" in resp.json()["detail"]
    assert _resident(client, officer, SANJAY)["relationToHead"] == "child"


def test_the_database_refuses_a_second_head_when_the_api_is_bypassed():
    """The routes are one way in. A script, a seed or a console is another, and
    the flag this replaces was wrong on nine rows without anything noticing."""
    with SessionLocal() as db:
        db.get(Citizen, SANJAY).relation_to_head = "self"
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()
        assert db.get(Citizen, SANJAY).relation_to_head == "child"


def test_a_head_cannot_stop_being_one_without_a_successor(client, officer):
    resp = client.patch(
        f"{API}/citizens/{SAVITA}", headers=officer, json={"relationToHead": "parent"}
    )

    assert resp.status_code == 409
    # Told why, and what to do instead — not that her household "has no head".
    assert "Savita Patil is the head of Patil Family" in resp.json()["detail"]
    assert _heads(_household(client, officer, "fam_patil")) == [SAVITA]


def test_the_old_head_flag_is_no_longer_something_a_request_can_set(client, officer, add):
    """`isHead: true` used to be written straight to the row. It is ignored now:
    being the head follows from the household, not from saying so."""
    lodger = add(isHead=True, relation="Household Head")
    assert lodger["isHead"] is False
    assert lodger["familyId"] is None

    resp = client.patch(f"{API}/citizens/{SANJAY}", headers=officer, json={"isHead": True})
    assert resp.status_code == 200
    assert resp.json()["isHead"] is False


# ── Joining a household ─────────────────────────────────────────────────────

def test_joining_a_household_means_saying_how_you_are_related_to_its_head(client, officer, add):
    refused = add(expect=422, familyId="fam_patil")
    assert "related to the head" in refused["detail"]
    assert len(_household(client, officer, "fam_patil")["members"]) == 3

    joined = add(
        name="Kavita Patil", nameMr="कविता पाटील", age=35,
        familyId="fam_patil", relationToHead="child_in_law",
    )
    assert (joined["relation"], joined["relationMr"]) == ("Daughter-in-law", "सून")
    assert joined["isHead"] is False


@pytest.mark.parametrize("body, status", [
    # A relation with nobody to be related to.
    ({"relationToHead": "child"}, 422),
    # Two answers to "which household".
    ({"familyId": "fam_patil", "newFamily": {"name": "X"}}, 422),
    # A new household's first member is its head, not its head's child.
    ({"newFamily": {"name": "X"}, "relationToHead": "child"}, 422),
    ({"newFamily": {"name": "   "}}, 422),
    # Not in the vocabulary, which is closed.
    ({"familyId": "fam_patil", "relationToHead": "wife"}, 422),
    ({"familyId": "fam_no_such", "relationToHead": "child"}, 400),
])
def test_a_household_placement_that_does_not_make_sense_is_refused(client, officer, add, body, status):
    add(expect=status, **body)

    assert len(client.get(f"{API}/citizens", headers=officer).json()) == 10
    assert len(client.get(f"{API}/families", headers=officer).json()) == 5


def test_a_members_relation_can_be_corrected(client, officer, add):
    member = add(familyId="fam_patil", relationToHead="other_relative")

    resp = client.patch(
        f"{API}/citizens/{member['id']}", headers=officer, json={"relationToHead": "sibling"}
    )
    assert resp.status_code == 200
    assert resp.json()["relation"] == "Sister"

    # And the word follows the person: record her as male and it changes with her.
    resp = client.patch(
        f"{API}/citizens/{member['id']}", headers=officer,
        json={"gender": "Male", "genderMr": "पुरुष"},
    )
    assert resp.json()["relation"] == "Brother"


def test_a_relation_cannot_be_given_to_someone_in_no_household(client, officer, add):
    loner = add()
    resp = client.patch(
        f"{API}/citizens/{loner['id']}", headers=officer, json={"relationToHead": "child"}
    )
    assert resp.status_code == 400


# ── Changing the head ───────────────────────────────────────────────────────

@pytest.fixture
def kamble(add):
    """A mother who heads her household, her son and her daughter."""
    mother = add(newFamily={"name": "Kamble Family"})
    son = add(
        name="Rohan Kamble", nameMr="रोहन कांबळे", age=19, gender="Male", genderMr="पुरुष",
        familyId=mother["familyId"], relationToHead="child",
    )
    daughter = add(
        name="Asha Kamble", nameMr="आशा कांबळे", age=22,
        familyId=mother["familyId"], relationToHead="child",
    )
    return {"family": mother["familyId"], "mother": mother["id"],
            "son": son["id"], "daughter": daughter["id"]}


def _change_head(client, headers, family_id: str, head_id: str, relations: dict):
    return client.put(
        f"{API}/families/{family_id}/head", headers=headers,
        json={"headId": head_id, "relations": relations},
    )


def test_changing_the_head_restates_everyone_against_the_new_one(client, officer, kamble):
    resp = _change_head(client, officer, kamble["family"], kamble["son"], {
        kamble["mother"]: "parent", kamble["daughter"]: "sibling",
    })

    assert resp.status_code == 200, resp.text
    row = resp.json()
    assert row["headId"] == kamble["son"]
    assert _heads(row) == [kamble["son"]]
    words = {m["id"]: m["relation"] for m in row["members"]}
    assert words == {
        kamble["son"]: "Head of household",
        kamble["mother"]: "Mother",
        kamble["daughter"]: "Sister",
    }

    # And from a man to a woman, by the same route with the same checks.
    resp = _change_head(client, officer, kamble["family"], kamble["daughter"], {
        kamble["mother"]: "parent", kamble["son"]: "sibling",
    })
    assert resp.status_code == 200, resp.text
    assert _heads(resp.json()) == [kamble["daughter"]]
    assert _resident(client, officer, kamble["son"])["relation"] == "Brother"


def test_changing_the_head_needs_every_other_members_relation(client, officer, kamble):
    """Nothing is carried over or worked out. A son who becomes the head is not
    assumed to be the brother of everyone who was the old head's child."""
    resp = _change_head(client, officer, kamble["family"], kamble["son"], {
        kamble["mother"]: "parent",
    })

    assert resp.status_code == 422
    assert "Asha Kamble" in resp.json()["detail"]
    row = _household(client, officer, kamble["family"])
    assert row["headId"] == kamble["mother"]
    assert {m["relationToHead"] for m in row["members"]} == {"self", "child"}


@pytest.mark.parametrize("problem, status", [
    ("stranger_as_head", 400),
    ("relation_for_a_stranger", 400),
    ("relation_for_the_head", 400),
    ("a_second_head", 422),
    ("made_up_relation", 422),
])
def test_a_change_of_head_that_does_not_add_up_changes_nothing(client, officer, kamble, problem, status):
    relations = {kamble["mother"]: "parent", kamble["daughter"]: "sibling"}
    head = kamble["son"]
    if problem == "stranger_as_head":
        head = SAVITA
    elif problem == "relation_for_a_stranger":
        relations[SAVITA] = "parent"
    elif problem == "relation_for_the_head":
        relations[kamble["son"]] = "child"
    elif problem == "a_second_head":
        relations[kamble["daughter"]] = "self"
    elif problem == "made_up_relation":
        relations[kamble["daughter"]] = "dependant"

    resp = _change_head(client, officer, kamble["family"], head, relations)

    assert resp.status_code == status, resp.text
    row = _household(client, officer, kamble["family"])
    assert row["headId"] == kamble["mother"]
    assert _heads(_household(client, officer, "fam_patil")) == [SAVITA]


def test_the_same_head_can_be_confirmed_to_restate_the_relations(client, officer, kamble):
    resp = _change_head(client, officer, kamble["family"], kamble["mother"], {
        kamble["son"]: "grandchild", kamble["daughter"]: "child",
    })

    assert resp.status_code == 200
    assert _resident(client, officer, kamble["son"])["relation"] == "Grandson"


def test_a_missing_household_is_a_404(client, officer):
    assert _change_head(client, officer, "fam_no_such", SAVITA, {}).status_code == 404


# ── A household with no head on record ──────────────────────────────────────

@pytest.fixture
def headless():
    """Two people in a household with nobody recorded as its head — what the
    migration leaves where the old data named several heads."""
    family_id = f"fam_hh_{uuid4().hex[:8]}"
    ids = [f"cit_hh_{uuid4().hex[:8]}" for _ in range(2)]
    with SessionLocal() as db:
        db.add(Family(id=family_id, name="More Family", name_mr="मोरे कुटुंब",
                      ward=1, village_id=HOME))
        for citizen_id, name, gender in zip(ids, ("Sushila More", "Ganesh More"), ("Female", "Male")):
            db.add(Citizen(
                id=citizen_id, name=name, name_mr=name, age=50, gender=gender,
                gender_mr=gender, occupation="Tailor", occupation_mr="शिंपी",
                income=50000, ward=1, village_id=HOME, family_id=family_id,
                social_category="Open", land_holding_hectares=0.0, disability_percent=0,
            ))
        db.commit()
    yield {"family": family_id, "woman": ids[0], "man": ids[1]}
    _sweep(ids)


def test_no_head_on_record_is_shown_as_that_and_not_filled_in(client, officer, headless):
    row = _household(client, officer, headless["family"])

    assert row["headId"] is None
    assert _heads(row) == []
    assert {m["relationToHead"] for m in row["members"]} == {None}
    assert {m["relation"] for m in row["members"]} == {None}


def test_nobody_can_join_as_a_relation_of_a_head_who_is_not_on_record(client, officer, add, headless):
    refused = add(expect=409, familyId=headless["family"], relationToHead="child")
    assert "no head on record" in refused["detail"]


def test_nobody_in_it_can_be_given_a_relation_to_a_head_who_is_not_on_record(client, officer, headless):
    resp = client.patch(
        f"{API}/citizens/{headless['woman']}", headers=officer, json={"relationToHead": "spouse"}
    )

    assert resp.status_code == 409
    assert "no head on record" in resp.json()["detail"]
    assert _resident(client, officer, headless["woman"])["relationToHead"] is None


def test_the_first_person_recorded_in_an_empty_household_is_its_head(client, officer, add):
    """An empty household is not something the routes leave behind, but a seed
    or an older database can. Whoever is first has nobody to be related to."""
    family_id = f"fam_hh_{uuid4().hex[:8]}"
    with SessionLocal() as db:
        db.add(Family(id=family_id, name="Empty Household", name_mr="रिकामे कुटुंब",
                      ward=1, village_id=HOME))
        db.commit()

    refused = add(expect=409, familyId=family_id, relationToHead="child")
    assert "nobody in it yet" in refused["detail"]

    first = add(familyId=family_id)
    assert (first["isHead"], first["relationToHead"]) == (True, "self")


def test_recording_the_head_of_a_household_that_had_none(client, officer, headless):
    resp = _change_head(client, officer, headless["family"], headless["woman"], {
        headless["man"]: "spouse",
    })

    assert resp.status_code == 200, resp.text
    assert resp.json()["headId"] == headless["woman"]
    assert _resident(client, officer, headless["man"])["relation"] == "Husband"


def test_a_member_of_a_headless_household_can_be_recorded_as_its_head(client, officer, headless):
    resp = client.patch(
        f"{API}/citizens/{headless['man']}", headers=officer, json={"relationToHead": "self"}
    )

    assert resp.status_code == 200
    assert resp.json()["isHead"] is True
    # The other member is still not recorded as anything to him.
    assert _resident(client, officer, headless["woman"])["relationToHead"] is None


# ── Leaving, and being removed ──────────────────────────────────────────────

def test_a_head_cannot_be_moved_out_while_others_remain(client, officer, kamble):
    for body in ({"familyId": None}, {"familyId": "fam_patil", "relationToHead": "sibling"},
                 {"newFamily": {"name": "On Her Own"}}):
        resp = client.patch(f"{API}/citizens/{kamble['mother']}", headers=officer, json=body)
        assert resp.status_code == 409, resp.text
        assert "new head" in resp.json()["detail"]

    row = _household(client, officer, kamble["family"])
    assert row["headId"] == kamble["mother"]
    assert len(row["members"]) == 3


def test_a_head_cannot_be_removed_while_others_remain(client, officer, kamble):
    resp = client.delete(f"{API}/citizens/{kamble['mother']}", headers=officer)
    assert resp.status_code == 409
    assert _resident(client, officer, kamble["mother"])["isHead"] is True

    # Once the household has said who heads it now, her record can go.
    assert _change_head(client, officer, kamble["family"], kamble["daughter"], {
        kamble["mother"]: "parent", kamble["son"]: "sibling",
    }).status_code == 200
    assert client.delete(f"{API}/citizens/{kamble['mother']}", headers=officer).status_code == 204
    row = _household(client, officer, kamble["family"])
    assert (row["headId"], len(row["members"])) == (kamble["daughter"], 2)


def test_a_member_who_leaves_a_household_is_still_on_the_register(client, officer, kamble):
    """The household used to own its members: taking someone out of one deleted
    the person. The foreign key said SET NULL and the ORM said delete."""
    resp = client.patch(f"{API}/citizens/{kamble['son']}", headers=officer, json={"familyId": None})

    assert resp.status_code == 200
    body = resp.json()
    assert (body["familyId"], body["relationToHead"], body["isHead"]) == (None, None, False)
    assert _resident(client, officer, kamble["son"])["name"] == "Rohan Kamble"
    assert len(_household(client, officer, kamble["family"])["members"]) == 2


def test_removing_a_household_does_not_remove_the_people_in_it(kamble):
    with SessionLocal() as db:
        db.delete(db.get(Family, kamble["family"]))
        db.commit()
        for key in ("mother", "son", "daughter"):
            person = db.get(Citizen, kamble[key])
            assert person is not None
            assert person.family_id is None


def test_a_woman_can_leave_with_her_child_and_head_a_household_of_her_own(client, officer, add):
    husband = add(
        name="Suresh Gaikwad", nameMr="सुरेश गायकवाड", age=41, gender="Male", genderMr="पुरुष",
        newFamily={"name": "Gaikwad Family"},
    )
    wife = add(
        name="Rekha Gaikwad", nameMr="रेखा गायकवाड", age=36,
        familyId=husband["familyId"], relationToHead="spouse",
    )
    child = add(
        name="Pooja Gaikwad", nameMr="पूजा गायकवाड", age=11,
        familyId=husband["familyId"], relationToHead="child",
    )

    moved = client.patch(
        f"{API}/citizens/{wife['id']}", headers=officer,
        json={"newFamily": {"name": "Rekha Gaikwad's household"}},
    )
    assert moved.status_code == 200, moved.text
    her_household = moved.json()["familyId"]
    assert her_household != husband["familyId"]
    assert moved.json()["isHead"] is True

    joined = client.patch(
        f"{API}/citizens/{child['id']}", headers=officer,
        json={"familyId": her_household, "relationToHead": "child"},
    )
    assert joined.status_code == 200, joined.text
    assert joined.json()["relation"] == "Daughter"

    hers = _household(client, officer, her_household)
    assert (hers["headId"], len(hers["members"])) == (wife["id"], 2)
    his = _household(client, officer, husband["familyId"])
    assert (his["headId"], len(his["members"])) == (husband["id"], 1)


def test_a_household_left_with_nobody_in_it_is_removed(client, officer, add):
    alone = add(newFamily={"name": "Solo Household"})
    family_id = alone["familyId"]
    assert len(client.get(f"{API}/families", headers=officer).json()) == 6

    # The only member of a household is its head, and may leave it.
    assert client.delete(f"{API}/citizens/{alone['id']}", headers=officer).status_code == 204

    assert len(client.get(f"{API}/families", headers=officer).json()) == 5
    with SessionLocal() as db:
        assert db.get(Family, family_id) is None


def test_the_last_person_to_move_out_takes_the_household_with_them(client, officer, add):
    alone = add(newFamily={"name": "Solo Household"})

    moved = client.patch(
        f"{API}/citizens/{alone['id']}", headers=officer,
        json={"familyId": "fam_ghadge", "relationToHead": "sibling"},
    )

    assert moved.status_code == 200, moved.text
    assert moved.json()["familyName"] == "Ghadge Family"
    assert len(client.get(f"{API}/families", headers=officer).json()) == 5


# ── Who may do this ─────────────────────────────────────────────────────────

def test_another_villages_officer_cannot_change_a_households_head(client, officer, neighbour_officer):
    resp = _change_head(client, neighbour_officer, "fam_patil", SANJAY, {
        SAVITA: "parent", ANANDRAO: "other_relative",
    })

    assert resp.status_code == 403
    assert _heads(_household(client, officer, "fam_patil")) == [SAVITA]


def test_a_resident_cannot_change_who_heads_their_own_household(client, officer, citizen):
    resp = _change_head(client, citizen, "fam_patil", SANJAY, {
        SAVITA: "parent", ANANDRAO: "other_relative",
    })

    assert resp.status_code == 403
    assert _heads(_household(client, officer, "fam_patil")) == [SAVITA]


def test_a_new_household_belongs_to_the_village_of_the_officer_who_recorded_it(
    client, officer, neighbour_officer, add
):
    theirs = add(headers=neighbour_officer, newFamily={"name": "Theur Household"})

    assert [row["id"] for row in client.get(f"{API}/families", headers=neighbour_officer).json()] == [
        theirs["familyId"]
    ]
    assert theirs["familyId"] not in {
        row["id"] for row in client.get(f"{API}/families", headers=officer).json()
    }
    # And an officer of the other village cannot file their own resident under it.
    add(expect=403, familyId=theirs["familyId"], relationToHead="sibling")


def test_an_admin_cannot_file_a_resident_of_one_village_under_a_household_of_another(
    client, admin, neighbour_officer, add
):
    theirs = add(headers=neighbour_officer, newFamily={"name": "Theur Household"})

    resp = client.patch(
        f"{API}/citizens/{SANJAY}", headers=admin,
        json={"familyId": theirs["familyId"], "relationToHead": "sibling"},
    )

    assert resp.status_code == 400
    assert _resident(client, admin, SANJAY)["familyId"] == "fam_patil"


def test_a_resident_an_admin_adds_to_a_household_takes_its_village(admin, add):
    """An admin has no village of their own to give. Without this the resident
    had none either, and so appeared on no officer's register."""
    joined = add(headers=admin, familyId="fam_patil", relationToHead="grandchild")

    assert joined["villageId"] == HOME
    assert joined["relation"] == "Granddaughter"


def test_a_change_of_head_is_a_named_record_in_the_audit_trail():
    assert audit.identify(f"{API}/families/fam_patil/head") == ("family", "fam_patil")
    assert audit.identify(f"{API}/families/relations") == (None, None)
    assert audit.identify(f"{API}/families") == (None, None)


# ── What being the head changes ─────────────────────────────────────────────

def test_a_rule_about_household_heads_reads_the_recorded_head():
    with SessionLocal() as db:
        savita = eligibility.evaluate(db.get(Citizen, SAVITA), {"is_head": True})
        sanjay = eligibility.evaluate(db.get(Citizen, SANJAY), {"is_head": True})

    assert (savita.passed, savita.unknown) == (True, [])
    assert sanjay.passed is False
    assert sanjay.reasons == ["Scheme applies to household heads only"]


def test_no_head_on_record_is_a_question_for_an_officer_not_a_refusal(headless, add):
    loner = add()
    with SessionLocal() as db:
        in_headless = eligibility.evaluate(db.get(Citizen, headless["woman"]), {"is_head": True})
        in_none = eligibility.evaluate(db.get(Citizen, loner["id"]), {"is_head": True})

    for outcome in (in_headless, in_none):
        assert outcome.passed is True
        assert outcome.unknown == ["head of household"]


def _toilet_incentive(client, officer, citizen_id: str) -> dict:
    rows = client.get(f"{API}/citizens/{citizen_id}/eligibility", headers=officer).json()
    return next(row for row in rows if row["schemeId"] == TOILET_INCENTIVE)


# Above the poverty line, not SC or ST, no farm, no disability: nothing in the
# toilet incentive's other conditions applies to this person.
NO_OTHER_GROUND = {
    "isBpl": False, "socialCategory": "Open", "landHoldingHectares": 0.0,
    "disabilityPercent": 0, "occupation": "Tailor", "occupationMr": "शिंपी",
}


def test_a_woman_who_heads_her_household_qualifies_for_the_toilet_incentive(client, officer, add):
    """Swachh Bharat Mission (Gramin) lists women-headed households among those
    eligible. A register that assumed the head was a man could not see them."""
    mother = add(**NO_OTHER_GROUND, newFamily={"name": "Kamble Family"})

    row = _toilet_incentive(client, officer, mother["id"])

    assert row["status"] in ("Eligible", "Missing Documents"), row
    assert row["failedCriteria"] == []
    assert row["unknownAttributes"] == []


def test_the_same_woman_in_a_household_someone_else_heads_does_not(client, officer, add):
    brother = add(
        **NO_OTHER_GROUND, name="Nitin Kamble", nameMr="नितीन कांबळे",
        gender="Male", genderMr="पुरुष", newFamily={"name": "Kamble Family"},
    )
    sister = add(**NO_OTHER_GROUND, familyId=brother["familyId"], relationToHead="sibling")

    assert _toilet_incentive(client, officer, sister["id"])["status"] == "Ineligible"
    # Heading a household is not the condition; a woman heading it is. That is
    # the scheme's rule and it is applied as the scheme states it.
    assert _toilet_incentive(client, officer, brother["id"])["status"] == "Ineligible"


def test_an_unrecorded_head_sends_only_those_it_could_matter_to_for_review(client, officer, headless):
    """In a household with no head on record, the woman may be its head and the
    scheme may be hers, so an officer is asked. The man cannot qualify on that
    ground whoever heads it, so he is not sent to have a pointless question
    settled."""
    woman = _toilet_incentive(client, officer, headless["woman"])
    man = _toilet_incentive(client, officer, headless["man"])

    assert woman["status"] == "Needs Review"
    assert woman["unknownAttributes"] == ["head of household"]
    assert man["status"] == "Ineligible"
    assert man["unknownAttributes"] == []


def test_a_corrected_scheme_rule_reaches_a_database_seeded_before_it():
    """Seeding skips a scheme that already exists, so the women-headed-household
    ground would never arrive in a database that was seeded without it."""
    from app.models import Scheme

    data = seeder.load_data()
    woman_headed = {"gender": "Female", "is_head": True}
    with SessionLocal() as db:
        scheme = db.get(Scheme, TOILET_INCENTIVE)
        seeded_rules, seeded_status = scheme.criteria, scheme.status
        try:
            # As an older database holds it, and switched off by an officer.
            scheme.criteria = {"any_of": [{"requires_bpl": True}]}
            scheme.status = "pending"
            db.commit()

            assert seeder.refresh_scheme(db, data, TOILET_INCENTIVE) is True

            db.refresh(scheme)
            assert woman_headed in scheme.criteria["any_of"]
            # Whether it is switched on was the officer's call and is left alone.
            assert scheme.status == "pending"
            assert seeder.refresh_scheme(db, data, "scheme_no_such") is False
        finally:
            scheme.criteria, scheme.status = seeded_rules, seeded_status
            db.commit()


# ── Putting the seeded households back ──────────────────────────────────────

def test_the_seeded_households_can_be_put_back_after_being_rearranged(
    client, officer, add, seeded_households
):
    assert _change_head(client, officer, "fam_patil", SANJAY, {
        SAVITA: "parent", ANANDRAO: "other_relative",
    }).status_code == 200
    lodger = add(familyId="fam_patil", relationToHead="unrelated")
    assert _heads(_household(client, officer, "fam_patil")) == [SANJAY]

    with SessionLocal() as db:
        seeder.reset_households(db, seeder.load_data())

    row = _household(client, officer, "fam_patil")
    assert row["headId"] == SAVITA
    recorded = {m["id"]: m["relationToHead"] for m in row["members"]}
    assert recorded[SANJAY] == "child"
    assert recorded[ANANDRAO] == "sibling"
    # Someone an officer added stays, without a relation: theirs was to Sanjay.
    assert recorded[lodger["id"]] is None


def test_a_seeded_resident_moved_into_a_new_household_is_brought_home(
    client, officer, seeded_households
):
    moved = client.patch(
        f"{API}/citizens/{SANJAY}", headers=officer, json={"newFamily": {"name": "Sanjay's own"}}
    )
    assert moved.status_code == 200, moved.text
    assert len(client.get(f"{API}/families", headers=officer).json()) == 6

    with SessionLocal() as db:
        seeder.reset_households(db, seeder.load_data())

    assert _resident(client, officer, SANJAY)["familyId"] == "fam_patil"
    assert len(client.get(f"{API}/families", headers=officer).json()) == 5
