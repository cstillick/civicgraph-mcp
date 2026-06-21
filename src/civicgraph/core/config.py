"""Typed configuration loaded from environment / .env.

Secrets (API keys) are read from the environment and never committed. The v1
demo runs entirely offline on committed sample data, so the keys are optional
unless you run live ingestion.
"""

from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Secrets (free keys) ---
    fec_api_key: str | None = Field(default=None, validation_alias="FEC_API_KEY")
    lda_api_key: str | None = Field(default=None, validation_alias="LDA_API_KEY")

    # --- Paths ---
    data_dir: Path = Field(default=Path("./data"), validation_alias="CIVICGRAPH_DATA_DIR")

    # --- Entity-resolution thresholds (0..1) ---
    # Auto-merge at/above HIGH; record a review candidate at/above LOW; never
    # link below LOW. Conservatism is deliberate — a wrong link in accountability
    # data is a serious failure.
    match_high: float = Field(default=0.85, validation_alias="CIVICGRAPH_MATCH_HIGH")
    match_low: float = Field(default=0.65, validation_alias="CIVICGRAPH_MATCH_LOW")

    # --- API bases ---
    fec_base: str = "https://api.open.fec.gov/v1"
    usaspending_base: str = "https://api.usaspending.gov/api/v2"
    # Senate LDA is migrating lda.senate.gov -> lda.gov; we try primary then fallback.
    lda_base: str = Field(
        default="https://lda.senate.gov/api/v1", validation_alias="CIVICGRAPH_LDA_BASE"
    )
    lda_base_fallback: str = "https://lda.gov/api/v1"

    # FEC shared key allows ~1,000 requests/hour; we cache + back off to respect it.
    fec_rate_per_hour: int = 1000

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def store_dir(self) -> Path:
        return self.data_dir / "store"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def db_path(self) -> Path:
        return self.store_dir / "civicgraph.duckdb"

    def ensure_dirs(self) -> None:
        for d in (self.raw_dir, self.store_dir, self.cache_dir):
            d.mkdir(parents=True, exist_ok=True)


def get_settings() -> Settings:
    """Construct settings from the current environment (and .env if present)."""
    return Settings()
