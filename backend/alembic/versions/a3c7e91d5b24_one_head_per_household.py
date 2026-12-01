"""one head for a household, and relations that say whom they are to

Revision ID: a3c7e91d5b24
Revises: f5d2c9a41b78
Create Date: 2026-10-08 19:24:11.507340
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a3c7e91d5b24'
down_revision: Union[str, None] = 'f5d2c9a41b78'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


INDEX = "uq_citizens_one_head_per_family"
IS_HEAD = sa.text("relation_to_head = 'self'")

# The words the old free-text column is known to have held, and the relation
# each one names. Trusted only in a household that had exactly one head for
# them to be relative to.
_FROM_WORDS: dict[str, tuple[str, ...]] = {
    "spouse": ("Spouse", "Husband", "Wife"),
    "child": ("Son", "Daughter", "Child"),
    "parent": ("Father", "Mother", "Parent"),
    "sibling": ("Brother", "Sister", "Sibling"),
    "grandchild": ("Grandson", "Granddaughter", "Grandchild"),
    "grandparent": ("Grandfather", "Grandmother", "Grandparent"),
    "child_in_law": ("Son-in-law", "Daughter-in-law"),
    "parent_in_law": ("Father-in-law", "Mother-in-law"),
}

# For the way back: relation -> gender -> (English, Marathi). A copy rather
# than an import, so this file keeps meaning what it meant when it was written.
_TO_WORDS: dict[str, dict[str | None, tuple[str, str]]] = {
    "spouse": {"Male": ("Husband", "पती"), "Female": ("Wife", "पत्नी"),
               None: ("Spouse", "जोडीदार")},
    "child": {"Male": ("Son", "मुलगा"), "Female": ("Daughter", "मुलगी"),
              None: ("Child", "अपत्य")},
    "parent": {"Male": ("Father", "वडील"), "Female": ("Mother", "आई"),
               None: ("Parent", "पालक")},
    "sibling": {"Male": ("Brother", "भाऊ"), "Female": ("Sister", "बहीण"),
                None: ("Sibling", "भावंड")},
    "grandchild": {"Male": ("Grandson", "नातू"), "Female": ("Granddaughter", "नात"),
                   None: ("Grandchild", "नातवंड")},
    "grandparent": {"Male": ("Grandfather", "आजोबा"), "Female": ("Grandmother", "आजी"),
                    None: ("Grandparent", "आजी/आजोबा")},
    "child_in_law": {"Male": ("Son-in-law", "जावई"), "Female": ("Daughter-in-law", "सून"),
                     None: ("Child's spouse", "अपत्याचा जोडीदार")},
    "parent_in_law": {"Male": ("Father-in-law", "सासरे"), "Female": ("Mother-in-law", "सासू"),
                      None: ("Spouse's parent", "जोडीदाराचे पालक")},
    "other_relative": {None: ("Other relative", "इतर नातेवाईक")},
    "unrelated": {None: ("Not related", "नातेवाईक नाही")},
}


def _citizens() -> sa.TableClause:
    return sa.table(
        "citizens",
        sa.column("id", sa.String),
        sa.column("family_id", sa.String),
        sa.column("gender", sa.String),
        sa.column("relation", sa.String),
        sa.column("relation_mr", sa.String),
        sa.column("is_head", sa.Boolean),
        sa.column("relation_to_head", sa.String),
    )


def upgrade() -> None:
    """Three columns that could disagree become one that cannot.

    `is_head` was a flag nothing kept true: the seed set it on every resident
    who had a relative, so most households had as many heads as members.
    `relation` was a word with no stated reference point, and `relation_mr` a
    translation of it. One column replaces all three — how this person is
    related to the head of their household, with 'self' for the head — and a
    partial unique index lets a household have only one.

    The rows that exist are carried over only as far as they can be trusted:

      * someone alone in a household is its head, there being nobody else;
      * a household that had exactly one head keeps that head, and its other
        members keep their relation where the old word is a recognised one;
      * a household that had several heads, or several members and no head,
        is left with none on record and no relations. Which of several "heads"
        was the real one is not something this can know, and choosing — the
        eldest, the first, the man — is the assumption this change removes.
        An officer records the head, or `python -m app.seed --reset-households`
        does it for the seeded demo households.

    Every statement is plain SQL with nothing read back into Python, so
    `alembic upgrade --sql` shows exactly what will run on PostgreSQL.
    """
    with op.batch_alter_table("citizens") as batch:
        batch.add_column(
            sa.Column("relation_to_head", sa.String(length=20), nullable=True)
        )

    c = _citizens()
    other = c.alias("other")
    same_household = other.c.family_id == c.c.family_id
    members = (
        sa.select(sa.func.count()).select_from(other)
        .where(same_household).scalar_subquery()
    )
    heads = (
        sa.select(sa.func.count()).select_from(other)
        .where(same_household, other.c.is_head == sa.true()).scalar_subquery()
    )
    housed = c.c.family_id.isnot(None)
    had_one_head = sa.and_(housed, members > 1, heads == 1)

    op.execute(
        c.update().where(housed, members == 1).values(relation_to_head="self")
    )
    op.execute(
        c.update().where(had_one_head, c.c.is_head == sa.true())
        .values(relation_to_head="self")
    )
    for relation, old_words in _FROM_WORDS.items():
        op.execute(
            c.update()
            .where(had_one_head, c.c.is_head == sa.false(), c.c.relation.in_(old_words))
            .values(relation_to_head=relation)
        )

    with op.batch_alter_table("citizens") as batch:
        batch.drop_column("relation")
        batch.drop_column("relation_mr")
        batch.drop_column("is_head")

    # After the table is rebuilt, not inside the batch: SQLite's batch mode
    # recreates the table, and this is the one index on it that has a WHERE.
    op.create_index(
        INDEX, "citizens", ["family_id"], unique=True,
        sqlite_where=IS_HEAD, postgresql_where=IS_HEAD,
    )


def downgrade() -> None:
    """Back to a flag and two words.

    The head is flagged and every recorded relation is written out as the word
    for it, so the older code shows the same thing it would be shown now. What
    does not come back is what was wrong: no household gets a second head.
    """
    op.drop_index(INDEX, table_name="citizens")

    with op.batch_alter_table("citizens") as batch:
        batch.add_column(sa.Column("relation", sa.String(length=80), nullable=True))
        batch.add_column(sa.Column("relation_mr", sa.String(length=80), nullable=True))
        batch.add_column(
            sa.Column("is_head", sa.Boolean(), nullable=False, server_default=sa.false())
        )

    c = _citizens()
    op.execute(
        c.update().where(c.c.relation_to_head == "self")
        .values(is_head=sa.true(), relation="Household Head", relation_mr="कुटुंब प्रमुख")
    )
    for relation, by_gender in _TO_WORDS.items():
        recorded = c.c.relation_to_head == relation
        english, marathi = by_gender[None]
        op.execute(c.update().where(recorded).values(relation=english, relation_mr=marathi))
        for gender, (english, marathi) in by_gender.items():
            if gender is None:
                continue
            op.execute(
                c.update().where(recorded, c.c.gender == gender)
                .values(relation=english, relation_mr=marathi)
            )

    with op.batch_alter_table("citizens") as batch:
        batch.alter_column(
            "is_head", server_default=None,
            existing_type=sa.Boolean(), existing_nullable=False,
        )
        batch.drop_column("relation_to_head")
