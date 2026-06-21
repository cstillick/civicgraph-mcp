"""Blocking — cheaply group nodes so we only score plausible pairs (avoid O(n²)).

Two raw nodes are a candidate pair iff they share a blocking key, are the **same
kind**, and come from **different sources** (within-source dedup already happened
at build time). Blocking is a *recall* filter — it errs toward over-generating
pairs; the scorer decides what is actually a match.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations

# Tokens too generic to anchor an organization block on their own.
GENERIC_ORG_TOKENS = {
    "department",
    "of",
    "the",
    "and",
    "for",
    "national",
    "american",
    "services",
    "service",
    "systems",
    "group",
    "company",
    "authority",
    "municipal",
    "office",
    "fund",
    "pac",
    "committee",
    "friends",
    "association",
    "federal",
    "united",
    "states",
}

_PERSON_KINDS = {"person", "candidate"}


@dataclass
class Node:
    raw_id: str
    source: str
    kind: str
    norm_name: str
    attrs: dict = field(default_factory=dict)


def blocking_keys(kind: str, norm_name: str) -> set[str]:
    tokens = norm_name.split()
    keys: set[str] = set()
    if not tokens:
        return keys
    if kind in _PERSON_KINDS:
        surname = tokens[-1]
        first = tokens[0]
        keys.add(f"p|{surname}|{first[:1]}")
        keys.add(f"p|{surname}")
    else:
        for t in tokens:
            if len(t) > 2 and t not in GENERIC_ORG_TOKENS:
                keys.add(f"o|{t}")
        if not keys:  # fall back to whole name if all tokens were generic
            keys.add(f"o|{norm_name}")
    return keys


def candidate_pairs(nodes: list[Node]) -> set[tuple[str, str]]:
    """Unordered cross-source, same-kind pairs sharing at least one block key."""
    buckets: dict[str, list[Node]] = {}
    for n in nodes:
        for key in blocking_keys(n.kind, n.norm_name):
            buckets.setdefault(key, []).append(n)

    pairs: set[tuple[str, str]] = set()
    for members in buckets.values():
        for a, b in combinations(members, 2):
            if a.kind != b.kind or a.source == b.source:
                continue
            pair = tuple(sorted((a.raw_id, b.raw_id)))
            pairs.add(pair)
    return pairs
