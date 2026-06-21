"""M2: each adapter normalizes its committed sample into staging records."""

from __future__ import annotations

from civicgraph.adapters.fec import FECAdapter
from civicgraph.adapters.lda import LDAAdapter
from civicgraph.adapters.usaspending import USASpendingAdapter
from civicgraph.core.slices import get_slice

SLICE = get_slice("oklahoma-2024")
AS_OF = "2026-06-20"


def test_fec_normalizes_donations_and_candidate_links() -> None:
    recs = FECAdapter().normalize(FECAdapter().load_sample(), SLICE, AS_OF)
    donated = [r for r in recs if r.edge_type == "donated_to"]
    affiliated = [r for r in recs if r.edge_type == "affiliated_with"]
    assert len(donated) == 7
    assert len(affiliated) == 1  # Hartwell -> Friends of Dale Hartwell

    whit = next(r for r in donated if r.src.name == "WHITFIELD, MARGARET A")
    assert whit.src.kind == "person"
    assert whit.src.attrs["employer"] == "SOONER STATE GOVERNMENT RELATIONS"
    assert whit.src.attrs["state"] == "OK"
    assert whit.dst.kind == "committee"
    assert whit.dst.attrs["local_id"] == "C00222222"
    assert whit.amount == 2900.0
    assert whit.as_of == AS_OF
    assert whit.record_url.startswith("https://www.fec.gov/data/receipts/")

    # Organizations are kind=org, not person.
    redbud = next(r for r in donated if r.src.name == "REDBUD ENERGY PARTNERS LLC")
    assert redbud.src.kind == "org"


def test_lda_normalizes_registrant_client_and_lobbyists() -> None:
    recs = LDAAdapter().normalize(LDAAdapter().load_sample(), SLICE, AS_OF)
    # F1: 1 reg-client + 2 lobbyists*2 = 5; F2: 3; F3: 3  => 11
    assert len(recs) == 11
    assert {r.edge_type for r in recs} == {"lobbied_for", "employed_by"}

    reg_client = [r for r in recs if r.edge_type == "lobbied_for" and r.src.kind == "org"]
    assert any(
        r.src.name == "Sooner State Government Relations"
        and r.dst.name == "Redbud Energy Partners, LLC"
        for r in reg_client
    )
    # Lobbyist Margaret Whitfield appears as a person on the filings.
    assert any(r.src.kind == "person" and r.src.name == "Margaret Whitfield" for r in recs)
    # Provenance points at the Senate LDA filing.
    assert all("lda.senate.gov" in r.record_url for r in recs)


def test_usaspending_normalizes_contracts() -> None:
    recs = USASpendingAdapter().normalize(USASpendingAdapter().load_sample(), SLICE, AS_OF)
    assert len(recs) == 3
    assert all(r.edge_type == "contracted_with" for r in recs)

    redbud = next(r for r in recs if r.src.name == "REDBUD ENERGY PARTNERS L.L.C.")
    assert redbud.src.kind == "org"
    assert redbud.dst.kind == "agency"
    assert redbud.dst.name == "Department of Energy"
    assert redbud.amount == 1850000.0
    assert (
        redbud.record_url == "https://www.usaspending.gov/award/CONT_AWD_DE0001_8900_-NONE-_-NONE-/"
    )
