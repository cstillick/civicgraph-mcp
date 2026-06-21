"""Graph queries over the canonical graph.

Edges are stored between *raw* nodes; every query maps endpoints through
``node_map`` to canonical entity ids, so the same code works before resolution
(identity map) and after (merged map). This module provides ``entity_profile``
and ``connections`` (M3); ``path_between`` and ``search`` are added in M5.
"""

from __future__ import annotations

from collections import defaultdict

import duckdb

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


def find_entity_ids(con: duckdb.DuckDBPyConnection, substring: str) -> list[tuple[str, str]]:
    """Helper: (id, canonical_name) where the name contains ``substring`` (ci)."""
    rows = con.execute(
        "SELECT id, canonical_name FROM entities WHERE lower(canonical_name) LIKE ? "
        "ORDER BY canonical_name",
        [f"%{substring.lower()}%"],
    ).fetchall()
    return [(r[0], r[1]) for r in rows]
