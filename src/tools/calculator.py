"""Deductible (Franchise) and co-payment (Selbstbehalt) calculator, KVG basic insurance.

The model never does arithmetic: it extracts the inputs and calls this tool.
Rules (KVG/KVV, as published by the BAG; check against the source doc):

- The insured person pays the bills up to the chosen Franchise per calendar year.
- Above the Franchise: 10 % Selbstbehalt, capped at CHF 700 per year for adults
  and CHF 350 for children.
- Allowed Franchise levels: adults 300, 500, 1000, 1500, 2000, 2500;
  children 0, 100, 200, 300, 400, 500, 600.

Not covered (on purpose, stated in the result): hospital contribution
(Spitalbeitrag), maternity, prevention and other exemptions.
"""

from __future__ import annotations

from typing import Any

ADULT_FRANCHISES = (300, 500, 1000, 1500, 2000, 2500)
CHILD_FRANCHISES = (0, 100, 200, 300, 400, 500, 600)
SELBSTBEHALT_RATE = 0.10
SELBSTBEHALT_CAP = {"adult": 700.0, "child": 350.0}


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
) -> dict[str, Any]:
    """Split medical costs between the insured person and the insurer.

    Args:
        costs: Amount of the new bill(s) in CHF.
        franchise: Chosen yearly Franchise in CHF.
        franchise_used: Franchise already paid this year.
        selbstbehalt_used: Selbstbehalt already paid this year.
        person: "adult" or "child".
    """
    costs, franchise = float(costs), float(franchise)
    franchise_used, selbstbehalt_used = float(franchise_used), float(selbstbehalt_used)
    if person not in SELBSTBEHALT_CAP:
        raise ValueError("person must be 'adult' or 'child'")
    allowed = ADULT_FRANCHISES if person == "adult" else CHILD_FRANCHISES
    if franchise not in allowed:
        raise ValueError(f"franchise {franchise:g} is not allowed for {person}; allowed: {list(allowed)}")
    if costs < 0 or franchise_used < 0 or selbstbehalt_used < 0:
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
    customer = _chf(franchise_part + selbstbehalt_part)
    insurer = _chf(costs - customer)

    # The amount above the Franchise is named so an answer that mentions it can be verified.
    basis = f"10 % von CHF {_fmt(_chf(above))}" + (f", begrenzt auf CHF {_fmt(_chf(cap_left))}" if capped else "")
    explanation = (
        f"Kosten CHF {_fmt(costs)}: Franchise CHF {_fmt(franchise_part)} + Selbstbehalt CHF "
        f"{_fmt(selbstbehalt_part)} ({basis}) = Kundenanteil CHF {_fmt(customer)}; Versicherung CHF {_fmt(insurer)}."
    )
    return {
        "costs": _chf(costs),
        "franchise_part": franchise_part,
        "selbstbehalt_part": selbstbehalt_part,
        "customer_total": customer,
        "insurer_total": insurer,
        "franchise_left_after": _chf(franchise_left - franchise_part),
        "selbstbehalt_left_after": _chf(max(cap - selbstbehalt_used, 0.0) - selbstbehalt_part),
        "explanation": explanation,
        "not_included": "Spitalbeitrag, Mutterschaft, Prävention und andere Ausnahmen",
    }
