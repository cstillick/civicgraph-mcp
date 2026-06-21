"""Pydantic data model for the graph and entity resolution.

`StagingRecord` is the common currency every source adapter emits: a normalized,
source-tagged edge whose two endpoints are *described* (name + kind + attrs) but
not yet assigned graph IDs. The graph builder turns these into `nodes`/`edges`;
the resolver clusters nodes into canonical `Entity` records.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

EntityKind = Literal["person", "org", "committee", "candidate", "agency"]
EdgeType = Literal["donated_to", "lobbied_for", "contracted_with", "employed_by", "affiliated_with"]
Source = Literal["fec", "lda", "usaspending"]


class EntityRef(BaseModel):
    """One endpoint of a staging edge, before graph IDs or resolution.

    `attrs` carries the resolution-relevant features the source gives us:
    e.g. ``state``, ``zip``, ``employer``, ``occupation``, and ``local_id`` (a
    stable source-side identifier such as an FEC committee id, when present).
    """

    name: str
    kind: EntityKind
    attrs: dict = Field(default_factory=dict)


class StagingRecord(BaseModel):
    """A normalized edge with both endpoints described — what adapters emit."""

    source: Source
    record_id: str
    record_url: str
    as_of: str
    src: EntityRef
    dst: EntityRef
    edge_type: EdgeType
    amount: float | None = None
    date: str | None = None


class Entity(BaseModel):
    """A canonical graph entity (possibly a merge of nodes across sources)."""

    id: str
    kind: EntityKind
    canonical_name: str
    aliases: list[str] = Field(default_factory=list)
    attrs: dict = Field(default_factory=dict)
    sources: list[str] = Field(default_factory=list)


class Edge(BaseModel):
    """A typed, sourced relationship. Endpoints are canonical entity IDs."""

    id: str
    src: str
    dst: str
    type: EdgeType
    amount: float | None = None
    date: str | None = None
    source: str
    source_record_url: str
    as_of: str


class MatchResult(BaseModel):
    """The result of resolving a name/org to a canonical entity.

    Always carries the confidence and the *features* that drove the decision,
    plus runner-up alternatives, so a caller can judge the match themselves.
    """

    entity_id: str | None
    confidence: float
    features: dict = Field(default_factory=dict)
    alternatives: list[tuple[str, float]] = Field(default_factory=list)
    canonical_name: str | None = None
    kind: EntityKind | None = None
