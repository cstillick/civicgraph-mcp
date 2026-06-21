"""Committed offline sample extracts (shipped with the package).

These fixtures mimic the real FEC / Senate LDA / USASpending API response shapes,
so the adapters' normalization is exercised identically online and offline and a
fresh checkout can run the whole pipeline with no network or API keys.

IMPORTANT: every person and organization here is **synthetic** — invented for the
``oklahoma-2024`` demo slice. The cast is designed to contain genuine
cross-source entities (a donor who is also a lobbying client or a federal
contractor) plus one deliberate same-name *hard negative* (two different
"James Carter"s that must NOT be merged). No real individual is implicated by any
edge in this sample data.
"""
