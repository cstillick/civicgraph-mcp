"""Name normalization — the shared front end for node-keying and resolution.

Turns a raw source string into a comparable canonical form:

- ``"WHITFIELD, MARGARET A"`` (person) -> ``"margaret a whitfield"``
- ``"REDBUD ENERGY PARTNERS L.L.C."`` (org) -> ``"redbud energy partners"``
- ``"FRIENDS OF DALE HARTWELL"`` (committee) -> ``"friends of dale hartwell"``

Used both within a source (to collapse repeated records into one raw node, M3)
and across sources (to block + score candidate matches, M4).
"""

from __future__ import annotations

import re
import unicodedata

PERSON_HONORIFICS = {"mr", "mrs", "ms", "dr", "prof", "hon", "rep", "sen", "the"}
ORG_SUFFIXES = {
    "llc",
    "l l c",
    "inc",
    "incorporated",
    "corp",
    "corporation",
    "co",
    "company",
    "ltd",
    "limited",
    "llp",
    "lp",
    "plc",
    "pllc",
    "pc",
    "na",
    "the",
}
_ORG_KINDS = {"org", "committee", "agency"}


def _strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def normalize_name(name: str | None, kind: str) -> str:
    """Canonical, comparable form of a name for a given entity kind."""
    if not name:
        return ""
    s = _strip_accents(str(name)).lower()

    # "last, first middle" -> "first middle last" for people/candidates
    if kind in ("person", "candidate") and "," in s:
        last, _, rest = s.partition(",")
        s = f"{rest.strip()} {last.strip()}"

    # punctuation -> spaces, collapse
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    tokens = s.split()

    drop = ORG_SUFFIXES if kind in _ORG_KINDS else PERSON_HONORIFICS
    tokens = [t for t in tokens if t not in drop]

    return " ".join(tokens).strip()


def name_tokens(normalized: str) -> set[str]:
    return set(normalized.split())
