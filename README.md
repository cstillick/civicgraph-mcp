# civicgraph-mcp

**A money-in-politics knowledge graph, as an MCP server.** It *links* entities across federal campaign donations, lobbying disclosures, and government contracts — so an agent can trace a name from a donor record, to a lobbying client, to a federal contract, and surface the "follow the money" / revolving-door connections nobody else exposes as a tool.

## Why this exists

The raw sources each already have MCP servers — FEC (donations), Senate LDA (lobbying), USASpending (contracts). But they're **islands**. The valuable, hard, unbuilt part isn't the rows; it's the **joins**: resolving that the "John A. Smith" in an FEC filing, the lobbyist in an LDA report, and the contractor contact in USASpending are (or aren't) the same entity, and letting you walk those connections. OpenSecrets does some of this internally with a limited API and no MCP. Even pending federal legislation (the 2025 *Close the Revolving Door Act*) is trying to mandate this linkage because it doesn't exist cleanly today.

This is the ambitious flagship. It's deliberately built *after* `whoreps-mcp` and `statefinance-mcp`, reusing their ingestion patterns.

## What it does

MCP tools:

- `resolve_entity(name, hints?)` — fuzzy-match a name/org to a canonical graph entity (with confidence + the evidence).
- `entity_profile(entity_id)` — everything we know: donations made/received, lobbying roles, contracts, aliases.
- `connections(entity_id, hops=1, types?)` — neighbors in the graph (donor→committee, lobbyist→client, contractor→agency).
- `path_between(entity_a, entity_b, max_hops)` — how are these two connected?
- `search(query)` — full-text across nodes.

Every edge carries its source record and date; every entity match carries a confidence score and the features behind it.

## Status

Scaffold / planning. This is the hardest of the three — the core challenge is **entity resolution**, treated as a first-class component. See `SPEC.md`, `BUILD_PLAN.md`, `CLAUDE.md`.

## License

MIT (intended).
