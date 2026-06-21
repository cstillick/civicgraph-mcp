"""The common source-adapter pattern: snapshot -> normalize.

Every adapter:

1. ``fetch(slice)`` — pull the slice from the live API and write a **raw
   snapshot** under ``data/raw/<source>/`` (so runs are auditable) before any
   normalization, then return the raw payload.
2. ``normalize(raw, slice, as_of)`` — a **pure** function turning the raw payload
   into ``StagingRecord``s. This is what tests exercise against committed samples.
3. ``load_sample()`` — read the committed offline fixture shipped inside the
   package, in the same shape the live API returns, so normalization is exercised
   identically online and offline.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from importlib.resources import files
from pathlib import Path

from civicgraph.core.config import Settings
from civicgraph.core.models import StagingRecord
from civicgraph.core.slices import Slice


class SourceAdapter(ABC):
    #: short source key, e.g. "fec"
    source: str
    #: committed fixture filename under civicgraph/samples/
    sample_filename: str

    @abstractmethod
    def normalize(self, raw: dict, slc: Slice, as_of: str) -> list[StagingRecord]:
        """Pure: raw API payload -> normalized staging edges. No I/O."""

    @abstractmethod
    def fetch(self, slc: Slice, settings: Settings) -> dict:
        """Live: pull the slice from the API, snapshot it, return the raw payload."""

    def load_sample(self) -> dict:
        text = (files("civicgraph.samples") / self.sample_filename).read_text(encoding="utf-8")
        return json.loads(text)

    def snapshot(self, settings: Settings, slc: Slice, raw: dict) -> Path:
        """Persist the raw payload before normalizing (audit trail)."""
        out_dir = settings.raw_dir / self.source
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{slc.name}.json"
        path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
        return path
