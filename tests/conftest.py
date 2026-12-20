import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def no_chrome_reads(monkeypatch):
    """Tests start with no reads from Scott's Chrome, whatever data/chrome_reads.json holds on this machine."""
    import fetch_data
    monkeypatch.setattr(fetch_data, "_chrome_reads", {})


@pytest.fixture(autouse=True)
def no_real_data_writes(monkeypatch, tmp_path_factory):
    """Tests write saved plays to a temporary folder. record_finals() calls record_plays(), and a test that pointed
    only SLATES at tmp_path wrote data/plays/2025-11-07.json into the repository (2026-12-20)."""
    import fetch_data
    monkeypatch.setattr(fetch_data, "PLAYS", tmp_path_factory.mktemp("plays"))
