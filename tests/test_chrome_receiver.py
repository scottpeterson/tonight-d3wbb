"""tools/chrome_receiver.py: parsing reads from the Chrome extension and storing the newest per page."""
import json
from datetime import datetime, timedelta, timezone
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


def test_store_keeps_the_game_page_an_events_page_led_to(tmp_path):
    out = tmp_path / "chrome_reads.json"
    key = f.page_key("https://www.statbroadcast.com/events/statbroadcast.php?gid=ccmm#tonight-auto&date=2026-12-12")
    assert key == "statbroadcast.com/events/statbroadcast.php?gid=ccmm"
    r.store(key, None, out, follow={"to": "https://stats.statbroadcast.com/broadcast/?id=685260", "date": "2026-12-12", "teams": "Hamline|Concordia (MN)"})
    # A second game on the same events page keeps its own link (Rollins's page, 2026-12-20).
    r.store(key, None, out, follow={"to": "https://stats.statbroadcast.com/broadcast/?id=685261", "date": "2026-12-12", "teams": "Scranton|Bethel"})
    data = json.loads(out.read_text())
    key = f.follow_key("https://www.statbroadcast.com/events/statbroadcast.php?gid=ccmm", "Hamline", "Concordia (MN)")
    assert data["follow"][key]["to"].endswith("id=685260") and data["follow"][key]["date"] == "2026-12-12"
    assert data["follow"][f.follow_key("https://www.statbroadcast.com/events/statbroadcast.php?gid=ccmm", "Scranton", "Bethel")]["to"].endswith("id=685261")
    assert data["boxes"] == {} and key.split("#")[0] in data["seen"]
    # A later read keeps the link.
    r.store("other", None, out)
    assert key in json.loads(out.read_text())["follow"]


def test_followed_accepts_only_an_events_page_and_a_game_page():
    good = {"url": "https://www.statbroadcast.com/events/statbroadcast.php?gid=ccmm", "date": "2026-12-12",
            "follow": "https://stats.statbroadcast.com/broadcast/?id=685260"}
    assert r.GAME_PAGE.match(good["follow"]) and f.SB_EVENTS.search(good["url"]) and r.DAY.match(good["date"])
    assert not r.GAME_PAGE.match("https://evil.test/?id=1")
    assert not r.GAME_PAGE.match("https://stats.statbroadcast.com/broadcast/?id=685260&x=1")
    assert not f.SB_EVENTS.search("https://example.com/events/x.php?gid=ccmm")


def test_store_records_when_halftime_began(tmp_path):
    out = tmp_path / "chrome_reads.json"
    # Today's date: the receiver drops reads older than KEEP, so a fixed date fails 4 days later.
    day = (datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat()
    read = lambda at, status: {"at": f"{day}T23:{at}+00:00", "url": "u", "source": "presto", "box": {"complete": False, "status": status}}
    # A second-quarter read a minute before: the first halftime read's time is exact.
    r.store("k", read("40:00", "00:12 Q2"), out)
    r.store("k", read("41:00", "00:00 Q2"), out)
    box = json.loads(out.read_text())["boxes"]["k"]["box"]
    assert (box["half_at"], box["half_rough"]) == (f"{day}T23:41:00+00:00", False)
    # Later halftime reads keep that time.
    r.store("k", read("44:00", "00:00 Q2"), out)
    assert json.loads(out.read_text())["boxes"]["k"]["box"]["half_at"] == f"{day}T23:41:00+00:00"
    # The third quarter drops it.
    r.store("k", read("57:00", "09:40 Q3"), out)
    assert "half_at" not in json.loads(out.read_text())["boxes"]["k"]["box"]
    # A tab opened at halftime: the start can be minutes early, so it is rough.
    r.store("j", read("45:00", "00:00 Q2"), out)
    assert json.loads(out.read_text())["boxes"]["j"]["box"]["half_rough"] is True
