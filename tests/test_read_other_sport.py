"""tools/read_other_sport.py: the StatBroadcast scores of men's games."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import chrome_receiver
import fetch_data as f
import read_other_sport as r

LINK = "https://stats.statbroadcast.com/broadcast/?id=680455"
KEY = "stats.statbroadcast.com/broadcast?id=680455"
TIP = datetime(2026, 12, 28, 17, tzinfo=timezone.utc)
GAME = {"id": "2026-12-28-cairn-at-drexel", "date": "2026-12-28", "tip": "2026-12-28T17:00:00Z", "neutral": False, "home": "Drexel", "away": "Cairn", "link": LINK}


def score(title, minute=60, late=0, **change):
    """What a page with this title gives, read `minute` minutes after tipoff and used `late` minutes later."""
    at = TIP + timedelta(minutes=minute)
    return r.score_of(dict(GAME, **change), {"at": at.isoformat(), "box": f.statbroadcast_box(title, "")}, at + timedelta(minutes=late))


@pytest.mark.parametrize("period, status", [(1, "15:46 1st half"), (2, "15:46 2nd half"), (3, "15:46 OT"), (4, "15:46 OT2"), (5, "15:46 OT3"), (6, "15:46 OT4")])
def test_the_periods_of_a_page_are_halves_and_overtimes(period, status):
    # Cairn at Drexel, 2026-12-28
    found = score(f"CRN 24, DRX 78 - 15:46 (PRD {period})")["snapshot"]
    assert found == {"home": 78, "away": 24, "status": status, "at": "2026-12-28T18:00:00+00:00"}


@pytest.mark.parametrize("title, final", [
    ("CRN 41, DRX 110 - FINAL", [110, 41]), ("CRN 41, DRX 110 - 00:00 (PRD 2)", [110, 41]), ("CRN 80, DRX 82 - 0:00 (PRD 3)", [82, 80]),
    ("CRN 70, DRX 70 - 00:00 (PRD 2)", None), ("CRN 21, DRX 61 - 00:00 (PRD 1)", None), ("CRN 41, DRX 110 - 00:04 (PRD 2)", None)])
def test_a_mens_game_ends_at_the_horn_of_the_second_half_or_an_overtime(title, final):
    assert score(title, minute=110).get("final") == final


def test_a_read_that_is_early_or_old_gives_nothing():
    assert score("CRN 41, DRX 110 - FINAL", minute=30) is None
    assert score("CRN 2, DRX 4 - 18:00 (PRD 1)", minute=-5) is None
    assert score("CRN 24, DRX 78 - 15:46 (PRD 2)", late=16) is None


def test_the_sides_at_a_neutral_site_come_from_the_names():
    neutral = dict(neutral=True, home="Ramapo", away="Emmanuel")
    assert score("RAM 30, EMM 20 - 15:46 (PRD 2)", **neutral)["snapshot"]["home"] == 30
    assert score("EMM 20, RAM 30 - 15:46 (PRD 2)", **neutral)["snapshot"]["home"] == 30
    assert score("XQZ 30, QXJ 20 - 15:46 (PRD 2)", **neutral) is None


def test_the_script_opens_the_page_and_prints_the_score(tmp_path, monkeypatch, capsys):
    now = datetime.now(timezone.utc)
    other = dict(GAME, id="x", link="https://www.statbroadcast.com/events/central.php?tid=886")
    slate, reads, opened = tmp_path / "slate.json", tmp_path / "reads.json", []
    slate.write_text(json.dumps({"games": [dict(GAME, tip=(now - timedelta(hours=1)).isoformat()), other]}))
    monkeypatch.setattr(r.tabs, "LOGS", tmp_path)
    monkeypatch.setattr(r.tabs.subprocess, "run", lambda command, check: opened.append(command[-1]))
    monkeypatch.setattr(sys, "argv", ["x", "--sport", "mbb", "--slate", str(slate), "--reads", str(reads)])
    r.main()
    assert json.loads(capsys.readouterr().out) == {} and opened == [LINK + "#tonight-auto&sport=mbb"]
    reads.write_text(json.dumps({"boxes": {KEY: {"at": now.isoformat(), "box": f.statbroadcast_box("CRN 24, DRX 78 - 15:46 (PRD 2)", "")}}}))
    r.main()
    assert json.loads(capsys.readouterr().out)[GAME["id"]]["snapshot"]["home"] == 78 and len(opened) == 1


def test_a_womens_game_never_takes_the_read_of_another_sport(tmp_path, monkeypatch):
    out, now = tmp_path / "reads.json", datetime.now(timezone.utc)
    women = {"id": "w", "date": "2026-12-28", "tip": (now - timedelta(hours=1)).isoformat(), "home": "Oglethorpe", "away": "Trinity (TX)", "link": None}
    page = {"title": "TRIN 41, OGLE 38 - 04:12 (PRD 2)", "text": "Trinity (TX) vs. Oglethorpe"}
    counts = []
    for end in ("", "#tonight-auto&sport=mbb", ""):  # the third read has lost the end of its URL
        chrome_receiver.store(*chrome_receiver.parse({"url": LINK + end, **page}), out)
        monkeypatch.setattr(f, "_chrome_reads", json.loads(out.read_text()))
        counts.append(f.statbroadcast_read(women) is not None)
    assert counts == [True, False, False]
