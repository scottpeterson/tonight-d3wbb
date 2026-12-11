import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def no_chrome_reads(monkeypatch):
    """Tests start with no reads from Scott's Chrome, whatever data/chrome_reads.json holds on this machine."""
    import fetch_data
    monkeypatch.setattr(fetch_data, "_chrome_reads", {})
