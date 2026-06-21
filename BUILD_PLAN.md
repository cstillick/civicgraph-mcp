# BUILD_PLAN — civicgraph-mcp

Ordered milestones for Claude Code. This is the hardest repo; build it **after** `whoreps-mcp` and `statefinance-mcp` and reuse their patterns. Each milestone ends committed and working.

## Handoff prompt (paste into Claude Code at repo root)

> Read CLAUDE.md and SPEC.md. Build this graph MCP milestone by milestone per BUILD_PLAN.md, committing after each. Python 3.11+, uv, official `mcp` SDK (FastMCP), DuckDB for node/edge tables, rapidfuzz for matching. The core deliverable is explainable entity resolution — never auto-merge below threshold, and always expose confidence + features. Keep v1 to a bounded data slice. Start at M0.

---

### M0 — Scaffold
- `pyproject.toml` (uv); packages `civicgraph/{core,adapters,resolve,server,cli}`.
- FastMCP server with `ping`; CLI `civicgraph`.
- DuckDB node/edge tables per SPEC; `.env.example` (`FEC_API_KEY`, `LDA_API_KEY`); MIT `LICENSE`, `.gitignore`, `CHANGELOG.md`; `data/{raw,store}`.
- **Done when:** server starts, empty graph initializes, CLI help works.

### M1 — Define the bounded slice
- Choose and document a tractable v1 slice in `docs/slice.md` (e.g., all filers tied to one state or one sector for one cycle). Justify it.
- **Done when:** the slice is precisely defined with the queries/filters that produce it.

### M2 — Source adapters (snapshot → normalize)
- `adapters/fec.py`, `adapters/lda.py`, `adapters/usaspending.py`, each: fetch within the slice → raw snapshot → normalized records. Mirror statefinance-mcp's pattern. Respect FEC 1,000/hr (cache + backoff). Support lda.senate.gov **and** lda.gov.
- `civicgraph ingest --slice <name>` loads normalized records.
- **Done when:** all three sources ingest the slice into staging tables with provenance, tested against committed sample extracts.

### M3 — Build the graph (pre-resolution)
- Create nodes/edges directly from normalized records *within each source* (no cross-source merge yet): donor→committee, lobbyist→client, contractor→agency.
- **Done when:** `entity_profile` and `connections` work on the single-source graph with sourced edges.

### M4 — Entity resolution
- `resolve/normalize.py`, `resolve/blocking.py`, `resolve/score.py`, `resolve/merge.py`.
- Produce scored, explainable cross-source matches; auto-merge above HIGH, record candidates above LOW, never below; persist features + confidence; keep a `match_candidates` table.
- Implement `resolve_entity`.
- **Done when:** a known cross-source individual (donor + lobbyist, or contractor + donor) resolves with the right entity, confidence, and feature explanation.

### M5 — Graph query tools
- `connections` (n-hop, type filters), `path_between` (shortest path), `search` (full-text).
- **Done when:** `path_between(donor, agency)` returns a real, sourced multi-hop path across domains on the slice.

### M6 — Evaluation + hardening
- Hand-label a resolution sample; compute precision/recall; commit `docs/resolution-eval.md`.
- Offline test suite; GitHub Actions CI green; error handling; tune thresholds from the eval.
- README quick-start verified; CHANGELOG; tag `v0.1.0`.
- **Done when:** resolution quality is measured and documented, and a fresh checkout can ingest the slice and answer `path_between` from the README alone.

### M7 (optional) — Growth
- Widen the slice; add a bridge to `statefinance-mcp` (state donations as additional edges); publish + registry submission; write up the entity-resolution approach (strong portfolio artifact).

## Validation checks
- Verify 5 auto-merges by hand — are they truly the same entity?
- Verify the resolver does NOT merge two distinct same-named people in the sample.
- Confirm every edge in a returned path links back to a real source record.
