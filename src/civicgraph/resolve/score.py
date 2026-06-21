"""Explainable pair scoring.

Every score is a transparent weighted sum of named features, returned alongside
the features so a caller can see *why*. The weights encode the project's core
bias: a strong name match alone is **not** enough to merge — identity needs
corroboration (shared employer/firm, state, zip). Conflicting evidence (different
states) is penalized hard. This is what keeps two different "James Carter"s apart.
"""

from __future__ import annotations

from dataclasses import dataclass

from rapidfuzz import fuzz

from civicgraph.resolve.blocking import Node
from civicgraph.resolve.normalize import name_tokens, normalize_name


@dataclass
class Scored:
    confidence: float
    features: dict


def name_similarity(a_norm: str, b_norm: str) -> float:
    if not a_norm or not b_norm:
        return 0.0
    return max(fuzz.token_set_ratio(a_norm, b_norm), fuzz.token_sort_ratio(a_norm, b_norm)) / 100.0


def _token_jaccard(a_norm: str, b_norm: str) -> float:
    ta, tb = name_tokens(a_norm), name_tokens(b_norm)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _employer_similarity(a: Node, b: Node) -> float | None:
    ea, eb = a.attrs.get("employer"), b.attrs.get("employer")
    if not ea or not eb:
        return None
    return name_similarity(normalize_name(ea, "org"), normalize_name(eb, "org"))


def _state_signal(a: Node, b: Node) -> tuple[float, float]:
    """Return (match, conflict): (1,0) if both equal, (0,1) if both present & differ."""
    sa, sb = a.attrs.get("state"), b.attrs.get("state")
    if sa and sb:
        return (1.0, 0.0) if sa.upper() == sb.upper() else (0.0, 1.0)
    return (0.0, 0.0)


def _zip_match(a: Node, b: Node) -> float:
    za, zb = a.attrs.get("zip"), b.attrs.get("zip")
    return 1.0 if za and zb and za[:5] == zb[:5] else 0.0


def _exact_first_last(a: Node, b: Node) -> bool:
    ta, tb = a.norm_name.split(), b.norm_name.split()
    return bool(ta and tb and ta[0] == tb[0] and ta[-1] == tb[-1])


def score_pair(a: Node, b: Node) -> Scored:
    """Score two raw nodes for being the same real-world entity. 0..1 + features."""
    nsim = name_similarity(a.norm_name, b.norm_name)
    features: dict = {"name_sim": round(nsim, 3)}

    if a.kind != b.kind:
        features["kind_mismatch"] = True
        return Scored(0.0, features)

    state_match, state_conflict = _state_signal(a, b)
    features["state_match"] = state_match
    if state_conflict:
        features["state_conflict"] = True

    if a.kind in ("org", "committee", "agency"):
        jac = _token_jaccard(a.norm_name, b.norm_name)
        features["token_jaccard"] = round(jac, 3)
        score = 0.55 * nsim + 0.25 * jac + 0.20 * state_match - 0.30 * state_conflict
    else:  # person / candidate
        emp = _employer_similarity(a, b)
        features["employer_sim"] = None if emp is None else round(emp, 3)
        zip_m = _zip_match(a, b)
        features["zip_match"] = zip_m
        bonus = 0.05 if _exact_first_last(a, b) else 0.0
        emp_term = 0.0 if emp is None else 0.40 * emp
        score = 0.42 * nsim + emp_term + 0.10 * state_match + 0.10 * zip_m + bonus
        score -= 0.35 * state_conflict

    score = max(0.0, min(1.0, score))
    features["confidence"] = round(score, 3)
    return Scored(score, features)
