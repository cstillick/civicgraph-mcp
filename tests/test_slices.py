"""M1: the bounded slice is precisely defined and discoverable."""

from __future__ import annotations

import pytest

from civicgraph.core.slices import get_slice, list_slices


def test_oklahoma_2024_slice_is_defined() -> None:
    s = get_slice("oklahoma-2024")
    assert s.state == "OK"
    assert s.cycle == 2024
    assert s.years == [2023, 2024]
    # Each source carries concrete, OK-scoped filters.
    assert s.fec.contributor_state == "OK"
    assert s.fec.two_year_transaction_period == 2024
    assert s.lda.client_state == "OK"
    assert s.lda.filing_years == [2023, 2024]
    assert s.usaspending.recipient_state == "OK"
    assert s.usaspending.award_type_codes == ["A", "B", "C", "D"]


def test_unknown_slice_raises_helpfully() -> None:
    with pytest.raises(KeyError, match="available:"):
        get_slice("nope")


def test_list_slices_nonempty() -> None:
    assert any(s.name == "oklahoma-2024" for s in list_slices())
