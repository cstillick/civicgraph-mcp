"""Graph queries over the canonical graph.

Edges are stored between *raw* nodes; every query maps endpoints through
``node_map`` to canonical entity ids, so the same code works before resolution
(identity map) and after (merged map). This module provides ``entity_profile``
and ``connections`` (M3); ``path_between`` and ``search`` are added in M5.
"""

from __future__ import annotations

from collections import defaultdict, deque

import duckdb
from rapidfuzz import fuzz

from civicgraph.core import db

_CANONICAL_EDGES = """
SELECT e.id, ms.entity_id AS src_ent, md.entity_id AS dst_ent,
       e.type, e.amount, e.date, e.source, e.source_record_url, e.as_of
FROM edges e
JOIN node_map ms ON e.src_raw = ms.raw_id
JOIN node_map md ON e.dst_raw = md.raw_id
"""


def get_entity(con: duckdb.DuckDBPyConnection, entity_id: str) -> dict | None:
    row = con.execute(
        "SELECT id, kind, canonical_name, aliases_json, attrs_json, sources_json "
        "FROM entities WHERE id = ?",
        [entity_id],
    ).fetchone()
    if not row:
        return None
    return {
        "id": row[0],
        "kind": row[1],
        "canonical_name": row[2],
        "aliases": db.loads(row[3]) or [],
        "attrs": db.loads(row[4]) or {},
        "sources": db.loads(row[5]) or [],
    }


def _edge_row_to_dict(row: tuple) -> dict:
    return {
        "edge_id": row[0],
        "src": row[1],
        "dst": row[2],
        "type": row[3],
        "amount": row[4],
        "date": row[5],
        "source": row[6],
        "source_record_url": row[7],
        "as_of": row[8],
    }


def entity_profile(con: duckdb.DuckDBPyConnection, entity_id: str) -> dict | None:
    """Everything we know about an entity: attrs, aliases, sources, and its
    edges (summarized by type) with full provenance on each."""
    ent = get_entity(con, entity_id)
    if ent is None:
        return None

    rows = con.execute(
        _CANONICAL_EDGES + " WHERE ms.entity_id = ? OR md.entity_id = ?",
        [entity_id, entity_id],
    ).fetchall()

    names: dict[str, str] = {}

    def name_of(eid: str) -> str:
        if eid not in names:
            e = get_entity(con, eid)
            names[eid] = e["canonical_name"] if e else eid
        return names[eid]

    edges: list[dict] = []
    summary: dict[str, dict] = defaultdict(lambda: {"out": 0, "in": 0, "total_amount": 0.0})
    for row in rows:
        e = _edge_row_to_dict(row)
        direction = "out" if e["src"] == entity_id else "in"
        other = e["dst"] if direction == "out" else e["src"]
        edges.append(
            {
                "direction": direction,
                "type": e["type"],
                "other_id": other,
                "other_name": name_of(other),
                "amount": e["amount"],
                "date": e["date"],
                "source": e["source"],
                "source_record_url": e["source_record_url"],
                "as_of": e["as_of"],
            }
        )
        summary[e["type"]][direction] += 1
        if e["amount"]:
            summary[e["type"]]["total_amount"] += e["amount"]

    ent["edges"] = edges
    ent["edge_summary"] = dict(summary)
    return ent


def _adjacency(
    con: duckdb.DuckDBPyConnection, types: list[str] | None
) -> dict[str, list[tuple[str, dict, str]]]:
    """entity -> list of (neighbor, edge_dict, direction)."""
    adj: dict[str, list[tuple[str, dict, str]]] = defaultdict(list)
    for row in con.execute(_CANONICAL_EDGES).fetchall():
        e = _edge_row_to_dict(row)
        if types and e["type"] not in types:
            continue
        adj[e["src"]].append((e["dst"], e, "out"))
        adj[e["dst"]].append((e["src"], e, "in"))
    return adj


def connections(
    con: duckdb.DuckDBPyConnection,
    entity_id: str,
    hops: int = 1,
    types: list[str] | None = None,
) -> dict:
    """Neighboring entities within ``hops``, optionally filtered by edge type.

    Returns each reached entity with the depth and the edge that first reached it.
    """
    root = get_entity(con, entity_id)
    if root is None:
        return {"root": entity_id, "found": False, "neighbors": []}

    adj = _adjacency(con, types)
    visited = {entity_id: 0}
    via: dict[str, tuple[dict, str, str]] = {}
    order: list[str] = []
    frontier = [entity_id]
    depth = 0
    while frontier and depth < hops:
        depth += 1
        nxt: list[str] = []
        for u in frontier:
            for neighbor, edge, direction in adj.get(u, []):
                if neighbor not in visited:
                    visited[neighbor] = depth
                    via[neighbor] = (edge, direction, u)
                    order.append(neighbor)
                    nxt.append(neighbor)
        frontier = nxt

    neighbors = []
    for v in order:
        ent = get_entity(con, v)
        edge, direction, frm = via[v]
        neighbors.append(
            {
                "entity_id": v,
                "canonical_name": ent["canonical_name"] if ent else v,
                "kind": ent["kind"] if ent else None,
                "depth": visited[v],
                "from": frm,
                "via": {
                    "type": edge["type"],
                    "direction": direction,
                    "source": edge["source"],
                    "source_record_url": edge["source_record_url"],
                    "amount": edge["amount"],
                    "date": edge["date"],
                },
            }
        )

    return {
        "root": entity_id,
        "root_name": root["canonical_name"],
        "found": True,
        "hops": hops,
        "types": types,
        "neighbors": neighbors,
    }


