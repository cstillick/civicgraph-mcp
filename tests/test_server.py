"""Integration test: the MCP server boots over stdio and answers tool calls.

Spawns `python -m civicgraph serve` as a subprocess and drives it with the
official MCP client, exactly as a real MCP host would.
"""

from __future__ import annotations

import asyncio
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def _run(coro):
    return asyncio.run(coro)


def test_server_boots_and_lists_tools() -> None:
    async def go():
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "civicgraph", "serve"],
            env={**os.environ, "PYTHONPATH": "src"},
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                names = {t.name for t in tools.tools}
                assert "ping" in names
                assert "graph_stats" in names

                result = await session.call_tool("ping", {})
                text = "".join(block.text for block in result.content if block.type == "text")
                assert "pong" in text

    _run(go())
