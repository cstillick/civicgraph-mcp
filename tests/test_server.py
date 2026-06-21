"""Integration test: the MCP server boots over stdio and answers tool calls.

Spawns `python -m civicgraph serve` as a subprocess and drives it with the
official MCP client, exactly as a real MCP host would.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from civicgraph.core import db
from civicgraph.core.slices import get_slice
from civicgraph.graph.build import build_graph
from civicgraph.ingest import ingest_slice
from civicgraph.resolve.merge import resolve

TOOLS = {
    "ping",
    "graph_stats",
    "resolve_entity",
    "entity_profile",
    "connections",
    "path_between",
    "search",
}


def _run(coro):
    return asyncio.run(coro)


def _payload(result) -> dict | str:
    text = "".join(b.text for b in result.content if b.type == "text")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def _populate_default_store() -> None:
    con = db.connect()  # default settings -> the session temp data dir (conftest)
    try:
        ingest_slice(con, get_slice("oklahoma-2024"), as_of="2026-06-20")
        build_graph(con)
        resolve(con)
    finally:
        con.close()


def _server_params() -> StdioServerParameters:
    return StdioServerParameters(
        command=sys.executable,
        args=["-m", "civicgraph", "serve"],
        env={**os.environ, "PYTHONPATH": "src"},
    )


def test_server_lists_all_tools_and_pings(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("CIVICGRAPH_DATA_DIR", str(tmp_path))

    async def go():
        async with stdio_client(_server_params()) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                assert TOOLS.issubset({t.name for t in tools.tools})
                assert "pong" in _payload(await session.call_tool("ping", {}))

    _run(go())


def test_server_query_flow_end_to_end(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("CIVICGRAPH_DATA_DIR", str(tmp_path))
    _populate_default_store()

    async def go():
        async with stdio_client(_server_params()) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()

                # search -> find Redbud
                found = _payload(await session.call_tool("search", {"query": "Redbud"}))
                assert found["count"] >= 1
                redbud_id = found["results"][0]["entity_id"]

                # resolve_entity -> the same merged Redbud, with evidence
                resolved = _payload(
                    await session.call_tool(
                        "resolve_entity", {"name": "Redbud Energy Partners", "state": "OK"}
                    )
                )
                assert resolved["entity_id"] == redbud_id
                assert resolved["confidence"] > 0.5
                assert "name_sim" in resolved["features"]

                # entity_profile -> edges spanning all three sources
                prof = _payload(await session.call_tool("entity_profile", {"entity_id": redbud_id}))
                assert {e["source"] for e in prof["edges"]} == {"fec", "lda", "usaspending"}

                # path_between -> sourced cross-domain path to a defense agency
                army = _payload(
                    await session.call_tool("search", {"query": "Department of the Army"})
                )["results"][0]["entity_id"]
                pac = _payload(
                    await session.call_tool("search", {"query": "Oklahoma Prosperity PAC"})
                )["results"][0]["entity_id"]
                path = _payload(
                    await session.call_tool("path_between", {"entity_a": pac, "entity_b": army})
                )
                assert path["found"] is True
                assert path["hops"] == 2
                assert {e["type"] for e in path["edges"]} == {"donated_to", "contracted_with"}

    _run(go())
