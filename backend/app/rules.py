"""Check a lease against Seattle and Washington rules without an AI model.

Every number the law sets is a constant here and is mirrored in knowledge-base/seattle.json
(tests/test_rules.py fails if the two disagree). Results use the same shape the AI returns, so the
sidebar shows either one. This is pattern matching on common wording: it points a renter at clauses
to read closely, and "Not found" means "not recognized", not "not in the lease".
"""
import re
from dataclasses import asdict, dataclass

DEPOSIT_MAX_MONTHS = 1  # deposit + move-in fees, SMC 7.24.035
DEPOSIT_RETURN_DAYS = 30  # RCW 59.18.280
PET_DEPOSIT_MAX_PCT = 25  # of the first month's rent, SMC 7.24.035
LATE_FEE_MAX = 10  # dollars per month, SMC 7.24.034
ENTRY_NOTICE_HOURS = 48  # RCW 59.18.150
RENT_INCREASE_NOTICE_DAYS = 180  # SMC 7.24.030
EARLY_EXIT_TYPICAL_MONTHS = 2  # market norm, not a legal limit

NONE = "No specific regulation applies"


@dataclass
class Term:
    id: str
    label: str
    value: str = "Not found"
    risk: str = "unknown"  # low | medium | high | unknown
    explanation: str = "This checker did not recognize a clause about this. Look for it yourself or ask the landlord."
    citation: str = NONE
    market_note: str = ""
    excerpt: str = ""


WORD_NUMBERS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve".split())}
NUM = r"(\d+(?:\.\d+)?|" + "|".join(WORD_NUMBERS) + r")"
MONEY = r"\$\s?(\d[\d,]*(?:\.\d{1,2})?)"


def number(s: str) -> float:
    s = s.lower().replace(",", "")
    return float(WORD_NUMBERS.get(s, s) if s in WORD_NUMBERS else s)


def dollars(n: float) -> str:
    return f"${n:,.0f}" if n == int(n) else f"${n:,.2f}"


def split_clauses(text: str) -> list[str]:
    """Split into numbered clauses when the lease has them, else into sentences."""
    flat = re.sub(r"\s+", " ", text).strip()
    clauses = re.split(r"(?=(?<!\S)\d{1,2}[.)]\s+[A-Z])", flat)
    if len(clauses) < 4:
        clauses = re.split(r"(?<=[.;!?])\s+(?=[A-Z])", flat)
    return [c.strip() for c in clauses if c.strip()]


def find(clauses: list[str], pattern: str) -> str:
    """The clause that is about `pattern`: one that opens with it wins over one that mentions it."""
    hits = [c for c in clauses if re.search(pattern, c, re.I)]
    opening = [c for c in hits if re.search(pattern, c[:45], re.I)]
    return (opening or hits or [""])[0]


def first_number(pattern: str, clause: str) -> float | None:
    m = re.search(pattern, clause, re.I)
    return number(m.group(1)) if m else None


def monthly_rent(clauses: list[str]) -> tuple[float | None, str]:
    per_month = MONEY + r"\s*(?:USD\s*)?(?:per|a|each|every|/)\s*(?:calendar\s+)?month"
    for pattern in (per_month, r"(?:monthly\s+rent|rent)\b[^.$]{0,60}" + MONEY):
        for clause in clauses:
            if re.search(r"\brent\b", clause, re.I) and not re.search(r"\b(pet|parking|storage) (?:rent|fee)", clause[:45], re.I):
                amount = first_number(pattern, clause)
                if amount:
                    return amount, clause
    return None, ""


