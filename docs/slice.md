# The v1 bounded slice — `oklahoma-2024`

> Scope discipline is a feature. v1 ingests **one state for one cycle**, not the
> federal firehose. A correct, explainable small graph is the win; breadth is
> later (`M7`). The slice below is defined precisely in code at
> [`core/slices.py`](../src/civicgraph/core/slices.py) and surfaced via
> `civicgraph slices` — this document explains *why* and lists the exact filters.

## Definition

**Oklahoma, 2024 federal election cycle (calendar 2023–2024).** Across all three
sources, we keep records whose principal Oklahoma-side entity — the **donor**
(FEC), the lobbying **client** (LDA), or the award **recipient** (USASpending) —
is tied to Oklahoma, within the 2024 cycle window.

## Why this slice

- **Tractable + offline CI.** One state × one cycle bounds every source to
  volumes we can snapshot, commit small extracts of, and test without network.
- **Maximizes cross-source overlap.** Entity resolution is only interesting when
  the *same* entity appears in more than one source. Concentrating on a single
  state and window raises the odds that an Oklahoma defense contractor,
  university, tribe, energy company, or individual shows up as a **donor**, a
  **lobbying client/registrant**, *and* a **federal contractor** — exactly the
  "follow the money" / revolving-door links this project exists to expose.
- **Domain leverage.** Oklahoma federal money-in-politics is a space with known
  named entities, which makes the hand-labeled resolution eval (`M6`) meaningful
  rather than arbitrary.

## Exact per-source filters

### FEC / OpenFEC — donations
`GET /v1/schedules/schedule_a/`
- `contributor_state = OK`
- `two_year_transaction_period = 2024` (the FEC cycle key for itemized receipts)
- `is_individual = true` and organization receipts
- `min_amount = 200` (itemization threshold — trims unnamed micro-noise)

Plus the committees/candidates those donations touch:
`GET /v1/candidates/?state=OK&cycle=2024` and the committees they donate to
(resolved by `committee_id`). Edges: **person/org `donated_to` committee**, and
**candidate ↔ principal committee** (`affiliated_with`).

### Senate LDA — lobbying
`GET /api/v1/filings/?filing_year={2023,2024}&client_state=OK`
- LD-2 activity filings where the **client** is in Oklahoma.
- Edges: **registrant `lobbied_for` client**, **lobbyist `employed_by`
  registrant**, **lobbyist `lobbied_for` client** (via the filing).
- Host note: `lda.senate.gov` is migrating to `lda.gov`; the adapter tries the
  configured base then falls back to the other.

### USASpending — contracts
`POST /api/v2/search/spending_by_award/`
```json
{
  "filters": {
    "recipient_locations": [{ "country": "USA", "state": "OK" }],
    "time_period": [{ "start_date": "2023-01-01", "end_date": "2024-12-31" }],
    "award_type_codes": ["A", "B", "C", "D"]
  }
}
```
- Prime contract awards to Oklahoma recipients. Grants/loans excluded for a
  tighter v1.
- Edges: **recipient `contracted_with` awarding agency**.

## What's deliberately out (v1)

- Non-OK records, and cycles other than 2024.
- State campaign finance (a later bridge to `statefinance-mcp`).
- Grants/loans, independent-expenditure-only detail, news/press scraping,
  real-time updates.

## Size & rate notes

- FEC itemized OK receipts for a cycle are in the low-to-mid tens of thousands of
  rows before the `min_amount` cut; we page within the **1,000 req/hr** key limit
  using cache + backoff (`M2`).
- The committed sample extracts under `data/samples/` are a hand-built, much
  smaller subset chosen to include genuine cross-source entities, so the full
  pipeline (ingest → build → resolve → query) runs end-to-end offline.
