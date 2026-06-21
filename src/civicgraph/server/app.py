"""FastMCP server for civicgraph.

M0 registers a health check (`ping`) and `graph_stats`. The graph query tools
(`resolve_entity`, `entity_profile`, `connections`, `path_between`, `search`)
are registered here as later milestones land. Run with `civicgraph serve`.
"""

from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from civicgraph.core import db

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


def run_stdio() -> None:
    """Run the MCP server over stdio (the default transport)."""
    mcp.run()


if __name__ == "__main__":
    run_stdio()
