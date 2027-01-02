"""tools/read_other_sport.py: the StatBroadcast scores of men's games."""
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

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
    ("CRN 41, DRX 110 - FINAL", [110, 41]), ("CRN 41, DRX 110 - 00:00 (PRD 2)", None)])
def test_only_the_word_final_ends_a_mens_game(title, final):
    assert score(title, minute=110).get("final") == final


def test_a_read_that_is_early_or_old_gives_nothing():
    assert score("CRN 41, DRX 110 - FINAL", minute=30) is None
    assert score("CRN 2, DRX 4 - 18:00 (PRD 1)", minute=-5) is None
    assert score("CRN 24, DRX 78 - 15:46 (PRD 2)", late=16) is None


def test_a_mens_game_has_no_live_score_until_a_team_scores():
    # A stopped clock before WPI at Trinity (TX), 2027-01-01
    assert score("CRN 0, DRX 0 - 16:41 (PRD 1)", minute=2) is None
    assert score("CRN 0, DRX 0 - 00:00 (PRD 1)", minute=9) is None
    assert score("CRN 0, DRX 3 - 18:45 (PRD 1)", minute=12)["snapshot"]["home"] == 3


def test_the_sides_at_a_neutral_site_come_from_the_names():
    neutral = dict(neutral=True, home="Ramapo", away="Emmanuel")
    assert score("RAM 30, EMM 20 - 15:46 (PRD 2)", **neutral)["snapshot"]["home"] == 30
    assert score("EMM 20, RAM 30 - 15:46 (PRD 2)", **neutral)["snapshot"]["home"] == 30
    assert score("XQZ 30, QXJ 20 - 15:46 (PRD 2)", **neutral) is None


def test_a_page_of_two_other_teams_gives_nothing():
    at = TIP + timedelta(minutes=60)
    for names, counts in (("Juniata vs. Hunter", False), ("Cairn vs. Drexel", True)):
        box = f.statbroadcast_box("AAA 50, BBB 61 - 15:46 (PRD 2)", names)
        assert (r.score_of(GAME, {"at": at.isoformat(), "box": box}, at) is not None) == counts


def test_the_script_opens_the_page_and_prints_the_score(tmp_path, monkeypatch, capsys):
    now = datetime.now(timezone.utc)
    other = dict(GAME, id="x", link="https://www.statbroadcast.com/events/central.php?tid=886")
    slate, reads, opened = tmp_path / "slate.json", tmp_path / "reads.json", []
    slate.write_text(json.dumps({"games": [dict(GAME, date=now.date().isoformat(), tip=(now - timedelta(hours=1)).isoformat()), other]}))
    monkeypatch.setattr(r.tabs, "LOGS", tmp_path)
    monkeypatch.setattr(r.tabs.subprocess, "run", lambda command, check: opened.append(command[-1]))
    monkeypatch.setattr(sys, "argv", ["x", "--sport", "mbb", "--slate", str(slate), "--reads", str(reads)])
    r.main()
    assert json.loads(capsys.readouterr().out) == {} and opened == [LINK + "#tonight-auto&sport=mbb"]
    reads.write_text(json.dumps({"boxes": {KEY: {"at": now.isoformat(), "box": f.statbroadcast_box("CRN 24, DRX 78 - 15:46 (PRD 2)", "")}}}))
    r.main()
    assert json.loads(capsys.readouterr().out)[GAME["id"]]["snapshot"]["home"] == 78 and len(opened) == 1
    # A finished page stays closed, although its last read is old.
    old = (now - timedelta(minutes=8)).isoformat()
    for title, tabs in (("CRN 41, DRX 110 - FINAL", 1), ("CRN 24, DRX 78 - 15:46 (PRD 2)", 2)):
        reads.write_text(json.dumps({"boxes": {KEY: {"at": old, "box": f.statbroadcast_box(title, "")}}}))
        (tmp_path / "opened_tabs_mbb.json").unlink()
        r.main()
        assert len(opened) == tabs
    monkeypatch.setattr(sys, "argv", [*sys.argv, "--games", "another"])
    capsys.readouterr()
    r.main()
    assert json.loads(capsys.readouterr().out) == {}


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


PRESTO = "https://blufftonbeavers.com/sports/mbkb/2026-27/boxscores/20261229_kvff.xml"
BLUFFTON = dict(GAME, id="b", home="Bluffton", away="Adrian", link=PRESTO)


