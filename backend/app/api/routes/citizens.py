"""Citizens and households."""

from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.deps import (
    assert_can_access_village,
    assert_can_read_citizen,
    get_current_user,
    require_officer,
    village_scope,
)
from app.db.session import get_db
from app.models import Citizen, Family, User
from app.schemas import (
    CitizenCreate,
    CitizenOut,
    CitizenUpdate,
    FamilyMemberOut,
    FamilyOut,
    HeadChange,
    NewFamily,
    RelationOption,
)
from app.services import household
from app.services.household import HouseholdError

router = APIRouter(tags=["citizens"])


def _refuse(exc: HouseholdError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.message)


def _member_out(m: Citizen) -> FamilyMemberOut:
    word, word_mr = household.words(m.relation_to_head, m.gender)
    return FamilyMemberOut(
        id=m.id, name=m.name, name_mr=m.name_mr, age=m.age, gender=m.gender,
        relation_to_head=m.relation_to_head, relation=word, relation_mr=word_mr,
        is_head=m.is_head,
    )


def _family_out(f: Family) -> FamilyOut:
    members = household.ordered(f.members)
    head = next((m for m in members if m.is_head), None)
    return FamilyOut(
        id=f.id, name=f.name, name_mr=f.name_mr, ward=f.ward,
        address=f.address, address_mr=f.address_mr,
        head_id=head.id if head else None,
        members=[_member_out(m) for m in members],
    )


def _to_out(c: Citizen) -> CitizenOut:
    """Rebuild the shape the React components expect, including the family
    members list that used to be denormalised onto every citizen row.

    Every relation in it is to the head of the household, not to `c`. The head
    is listed first and marked, so a reader can tell whom the words refer to.
    """
    members = [
        _member_out(m)
        for m in household.ordered(c.family.members if c.family else [])
        if m.id != c.id
    ]
    word, word_mr = household.words(c.relation_to_head, c.gender)
    return CitizenOut(
        id=c.id, village_id=c.village_id,
        name=c.name, name_mr=c.name_mr, age=c.age,
        gender=c.gender, gender_mr=c.gender_mr,
        occupation=c.occupation, occupation_mr=c.occupation_mr,
        income=float(c.income or 0), ward=c.ward, phone=c.phone,
        family_id=c.family_id, relation_to_head=c.relation_to_head,
        relation=word, relation_mr=word_mr,
        is_head=c.is_head, date_of_birth=c.date_of_birth,
        family_name=c.family.name if c.family else None,
        family_name_mr=c.family.name_mr if c.family else None,
        family_members=members,
        created_at=c.created_at,
        social_category=c.social_category, is_bpl=c.is_bpl,
        secc_listed=c.secc_listed, ration_card_type=c.ration_card_type,
        land_holding_hectares=c.land_holding_hectares,
        marital_status=c.marital_status, disability_percent=c.disability_percent,
    )


@router.get("/citizens", response_model=list[CitizenOut])
def list_citizens(
    search: str | None = Query(None, description="Match name, id or phone"),
    ward: int | None = None,
    limit: int = Query(200, le=1000),
    offset: int = 0,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[CitizenOut]:
    # A citizen sees exactly one row: their own.
    if user.role == "citizen":
        if not user.citizen_id:
            return []
        c = db.get(Citizen, user.citizen_id)
        return [_to_out(c)] if c else []

    stmt = select(Citizen).options(
        selectinload(Citizen.family).selectinload(Family.members)
    )
    # An officer sees their own Gram Panchayat only; an admin sees the district.
    scope = village_scope(user)
    if scope is not None:
        stmt = stmt.where(Citizen.village_id == scope)
    if ward is not None:
        stmt = stmt.where(Citizen.ward == ward)
    if search:
        pattern = f"%{search.lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Citizen.name).like(pattern),
                func.lower(Citizen.name_mr).like(pattern),
                func.lower(Citizen.id).like(pattern),
                func.lower(Citizen.phone).like(pattern),
            )
        )
    stmt = stmt.order_by(Citizen.ward, Citizen.name).limit(limit).offset(offset)
    return [_to_out(c) for c in db.scalars(stmt)]


@router.get("/citizens/{citizen_id}", response_model=CitizenOut)
def get_citizen(
    citizen_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CitizenOut:
    assert_can_read_citizen(db, user, citizen_id)
    citizen = db.get(Citizen, citizen_id)
    if citizen is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No citizen with that ID.")
    return _to_out(citizen)


def _assert_household_is_ours(db: Session, officer: User, family_id: str | None) -> None:
    """A resident may only be placed in a household of the officer's own village.

    This is a write that works as a read. The response to creating or editing a
    resident lists the other members of their household, so an officer who could
    name any household could have its members' names and ages handed back to
    them — from a village whose resident list they are not allowed to see.
    """
    if not family_id:
        return
    family = db.get(Family, family_id)
    if family is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No family with that ID.")
    assert_can_access_village(officer, family.village_id)


def _one_household(family_id: str | None, new_family: NewFamily | None) -> None:
    if family_id and new_family is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Give an existing household or a new one, not both.",
        )


