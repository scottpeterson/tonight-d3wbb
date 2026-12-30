"""tools/check_live.py, with literal card files in temporary folders."""
import importlib.util
import json
import os
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "check_live.py"
spec = importlib.util.spec_from_file_location("check_live", SCRIPT)
check_live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_live)

DAY, TIP = "2026-12-29", "2026-12-29T19:00:00Z"
NOW = datetime(2026, 12, 29, 19, 30, tzinfo=timezone.utc)
LINK = "https://sidearmstats.com/bluffton/mbball/"


def program(path, text):
    path.write_text("#!/bin/bash\n" + text + "\n")
    path.chmod(0o755)
    return str(path)


@pytest.fixture(autouse=True)
def notes(tmp_path, monkeypatch):
    """Each notification goes to a file, with a line `--` after it. The function returns the texts."""
    path = tmp_path / "notes"
    monkeypatch.setenv("LIVE_CHECK_NOTIFY", program(tmp_path / "notify", f'printf \'%s\\n--\\n\' "$1" >> "{path}"'))
    return lambda: path.read_text().split("\n--\n")[:-1] if path.exists() else []


def game(away="Adrian", home="Bluffton", **fields):
    return {"id": f"{away}-{home}", "tip": TIP, "status": "scheduled", "off": None, "final": None, "stats": LINK,
            "away": {"name": away}, "home": {"name": home}, **fields}


def write(tmp_path, live, card=None, sport="men's", day=DAY):
    men = tmp_path / "projects" / "d3-bball-npi" / "live-card" / "mbb"
    paths = {"men's": (men / "live", men / "card"),
             "women's": (tmp_path / "live-card" / "card", tmp_path / "projects" / "tonight-d3wbb-runner" / "docs" / "card")}[sport]
    for folder, games in zip(paths, (live, live if card is None else card)):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{day}.json").write_text(json.dumps({"date": day, "games": games}))


def run(tmp_path, now=NOW):
    check_live.main(now=now, root=tmp_path, home=tmp_path)


def logged(tmp_path):
    """The lines of the log, without their times."""
    path = tmp_path / "logs" / "check_live.log"
    return [line[20:] for line in path.read_text().splitlines()] if path.exists() else []


def found(live, card=None, now=NOW):
    return list(check_live.problems("men's", {"games": [live]}, {"games": [card or live]}, now))


@pytest.mark.parametrize("value", [None, "", [], {}])
def test_a_value_of_the_card_that_the_live_file_lost(value):
    card = game(statsLabel="stats on Presto")
    assert found(dict(card, statsLabel=value), card, datetime(2026, 12, 29, 18, 0, tzinfo=timezone.utc)) == [
        ("lost", "Adrian at Bluffton (men's): statsLabel is missing")]


def test_false_and_zero_are_values_and_an_empty_card_field_is_not_lost():
    card = game(neutral=False, leverage=0, watch=None, ripple=[])
    assert found(card, card, datetime(2026, 12, 29, 18, 0, tzinfo=timezone.utc)) == []


def test_a_live_game_has_no_label_and_keeps_its_link():
    card = game(statsLabel="stats on Presto")
    live = dict(card, status="live", statsLabel=None, stats=None)
    assert found(live, card) == [("lost", "Adrian at Bluffton (men's): stats is missing")]


@pytest.mark.parametrize("live, card", [
    (game(status="final", stats=None, final=[60, 50]), game()),
    # The final reached the card some minutes before the live file.
    (game(stats=None), game(final=[60, 50]))], ids=["final in the live file", "final in the card"])
def test_a_game_with_a_final_gives_no_report(live, card):
    assert found(live, card) == []


@pytest.mark.parametrize("now, late", [
    ((19, 19, 59), False), ((19, 20, 0), True), ((23, 0, 0), True), ((23, 0, 1), False), ((18, 0, 0), False)],
    ids=["before 20 minutes", "20 minutes", "4 hours", "after 4 hours", "future"])
def test_a_game_is_late_from_20_minutes_to_4_hours_after_tipoff(now, late):
    result = found(game(), now=datetime(2026, 12, 29, *now, tzinfo=timezone.utc))
    assert result == ([("late", "Adrian at Bluffton (men's): no score")] if late else [])


@pytest.mark.parametrize("fields", [{"off": "Postponed"}, {"status": "live"}, {"tip": None}], ids=["postponed", "live", "no time"])
def test_a_game_that_is_not_late(fields):
    assert found(game(**fields)) == []


@pytest.mark.parametrize("sport", ["men's", "women's"])
@pytest.mark.parametrize("minutes, over, final, stopped", [
    (44, False, None, False), (45, False, None, True), (113, False, None, True), (113, True, None, False), (113, False, [71, 70], False)],
    ids=["44 minutes", "45 minutes", "113 minutes", "final pending", "final in the card"])