def check_deposit(clauses: list[str], rent: float | None) -> Term:
    t = Term("security_deposit", "Security Deposit")
    clause = find(clauses, r"security deposit|damage deposit")
    if not clause:
        return t
    t.excerpt, t.citation = clause, "SMC 7.24.035; RCW 59.18.280"
    amount = first_number(r"deposit[^$]{0,80}" + MONEY, clause) or first_number(MONEY, clause)
    returned = first_number(r"(?:within|no later than)\s+" + NUM + r"\s*(?:\(\d+\)\s*)?(?:calendar\s+)?days", clause)
    t.value = dollars(amount) if amount else "Amount not stated"
    problems = []
    if amount and rent and amount > rent * DEPOSIT_MAX_MONTHS:
        problems.append(f"The deposit is {amount / rent:.1f}x the monthly rent. In Seattle, the deposit and move-in fees "
                        "together can't be more than the first month's rent.")
    if returned and returned > DEPOSIT_RETURN_DAYS:
        problems.append(f"It gives the landlord {returned:.0f} days to return the deposit; state law allows {DEPOSIT_RETURN_DAYS}.")
    if problems:
        t.risk, t.explanation = "high", " ".join(problems)
    elif amount and rent:
        t.risk, t.explanation = "low", "The deposit is within Seattle's limit of one month's rent. Move-in fees count toward that limit too."
    else:
        t.risk, t.explanation = "medium", "Could not compare the deposit with the rent. Together with move-in fees it can't be more than one month's rent."
    return t


def check_late_fee(clauses: list[str], rent: float | None) -> Term:
    t = Term("late_fee", "Late Fee")
    clause = find(clauses, r"late (?:fee|charge|payment)")
    if not clause:
        return t
    t.excerpt, t.citation = clause, "SMC 7.24.034; RCW 59.18.170"
    near = r"late (?:fee|charge|payment)[^$%]{0,80}"
    amount = first_number(near + MONEY, clause) or first_number(MONEY + r"\s+late (?:fee|charge)", clause)
    pct = first_number(r"late (?:fee|charge|payment)[^$%]{0,80}?" + NUM + r"\s*(?:%|percent)", clause)
    if amount is None and pct is not None:
        t.value = f"{pct:g}% of rent"
        amount = rent * pct / 100 if rent else None
    elif amount is not None:
        t.value = dollars(amount)
    if amount is None:
        t.risk, t.explanation = "medium", f"No clear amount. Seattle caps late fees at {dollars(LATE_FEE_MAX)} a month, so ask for it in writing."
        t.value = t.value if pct is not None else "Amount not stated"
    elif amount > LATE_FEE_MAX:
        t.risk, t.explanation = "high", f"Seattle caps late fees at {dollars(LATE_FEE_MAX)} a month. This lease asks for {dollars(amount)}."
    else:
        t.risk, t.explanation = "low", f"Within Seattle's {dollars(LATE_FEE_MAX)} a month cap."
    return t


def check_entry(clauses: list[str]) -> Term:
    t = Term("landlord_entry", "Landlord Entry")
    clause = find(clauses, r"\b(?:entry|enter)\b[^.]{0,60}(?:premises|unit|dwelling|apartment|notice)|(?:landlord|owner|agent)[^.]{0,40}\benter\b|right of entry")
    if not clause:
        return t
    t.excerpt, t.citation = clause, "RCW 59.18.150"
    gap = r"[\s-]*(?:\(\d+\)\s*)?"
    hours = first_number(NUM + gap + r"hours?\b", clause)
    days = first_number(NUM + gap + r"days?\b", clause)
    notice = hours if hours is not None else days * 24 if days is not None else None
    if notice is None:
        t.value, t.risk = "Notice not stated", "medium"
        t.explanation = "The clause gives no notice period. State law still requires two days' written notice, except in an emergency."
        if re.search(r"without (?:prior )?notice|at any time", clause, re.I):
            t.value, t.risk = "Without notice", "high"
    else:
        t.value = f"{notice:g} hours' notice"
        if notice < ENTRY_NOTICE_HOURS:
            t.risk = "high"
            t.explanation = "State law requires at least two days' written notice before entry, or one day to show the unit. This lease gives less than two."
        else:
            t.risk, t.explanation = "low", "Meets the two-day written notice that state law requires."
    return t


