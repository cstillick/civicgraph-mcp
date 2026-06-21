"""Source adapters: fetch within the slice -> raw snapshot -> normalized records.

Each adapter mirrors the same pattern (snapshot then normalize) and emits the
common ``StagingRecord`` shape. See ``adapters/base.py``.
"""

from __future__ import annotations

from civicgraph.adapters.base import SourceAdapter
from civicgraph.adapters.fec import FECAdapter
from civicgraph.adapters.lda import LDAAdapter
from civicgraph.adapters.usaspending import USASpendingAdapter


def default_adapters() -> list[SourceAdapter]:
    return [FECAdapter(), LDAAdapter(), USASpendingAdapter()]


__all__ = [
    "SourceAdapter",
    "FECAdapter",
    "LDAAdapter",
    "USASpendingAdapter",
    "default_adapters",
]