def test_a_live_score_that_stopped(tmp_path, notes, sport, minutes, over, final, stopped):
    # Ramapo at Worcester St. (men's), 2026-12-29: the last score came at 7:57 PM ET.
    now = datetime(2026, 12, 30, 2, 50, tzinfo=timezone.utc)
    updated = (now - timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    live = game("Ramapo", "Worcester St.", tip="2026-12-29T21:00:00Z", status="live", live={"score": [39, 36], "period": "Halftime", "over": over, "updated": updated})
    write(tmp_path, [live], [game("Ramapo", "Worcester St.", final=final)], sport=sport)
    run(tmp_path, now)
    assert notes() == ([f"Ramapo at Worcester St. ({sport}): no new score for 45 minutes"] if stopped else [])


def test_a_late_game_gives_one_notification_and_one_report_a_night(tmp_path, notes):
    write(tmp_path, [game()])
    run(tmp_path)
    run(tmp_path, datetime(2026, 12, 29, 19, 35, tzinfo=timezone.utc))
    assert notes() == ["Adrian at Bluffton (men's): no score"]
    assert (tmp_path / "logs" / "check_live.log").read_text() == "2026-12-29 19:30:00 late: Adrian at Bluffton (men's): no score\n"
    assert json.loads((tmp_path / "logs" / "check_live.json").read_text()) == {"date": "2026-12-29", "texts": ["Adrian at Bluffton (men's): no score"]}
    # The next night reports the same text again.
    write(tmp_path, [game(tip="2026-12-30T19:00:00Z")], day="2026-12-30")
    run(tmp_path, datetime(2026, 12, 30, 19, 30, tzinfo=timezone.utc))
    assert notes() == ["Adrian at Bluffton (men's): no score"] * 2


def test_a_late_game_with_no_link_gives_a_line_and_no_notification(tmp_path, notes):
    write(tmp_path, [game("SUNY Geneseo", "TCNJ", stats=None)], sport="women's")
    run(tmp_path)
    assert notes() == [] and logged(tmp_path) == ["late, no link: SUNY Geneseo at TCNJ (women's): no score"]


def test_the_two_sports_give_one_notification(tmp_path, notes):
    write(tmp_path, [game("Ithaca", "Immaculata")], sport="women's")
    write(tmp_path, [game(tip="2026-12-29T23:00:00Z", statsLabel=None)], [game(statsLabel="stats on Presto")])
    run(tmp_path)
    assert notes() == ["Ithaca at Immaculata (women's): no score\nAdrian at Bluffton (men's): statsLabel is missing"]


@pytest.mark.parametrize("count, more", [(3, []), (5, ["and 2 more. See LOG."])])
def test_a_notification_has_3_texts_at_most(tmp_path, notes, count, more):
    write(tmp_path, [game(f"Team {i}") for i in range(1, count + 1)])
    run(tmp_path)
    expected = [f"Team {i} at Bluffton (men's): no score" for i in (1, 2, 3)]
    assert notes()[0].split("\n") == expected + [line.replace("LOG", str(tmp_path / "logs" / "check_live.log")) for line in more]
    assert len(logged(tmp_path)) == count


def test_a_name_with_a_quotation_mark(tmp_path, notes):
    write(tmp_path, [game('The "A" Team')])
    run(tmp_path)
    assert notes() == ['The "A" Team at Bluffton (men\'s): no score']


def test_the_text_is_an_argument_of_osascript(tmp_path, monkeypatch):
    calls = []
    monkeypatch.delenv("LIVE_CHECK_NOTIFY")
    monkeypatch.setattr(check_live.subprocess, "run", lambda arguments, **options: calls.append(arguments))
    write(tmp_path, [game('The "A" Team')])
    run(tmp_path)
    assert calls == [["/usr/bin/osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Live scores"',
                      "-e", "end run", 'The "A" Team at Bluffton (men\'s): no score']]


@pytest.mark.parametrize("missing", ["live", "card"])
def test_a_sport_with_a_missing_file_is_skipped(tmp_path, notes, missing):
    write(tmp_path, [game()])
    write(tmp_path, [game("Ithaca", "Immaculata")], sport="women's")
    (tmp_path / "projects" / "d3-bball-npi" / "live-card" / "mbb" / missing / f"{DAY}.json").unlink()
    run(tmp_path)
    assert notes() == ["Ithaca at Immaculata (women's): no score"]


def test_the_night_ends_at_four_in_the_morning(tmp_path, notes):
    write(tmp_path, [game(tip="2026-12-30T05:00:00Z")])
    run(tmp_path, datetime(2026, 12, 30, 8, 59, tzinfo=timezone.utc))
    assert notes() == ["Adrian at Bluffton (men's): no score"]


@pytest.mark.skipif(os.uname().sysname != "Darwin", reason="/usr/bin/python3 of the Mac runs the script")
def test_the_script_runs_with_the_python_of_the_mac(tmp_path, notes):
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "check_live.py").write_text(SCRIPT.read_text())
    # The script reads the night of the real clock, which has the UTC date of today or of yesterday.
    today = datetime.now(timezone.utc).date().toordinal()
    for day in (today - 1, today):
        updated = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S.905Z")
        write(tmp_path, [game(stats=None, tip=None, status="live", live={"over": False, "updated": updated})], [game(tip=None)],
              day=str(datetime.fromordinal(day).date()))
    subprocess.run(["/usr/bin/python3", tmp_path / "tools" / "check_live.py"], env=dict(os.environ, HOME=str(tmp_path), PYTHONDONTWRITEBYTECODE="1"),
                   check=True, timeout=20)
    assert notes() == ["Adrian at Bluffton (men's): stats is missing\nAdrian at Bluffton (men's): no new score for 45 minutes"]
