"""Senate LDA adapter — lobbying disclosure (LD-2 activity filings).

Each filing yields: ``registrant lobbied_for client``, and for every distinct
lobbyist on the filing, ``lobbyist employed_by registrant`` and
``lobbyist lobbied_for client``.

Host note: lda.senate.gov is migrating to lda.gov. ``fetch`` tries the configured
base, then the fallback, so either host works.
"""

from __future__ import annotations

import httpx

from civicgraph.adapters.base import SourceAdapter
from civicgraph.core.config import Settings
from civicgraph.core.http import CachedHTTPClient
from civicgraph.core.models import EntityRef, StagingRecord
from civicgraph.core.slices import Slice

FILING_URL = "https://lda.senate.gov/filings/public/filing/{uuid}/"


class LDAAdapter(SourceAdapter):
    source = "lda"
    sample_filename = "lda.json"

    def normalize(self, raw: dict, slc: Slice, as_of: str) -> list[StagingRecord]:
        out: list[StagingRecord] = []

        for f in raw.get("results", []):
            uuid = f.get("filing_uuid")
            registrant = f.get("registrant") or {}
            client = f.get("client") or {}
            url = f.get("filing_document_url") or FILING_URL.format(uuid=uuid)
            date = (f.get("dt_posted") or "")[:10] or f"{f.get('filing_year')}"
            amount = _to_float(f.get("income")) or _to_float(f.get("expenses"))

            reg_ref = EntityRef(
                name=registrant.get("name"),
                kind="org",
                attrs=_clean(
                    {"local_id": _id(registrant.get("id")), "state": registrant.get("state")}
                ),
            )
            client_ref = EntityRef(
                name=client.get("name"),
                kind="org",
                attrs=_clean(
                    {
                        "local_id": _id(client.get("client_id") or client.get("id")),
                        "state": client.get("state"),
                    }
                ),
            )

            # registrant lobbied_for client
            out.append(
                StagingRecord(
                    source="lda",
                    record_id=f"{uuid}:reg-client",
                    record_url=url,
                    as_of=as_of,
                    src=reg_ref,
                    dst=client_ref,
                    edge_type="lobbied_for",
                    amount=amount,
                    date=date,
                )
            )

            # distinct lobbyists across all activities on this filing
            seen: dict[str, dict] = {}
            for activity in f.get("lobbying_activities", []):
                for entry in activity.get("lobbyists", []):
                    lob = entry.get("lobbyist") or {}
                    key = str(lob.get("id") or f"{lob.get('first_name')} {lob.get('last_name')}")
                    seen.setdefault(key, lob)

            for key, lob in seen.items():
                name = " ".join(
                    p for p in [lob.get("first_name"), lob.get("last_name")] if p
                ).strip()
                if not name:
                    continue
                # Enrich the lobbyist with their registrant (firm) as a matching
                # hint: a lobbyist is employed_by the registrant, and the firm's
                # state is the best available locality signal for resolution.
                lob_ref = EntityRef(
                    name=name,
                    kind="person",
                    attrs=_clean(
                        {
                            "local_id": _id(lob.get("id")),
                            "employer": registrant.get("name"),
                            "state": registrant.get("state"),
                        }
                    ),
                )
                out.append(
                    StagingRecord(
                        source="lda",
                        record_id=f"{uuid}:lob-{key}:emp",
                        record_url=url,
                        as_of=as_of,
                        src=lob_ref,
                        dst=reg_ref,
                        edge_type="employed_by",
                        date=date,
                    )
                )
                out.append(
                    StagingRecord(
                        source="lda",
                        record_id=f"{uuid}:lob-{key}:client",
                        record_url=url,
                        as_of=as_of,
                        src=lob_ref,
                        dst=client_ref,
                        edge_type="lobbied_for",
                        date=date,
                    )
                )

        return out

    def fetch(self, slc: Slice, settings: Settings) -> dict:  # pragma: no cover - network
        client = CachedHTTPClient(settings.cache_dir / "lda")
        headers = {"Authorization": f"Token {settings.lda_api_key}"} if settings.lda_api_key else {}
        results: list[dict] = []
        for base in (settings.lda_base, settings.lda_base_fallback):
            try:
                for year in slc.lda.filing_years:
                    page = 1
                    while True:
                        data = client.get_json(
                            f"{base}/filings/",
                            params={
                                "filing_year": year,
                                "client_state": slc.lda.client_state,
                                "page": page,
                                "page_size": 100,
                            },
                            headers=headers,
                        )
                        results.extend(data.get("results", []))
                        if not data.get("next"):
                            break
                        page += 1
                break  # primary host worked
            except (httpx.HTTPError, RuntimeError):
                results.clear()
                continue  # try fallback host

        raw = {"results": results}
        self.snapshot(settings, slc, raw)
        return raw


def _id(v) -> str | None:
    return str(v) if v is not None else None


def _clean(d: dict) -> dict:
    return {k: v for k, v in d.items() if v is not None}


def _to_float(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
