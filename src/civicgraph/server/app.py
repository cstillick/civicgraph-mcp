"""FastMCP server for civicgraph — the linked money-in-politics graph.

Tools:

- ``ping`` / ``graph_stats`` — health + store counts.
- ``resolve_entity`` — fuzzy-match a name/org to a canonical entity (confidence + features).
- ``entity_profile`` — everything known about an entity (edges by type, provenance).
- ``connections`` — n-hop neighbors, optional edge-type filter.
- ``path_between`` — shortest sourced path between two entities ("follow the money").
- ``search`` — full-text across nodes.

Every edge carries its source record + date; every resolution carries confidence
+ the features behind it. Run with ``civicgraph serve``.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from civicgraph.core import db
from civicgraph.graph import query as gq
from civicgraph.resolve.merge import resolve_entity as _resolve_entity

mcp = FastMCP("civicgraph")


@mcp.tool()
def ping() -> str:
    """Health check. Returns 'pong' if the server is alive."""
    return "pong"


@mcp.tool()
def graph_stats() -> dict:
    """Row counts for the current graph store (nodes, edges, entities, ...)."""
    con = db.connect()
    try:
        return db.counts(con)
    finally:
        con.close()


@mcp.tool()
def resolve_entity(
    name: str,
    state: str | None = None,
    employer: str | None = None,
    kind: str | None = None,
) -> dict:
    """Resolve a name/organization to a canonical entity.

    Optional hints (``state``, ``employer``, ``kind``) disambiguate. Returns the
    best match with a confidence score, the features that drove it, and runner-up
    alternatives — never a silent merge.
    """
    hints = {k: v for k, v in {"state": state, "employer": employer, "kind": kind}.items() if v}
    con = db.connect()
    try:
        return _resolve_entity(con, name, hints).model_dump()
    finally:
        con.close()


@mcp.tool()
def entity_profile(entity_id: str) -> dict:
    """Everything we know about an entity: aliases, sources, and its edges
    (donations, lobbying, contracts) summarized by type, each with provenance."""
    con = db.connect()
    try:
        prof = gq.entity_profile(con, entity_id)
        return prof if prof is not None else {"entity_id": entity_id, "found": False}
    finally:
        con.close()


@mcp.tool()
def connections(entity_id: str, hops: int = 1, types: list[str] | None = None) -> dict:
    """Neighboring entities within ``hops``, optionally filtered to edge ``types``
    (donated_to, lobbied_for, contracted_with, employed_by, affiliated_with)."""
    con = db.connect()
    try:
        return gq.connections(con, entity_id, hops=hops, types=types)
    finally:
        con.close()


@mcp.tool()
def path_between(entity_a: str, entity_b: str, max_hops: int = 4) -> dict:
    """Shortest sourced path between two entities — how the money/influence
    connects them across donations, lobbying, and contracts."""
    con = db.connect()
    try:
        return gq.path_between(con, entity_a, entity_b, max_hops=max_hops)
    finally:
        con.close()


@mcp.tool()
def search(query: str, limit: int = 10) -> dict:
    """Full-text search across entity names and aliases, ranked by similarity."""
    con = db.connect()
    try:
        return gq.search(con, query, limit=limit)
    finally:
        con.close()


def run_stdio() -> None:
    """Run the MCP server over stdio (the default transport)."""
    mcp.run()


if __name__ == "__main__":
    run_stdio()
