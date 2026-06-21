"""Shared test fixtures.

Point the default data dir at an isolated temp directory so any code that calls
`db.connect()` with default settings writes to a throwaway store, never the repo.
"""

from __future__ import annotations

import os
import tempfile

import pytest


@pytest.fixture(scope="session", autouse=True)
def _isolated_data_dir() -> None:
    d = tempfile.mkdtemp(prefix="civicgraph-test-")
    os.environ["CIVICGRAPH_DATA_DIR"] = d
    yield
