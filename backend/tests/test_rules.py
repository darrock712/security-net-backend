import json
from pathlib import Path

import pytest

from app import rules
from app.rules import check_lease

RENT = "2. RENT: Tenant shall pay $2,000 per month, due on the 1st."


def lease(*clauses: str) -> dict[str, dict]:
    """Check a lease made of RENT plus these clauses, keyed by term id."""
    text = "\n".join(["1. TERM: Twelve months.", RENT, *(f"{i}. {c}" for i, c in enumerate(clauses, 3)), "9. NOTICES: In writing."])
    return {t["id"]: t for t in check_lease(text)}


@pytest.mark.parametrize("term, clause, risk", [
    ("security_deposit", "SECURITY DEPOSIT: Tenant pays a security deposit of $2,000.", "low"),
    ("security_deposit", "SECURITY DEPOSIT: Tenant pays a security deposit of $2,001.", "high"),
    ("security_deposit", "SECURITY DEPOSIT: A deposit of $1,000, returned within 30 days.", "low"),
    ("security_deposit", "SECURITY DEPOSIT: A deposit of $1,000, returned within 45 days.", "high"),
    ("late_fee", "LATE FEES: A late fee of $10 applies after the 5th.", "low"),
    ("late_fee", "LATE FEES: A late fee of $10.50 applies after the 5th.", "high"),
    ("late_fee", "LATE FEES: A late fee of 5% of rent applies.", "high"),
    ("late_fee", "LATE FEES: A late fee may apply.", "medium"),
    ("landlord_entry", "ENTRY: Landlord may enter the unit with 48 hours notice.", "low"),
    ("landlord_entry", "ENTRY: Landlord may enter the unit with two (2) days written notice.", "low"),
    ("landlord_entry", "ENTRY: Landlord may enter the unit with 24-hour notice.", "high"),
    ("landlord_entry", "ENTRY: Landlord may enter the unit at any time.", "high"),
    ("landlord_entry", "ENTRY: Landlord may enter the unit for repairs.", "medium"),
    ("rent_increase", "RENT INCREASES: Landlord may raise rent with 180 days notice.", "low"),
    ("rent_increase", "RENT INCREASES: Landlord may raise rent with 179 days notice.", "high"),
    ("rent_increase", "RENT INCREASES: Landlord may raise rent.", "medium"),
    ("early_termination", "EARLY TERMINATION: Tenant owes three months' rent.", "high"),
    ("early_termination", "EARLY TERMINATION: Tenant owes 1 month's rent.", "medium"),
    ("early_termination", "EARLY TERMINATION: Tenant forfeits the deposit and pays two months rent.", "high"),
    ("pet_policy", "PETS: A pet deposit of $500 is required.", "low"),
    ("pet_policy", "PETS: A pet deposit of $501 is required.", "high"),
    ("pet_policy", "PETS: No pets.", "low"),
    ("pet_policy", "PETS: Fees at the landlord's discretion.", "medium"),
])
def test_each_limit(term, clause, risk):
    assert lease(clause)[term]["risk"] == risk


@pytest.mark.parametrize("clause", [
    "RIGHTS: Tenant waives all rights under the Residential Landlord-Tenant Act.",
    "DISPUTES: Tenant waives the right to join a class action.",
    "DEFAULT: Tenant agrees to a confession of judgment.",
    "COSTS: Tenant shall pay all of the Landlord's attorney fees.",
    "LIABILITY: Landlord is not liable for any injury on the property.",
    "PAYMENT: Rent may be paid only by electronic transfer.",
])
def test_flags_terms_a_lease_cannot_have(clause):
    term = lease(clause)["prohibited_terms"]
    assert term["risk"] == "high"
    assert clause in term["excerpt"]


def test_ordinary_clauses_are_not_called_prohibited():
    ordinary = lease(
        "PAYMENT: Rent may be paid by check or online.",
        "COSTS: The prevailing party may recover attorney fees as the law allows.",
        "LIABILITY: Tenant should carry renter's insurance.",
    )
    assert "prohibited_terms" not in ordinary


def test_missing_terms_say_not_found_and_come_last():
    terms = check_lease("1. A: x. 2. B: y. 3. LATE FEES: A late fee of $50. 4. C: z.")
    assert terms[0]["id"] == "late_fee"
    assert terms[-1]["risk"] == "unknown"
    assert {t["id"]: t["value"] for t in terms}["parking"] == "Not found"


def test_pet_rent_is_not_mistaken_for_the_monthly_rent():
    terms = {t["id"]: t for t in check_lease("Pet rent is $50 per month. The monthly rent is $1,800.")}
    assert terms["monthly_rent"]["value"] == "$1,800"


def test_reads_leases_without_numbered_clauses():
    terms = {t["id"]: t for t in check_lease("Rent is $1,500 per month. A security deposit of $3,000 is due. Thank you.")}
    assert terms["security_deposit"]["risk"] == "high"


def test_limits_match_the_knowledge_base():
    """The AI reads the JSON and the checker reads rules.py, so they must state the same law."""
    kb = json.loads((Path(__file__).parents[2] / "knowledge-base" / "seattle.json").read_text(encoding="utf-8"))
    limits = {r["id"]: r.get("limits") for r in kb["regulations"]}
    assert limits["security_deposit"] == {"max_months_rent": rules.DEPOSIT_MAX_MONTHS, "return_days": rules.DEPOSIT_RETURN_DAYS}
    assert limits["late_fee"] == {"max_dollars_per_month": rules.LATE_FEE_MAX}
    assert limits["landlord_entry"] == {"notice_hours": rules.ENTRY_NOTICE_HOURS}
    assert limits["rent_increase"] == {"notice_days": rules.RENT_INCREASE_NOTICE_DAYS}
    assert limits["pet_policy"] == {"deposit_max_pct": rules.PET_DEPOSIT_MAX_PCT}
