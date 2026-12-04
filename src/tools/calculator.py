"""Deductible (Franchise) and co-payment (Selbstbehalt) calculator, KVG basic insurance.

The model never does arithmetic: it extracts the inputs and calls this tool.
Rules (KVG/KVV, as published by the BAG; check against the source doc):

- The insured person pays the bills up to the chosen Franchise per calendar year.
- Above the Franchise: 10 % Selbstbehalt, capped at CHF 700 per year for adults
  and CHF 350 for children.
- Allowed Franchise levels: adults 300, 500, 1000, 1500, 2000, 2500;
  children 0, 100, 200, 300, 400, 500, 600.
- Hospital stay: adults pay a Spitalbeitrag of CHF 15 per day on top of
  Franchise and Selbstbehalt (data/docs/kvg_kostenbeteiligung_de.md); it has no
  yearly cap and is part of the customer's share of the bill.

Not covered (on purpose, stated in the result): maternity, prevention and other
exemptions, e.g. no Spitalbeitrag for young adults up to 25 in education.
"""

from __future__ import annotations

from typing import Any

ADULT_FRANCHISES = (300, 500, 1000, 1500, 2000, 2500)
CHILD_FRANCHISES = (0, 100, 200, 300, 400, 500, 600)
SELBSTBEHALT_RATE = 0.10
SELBSTBEHALT_CAP = {"adult": 700.0, "child": 350.0}
SPITALBEITRAG_PER_DAY = {"adult": 15.0, "child": 0.0}


def _chf(value: float) -> float:
    """Round to 5 Rappen, like Swiss invoices."""
    return round(round(value * 20) / 20, 2)


def _fmt(value: float) -> str:
    return f"{value:.2f}".removesuffix(".00")


def cost_share(
    costs: float,
    franchise: float,
    franchise_used: float = 0,
    selbstbehalt_used: float = 0,
    person: str = "adult",
    hospital_days: float = 0,
) -> dict[str, Any]:
    """Split medical costs between the insured person and the insurer.

    Args:
        costs: Amount of the new bill(s) in CHF.
        franchise: Chosen yearly Franchise in CHF.
        franchise_used: Franchise already paid this year.
        selbstbehalt_used: Selbstbehalt already paid this year.
        person: "adult" or "child".
        hospital_days: Days of an inpatient hospital stay on this bill (Spitalbeitrag).
    """
    costs, franchise = float(costs), float(franchise)
    franchise_used, selbstbehalt_used = float(franchise_used), float(selbstbehalt_used)
    if person not in SELBSTBEHALT_CAP:
        raise ValueError("person must be 'adult' or 'child'")
    allowed = ADULT_FRANCHISES if person == "adult" else CHILD_FRANCHISES
    if franchise not in allowed:
        raise ValueError(f"franchise {franchise:g} is not allowed for {person}; allowed: {list(allowed)}")
    hospital_days = int(float(hospital_days))
    if costs < 0 or franchise_used < 0 or selbstbehalt_used < 0 or hospital_days < 0:
        raise ValueError("amounts must not be negative")

    cap = SELBSTBEHALT_CAP[person]
    franchise_left = max(franchise - franchise_used, 0.0)
    franchise_part = min(costs, franchise_left)
    above = costs - franchise_part
    cap_left = max(cap - selbstbehalt_used, 0.0)
    selbstbehalt_part = min(above * SELBSTBEHALT_RATE, cap_left)
    capped = above * SELBSTBEHALT_RATE > cap_left

    franchise_part = _chf(franchise_part)
    selbstbehalt_part = _chf(selbstbehalt_part)
    spitalbeitrag_part = _chf(hospital_days * SPITALBEITRAG_PER_DAY[person])
    customer = _chf(franchise_part + selbstbehalt_part + spitalbeitrag_part)
    insurer = _chf(max(costs - customer, 0.0))

    # The amount above the Franchise is named so an answer that mentions it can be verified.
    basis = f"10 % von CHF {_fmt(_chf(above))}" + (f", begrenzt auf CHF {_fmt(_chf(cap_left))}" if capped else "")
    hospital = (
        f" + Spitalbeitrag CHF {_fmt(spitalbeitrag_part)} ({hospital_days} Tage à CHF "
        f"{_fmt(SPITALBEITRAG_PER_DAY[person])})" if spitalbeitrag_part else ""
    )
    explanation = (
        f"Kosten CHF {_fmt(costs)}: Franchise CHF {_fmt(franchise_part)} + Selbstbehalt CHF "
        f"{_fmt(selbstbehalt_part)} ({basis}){hospital} = Kundenanteil CHF {_fmt(customer)}; "
        f"Versicherung CHF {_fmt(insurer)}."
    )
    return {
        "costs": _chf(costs),
        "franchise_part": franchise_part,
        "selbstbehalt_part": selbstbehalt_part,
        "spitalbeitrag_part": spitalbeitrag_part,
        "customer_total": customer,
        "insurer_total": insurer,
        "franchise_left_after": _chf(franchise_left - franchise_part),
        "selbstbehalt_left_after": _chf(max(cap - selbstbehalt_used, 0.0) - selbstbehalt_part),
        "explanation": explanation,
        "not_included": ("Mutterschaft, Prävention und andere Ausnahmen (z. B. kein Spitalbeitrag für junge "
                         "Erwachsene bis 25 in Ausbildung)" if hospital_days else
                         "Spitalbeitrag (nur bei stationärem Aufenthalt: hospital_days angeben), Mutterschaft, "
                         "Prävention und andere Ausnahmen"),
    }
