"""USASpending adapter — federal contracts (prime awards).

Each award yields ``recipient contracted_with awarding_agency``.
"""

from __future__ import annotations

from civicgraph.adapters.base import SourceAdapter
from civicgraph.core.config import Settings
from civicgraph.core.http import CachedHTTPClient
from civicgraph.core.models import EntityRef, StagingRecord
from civicgraph.core.slices import Slice

AWARD_URL = "https://www.usaspending.gov/award/{gid}/"


class USASpendingAdapter(SourceAdapter):
    source = "usaspending"
    sample_filename = "usaspending.json"

    def normalize(self, raw: dict, slc: Slice, as_of: str) -> list[StagingRecord]:
        out: list[StagingRecord] = []
        for a in raw.get("results", []):
            gid = a.get("generated_internal_id") or str(a.get("internal_id"))
            recipient = EntityRef(
                name=a.get("Recipient Name"),
                kind="org",
                attrs=_clean(
                    {
                        "local_id": a.get("recipient_id"),
                        "state": a.get("recipient_state") or a.get("Recipient State"),
                    }
                ),
            )
            agency_name = a.get("Awarding Agency")
            agency = EntityRef(
                name=agency_name,
                kind="agency",
                attrs={"local_id": agency_name} if agency_name else {},
            )
            out.append(
                StagingRecord(
                    source="usaspending",
                    record_id=gid,
                    record_url=AWARD_URL.format(gid=gid),
                    as_of=as_of,
                    src=recipient,
                    dst=agency,
                    edge_type="contracted_with",
                    amount=_to_float(a.get("Award Amount")),
                    date=a.get("Action Date") or a.get("Start Date"),
                )
            )
        return out

    def fetch(self, slc: Slice, settings: Settings) -> dict:  # pragma: no cover - network
        client = CachedHTTPClient(settings.cache_dir / "usaspending")
        fields = [
            "Award ID",
            "Recipient Name",
            "Awarding Agency",
            "Awarding Sub Agency",
            "Award Amount",
            "Action Date",
            "Start Date",
        ]
        results: list[dict] = []
        page = 1
        while True:
            data = client.post_json(
                f"{settings.usaspending_base}/search/spending_by_award/",
                body={
                    "filters": {
                        "recipient_locations": [
                            {"country": "USA", "state": slc.usaspending.recipient_state}
                        ],
                        "time_period": [
                            {
                                "start_date": slc.usaspending.start_date,
                                "end_date": slc.usaspending.end_date,
                            }
                        ],
                        "award_type_codes": slc.usaspending.award_type_codes,
                    },
                    "fields": fields,
                    "page": page,
                    "limit": 100,
                },
            )
            results.extend(data.get("results", []))
            meta = data.get("page_metadata") or {}
            if not meta.get("hasNext"):
                break
            page += 1

        raw = {"results": results}
        self.snapshot(settings, slc, raw)
        return raw


def _clean(d: dict) -> dict:
    return {k: v for k, v in d.items() if v is not None}


def _to_float(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
