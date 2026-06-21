"""Resolution: block -> score -> decide -> merge, with every decision recorded.

Rules (conservative by design — a wrong link in accountability data is a serious
failure):

- score >= HIGH  -> auto-merge the two raw nodes into one canonical entity
- LOW <= score < HIGH -> record a *candidate* for human review; do NOT merge
- score < LOW -> ignore

Merges are applied with union-find over the raw nodes, then ``node_map`` is
repointed and a canonical ``entity`` is written per cluster. Edges are never
touched (they reference raw nodes), so resolution is non-destructive and
re-runnable. Every pair at/above LOW is persisted to ``match_candidates`` with
the features behind its score.
"""

from __future__ import annotations

import hashlib

import duckdb

from civicgraph.core import db
from civicgraph.core.config import Settings, get_settings
from civicgraph.core.models import MatchResult
from civicgraph.graph.build import write_identity
from civicgraph.resolve.blocking import Node, candidate_pairs
from civicgraph.resolve.normalize import normalize_name
from civicgraph.resolve.score import name_similarity, score_pair


def _load_nodes(con: duckdb.DuckDBPyConnection) -> dict[str, Node]:
    rows = con.execute("SELECT raw_id, source, kind, norm_name, attrs_json FROM nodes").fetchall()
    return {r[0]: Node(r[0], r[1], r[2], r[3], db.loads(r[4]) or {}) for r in rows}


def _load_identity(con: duckdb.DuckDBPyConnection) -> dict[str, dict]:
    rows = con.execute(
        "SELECT raw_id, source, kind, name, aliases_json, attrs_json FROM nodes"
    ).fetchall()
    return {
        r[0]: {
            "source": r[1],
            "kind": r[2],
            "name": r[3],
            "aliases": db.loads(r[4]) or [r[3]],
            "attrs": db.loads(r[5]) or {},
        }
        for r in rows
    }


def _pick_display(names: list[str]) -> str:
    # Prefer the most human-readable variant: most lowercase letters, then longest.
    return max(names, key=lambda s: (sum(c.islower() for c in s), len(s)))


def _merge_attrs(attrs_list: list[dict]) -> dict:
    out: dict = {}
    local_ids: list[str] = []
    for attrs in attrs_list:
        for k, v in attrs.items():
            if k == "local_id":
                if v and v not in local_ids:
                    local_ids.append(v)
            elif v is not None and k not in out:
                out[k] = v
    if local_ids:
        out["local_ids"] = local_ids
    return out


class _UnionFind:
    def __init__(self, items: list[str]) -> None:
        self.parent = {x: x for x in items}

    def find(self, x: str) -> str:
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def resolve(con: duckdb.DuckDBPyConnection, settings: Settings | None = None) -> dict:
    """Run resolution over the built graph. Idempotent. Returns a summary."""
    settings = settings or get_settings()
    high, low = settings.match_high, settings.match_low

    # Always start from identity so re-runs are deterministic.
    write_identity(con)
    con.execute("DELETE FROM match_candidates")

    nodes = _load_nodes(con)
    ident = _load_identity(con)
    pairs = candidate_pairs(list(nodes.values()))

    uf = _UnionFind(list(nodes))
    candidate_rows: list[tuple] = []
    n_merge = n_candidate = 0
    for a, b in sorted(pairs):
        scored = score_pair(nodes[a], nodes[b])
        if scored.confidence < low:
            continue
        decision = "merge" if scored.confidence >= high else "candidate"
        if decision == "merge":
            uf.union(a, b)
            n_merge += 1
        else:
            n_candidate += 1
        candidate_rows.append((a, b, scored.confidence, db.dumps(scored.features), decision))

    db.executemany(
        con,
        "INSERT INTO match_candidates (entity_a, entity_b, confidence, features_json, decision) "
        "VALUES (?,?,?,?,?)",
        candidate_rows,
    )

    # Group raw nodes into clusters; rebuild canonical entities for merged ones.
    clusters: dict[str, list[str]] = {}
    for raw_id in nodes:
        clusters.setdefault(uf.find(raw_id), []).append(raw_id)

    merged_clusters = 0
    for members in clusters.values():
        if len(members) == 1:
            continue
        merged_clusters += 1
        infos = [ident[m] for m in members]
        aliases = sorted({a for info in infos for a in info["aliases"]})
        canonical_id = "ent:" + hashlib.sha1("|".join(sorted(members)).encode()).hexdigest()[:12]
        canonical_name = _pick_display(aliases)
        sources = sorted({info["source"] for info in infos})
        attrs = _merge_attrs([info["attrs"] for info in infos])
        kind = infos[0]["kind"]

        placeholders = ",".join("?" for _ in members)
        con.execute(f"DELETE FROM entities WHERE id IN ({placeholders})", members)
        con.execute(
            "INSERT INTO entities (id, kind, canonical_name, aliases_json, attrs_json, sources_json) "
            "VALUES (?,?,?,?,?,?)",
            [
                canonical_id,
                kind,
                canonical_name,
                db.dumps(aliases),
                db.dumps(attrs),
                db.dumps(sources),
            ],
        )
        con.executemany(
            "UPDATE node_map SET entity_id = ? WHERE raw_id = ?",
            [(canonical_id, m) for m in members],
        )

    return {
        "pairs_scored": len(pairs),
        "merges": n_merge,
        "candidates": n_candidate,
        "clusters_merged": merged_clusters,
        "entities_after": db.counts(con)["entities"],
        "high": high,
        "low": low,
    }


def resolve_entity(
    con: duckdb.DuckDBPyConnection,
    name: str,
    hints: dict | None = None,
    settings: Settings | None = None,
) -> MatchResult:
    """Resolve a free-text name/org to the best canonical entity, with evidence.

    ``hints`` may include ``state``, ``employer``, and ``kind`` to disambiguate.
    Returns the best match with confidence + features and runner-up alternatives.
    """
    hints = hints or {}
    settings = settings or get_settings()
    qkind = hints.get("kind")

    rows = con.execute(
        "SELECT id, kind, canonical_name, aliases_json, attrs_json FROM entities"
    ).fetchall()

    scored: list[tuple[float, str, str, str, dict]] = []
    for eid, kind, cname, aliases_json, attrs_json in rows:
        if qkind and kind != qkind:
            continue
        aliases = db.loads(aliases_json) or [cname]
        eattrs = db.loads(attrs_json) or {}
        qnorm = normalize_name(name, kind)
        # Best alias match anchors the comparison.
        best_alias = max(aliases, key=lambda al: name_similarity(qnorm, normalize_name(al, kind)))
        query_node = Node("query", "query", kind, qnorm, dict(hints))
        entity_node = Node(eid, "entity", kind, normalize_name(best_alias, kind), eattrs)
        s = score_pair(query_node, entity_node)
        scored.append((s.confidence, eid, cname, kind, s.features))

    scored.sort(key=lambda x: x[0], reverse=True)
    if not scored or scored[0][0] <= 0.0:
        return MatchResult(entity_id=None, confidence=0.0, features={}, alternatives=[])

    top = scored[0]
    alternatives = [(eid, round(conf, 3)) for conf, eid, *_ in scored[1:4] if conf > 0.0]
    return MatchResult(
        entity_id=top[1],
        confidence=round(top[0], 3),
        features=top[4],
        alternatives=alternatives,
        canonical_name=top[2],
        kind=top[3],
    )
