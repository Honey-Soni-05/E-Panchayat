"""Document types: what a resident can file, and what a scheme can ask for.

The locker offered three: an income certificate, an Aadhaar card and a 7/12
extract. The schemes on the same system ask for sixty-eight differently worded
things between them — a ration card, a birth certificate, a bank passbook, a
voter ID, a caste certificate — and a resident who was told "Girl's birth
certificate — not uploaded" had no way to upload one.

Listing all sixty-eight would not have fixed it. They are not sixty-eight
documents: "Bank passbook", "Bank account passbook", "Aadhaar-linked bank
passbook" and "Bank or post office passbook" are one booklet, asked for by four
schemes in four phrasings, and the old matcher compared the phrasings. A
resident would have had to file the same passbook four times under four names.

So there is one closed list of types, and both sides point at it:

  * a filed document has one type (`CitizenDocument.doc_kind`);
  * each requirement on a scheme names the type, or types, that satisfy it
    (`"types"` on the requirement). "BPL certificate / Ration card" names two,
    and either will do.

Every type here is one that at least one scheme's published requirements ask
for; a test holds that. Nothing was added because it seemed likely to be
useful. What an officer's verification decides is unchanged — a type says what
kind of paper it is, not whether this one is genuine or is the right person's.

Two things this deliberately does not do:

  * It does not treat one type as proof of another. An Aadhaar card is not
    accepted as age proof and a ration card is not accepted as a BPL
    certificate, unless the scheme's own requirement lists both. The one
    exception is definitional: a birth certificate and a school leaving
    certificate state a date of birth, so each is accepted where "age proof"
    is asked for, and that is written on the requirement, not assumed here.
  * It does not guess a type from a name it does not recognise. A document
    filed as "Other" and a requirement an officer typed by hand are compared by
    name, the way everything was before.
"""

from __future__ import annotations

from dataclasses import dataclass

OTHER = "other"


@dataclass(frozen=True)
class DocType:
    code: str
    label: str
    label_mr: str
    group: str
    # Names the same document has been filed or asked for under, for rows that
    # carry no type of their own. Not a general synonym list.
    also: tuple[str, ...] = ()


# In the order a form shows them.
GROUPS: dict[str, tuple[str, str]] = {
    "identity": ("Identity and age", "ओळख व वय"),
    "residence": ("Address and residence", "पत्ता व रहिवास"),
    "entitlement": ("Income, category and entitlement", "उत्पन्न, प्रवर्ग व पात्रता"),
    "family": ("Births, deaths and marriage", "जन्म, मृत्यू व विवाह"),
    "bank": ("Bank", "बँक"),
    "land": ("Land and property", "जमीन व मालमत्ता"),
    "education": ("Education", "शिक्षण"),
    "health": ("Health", "आरोग्य"),
    "forms": ("Forms, declarations and office records", "अर्ज, घोषणापत्रे व कार्यालयीन नोंदी"),
}

TYPES: tuple[DocType, ...] = (
    DocType("aadhaar", "Aadhaar card", "आधार कार्ड", "identity"),
    DocType("voter_id", "Voter ID", "मतदार ओळखपत्र", "identity"),
    DocType("photo_id", "Other government photo ID", "इतर शासकीय छायाचित्र ओळखपत्र", "identity"),
    DocType("photograph", "Passport-size photograph", "पासपोर्ट आकाराचे छायाचित्र", "identity"),
    DocType("age_proof", "Age proof", "वयाचा दाखला", "identity"),

    DocType("residence_certificate", "Residence certificate", "रहिवासी दाखला", "residence"),
    DocType("domicile_certificate", "Domicile certificate", "अधिवास प्रमाणपत्र", "residence"),
    DocType(
        "address_proof", "Address proof (property tax receipt or utility bill)",
        "पत्ता पुरावा (मालमत्ता कर पावती किंवा वीज बिल)", "residence",
        also=("Address proof",),
    ),

    DocType("ration_card", "Ration card", "शिधापत्रिका (रेशन कार्ड)", "entitlement",
            also=("रेशन कार्ड", "शिधापत्रिका")),
    DocType("bpl_certificate", "BPL certificate", "दारिद्र्यरेषेखालील (BPL) दाखला", "entitlement"),
    DocType("income_certificate", "Income certificate", "उत्पन्नाचा दाखला", "entitlement"),
    DocType("caste_certificate", "Caste certificate", "जातीचा दाखला", "entitlement"),
    DocType("disability_certificate", "Disability certificate", "दिव्यांगत्व प्रमाणपत्र",
            "entitlement"),

    DocType("birth_certificate", "Birth certificate", "जन्म दाखला", "family"),
    DocType("death_certificate", "Death certificate of a family member",
            "कुटुंबातील व्यक्तीचा मृत्यू दाखला", "family", also=("Death certificate",)),
    DocType("marriage_certificate", "Marriage certificate", "विवाह नोंदणी दाखला", "family"),
    DocType("family_planning_certificate", "Family planning certificate",
            "कुटुंब नियोजन प्रमाणपत्र", "family"),

    DocType("bank_passbook", "Bank or post office passbook", "बँक / पोस्ट ऑफिस पासबुक", "bank",
            also=("Bank passbook", "बँक पासबुक")),

    DocType(
        "land_record", "Land record (7/12 or 8-A extract)", "जमिनीचा उतारा (७/१२ किंवा ८-अ)",
        "land",
        # What the locker's own list called it until now.
        also=("Land ownership 7/12 Extract", "7/12 extract", "७/१२ उतारा"),
    ),
    DocType("property_proof", "Property or plot ownership proof",
            "मालमत्ता / भूखंड मालकी पुरावा", "land"),

    DocType("school_certificate", "School enrolment or leaving certificate",
            "शाळा प्रवेश / सोडल्याचा दाखला", "education"),
    DocType("mark_sheet", "Mark sheet", "गुणपत्रिका", "education"),
    DocType("bonafide_certificate", "Bonafide certificate", "बोनाफाईड प्रमाणपत्र", "education"),
    DocType("admission_proof", "Admission or allotment letter", "प्रवेश / वाटप पत्र", "education"),

    DocType("health_card", "Health scheme card", "आरोग्य योजना कार्ड", "health"),
    DocType("mcp_card", "Mother and Child Protection card", "माता व बाल संरक्षण कार्ड", "health"),

    DocType("gp_certificate", "Gram Panchayat certificate", "ग्रामपंचायत दाखला", "forms"),
    DocType("official_list_entry", "Entry in an official list (SECC, beneficiary list)",
            "अधिकृत यादीतील नोंद (एसईसीसी, लाभार्थी यादी)", "forms"),
    DocType("self_declaration", "Self-declaration", "स्वयंघोषणापत्र", "forms"),
    DocType("application_form", "Scheme application or KYC form", "योजनेचा अर्ज / केवायसी अर्ज",
            "forms"),
)

