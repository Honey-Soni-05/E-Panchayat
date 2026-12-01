"""give a filed document a type

Revision ID: c8f2a17d4e63
Revises: a3c7e91d5b24
Create Date: 2026-10-09 21:40:18.224951
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c8f2a17d4e63'
down_revision: Union[str, None] = 'a3c7e91d5b24'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# The names documents have been filed under so far, and the type each one is.
# A copy rather than an import of app.services.doctypes, so this file keeps
# meaning what it meant when it was written. Compared in lower case.
#
# Where a name offered a choice ("BPL certificate / Ration card") the document
# is taken to be the first of the two. Such rows exist only because the demo
# files were generated from a scheme's wording; a person files one or the other.
_KIND_FOR_NAME: dict[str, tuple[str, ...]] = {
    "aadhaar": (
        "Aadhaar Card", "Aadhaar Card (Aadhaar-linked bank account)",
        "Aadhaar Card (child and parents)", "Guardian's Aadhaar Card",
    ),
    "voter_id": ("Voter ID", "Voter ID (for final installment)"),
    "photo_id": ("Government photo ID (interim, until health card issued)",),
    "photograph": ("Passport-size photograph",),
    "age_proof": ("Age proof",),
    "residence_certificate": ("Residence certificate", "Residence proof"),
    "domicile_certificate": (
        "Domicile certificate", "Maharashtra domicile / residence certificate",
        "Residence certificate (15 years Maharashtra domicile)",
    ),
    "address_proof": ("Address proof", "Property tax / utility bill"),
    "ration_card": (
        "Ration card", "Ration card / family ID", "Yellow/Saffron ration card",
        "Yellow or Orange Ration Card with Aadhaar number", "Ration card or address proof",
    ),
    "bpl_certificate": (
        "BPL certificate", "BPL certificate / Ration card",
        "BPL certificate or category proof",
    ),
    "income_certificate": (
        "Income certificate", "Parental income certificate",
        "Previous year's income certificate",
    ),
    "caste_certificate": (
        "Caste certificate (Scheduled Tribe)", "Caste certificate (SC/Navbouddha)",
        "Caste certificate (SC/Neo-Buddhist)", "Caste certificate (for SC/ST subsidy rate)",
    ),
    "disability_certificate": ("Disability certificate",),
    "birth_certificate": (
        "Birth certificate (for newborns)", "Girl child's birth certificate",
        "Girl's birth certificate",
    ),
    "marriage_certificate": ("Marriage/birth certificate (for marital-status categories)",),
    "death_certificate": ("Husband's death certificate", "Death certificate of the breadwinner"),
    "family_planning_certificate": ("Family planning certificate (for later installments)",),
    "bank_passbook": (
        "Bank passbook", "Bank account passbook", "Bank passbook (Aadhaar-linked)",
        "Aadhaar-linked bank passbook", "Bank or post office passbook",
        "Bank or post office savings account", "Bank account details",
    ),
    "land_record": (
        "7/12 land extract", "7/12 and 8-A land extracts",
        "Land ownership record (7/12 extract)", "Land records (7/12 and 8A)",
        # What the locker's own three-item list called it.
        "Land ownership 7/12 Extract",
    ),
    "property_proof": ("Property/plot ownership proof",),
    "school_certificate": ("School enrollment/leaving certificate",),
    "mark_sheet": (
        "Class VII or VIII mark sheet", "Previous year mark sheet",
        "Previous year mark sheet / attendance record",
    ),
    "bonafide_certificate": ("Bonafide/admission certificate from institution",),
    "admission_proof": ("Admission/CAP allotment proof (professional courses)",),
    "health_card": ("MJPJAY/RGJAY Health Card (if issued)",),
    "mcp_card": ("Mother and Child Protection card",),
    "gp_certificate": ("Local authority (Gram Panchayat) certification",),
    "official_list_entry": ("SECC-2011 beneficiary list entry",),
    "self_declaration": (
        "Family declaration (first two children)", "Landlessness/homelessness declaration",
        "Sowing declaration",
    ),
    "application_form": ("Job card application", "KYC application form", "Nominee details"),
}


def upgrade() -> None:
    """A filed document says what kind of document it is.

    Until now it had only a name, and a scheme's requirement had only a name,
    and the two were compared as text. Four schemes that ask for the same bank
    passbook in four wordings needed it filed four times. A document now
    carries a type from one closed list, and a requirement names the types that
    satisfy it.

    Every document already on file is given its type from the name it was filed
    under. The name itself is left exactly as it was: it is what the resident
    chose and what the officer verified. A name that is not in the table stays
    without a type and goes on being matched by name, as before.

    Plain SQL throughout, so `alembic upgrade --sql` shows what PostgreSQL runs.
    """
    op.add_column(
        "citizen_documents", sa.Column("doc_kind", sa.String(length=40), nullable=True)
    )

    documents = sa.table(
        "citizen_documents",
        sa.column("doc_type", sa.String),
        sa.column("doc_kind", sa.String),
    )
    for kind, names in _KIND_FOR_NAME.items():
        op.execute(
            documents.update()
            .where(sa.func.lower(documents.c.doc_type).in_([name.lower() for name in names]))
            .values(doc_kind=kind)
        )


def downgrade() -> None:
    """Back to names only. Nothing a resident filed is lost: the type was
    derived from the name, and the name was never changed."""
    with op.batch_alter_table("citizen_documents") as batch:
        batch.drop_column("doc_kind")
