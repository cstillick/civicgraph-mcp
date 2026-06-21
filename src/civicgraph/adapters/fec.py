"""FEC / OpenFEC adapter — federal donations.

Normalizes Schedule A itemized receipts (``contributor donated_to committee``)
and candidate principal-committee links (``candidate affiliated_with committee``).
"""

from __future__ import annotations

from civicgraph.adapters.base import SourceAdapter
from civicgraph.core.config import Settings
from civicgraph.core.http import CachedHTTPClient
from civicgraph.core.models import EntityRef, StagingRecord
from civicgraph.core.slices import Slice

RECEIPT_URL = (
    "https://www.fec.gov/data/receipts/?data_type=processed"
    "&two_year_transaction_period={cycle}&committee_id={cid}"
)
CANDIDATE_URL = "https://www.fec.gov/data/candidate/{cand}/"


class FECAdapter(SourceAdapter):
    source = "fec"
    sample_filename = "fec.json"

    def normalize(self, raw: dict, slc: Slice, as_of: str) -> list[StagingRecord]:
        out: list[StagingRecord] = []

        for r in raw.get("schedule_a", []):
            is_ind = r.get("is_individual", r.get("entity_type") == "IND")
            committee = r.get("committee") or {}
            cid = r.get("committee_id") or committee.get("committee_id")
            donor_attrs = {
                "state": r.get("contributor_state"),
                "city": r.get("contributor_city"),
                "zip": (r.get("contributor_zip") or "")[:5] or None,
                "employer": r.get("contributor_employer"),
                "occupation": r.get("contributor_occupation"),
            }
            if r.get("contributor_first_name"):
                donor_attrs["first_name"] = r.get("contributor_first_name")
            if r.get("contributor_last_name"):
                donor_attrs["last_name"] = r.get("contributor_last_name")
            src = EntityRef(
                name=r["contributor_name"],
                kind="person" if is_ind else "org",
                attrs={k: v for k, v in donor_attrs.items() if v is not None},
            )
            dst = EntityRef(
                name=committee.get("name") or r.get("committee_name") or cid,
                kind="committee",
                attrs={"local_id": cid} if cid else {},
            )
            out.append(
                StagingRecord(
                    source="fec",
                    record_id=str(r["sub_id"]),
                    record_url=RECEIPT_URL.format(cycle=slc.fec.cycle, cid=cid or ""),
                    as_of=as_of,
                    src=src,
                    dst=dst,
                    edge_type="donated_to",
                    amount=_to_float(r.get("contribution_receipt_amount")),
                    date=r.get("contribution_receipt_date"),
                )
            )

        for c in raw.get("candidates", []):
            cand_id = c.get("candidate_id")
            pcc_id = c.get("principal_committee_id")
            pcc_name = c.get("principal_committee_name")
            if not (cand_id and pcc_id):
                continue
            cand = EntityRef(
                name=c["name"],
                kind="candidate",
                attrs={
                    "local_id": cand_id,
                    "state": c.get("state"),
                    "office": c.get("office"),
                },
            )
            pcc = EntityRef(name=pcc_name or pcc_id, kind="committee", attrs={"local_id": pcc_id})
            out.append(
                StagingRecord(
                    source="fec",
                    record_id=f"cand:{cand_id}",
                    record_url=CANDIDATE_URL.format(cand=cand_id),
                    as_of=as_of,
                    src=cand,
                    dst=pcc,
                    edge_type="affiliated_with",
                )
            )

        return out

    def fetch(self, slc: Slice, settings: Settings) -> dict:  # pragma: no cover - network
        if not settings.fec_api_key:
            raise RuntimeError("FEC_API_KEY is required for live FEC ingestion")
        client = CachedHTTPClient(
            settings.cache_dir / "fec", rate_per_hour=settings.fec_rate_per_hour
        )
        base = settings.fec_base

        schedule_a: list[dict] = []
        page = 1
        while True:
            data = client.get_json(
                f"{base}/schedules/schedule_a/",
                params={
                    "api_key": settings.fec_api_key,
                    "contributor_state": slc.fec.contributor_state,
                    "two_year_transaction_period": slc.fec.two_year_transaction_period,
                    "min_amount": slc.fec.min_amount,
                    "per_page": 100,
                    "page": page,
                    "sort": "contribution_receipt_date",
                },
            )
            schedule_a.extend(data.get("results", []))
            pages = (data.get("pagination") or {}).get("pages", 1)
            if page >= pages:
                break
            page += 1

        cand_data = client.get_json(
            f"{base}/candidates/",
            params={
                "api_key": settings.fec_api_key,
                "state": slc.fec.candidate_state,
                "cycle": slc.fec.cycle,
                "per_page": 100,
            },
        )
        candidates = [
            {
                "candidate_id": c.get("candidate_id"),
                "name": c.get("name"),
                "state": c.get("state"),
                "office": c.get("office"),
                "principal_committee_id": (c.get("principal_committees") or [{}])[0].get(
                    "committee_id"
                ),
                "principal_committee_name": (c.get("principal_committees") or [{}])[0].get("name"),
            }
            for c in cand_data.get("results", [])
        ]

        raw = {"schedule_a": schedule_a, "candidates": candidates}
        self.snapshot(settings, slc, raw)
        return raw


def _to_float(v) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None