def _place(
    db: Session,
    citizen: Citizen,
    *,
    family_id: str | None,
    new_family: NewFamily | None,
    relation: str | None,
) -> None:
    """Record a resident in an existing household, or in a new one of their own.

    A new household begins with this resident as its head. Nothing is asked
    about who they are before that is allowed: a woman on her own with her
    children is a household, and she is its head because she says so.
    """
    if new_family is not None:
        name = new_family.name.strip()
        if not name:
            raise HouseholdError("Give the new household a name.", 422)
        if relation not in (None, household.HEAD):
            raise HouseholdError(
                "A new household starts with this resident as its head.", 422
            )
        family = Family(
            id=f"fam_{uuid4().hex[:10]}",
            name=name,
            name_mr=(new_family.name_mr or "").strip() or name,
            ward=citizen.ward,
            village_id=citizen.village_id,
            address=new_family.address,
            address_mr=new_family.address_mr,
        )
        db.add(family)
        db.flush()
        household.join(db, citizen, family, household.HEAD)
        return

    if not family_id:
        if relation is not None:
            raise HouseholdError(
                "A relation is to the head of a household. Choose the household "
                "as well.",
                422,
            )
        return

    family = db.get(Family, family_id)
    # An officer is held to their own village before this is reached. An admin
    # is not held to any, so a resident they add takes the household's village,
    # and one who already has a village cannot be filed under another's.
    if citizen.village_id is None:
        citizen.village_id = family.village_id
    elif family.village_id != citizen.village_id:
        raise HouseholdError("That household belongs to another Gram Panchayat.", 400)
    household.join(db, citizen, family, relation)


@router.post("/citizens", response_model=CitizenOut, status_code=status.HTTP_201_CREATED)
def create_citizen(
    body: CitizenCreate,
    officer: User = Depends(require_officer),
    db: Session = Depends(get_db),
) -> CitizenOut:
    citizen_id = body.id or f"cit_{uuid4().hex[:10]}"
    if db.get(Citizen, citizen_id):
        raise HTTPException(status.HTTP_409_CONFLICT, "That citizen ID is already in use.")
    _one_household(body.family_id, body.new_family)
    _assert_household_is_ours(db, officer, body.family_id)

    # A new resident joins the officer's own village by default.
    citizen = Citizen(
        id=citizen_id,
        village_id=village_scope(officer),
        **body.model_dump(exclude={"id", "family_id", "relation_to_head", "new_family"}),
    )
    db.add(citizen)
    try:
        _place(
            db, citizen,
            family_id=body.family_id, new_family=body.new_family,
            relation=body.relation_to_head,
        )
    except HouseholdError as exc:
        db.rollback()
        raise _refuse(exc) from exc
    db.commit()
    db.refresh(citizen)
    return _to_out(citizen)


@router.patch("/citizens/{citizen_id}", response_model=CitizenOut)
def update_citizen(
    citizen_id: str,
    body: CitizenUpdate,
    officer: User = Depends(require_officer),
    db: Session = Depends(get_db),
) -> CitizenOut:
    # The role was checked and the village was not, so any officer in the block
    # could edit any resident. Income, age and ward are inputs to every
    # eligibility decision — editing them is deciding who qualifies.
    assert_can_read_citizen(db, officer, citizen_id)
    citizen = db.get(Citizen, citizen_id)
    if citizen is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No citizen with that ID.")

    given = body.model_fields_set
    _one_household(body.family_id, body.new_family)
    _assert_household_is_ours(db, officer, body.family_id)

    data = body.model_dump(
        exclude_unset=True, exclude={"family_id", "relation_to_head", "new_family"}
    )
    for field, value in data.items():
        setattr(citizen, field, value)

    # Which household, and how they are related to its head, go through the
    # household rules rather than being set like a phone number: one of them
    # being wrong is how a resident came to be shown two heads.
    moving = body.new_family is not None or (
        "family_id" in given and body.family_id != citizen.family_id
    )
    try:
        if moving:
            household.leave(db, citizen)
            _place(
                db, citizen,
                family_id=body.family_id, new_family=body.new_family,
                relation=body.relation_to_head,
            )
        elif body.relation_to_head is not None:
            household.set_relation(db, citizen, body.relation_to_head)
    except HouseholdError as exc:
        db.rollback()
        raise _refuse(exc) from exc

    db.commit()
    db.refresh(citizen)
    return _to_out(citizen)


@router.delete("/citizens/{citizen_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_citizen(
    citizen_id: str,
    officer: User = Depends(require_officer),
    db: Session = Depends(get_db),
) -> None:
    assert_can_read_citizen(db, officer, citizen_id)
    citizen = db.get(Citizen, citizen_id)
    if citizen is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No citizen with that ID.")
    try:
        household.leave(db, citizen)
    except HouseholdError as exc:
        db.rollback()
        raise _refuse(exc) from exc
    db.delete(citizen)
    db.commit()


@router.get("/families", response_model=list[FamilyOut])
def list_families(
    officer: User = Depends(require_officer), db: Session = Depends(get_db)
) -> list[FamilyOut]:
    """Households of the officer's own village. A row carries the name and age
    of everyone in it, so this is the resident list by another route and takes
    the same scope."""
    stmt = select(Family).options(selectinload(Family.members)).order_by(Family.name)
    scope = village_scope(officer)
    if scope is not None:
        stmt = stmt.where(Family.village_id == scope)
    return [_family_out(f) for f in db.scalars(stmt)]


@router.get("/families/relations", response_model=list[RelationOption])
def list_relations(_: User = Depends(require_officer)) -> list[dict]:
    """The ways a member can be related to the head of their household."""
    return household.vocabulary()


@router.put("/families/{family_id}/head", response_model=FamilyOut)
def change_head(
    family_id: str,
    body: HeadChange,
    officer: User = Depends(require_officer),
    db: Session = Depends(get_db),
) -> FamilyOut:
    """Record who heads a household. Any member can be named: the register
    holds what the household says, and applies no rule of its own about age,
    gender or earnings."""
    family = db.get(Family, family_id)
    if family is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No family with that ID.")
    assert_can_access_village(officer, family.village_id)
    try:
        household.change_head(db, family, body.head_id, dict(body.relations))
    except HouseholdError as exc:
        db.rollback()
        raise _refuse(exc) from exc
    db.commit()
    db.refresh(family)
    return _family_out(family)
