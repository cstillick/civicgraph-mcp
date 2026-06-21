# SPEC — civicgraph-mcp

## Problem

FEC, Senate LDA, and USASpending each have MCP servers, but they're siloed. The unbuilt, valuable thing is the **linkage** between them — tracing one entity across donations, lobbying, and contracts. We build that as a graph MCP whose core is explainable entity resolution.

## Users

Investigative journalists, accountability/watchdog orgs, researchers studying influence and the revolving door.

## Scope (v1)

- Sources: FEC (donations/committees/candidates), Senate LDA (registrants/clients/lobbyists/filings), USASpending (recipients/contracts/agencies).
- Graph: nodes (Person, Organization, Committee, Candidate, Agency) + typed edges with provenance.
- Entity resolution across sources, scored and explainable.
- A bounded real slice (e.g., one state's filers, or one sector, or one cycle) — not the full firehose in v1.
- Out of scope v1: state campaign finance (bridge to `statefinance-mcp` later), news/press revolving-door scraping, real-time updates.

## Architecture

```
FEC ─┐
LDA ─┼─▶ source adapters ─▶ raw snapshots ─▶ normalized records ─┐
USAspending ─┘                                                   ▼
                                            entity resolution (blocking → scoring → merge w/ evidence)
                                                                 ▼
                                            graph store (DuckDB edge/node tables)
                                                                 ▼
                                            MCP server (FastMCP) — graph query tools
```

## Data model

```python
class Entity(BaseModel):
    id: str                      # canonical graph id
    kind: Literal["person","org","committee","candidate","agency"]
    canonical_name: str
    aliases: list[str]
    attrs: dict                  # state, employer, occupation, etc.
    sources: list[str]

class Edge(BaseModel):
    id: str
    src: str; dst: str
    type: Literal["donated_to","lobbied_for","contracted_with","employed_by","affiliated_with"]
    amount: float | None
    date: str | None
    source: str                  # "fec" | "lda" | "usaspending"
    source_record_url: str
    as_of: str

class MatchResult(BaseModel):
    entity_id: str
    confidence: float            # 0..1
    features: dict               # what drove the match (name sim, shared zip, employer, ...)
    alternatives: list[tuple[str, float]]
```

## Entity resolution (the core)

1. **Normalize** names/orgs (case, punctuation, suffixes, common abbreviations).
2. **Block** to candidate pairs by cheap keys (normalized surname + state, or org token + zip) to avoid O(n²).
3. **Score** pairs with weighted features (string similarity via rapidfuzz, shared employer/occupation, shared address/zip, temporal plausibility).
4. **Decide**: auto-merge above `HIGH` threshold; record as candidate above `LOW`; never merge below. Keep a `match_candidates` table for review.
5. **Explain**: persist features + confidence on every merge; expose via tools.

## MCP tools

| Tool | Args | Returns |
|---|---|---|
| `resolve_entity` | `name, hints?{state,employer,kind}` | `MatchResult` (with alternatives) |
| `entity_profile` | `entity_id` | `Entity` + summarized edges by type |
| `connections` | `entity_id, hops=1, types?` | neighboring entities + connecting edges |
| `path_between` | `entity_a, entity_b, max_hops=4` | shortest path(s) + edges |
| `search` | `query` | matching nodes (full-text) |

All return structured JSON + concise text; edges always carry source + url + as_of; resolutions always carry confidence + features.

## Non-functional

- Bounded slice keeps v1 ingestion tractable and CI offline.
- Resolution quality is **measured**: hand-label a sample, report precision/recall, commit the eval.
- Respect FEC rate limits (1,000/hr) via cache + backoff.
- MIT.

## Risks / notes

- Entity resolution is genuinely hard; over-merging creates false "scandals." Bias toward *surfacing candidates with confidence* over silent merges. This conservatism is a feature, and a selling point.
- Senate LDA is migrating lda.senate.gov → lda.gov; support both base URLs.
- Scope discipline: resist ingesting everything. A correct, explainable small graph is the v1 win; breadth is later.
- This repo intentionally reuses `statefinance-mcp`'s snapshot→normalize→store pattern; build that first.
