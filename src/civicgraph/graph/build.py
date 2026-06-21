"""Build the graph from staging — within each source, no cross-source merge yet.

Distinct source-local entities become raw ``nodes`` (deduped by a node key:
stable ``local_id`` when present, else normalized name [+ state for people]).
Staging rows become ``edges`` between raw nodes. Each raw node is then mapped to
a canonical ``entity`` *as itself* (identity ``node_map``) — so the graph is fully
queryable on a single source before resolution runs (M4) and only repoints the
map.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

import duckdb

from civicgraph.core import db
from civicgraph.core.models import EntityRef
from civicgraph.resolve.normalize import normalize_name


@dataclass
class _NodeAcc:
    raw_id: str
    source: str
    kind: str
    norm_name: str
    names: list[str] = field(default_factory=list)
    attrs: dict = field(default_factory=dict)

    @property
    def display_name(self) -> str:
        # Most complete observed variant reads best as the canonical label.
        return max(self.names, key=len) if self.names else self.norm_name


def node_key(source: str, ref: EntityRef) -> tuple[str, str]:
    """Return (raw_id, norm_name) for an endpoint within its source."""
    norm = normalize_name(ref.name, ref.kind)
    local_id = ref.attrs.get("local_id")
    if local_id:
        basis = f"id:{local_id}"
    elif ref.kind == "person":
        state = (ref.attrs.get("state") or "").lower()
        basis = f"name:{norm}|st:{state}"
    else:
        basis = f"name:{norm}"
    key = f"{source}|{ref.kind}|{basis}"
    raw_id = f"{source}:{ref.kind}:{hashlib.sha1(key.encode()).hexdigest()[:12]}"
    return raw_id, norm


def build_graph(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """(Re)build nodes/edges/identity-entities from staging. Returns counts."""
    db.clear_derived(con)

    staging = con.execute(
        "SELECT source, record_id, record_url, as_of, src_json, dst_json, "
        "edge_type, amount, date FROM staging"
    ).fetchall()

    nodes: dict[str, _NodeAcc] = {}
    edges: list[tuple] = []

    def upsert(source: str, ref: EntityRef) -> str:
        raw_id, norm = node_key(source, ref)
        acc = nodes.get(raw_id)
        if acc is None:
            acc = _NodeAcc(raw_id=raw_id, source=source, kind=ref.kind, norm_name=norm)
            nodes[raw_id] = acc
        if ref.name and ref.name not in acc.names:
            acc.names.append(ref.name)
        for k, v in ref.attrs.items():
            if v is not None and k != "local_id":
                acc.attrs.setdefault(k, v)
            elif k == "local_id":
                acc.attrs["local_id"] = v
        return raw_id

    for source, record_id, url, as_of, src_json, dst_json, etype, amount, date in staging:
        src = EntityRef(**db.loads(src_json))
        dst = EntityRef(**db.loads(dst_json))
        s_id = upsert(source, src)
        d_id = upsert(source, dst)
        edges.append((f"{source}:{record_id}", s_id, d_id, etype, amount, date, source, url, as_of))

    # nodes (carry alias variants so identity can be rebuilt from this table alone)
    db.executemany(
        con,
        "INSERT INTO nodes (raw_id, source, kind, name, norm_name, aliases_json, attrs_json) "
        "VALUES (?,?,?,?,?,?,?)",
        [
            (
                n.raw_id,
                n.source,
                n.kind,
                n.display_name,
                n.norm_name,
                db.dumps(sorted(n.names)),
                db.dumps(n.attrs),
            )
            for n in nodes.values()
        ],
    )
    # edges
    db.executemany(
        con,
        "INSERT INTO edges (id, src_raw, dst_raw, type, amount, date, source, source_record_url, as_of) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        edges,
    )
    # identity map: each raw node is its own canonical entity, pre-resolution
    write_identity(con)

    return {"nodes": len(nodes), "edges": len(edges)}


def write_identity(con: duckdb.DuckDBPyConnection) -> None:
    """(Re)set node_map + entities to identity (one entity per raw node).

    Reads only the ``nodes`` table, so it is the idempotent starting point both
    for the freshly-built graph (M3) and for each resolution run (M4)."""
    con.execute("DELETE FROM node_map")
    con.execute("DELETE FROM entities")
    rows = con.execute(
        "SELECT raw_id, source, kind, name, aliases_json, attrs_json FROM nodes"
    ).fetchall()
    db.executemany(
        con,
        "INSERT INTO node_map (raw_id, entity_id) VALUES (?, ?)",
        [(r[0], r[0]) for r in rows],
    )
    db.executemany(
        con,
        "INSERT INTO entities (id, kind, canonical_name, aliases_json, attrs_json, sources_json) "
        "VALUES (?,?,?,?,?,?)",
        [(r[0], r[2], r[3], r[4], r[5], db.dumps([r[1]])) for r in rows],
    )
