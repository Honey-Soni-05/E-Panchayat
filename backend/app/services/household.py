"""Households: who heads one, and how everyone else is related to that person.

A household has one head, and it is whoever the household names. Nothing in
this module chooses one — not the eldest, not the earner and not the man. The
data this replaces marked every resident who had a relative as a head, and
labelled each person with whatever the last relative to mention them had called
them, so a widow's own card showed two men as heads and one of them as
"Father".

One thing is recorded, on the resident's row:

    relation_to_head    'self' for the head, otherwise how this person is
                        related to the head; null when the register does not say

A relation is always to the head and to nobody else, because a word with no
stated reference point is what went wrong before. It is stored without a gender
in it — 'child', not 'son' — and the word shown is worked out from the person's
own recorded gender. The two therefore cannot contradict each other, and the
head's gender never enters into it.

The vocabulary stops where a word would depend on which side of the family a
relative is on. Marathi has one word for a husband's brother and another for a
wife's brother, one for a brother's son and another for a sister's son, and the
register does not hold enough to choose between them. Those are "Other
relative" rather than a guess.

What the rules below refuse, and why:

  * a second head, because a household has one;
  * a relation in a household with no head, because there is nobody for it to
    be a relation to;
  * moving or removing a head while others remain, because everyone left behind
    would be recorded as related to someone who is no longer there. The officer
    names the new head first. The system never picks a successor.
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Citizen, Family

HEAD = "self"

# relation -> {gender: (English, Marathi)}. The None entry is the wording for a
# resident whose recorded gender is neither of the two the others are written
# for, and the wording a form shows before it knows whom it is about.
_WORDS: dict[str, dict[str | None, tuple[str, str]]] = {
    HEAD: {
        None: ("Head of household", "कुटुंब प्रमुख"),
    },
    "spouse": {
        "Male": ("Husband", "पती"),
        "Female": ("Wife", "पत्नी"),
        None: ("Spouse", "जोडीदार"),
    },
    "child": {
        "Male": ("Son", "मुलगा"),
        "Female": ("Daughter", "मुलगी"),
        None: ("Child", "अपत्य"),
    },
    "parent": {
        "Male": ("Father", "वडील"),
        "Female": ("Mother", "आई"),
        None: ("Parent", "पालक"),
    },
    "sibling": {
        "Male": ("Brother", "भाऊ"),
        "Female": ("Sister", "बहीण"),
        None: ("Sibling", "भावंड"),
    },
    "grandchild": {
        "Male": ("Grandson", "नातू"),
        "Female": ("Granddaughter", "नात"),
        None: ("Grandchild", "नातवंड"),
    },
    "grandparent": {
        "Male": ("Grandfather", "आजोबा"),
        "Female": ("Grandmother", "आजी"),
        None: ("Grandparent", "आजी/आजोबा"),
    },
    "child_in_law": {
        "Male": ("Son-in-law", "जावई"),
        "Female": ("Daughter-in-law", "सून"),
        None: ("Child's spouse", "अपत्याचा जोडीदार"),
    },
    "parent_in_law": {
        "Male": ("Father-in-law", "सासरे"),
        "Female": ("Mother-in-law", "सासू"),
        None: ("Spouse's parent", "जोडीदाराचे पालक"),
    },
    "other_relative": {
        None: ("Other relative", "इतर नातेवाईक"),
    },
    "unrelated": {
        None: ("Not related", "नातेवाईक नाही"),
    },
}

RELATIONS: tuple[str, ...] = tuple(_WORDS)
# What a member who is not the head can be recorded as.
MEMBER_RELATIONS: tuple[str, ...] = tuple(code for code in _WORDS if code != HEAD)


class HouseholdError(Exception):
    """A change the rules above do not allow. Routes turn this into a 4xx."""

    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ─────────────────────────────────────────────────────────────────────────────
# Words
# ─────────────────────────────────────────────────────────────────────────────

def words(relation: str | None, gender: str | None) -> tuple[str | None, str | None]:
    """The English and Marathi word for a relation, for a person of this gender.

    (None, None) when nothing is recorded, or when the row holds a code this
    vocabulary does not have: showing nothing is better than showing a guess.
    """
    forms = _WORDS.get(relation or "")
    if forms is None:
        return None, None
    return forms.get(gender) or forms[None]


def vocabulary() -> list[dict]:
    """The relations a form can offer, with the word for each gender.

    Sent to the client so that it holds no list of its own to drift from this
    one. The head is left out: who heads a household is its own question, not
    one of the answers to "how is this person related to the head".
    """
    return [
        {
            "code": code,
            "label": _WORDS[code][None][0],
            "label_mr": _WORDS[code][None][1],
            "by_gender": {
                gender: {"label": en, "label_mr": mr}
                for gender, (en, mr) in _WORDS[code].items()
                if gender is not None
            },
        }
        for code in MEMBER_RELATIONS
    ]


# ─────────────────────────────────────────────────────────────────────────────
# Reading a household
# ─────────────────────────────────────────────────────────────────────────────

def members_of(db: Session, family_id: str) -> list[Citizen]:
    """Everyone recorded in a household, read from the table.

    Queried rather than taken from `family.members`, which is a snapshot from
    whenever it was first loaded and does not see a member moved in or out by
    their `family_id` earlier in the same request.
    """
    db.flush()
    return list(db.scalars(select(Citizen).where(Citizen.family_id == family_id)))


def ordered(members: Iterable[Citizen]) -> list[Citizen]:
    """The head first, then everyone else by name — not by age and not by
    gender, either of which would read as a ranking."""
    return sorted(members, key=lambda m: (not m.is_head, m.name.lower(), m.id))


def heads_household(citizen: Citizen) -> bool | None:
    """Whether this resident heads their household, or None if nobody can say.

    None covers a resident who is in no household, and one whose household has
    no head on record. Neither is "not the head": for a scheme open to
    households headed by women, answering False to a woman because nobody has
    recorded her household yet would turn a gap in the register into a refusal.
    """
    if citizen.is_head:
        return True
    family = citizen.family
    if family is None:
        return None
    return False if any(m.is_head for m in family.members) else None


# ─────────────────────────────────────────────────────────────────────────────
# Changing a household
# ─────────────────────────────────────────────────────────────────────────────

def _others(db: Session, citizen: Citizen, family_id: str) -> list[Citizen]:
    return [m for m in members_of(db, family_id) if m.id != citizen.id]


def join(db: Session, citizen: Citizen, family: Family, relation: str | None) -> None:
    """Record a resident in a household.

    The first person in an empty household is its head: there is nobody else it
    could be and nobody for them to be related to. After that a relation has to
    be given, and it has to be to a head who is on record.
    """
    others = _others(db, citizen, family.id)
    head = next((m for m in others if m.is_head), None)

    if not others:
        if relation not in (None, HEAD):
            raise HouseholdError(
                f"{family.name} has nobody in it yet, so the first person "
                f"recorded in it is its head."
            )
        relation = HEAD
    elif relation is None:
        raise HouseholdError(
            "Say how this person is related to the head of the household.", 422
        )
    elif relation == HEAD:
        if head is not None:
            raise HouseholdError(
                f"{family.name} already has a head, {head.name}. To make someone "
                f"else its head, change the head of the household."
            )
    elif head is None:
        raise HouseholdError(
            f"{family.name} has no head on record. Record its head first — a "
            f"relation has to be to somebody."
        )

    citizen.family_id = family.id
    citizen.relation_to_head = relation
    db.flush()


def leave(db: Session, citizen: Citizen) -> None:
    """Take a resident out of their household, ahead of a move or a removal.

    A head cannot leave while others remain. A household that is left with
    nobody in it is removed, because it is not a household.
    """
    family_id = citizen.family_id
    if family_id is None:
        citizen.relation_to_head = None
        return

    others = _others(db, citizen, family_id)
    family = db.get(Family, family_id)
    if citizen.is_head and others:
        name = family.name if family else "the household"
        raise HouseholdError(
            f"{citizen.name} is the head of {name}. Record its new head first, "
            f"so that nobody is left related to someone who is no longer there."
        )

    citizen.family_id = None
    citizen.relation_to_head = None
    db.flush()
    if family is not None and not others:
        db.delete(family)
        db.flush()


def set_relation(db: Session, citizen: Citizen, relation: str) -> None:
    """Change how a member is recorded against the head of the household they
    are already in. Changing who the head is goes through `change_head`."""
    if citizen.family_id is None:
        raise HouseholdError(
            f"{citizen.name} is not recorded in a household, so there is no "
            f"head to be related to.",
            400,
        )
    if relation == citizen.relation_to_head:
        return

    family = db.get(Family, citizen.family_id)
    name = family.name if family else "the household"
    if citizen.is_head:
        raise HouseholdError(
            f"{citizen.name} is the head of {name}. To change that, record who "
            f"the new head is."
        )

    head = next((m for m in _others(db, citizen, citizen.family_id) if m.is_head), None)
    if relation == HEAD:
        if head is not None:
            raise HouseholdError(
                f"{name} already has a head, {head.name}. To make someone else "
                f"its head, change the head of the household."
            )
    elif head is None:
        raise HouseholdError(
            f"{name} has no head on record. Record its head first — a relation "
            f"has to be to somebody."
        )

    citizen.relation_to_head = relation
    db.flush()


def change_head(
    db: Session, family: Family, head_id: str, relations: dict[str, str]
) -> None:
    """Record who heads a household, and how everyone else is related to them.

    Every other member's relation is asked for, because each one was recorded
    against the outgoing head and means something different against the new
    one: her son is now the head, so she is no longer "head" but "mother". None
    of that is worked out here. A mother's husband is not always her child's
    father, and the register is told rather than left to assume.
    """
    members = members_of(db, family.id)
    new_head = next((m for m in members if m.id == head_id), None)
    if new_head is None:
        raise HouseholdError(
            "The head of a household has to be one of its members.", 400
        )

    others = [m for m in members if m.id != head_id]
    strangers = sorted(set(relations) - {m.id for m in others})
    if strangers:
        raise HouseholdError(
            "A relation was given for someone who is not another member of "
            f"this household: {', '.join(strangers)}.",
            400,
        )
    missing = [m.name for m in ordered(others) if m.id not in relations]
    if missing:
        raise HouseholdError(
            f"Say how each other member is related to {new_head.name}. "
            f"Missing: {', '.join(missing)}.",
            422,
        )
    if any(value not in MEMBER_RELATIONS for value in relations.values()):
        raise HouseholdError(
            "A household has one head, and every other member is related to "
            "that person in one of the listed ways.",
            400,
        )

    # The database allows a household one head at every instant, not only once
    # the request is over. So the outgoing head is given their new relation and
    # written before the incoming one is marked.
    for member in others:
        member.relation_to_head = relations[member.id]
    db.flush()
    new_head.relation_to_head = HEAD
    db.flush()