def presto(status, home, away, complete=False, names=("Bluffton", "Adrian")):
    return {"status": status, "complete": complete, "sides": {"H": {"name": names[0]}, "V": {"name": names[1]}}, "score": {"H": home, "V": away}, "lines": {"H": [], "V": []}}


def presto_score(box, minute=60, game=BLUFFTON):
    at = TIP + timedelta(minutes=minute)
    return r.score_of(game, {"at": at.isoformat(), "box": box}, at)


def test_a_presto_page_gives_the_score_of_a_mens_game():
    # Adrian at Bluffton and Waynesburg at Wittenberg, 2026-12-29: the app had no score, because only StatBroadcast counted.
    assert presto_score(presto("13:10 Q1", 15, 21))["snapshot"] == {"home": 15, "away": 21, "status": "13:10 1st half", "at": "2026-12-28T18:00:00+00:00"}
    assert presto_score(presto("Final", 84, 66, complete=True), minute=120) == {"final": [84, 66]}
    # The page names the teams the other way around, and a page of two other teams gives nothing.
    assert presto_score(presto("13:10 Q1", 21, 15, names=("Adrian", "Bluffton")))["snapshot"]["home"] == 15
    assert presto_score(presto("13:10 Q1", 15, 21, names=("Hunter", "Juniata"))) is None


def test_a_presto_page_writes_its_own_overtime_and_can_have_no_clock():
    at = TIP + timedelta(minutes=100)
    found = [r.score_of(BLUFFTON, {"at": at.isoformat(), "source": "presto", "box": presto(s, 70, 68)}, at)["snapshot"]["status"] for s in ("02:10 OT", "Q2", "Halftime")]
    assert found == ["02:10 OT", "2nd half", "Halftime"]


def test_the_page_of_a_game_is_one_that_chrome_can_read():
    sidearm = {"link": "https://goyeo.com/sidearmstats/mbball/summary", "boxscore": PRESTO}
    # A school linked the page of its next game (Moravian, 2026-12-29).
    assert [r.page_of(dict(sidearm, date=d)) for d in ("2026-12-29", "2026-12-30")] == [PRESTO, None]
    assert r.page_of(r.with_links({"link": "https://statb.us/b/686646"}, {})) == "https://stats.statbroadcast.com/broadcast/?id=686646"
    assert r.page_of({"link": "https://goyeo.com/sidearmstats/mbball/summary"}) is None


def test_the_interest_score_of_a_mens_game_sets_the_reload_of_its_tab(tmp_path, monkeypatch):
    card = {"games": [{"id": "b", "interest": {"rating": 3}, "live": {"interest": {"rating": 51.2}}}, {"id": "c", "interest": {"rating": 14.9}}, {"id": "d", "interest": {"rating": 15}}]}
    games = [dict(BLUFFTON, id=i, link=PRESTO.replace("kvff", i)) for i in "bcde"]
    tiers = r.tiers_of(games, card)
    assert list(tiers.values()) == ["hot", "cold", "warm"]
    (tmp_path / "tiers_mbb.json").write_text(json.dumps(tiers))
    monkeypatch.setattr(chrome_receiver, "OUT", tmp_path / "chrome_reads.json")
    monkeypatch.setattr(chrome_receiver, "LIVE", tmp_path)
    found = [chrome_receiver.tab_tier(g["link"] + "#tonight-auto&sport=mbb") for g in games]
    assert found == ["hot", "cold", "warm", "warm"]


EVENTS = "https://www.statbroadcast.com/events/schedule.php?live=1&gid=msap"
BROADCAST = "https://stats.statbroadcast.com/broadcast/?id=691457"


