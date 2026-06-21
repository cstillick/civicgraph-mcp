"""Bounded data slices.

A *slice* is the precise, named subset of the three federal sources we ingest in
v1. Keeping ingestion to a slice is a deliberate scope decision (see
``docs/slice.md``): a correct, explainable small graph is the v1 win; breadth is
later. Each slice carries the concrete per-source query parameters the adapters
turn into API requests, so the slice definition *is* the filter.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class FECFilter(BaseModel):
    # OpenFEC Schedule A (individual/organization contributions).
    contributor_state: str
    two_year_transaction_period: int  # FEC "cycle" key for itemized receipts
    candidate_state: str
    cycle: int
    min_amount: int = 200  # itemization threshold; trims noise, keeps named donors


class LDAFilter(BaseModel):
    # Senate LDA LD-2 filings (lobbying activity) + LD-203 (contributions).
    client_state: str
    filing_years: list[int]


class USASpendingFilter(BaseModel):
    # USASpending prime award search (contracts).
    recipient_state: str
    start_date: str
    end_date: str
    # Contract award type codes A/B/C/D (definitive contracts, purchase orders,
    # delivery orders, BPA calls). Excludes grants/loans for a tighter v1.
    award_type_codes: list[str] = Field(default_factory=lambda: ["A", "B", "C", "D"])


class Slice(BaseModel):
    name: str
    description: str
    state: str
    cycle: int
    years: list[int]
    fec: FECFilter
    lda: LDAFilter
    usaspending: USASpendingFilter


OKLAHOMA_2024 = Slice(
    name="oklahoma-2024",
    description=(
        "Oklahoma, 2024 federal election cycle (calendar 2023–2024). Federal "
        "donations (FEC), lobbying (Senate LDA), and contracts (USASpending) whose "
        "donor / client / recipient is tied to Oklahoma. Chosen because a single "
        "state + cycle is tractable to ingest and CI offline, and concentrates the "
        "cross-source overlaps (a donor who is also a lobbying client or a federal "
        "contractor) that make entity resolution worth doing."
    ),
    state="OK",
    cycle=2024,
    years=[2023, 2024],
    fec=FECFilter(
        contributor_state="OK",
        two_year_transaction_period=2024,
        candidate_state="OK",
        cycle=2024,
        min_amount=200,
    ),
    lda=LDAFilter(client_state="OK", filing_years=[2023, 2024]),
    usaspending=USASpendingFilter(
        recipient_state="OK",
        start_date="2023-01-01",
        end_date="2024-12-31",
    ),
)

SLICES: dict[str, Slice] = {OKLAHOMA_2024.name: OKLAHOMA_2024}


def get_slice(name: str) -> Slice:
    try:
        return SLICES[name]
    except KeyError:
        raise KeyError(f"unknown slice {name!r}; available: {', '.join(sorted(SLICES))}") from None


def list_slices() -> list[Slice]:
    return list(SLICES.values())
