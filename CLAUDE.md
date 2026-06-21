# CLAUDE.md — civicgraph-mcp

You are building an MCP server that exposes a **linked** money-in-politics graph across federal donations (FEC), lobbying (Senate LDA), and contracts (USASpending). Read `SPEC.md` and `BUILD_PLAN.md`. The product is the **entity resolution + graph**, not the raw data — the raw data is already wrapped by others. Build this only after the simpler repos; reuse their ingestion patterns.

## What this project is

A knowledge-graph MCP. Nodes = people/orgs/committees/agencies. Edges = donated_to, lobbied_for, contracted_with, employed_by, etc. Tools let an agent resolve a name to an entity and walk its connections across all three domains.

## Core principles

- **Entity resolution is the product.** Matching "John A. Smith" across three datasets with different formats is the hard, valuable core. Make it explicit, scored, and explainable — never silently merge.
- **Explainable links only.** Every merge and every edge exposes its evidence (matching features, source record, date). A confident-but-wrong link in accountability data is a serious failure. Prefer surfacing a *possible* match with a confidence score over an unexplained automatic merge.
- **Build on shoulders.** The ingestion layer mirrors `statefinance-mcp` (snapshot raw → normalize → store). Don't reinvent it.
- **Federal scope, clearly bounded.** v1 is FEC + LDA + USASpending. State data is a later bridge to `statefinance-mcp`.

## Tech stack (default)

- Python 3.11+, `uv`.
- Official MCP SDK (`mcp`, `FastMCP`).
- Graph store: start with **DuckDB + explicit edge tables** (portable, no server). Consider a graph DB (e.g., Kùzu/embedded) only if traversal needs outgrow SQL — document the decision, don't pre-optimize.
- Entity resolution: `rapidfuzz` for string similarity, blocking keys (normalized name + state/zip + employer), deterministic + scored probabilistic matching. Keep a human-reviewable "match candidates" table.
- `httpx`, `pydantic` v2, `polars`/`pandas` for ingestion.

## Data sources (federal, free)

- **FEC / OpenFEC** (`https://api.open.fec.gov`, free api.data.gov key, ~1,000 req/hr) — contributions, committees, candidates. Bulk files available for backfill.
- **Senate LDA** (`https://lda.senate.gov/api/`, free key) — registrations (LD-1), activity (LD-2), contributions (LD-203). Note: lda.senate.gov is migrating to **lda.gov** — handle both.
- **USASpending** (`https://api.usaspending.gov`, no key) — contracts/grants, recipients, agencies.

## Hard rules

- Respect rate limits (FEC 1,000/hr — cache, batch, backoff). No secrets in code.
- Ingestion writes raw snapshots before normalizing; runs are auditable.
- Never auto-merge below a configurable confidence threshold; expose `match_confidence` and `match_features` on every resolution.
- Every edge: `source`, `source_record_url`, `as_of`.
- Offline tests against small committed extracts.

## Definition of done for v1

A small but real slice of all three sources ingested; entity resolution produces scored, explainable matches; `resolve_entity`, `entity_profile`, `connections`, `path_between`, `search` all work against the slice with provenance and confidence; a documented evaluation of resolution quality (precision/recall on a hand-labeled sample) exists.