def test_an_events_page_leads_a_mens_game_to_its_own_page(tmp_path, monkeypatch, capsys):
    tip, out, opened = datetime.now(timezone.utc) - timedelta(hours=1), tmp_path / "chrome_reads.json", []
    # A game gets no tab after 09:00 UTC of the next day, so the date is the one of the tipoff.
    day = tip.date().isoformat()
    game = dict(GAME, id="m", date=day, home="MUW", away="Belhaven", link=EVENTS, tip=tip.isoformat())
    slate = tmp_path / "slate.json"
    slate.write_text(json.dumps({"games": [game]}))
    monkeypatch.setattr(r.tabs, "LOGS", tmp_path)
    monkeypatch.setattr(r.tabs.subprocess, "run", lambda command, check: opened.append(command[-1]))
    monkeypatch.setattr(sys, "argv", ["x", "--sport", "mbb", "--slate", str(slate), "--reads", str(out)])
    chrome_receiver.store("other page", None, out)  # version 1.3 of the extension names no version, and finds no men's row
    r.main()
    assert opened == []
    chrome_receiver.store("other page", None, out, version="1.4")
    r.main()
    assert opened == [EVENTS + f"#tonight-auto&sport=mbb&date={day}&teams=Belhaven%7CMUW"]
    # The women's game of the same two schools has its own record.
    chrome_receiver.store(f.page_key(EVENTS), None, out, follow={"to": LINK, "date": day, "teams": "Belhaven|MUW"})
    answers = []
    monkeypatch.setattr(chrome_receiver, "store", lambda key, entry, path=out, follow=None, version=None, store=chrome_receiver.store: store(key, entry, path, follow, version))
    receiver = SimpleNamespace(answer=lambda status, body: answers.append(status))
    read = {"url": opened[0], "follow": BROADCAST, "date": day, "sport": "mbb", "version": "1.4"}
    chrome_receiver.Handler.followed(receiver, read)
    assert answers == [200]
    r.main()
    assert opened[1:] == [BROADCAST + "#tonight-auto&sport=mbb"]
    monkeypatch.setattr(f, "_chrome_reads", json.loads(out.read_text()))
    assert f.sb_followed(EVENTS, day, "Belhaven", "MUW") == LINK
    # StatBroadcast can drop the tag on the way to the game page. The read is then still of the men's game.
    chrome_receiver.store(*chrome_receiver.parse({"url": BROADCAST, "title": "BEL 25, MUW 10 - 04:12 (PRD 2)", "text": "Belhaven vs. MUW"}))
    chrome_receiver.store(*chrome_receiver.parse({"url": LINK, "title": "BEL 41, MUW 38 - 04:12 (PRD 2)", "text": "Belhaven vs. MUW"}))
    boxes = json.loads(out.read_text())["boxes"]
    assert [boxes[f.page_key(u)].get("sport") for u in (BROADCAST, LINK)] == ["mbb", None]


def test_a_short_link_gives_its_address_and_stops_after_three_faults(tmp_path, monkeypatch, capsys):
    feed, short, broken = "https://stevensducks.com/sidearmstats/mbball/summary", "https://www.ecgulls.com/links/v39z5x", "https://bit.ly/x"
    asked = []

    def target(link, timeout):
        asked.append(link)
        if link == broken:
            raise OSError("no answer")
        return feed

    monkeypatch.setattr(r.f, "short_target", target)
    monkeypatch.setattr(r.tabs, "LOGS", tmp_path)
    slate = tmp_path / "slate.json"
    slate.write_text(json.dumps({"games": [dict(GAME, id="s", link=short), dict(GAME, id="b", link=broken)]}))
    monkeypatch.setattr(sys, "argv", ["x", "--sport", "mbb", "--slate", str(slate), "--reads", str(tmp_path / "none.json")])
    for _ in range(5):
        r.main()
        assert json.loads(capsys.readouterr().out) == {"s": {"link": feed}}
    assert (asked.count(short), asked.count(broken)) == (1, 3)


def test_slow_short_links_wait_for_the_next_run(monkeypatch):
    # The caller stops the script after 60 seconds, and no men's game then has a score.
    games, known, times = [dict(GAME, link=f"https://bit.ly/{i}") for i in "abc"], {}, iter([0, 0, 14, 44, 100, 100])
    monkeypatch.setattr(r.f, "short_target", lambda link, timeout: "https://x.com/" + link[-1])
    r.resolve(games, known, lambda: next(times))
    assert [k[-1] for k, v in known.items() if v["to"]] == ["a", "b"]
    r.resolve(games, known, lambda: next(times))
    assert [v["to"][-1] for v in known.values()] == ["a", "b", "c"]


TOURNAMENT = ["Dec 29 Belhaven vs. MUW\nWomen's Basketball", "Dec 29 Belhaven vs. MUW\nMen's Basketball", "Dec 29 Schreiner vs. Millsaps\nMen's Basketball"]
CALENDAR = ["12-29-26\tBelhaven 25, MUW 10 (PRD 1 10:45)\tWBB\nSTATS", "12-29-26\tBelhaven 25, MUW 10 (PRD 1 10:45)\tMBB\nSTATS", "12-30-26\tBelhaven vs. MUW\tMBB"]