def check_rent_increase(clauses: list[str]) -> Term:
    t = Term("rent_increase", "Rent Increases")
    clause = find(clauses, r"rent increases?|(?:increase|raise|adjust)[^.]{0,30}\brent\b")
    if not clause:
        return t
    t.excerpt, t.citation = clause, "SMC 7.24.030; RCW 59.18.140; RCW 59.18.700"
    days = first_number(NUM + r"[\s-]*(?:\(\d+\)\s*)?days?\b", clause)
    cap = "The state also caps most increases each year and bars any in the first 12 months."
    if days is None:
        t.value, t.risk = "Notice not stated", "medium"
        t.explanation = f"Seattle requires {RENT_INCREASE_NOTICE_DAYS} days' written notice of any increase. {cap}"
    elif days < RENT_INCREASE_NOTICE_DAYS:
        t.value, t.risk = f"{days:g} days' notice", "high"
        t.explanation = f"Seattle requires {RENT_INCREASE_NOTICE_DAYS} days' written notice of any increase; this lease gives {days:g}. {cap}"
    else:
        t.value, t.risk, t.explanation = f"{days:g} days' notice", "low", f"Meets Seattle's {RENT_INCREASE_NOTICE_DAYS}-day notice rule. {cap}"
    return t


def check_early_termination(clauses: list[str]) -> Term:
    t = Term("early_termination", "Early Termination")
    clause = find(clauses, r"early termination|terminat\w+[^.]{0,40}(?:before|prior to)|vacates? before|break(?:ing)? (?:the|this) lease")
    if not clause:
        return t
    t.excerpt, t.citation = clause, "RCW 59.18.310"
    months = first_number(NUM + r"\s*(?:\(\d+\)\s*)?months?['\u2019]?s?['\u2019]?\s+(?:of\s+)?rent", clause)
    forfeits = re.search(r"forfeit", clause, re.I)
    duty = "If you leave early, the landlord must make a reasonable effort to re-rent the unit, which limits what you owe."
    t.value = f"{months:g} months' rent" if months else "Penalty not clear"
    if months and (months > EARLY_EXIT_TYPICAL_MONTHS or (forfeits and months >= EARLY_EXIT_TYPICAL_MONTHS)):
        t.risk = "high"
        t.explanation = ("You would lose the deposit on top of the penalty. " if forfeits else "The penalty is above the usual one to two months. ") + duty
    else:
        t.risk, t.explanation = "medium", ("You would lose the deposit. " if forfeits else "") + duty
    return t


def check_pets(clauses: list[str], rent: float | None) -> Term:
    t = Term("pet_policy", "Pet Policy")
    clause = find(clauses, r"\bpets?\b|\banimals?\b")
    if not clause:
        return t
    t.excerpt, t.citation = clause, "SMC 7.24.035"
    deposit = first_number(r"pet (?:damage )?deposit[^$.]{0,60}" + MONEY, clause) or first_number(MONEY + r"[^$.]{0,20}pet (?:damage )?deposit", clause)
    if deposit:
        t.value = f"{dollars(deposit)} deposit"
        if rent and deposit > rent * PET_DEPOSIT_MAX_PCT / 100:
            t.risk = "high"
            t.explanation = f"Seattle caps a pet deposit at {PET_DEPOSIT_MAX_PCT}% of the first month's rent, which is {dollars(rent * PET_DEPOSIT_MAX_PCT / 100)} here."
        else:
            t.risk, t.explanation = "low", f"Seattle caps a pet deposit at {PET_DEPOSIT_MAX_PCT}% of the first month's rent."
    elif re.search(r"\bno (?:pets|animals)|not (?:allowed|permitted)|prohibited", clause, re.I):
        t.value, t.risk, t.explanation = "Not allowed", "low", "Pets are not allowed. Service and assistance animals have separate protections."
    else:
        t.value, t.risk = "Costs not stated", "medium"
        t.explanation = f"Get the amounts in writing before you sign. Seattle caps a pet deposit at {PET_DEPOSIT_MAX_PCT}% of the first month's rent."
    return t