BY_CODE: dict[str, DocType] = {doc_type.code: doc_type for doc_type in TYPES}

# What a document filed as "Other" is called until the resident names it.
OTHER_LABELS = ("Other document", "इतर दस्तऐवज")


def _plain(text: str | None) -> str:
    """A name reduced to its letters and digits, so that case, spacing and
    punctuation do not decide whether two names are the same."""
    return "".join(ch for ch in (text or "").casefold() if ch.isalnum())


_BY_NAME: dict[str, str] = {}
for _type in TYPES:
    for _name in (_type.label, _type.label_mr, *_type.also):
        _BY_NAME.setdefault(_plain(_name), _type.code)


def is_type(code: str | None) -> bool:
    """A real type: one of the list, and not the catch-all."""
    return bool(code) and code in BY_CODE


def labels(code: str) -> tuple[str, str]:
    doc_type = BY_CODE[code]
    return doc_type.label, doc_type.label_mr


def recognise(name: str | None, name_mr: str | None = None) -> str | None:
    """The type a name is, when the name is one a type goes by.

    Exact, once case and punctuation are set aside — "Aadhaar Card" is the
    Aadhaar card, "Aadhaar-linked bank passbook" is not. Used only where there
    is no recorded type to read: a document filed before types existed, and a
    requirement written by hand. A near miss returns None and the two names are
    compared as text instead, which is no worse than before.
    """
    for candidate in (name, name_mr):
        code = _BY_NAME.get(_plain(candidate))
        if code:
            return code
    return None


def wanted_by(requirement: dict) -> set[str]:
    """The types that satisfy one of a scheme's requirements.

    Read from the requirement; failing that, recognised from its name. An empty
    set means the requirement can only be matched by name.
    """
    listed = {code for code in requirement.get("types") or [] if is_type(code)}
    if listed:
        return listed
    code = recognise(requirement.get("name"), requirement.get("name_mr") or requirement.get("nameMr"))
    return {code} if code else set()


def kind_of(doc_kind: str | None, doc_type: str | None, doc_type_mr: str | None = None) -> str | None:
    """The type a filed document is: the one recorded on it, or — for a row
    filed before types were recorded — the one its name is."""
    if is_type(doc_kind):
        return doc_kind
    if doc_kind == OTHER:
        return None
    return recognise(doc_type, doc_type_mr)


def vocabulary() -> list[dict]:
    """The list a form offers, grouped, with "Other" last."""
    out = []
    for doc_type in TYPES:
        group, group_mr = GROUPS[doc_type.group]
        out.append({
            "code": doc_type.code, "label": doc_type.label, "label_mr": doc_type.label_mr,
            "group": doc_type.group, "group_label": group, "group_label_mr": group_mr,
        })
    out.sort(key=lambda row: list(GROUPS).index(row["group"]))
    out.append({
        "code": OTHER, "label": OTHER_LABELS[0], "label_mr": OTHER_LABELS[1],
        "group": OTHER, "group_label": "Anything else", "group_label_mr": "इतर काही",
    })
    return out