@pytest.mark.parametrize("texts", [TOURNAMENT, CALENDAR])
@pytest.mark.parametrize("tag, found", [("&sport=mbb", "2"), ("", "1"), ("&sport=wvb", None)])
def test_the_extension_finds_the_row_of_the_sport_of_the_tab(tag, found, texts):
    script = (Path(r.__file__).parent / "chrome_reader" / "content.js").read_text()
    url = EVENTS + "#tonight-auto" + tag + "&date=2026-12-29&teams=Belhaven%7CMUW"
    # The row of another day is first in the same group, and the climb from its link must not reach the row of the game.
    texts = ["Dec 28 Belhaven vs. MUW\nWomen's Basketball", "Dec 28 Belhaven vs. MUW\nMen's Basketball", *texts]
    rows = [[str(n), text] for n, text in enumerate(texts, -1)]
    page = f"""
const sent = [], at = new URL({json.dumps(url)});
globalThis.location = {{hostname: at.hostname, pathname: at.pathname, hash: at.hash, href: at.href}};
globalThis.document = {{querySelectorAll: () => {json.dumps(rows)}.map(([id, text]) => ({{href: 'https://stats.statbroadcast.com/broadcast/?id=' + id, innerText: 'Live', parentElement: {{innerText: text, parentElement: {{innerText: {json.dumps(chr(10).join(texts))}, parentElement: null}}}}}}))}};
globalThis.chrome = {{runtime: {{getManifest: () => ({{version: "1.4"}}), sendMessage: (m, then) => {{ sent.push(m); if (then) then({{ok: true}}); }}}}}};
globalThis.setTimeout = () => 0;
"""
    end = "\nfollow(0); process.stdout.write(JSON.stringify({sent, href: location.href}));"
    result = json.loads(subprocess.run(["node", "-"], input=page + script + end, capture_output=True, text=True, check=True).stdout.split("\n")[-1])
    if found is None:
        assert result["sent"] == [{"close": True, "auto": True}]
        return
    assert result["sent"][0]["follow"].endswith("?id=" + found) and result["sent"][0].get("sport") == ("mbb" if tag else None)
    assert result["href"] == f"https://stats.statbroadcast.com/broadcast/?id={found}#tonight-auto{tag}"


def test_the_presto_tabs_of_all_sports_share_six_requests_a_minute(tmp_path, monkeypatch):
    # 2027-01-16 has 24 men's and 22 women's games at schools with a Presto site.
    monkeypatch.setattr(chrome_receiver, "OUT", tmp_path / "chrome_reads.json")
    monkeypatch.setattr(chrome_receiver, "LIVE", tmp_path)
    monkeypatch.setattr(chrome_receiver, "_tabs", {})
    women, men = ([PRESTO.replace("mbkb", folder).replace("kvff", f"g{i}") for i in range(12)] for folder in ("wbkb", "mbkb"))
    (tmp_path / "tiers_mbb.json").write_text(json.dumps({f.page_key(men[0]): "hot"}))
    now = datetime(2027, 1, 16, 20, tzinfo=timezone.utc)
    ask = lambda url, minute=0, complete=False, box=True: chrome_receiver.reload_ms(url, complete, now + timedelta(minutes=minute), box)
    # 12 warm tabs and one hot tab need 4.67 requests a minute.
    assert [ask(u) for u in women] == [180_000] * 12 and ask(men[0]) == 90_000
    # With 11 more warm tabs, they need 8.33, so each wait is 1.39 times as long.
    last = [ask(u) for u in men[1:]][-1]
    assert (last, ask(men[0])) == (250_000, 125_000)
    # A finished game and a closed tab free their part.
    for u in men[1:]:
        ask(u, complete=True)
    assert ask(men[0]) == 90_000 and len(chrome_receiver._tabs) == 13
    assert ask(men[0], minute=4) == 90_000 and len(chrome_receiver._tabs) == 1
    assert ask(LINK) == 180_000 and len(chrome_receiver._tabs) == 1
    # A page with no box also reloads, so it counts. A hot game with no box waits as long as before.
    assert ask(men[0], minute=4, box=False) == 180_000 and len(chrome_receiver._tabs) == 1