def path_between(
    con: duckdb.DuckDBPyConnection,
    entity_a: str,
    entity_b: str,
    max_hops: int = 4,
) -> dict:
    """Shortest path between two entities (BFS over the canonical graph).

    Returns the node sequence and the connecting edges, each with provenance —
    the core "how are these two connected?" / follow-the-money query.
    """
    ea, eb = get_entity(con, entity_a), get_entity(con, entity_b)
    if ea is None or eb is None:
        return {"from": entity_a, "to": entity_b, "found": False, "reason": "unknown entity"}
    if entity_a == entity_b:
        return {
            "from": entity_a,
            "to": entity_b,
            "found": True,
            "hops": 0,
            "nodes": [_node_brief(ea)],
            "edges": [],
        }

    adj = _adjacency(con, None)
    prev: dict[str, tuple[str, dict, str] | None] = {entity_a: None}
    depth = {entity_a: 0}
    q = deque([entity_a])
    found = False
    while q and not found:
        u = q.popleft()
        if depth[u] >= max_hops:
            continue
        for neighbor, edge, direction in adj.get(u, []):
            if neighbor not in prev:
                prev[neighbor] = (u, edge, direction)
                depth[neighbor] = depth[u] + 1
                if neighbor == entity_b:
                    found = True
                    break
                q.append(neighbor)

    if entity_b not in prev:
        return {
            "from": entity_a,
            "to": entity_b,
            "found": False,
            "reason": f"no path within {max_hops} hops",
        }

    # Reconstruct b -> a, then reverse.
    chain_edges: list[dict] = []
    chain_nodes: list[str] = [entity_b]
    cur = entity_b
    while prev[cur] is not None:
        p, edge, _direction = prev[cur]
        chain_edges.append(
            {
                "from": p,
                "to": cur,
                "type": edge["type"],
                "edge_src": edge["src"],
                "edge_dst": edge["dst"],
                "source": edge["source"],
                "source_record_url": edge["source_record_url"],
                "amount": edge["amount"],
                "date": edge["date"],
            }
        )
        chain_nodes.append(p)
        cur = p
    chain_nodes.reverse()
    chain_edges.reverse()

    nodes = [_node_brief(get_entity(con, nid)) for nid in chain_nodes]
    return {
        "from": entity_a,
        "from_name": ea["canonical_name"],
        "to": entity_b,
        "to_name": eb["canonical_name"],
        "found": True,
        "hops": len(chain_edges),
        "nodes": nodes,
        "edges": chain_edges,
    }


def _node_brief(ent: dict | None) -> dict:
    if ent is None:
        return {}
    return {
        "entity_id": ent["id"],
        "canonical_name": ent["canonical_name"],
        "kind": ent["kind"],
        "sources": ent.get("sources", []),
    }


def search(con: duckdb.DuckDBPyConnection, query: str, limit: int = 10) -> dict:
    """Full-text-ish search across entity names + aliases, ranked by similarity."""
    rows = con.execute(
        "SELECT id, kind, canonical_name, aliases_json, sources_json FROM entities"
    ).fetchall()
    q = query.lower().strip()
    scored: list[tuple[float, dict]] = []
    for eid, kind, cname, aliases_json, sources_json in rows:
        aliases = db.loads(aliases_json) or []
        candidates = [cname, *aliases]
        score = max(fuzz.WRatio(query, c) for c in candidates) / 100.0
        if q and any(q in c.lower() for c in candidates):
            score = max(score, 0.85)  # substring hits rank high
        scored.append(
            (
                score,
                {
                    "entity_id": eid,
                    "canonical_name": cname,
                    "kind": kind,
                    "sources": db.loads(sources_json) or [],
                    "score": round(score, 3),
                },
            )
        )
    scored.sort(key=lambda x: x[0], reverse=True)
    results = [r for s, r in scored if s >= 0.5][:limit]
    return {"query": query, "count": len(results), "results": results}


def find_entity_ids(con: duckdb.DuckDBPyConnection, substring: str) -> list[tuple[str, str]]:
    """Helper: (id, canonical_name) where the name contains ``substring`` (ci)."""
    rows = con.execute(
        "SELECT id, canonical_name FROM entities WHERE lower(canonical_name) LIKE ? "
        "ORDER BY canonical_name",
        [f"%{substring.lower()}%"],
    ).fetchall()
    return [(r[0], r[1]) for r in rows]
