"""tools/chrome_receiver.py: parsing reads from the Chrome extension and storing the newest per page."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import chrome_receiver as r  # noqa: E402
import fetch_data as f  # noqa: E402

FIX = Path(__file__).parent / "fixtures"


def test_parse_reads_statbroadcast_and_presto_tabs():
    key, entry = r.parse({"url": "https://stats.statbroadcast.com/broadcast/?id=695450", "title": "OGLE 41, TRIN 38 - 2nd 4:12",
                          "text": "Oglethorpe vs. Trinity Univ."})
    assert key == "stats.statbroadcast.com/broadcast?id=695450" and entry["source"] == "statbroadcast"
    assert entry["box"]["score"] == {"V": 41, "H": 38}
    assert r.parse({"url": "https://stats.statbroadcast.com/broadcast/?id=695450", "title": "Oglethorpe vs. Trinity Univ."}) is None
    assert r.parse({"url": "https://example.com/news", "title": "x"}) is None


def test_store_keeps_the_newest_read_and_drops_old_ones(tmp_path):
    out = tmp_path / "chrome_reads.json"
    old = {"at": "2020-01-01T00:00:00+00:00", "url": "u", "source": "presto", "box": {}}
    out.write_text(json.dumps({"boxes": {"old": old}}))
    entry = {"at": f.now().isoformat(timespec="seconds"), "url": "u2", "source": "presto", "box": {"complete": False}}
    r.store("new", entry, out)
    data = json.loads(out.read_text())
    assert data["boxes"] == {"new": entry} and list(data["seen"]) == ["new"]


def test_store_records_a_post_with_no_box_as_seen_only(tmp_path):
    out = tmp_path / "chrome_reads.json"
    r.store("blocked", None, out)
    data = json.loads(out.read_text())
    assert data["boxes"] == {} and list(data["seen"]) == ["blocked"]
