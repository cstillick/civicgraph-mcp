"""Resolution evaluation: precision / recall / F1 against a hand-labeled gold set.

Each gold pair names a source record on each side; we look up the raw node in
each source, ask whether resolution placed them in the **same canonical entity**,
and compare to the label. We also report the *confidence margin* — the gap
between the weakest true-positive score and the strongest false-positive score —
which is the real measure of how safely the threshold separates matches from
non-matches.
"""

from __future__ import annotations

import json
from importlib.resources import files

import duckdb

from civicgraph.core import db
from civicgraph.resolve.blocking import Node
from civicgraph.resolve.score import score_pair


def load_labels() -> list[dict]:
    text = (files("civicgraph.samples") / "eval_labels.json").read_text(encoding="utf-8")
    return json.loads(text)["pairs"]


def _find_raw(con: duckdb.DuckDBPyConnection, source: str, name_substring: str) -> str | None:
    row = con.execute(
        "SELECT raw_id FROM nodes WHERE source = ? AND upper(name) LIKE ? LIMIT 1",
        [source, f"%{name_substring.upper()}%"],
    ).fetchone()
    return row[0] if row else None


def _node(con: duckdb.DuckDBPyConnection, raw_id: str) -> Node:
    r = con.execute(
        "SELECT raw_id, source, kind, norm_name, attrs_json FROM nodes WHERE raw_id = ?",
        [raw_id],
    ).fetchone()
    return Node(r[0], r[1], r[2], r[3], db.loads(r[4]) or {})


def _canonical(con: duckdb.DuckDBPyConnection, raw_id: str) -> str | None:
    r = con.execute("SELECT entity_id FROM node_map WHERE raw_id = ?", [raw_id]).fetchone()
    return r[0] if r else None


def evaluate(con: duckdb.DuckDBPyConnection, labels: list[dict] | None = None) -> dict:
    """Score the resolver against gold labels. Assumes the graph is built+resolved."""
    labels = labels if labels is not None else load_labels()
    tp = fp = fn = tn = 0
    pos_scores: list[float] = []
    neg_scores: list[float] = []
    rows: list[dict] = []

    for lab in labels:
        ra = _find_raw(con, lab["a"]["source"], lab["a"]["name"])
        rb = _find_raw(con, lab["b"]["source"], lab["b"]["name"])
        if ra is None or rb is None:
            rows.append({**lab, "error": "record not found", "ra": ra, "rb": rb})
            continue

        predicted_same = _canonical(con, ra) == _canonical(con, rb)
        gold_same = bool(lab["same"])
        confidence = score_pair(_node(con, ra), _node(con, rb)).confidence
        (pos_scores if gold_same else neg_scores).append(confidence)

        if gold_same and predicted_same:
            outcome, _ = "TP", tp
            tp += 1
        elif gold_same and not predicted_same:
            outcome = "FN"
            fn += 1
        elif not gold_same and predicted_same:
            outcome = "FP"
            fp += 1
        else:
            outcome = "TN"
            tn += 1

        rows.append(
            {
                "a": f"{lab['a']['source']}:{lab['a']['name']}",
                "b": f"{lab['b']['source']}:{lab['b']['name']}",
                "gold_same": gold_same,
                "predicted_same": predicted_same,
                "confidence": round(confidence, 3),
                "outcome": outcome,
                "note": lab.get("note", ""),
            }
        )

    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    # Margin: weakest true match vs strongest non-match. Positive = clean separation.
    margin = (min(pos_scores) - max(neg_scores)) if pos_scores and neg_scores else None

    return {
        "labeled_pairs": len(labels),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "min_true_positive_score": round(min(pos_scores), 3) if pos_scores else None,
        "max_false_positive_score": round(max(neg_scores), 3) if neg_scores else None,
        "margin": round(margin, 3) if margin is not None else None,
        "rows": rows,
    }
