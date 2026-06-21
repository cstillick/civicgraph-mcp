# Changelog

All notable changes to this project will be documented here.

## [Unreleased]

### M0 — Scaffold
- `pyproject.toml` (uv, hatchling, src layout); packages `civicgraph/{core,adapters,resolve,graph,server,cli}`.
- Core: typed `Settings` (env/.env), pydantic data model (`Entity`, `Edge`, `MatchResult`, `StagingRecord`, `EntityRef`), DuckDB store with the node/edge/`node_map`/`entities`/`match_candidates` schema (non-destructive resolution design).
- FastMCP server with `ping` + `graph_stats`; `civicgraph` CLI (`init-db`, `stats`, `serve`, `version`); `python -m civicgraph`.
- `.env.example` (`FEC_API_KEY`, `LDA_API_KEY`); `data/{raw,store,cache}` created at runtime (gitignored).
- Tests: store init, model round-trip, CLI, and a real MCP stdio handshake (7 passing). Ruff clean.

### Scaffold
- Initial spec, build plan, and project docs.