# Terms a Washington lease may not contain. RCW 59.18.230(2) makes them unenforceable.
PROHIBITED = [
    ("waives rights under the tenant law", r"(?:tenant|lessee|resident)[^.]{0,40}\bwaives?\b[^.]{0,80}(?:rights?|remed(?:y|ies)|59\.18|landlord.tenant act)"),
    ("gives up the right to join a class action", r"waives?[^.]{0,80}class action"),
    ("agrees to a confession of judgment", r"confess(?:ion of|es)? judgment"),
    ("pays the landlord's attorney fees in every case", r"(?:tenant|lessee|resident)\s+(?:shall|must|will|agrees to)\s+pay[^.]{0,60}(?:landlord|owner|lessor)[^.]{0,20}(?:attorney|legal)[^.]{0,10}fees"),
    ("frees the landlord from liability", r"(?:landlord|owner|lessor)\s+(?:is|shall|will)\s+not\s+(?:be\s+)?(?:liable|responsible)\s+for\s+any"),
    ("can only pay rent electronically", r"(?:only|exclusively)[^.]{0,30}(?:electronic|online)[^.]{0,30}pay|pay[^.]{0,40}(?:only|exclusively)[^.]{0,30}(?:electronic|online)"),
]


def check_prohibited(clauses: list[str]) -> Term | None:
    found = [(what, c) for what, pattern in PROHIBITED for c in clauses[:] if re.search(pattern, c, re.I)]
    if not found:
        return None
    names = list(dict.fromkeys(what for what, _ in found))
    return Term("prohibited_terms", "Terms a lease can't have", f"{len(names)} found", "high",
                "This wording looks like something state law doesn't allow in a lease: the tenant " + "; ".join(names)
                + ". Terms like these can't be enforced, but ask for them to be removed.",
                "RCW 59.18.230", "", found[0][1])


def check_plain(clauses: list[str], id_: str, label: str, pattern: str, note: str) -> Term:
    t = Term(id_, label)
    clause = find(clauses, pattern)
    if clause:
        t.value, t.risk, t.explanation, t.excerpt = "See clause", "low", note, clause
    return t


def check_lease(text: str) -> list[dict]:
    """Every term, worst first, as plain dicts."""
    clauses = split_clauses(text)
    rent, rent_clause = monthly_rent(clauses)
    rent_term = Term("monthly_rent", "Monthly Rent")
    if rent:
        rent_term = Term("monthly_rent", "Monthly Rent", dollars(rent), "low", "Used to check the limits that depend on rent.", excerpt=rent_clause)
    sublet = check_plain(clauses, "subletting", "Subletting", r"sublet|sublease|assign(?:ment)?\b", "The lease sets this. Check whether you can sublet with written consent.")
    terms = [
        rent_term,
        check_deposit(clauses, rent),
        check_late_fee(clauses, rent),
        check_rent_increase(clauses),
        check_entry(clauses),
        check_early_termination(clauses),
        check_pets(clauses, rent),
        sublet,
        check_plain(clauses, "utilities", "Utilities", r"utilit", "Check exactly which utilities you pay for."),
        check_plain(clauses, "parking", "Parking", r"\bparking\b", "Check whether parking is included or costs extra."),
    ]
    prohibited = check_prohibited(clauses)
    if prohibited:
        terms.append(prohibited)
    order = {"high": 0, "medium": 1, "low": 2, "unknown": 3}
    out = [asdict(t) for t in sorted(terms, key=lambda t: order[t.risk])]
    for t in out:
        if len(t["excerpt"]) > 400:
            t["excerpt"] = t["excerpt"][:397].rstrip() + "..."
    return out
