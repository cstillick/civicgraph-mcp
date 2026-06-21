# Changelog

All notable changes to this project will be documented here.

## [0.1.0] — first release

A linked money-in-politics knowledge-graph MCP across FEC donations, Senate LDA
lobbying, and USASpending contracts, with explainable entity resolution at its
core. The full pipeline (ingest → build → resolve → query) runs offline on
committed samples; resolution quality is measured (P/R/F1 = 1.0 on a hand-labeled
gold set with a clean confidence margin).

### M6 — Evaluation + hardening
- `eval.py` + `samples/eval_labels.json`: hand-labeled gold set (8 positives, 4 negatives incl. adversarial same-firm colleagues), end-to-end precision/recall/F1 + confidence margin. `civicgraph eval`; results in `docs/resolution-eval.md`; asserted in CI.
- GitHub Actions CI (uv sync --frozen, ruff check + format, pytest) — fully offline.
- Friendly CLI errors (unknown slice), verified README quick-start, full CLI pipeline test. 38 tests pass.

### M5 — Graph query tools
- `graph/query.py`: `path_between` (BFS shortest sourced path between two entities) and `search` (fuzzy full-text over names + aliases).
- All five tools wired into the FastMCP server: `resolve_entity`, `entity_profile`, `connections`, `path_between`, `search` (+ `ping`/`graph_stats`); matching CLI commands (`profile`, `connections`, `path`, `search`).
- End-to-end MCP test drives search → resolve → profile → path over stdio. On the slice, `path_between(Oklahoma Prosperity PAC, Department of the Army)` returns the 2-hop **donation → contract** path through the resolved donor-contractor Heartland, every edge carrying its source URL/amount/date. +6 tests.

### M4 — Entity resolution (the core)
- `resolve/blocking.py`: candidate-pair generation (cross-source, same-kind, shared block key) to avoid O(n²).
- `resolve/score.py`: explainable weighted-feature scoring — a strong name alone never merges; identity needs corroboration (shared employer/firm, state, zip), and conflicting state is penalized hard. Every score ships with its features.
- `resolve/merge.py`: threshold decisions (≥HIGH auto-merge, LOW–HIGH candidate, <LOW ignore), union-find clustering, non-destructive canonical-entity rebuild (edges untouched, re-runnable), `match_candidates` persisted with features + decision, and `resolve_entity` with alternatives.
- `civicgraph resolve` / `resolve-name`. On the sample slice: 6 cross-source entities merge (Redbud across all 3 sources), the two same-name "James Carter"s stay separate (0.23, state conflict), and `resolve_entity("James Carter", employer+state)` returns the right one at 0.97. +7 tests.

### M3 — Build the graph (pre-resolution)
- `resolve/normalize.py`: shared name normalizer (`"LAST, FIRST"` → `"first last"`, org-suffix stripping) used for node-keying and (later) matching.
- `graph/build.py`: staging → raw per-source `nodes` (deduped by stable `local_id` else normalized name [+ state for people]) + `edges`, with an **identity** `node_map`/`entities` so the graph is queryable on one source before any merge.
- `graph/query.py`: `entity_profile` (attrs/aliases/sources + edges summarized by type, full provenance per edge) and `connections` (n-hop BFS with edge-type filter), both via `node_map` so they work pre- and post-resolution.
- `civicgraph build`. Sample slice builds to 24 nodes / 22 edges; +5 tests (incl. the single-source-before-resolution invariant).

### M2 — Source adapters (snapshot → normalize)
- `adapters/{fec,lda,usaspending}.py` mirroring one pattern: live fetch → raw snapshot → pure `normalize` into the common `StagingRecord` shape. FEC = donations + candidate↔committee links; LDA = registrant→client + lobbyist→registrant/client; USASpending = recipient→agency.
- `core/http.py`: disk-cached client with exponential backoff (honors `Retry-After`) and a request-rate floor for FEC's 1,000/hr. LDA adapter tries `lda.senate.gov` then falls back to `lda.gov`.
- Committed **synthetic** Oklahoma sample extracts (shipped in-package) in real API shapes, with 6 genuine cross-source entities + 1 same-name hard negative.
- `civicgraph ingest --slice` (offline samples by default, `--live` for APIs); idempotent per-source staging load with full provenance (source, record id, URL, as-of). +8 tests.

### M1 — Bounded slice
- `core/slices.py`: machine-readable `oklahoma-2024` slice (concrete per-source filters) + `docs/slice.md` rationale; `civicgraph slices`.

### M0 — Scaffold
- `pyproject.toml` (uv, hatchling, src layout); packages `civicgraph/{core,adapters,resolve,graph,server,cli}`.
- Core: typed `Settings` (env/.env), pydantic data model (`Entity`, `Edge`, `MatchResult`, `StagingRecord`, `EntityRef`), DuckDB store with the node/edge/`node_map`/`entities`/`match_candidates` schema (non-destructive resolution design).
- FastMCP server with `ping` + `graph_stats`; `civicgraph` CLI (`init-db`, `stats`, `serve`, `version`); `python -m civicgraph`.
- `.env.example` (`FEC_API_KEY`, `LDA_API_KEY`); `data/{raw,store,cache}` created at runtime (gitignored).
- Tests: store init, model round-trip, CLI, and a real MCP stdio handshake (7 passing). Ruff clean.

### Scaffold
- Initial spec, build plan, and project docs.
