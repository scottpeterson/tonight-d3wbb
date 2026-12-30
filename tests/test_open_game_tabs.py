import datetime
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import open_game_tabs as o

NOW = datetime.datetime(2026, 12, 12, 0, 20, tzinfo=datetime.UTC)
PRESTO = "https://gocentenary.com/sports/wbkb/2026-27/boxscores/20261211_lck6.xml"
SB = "https://stats.statbroadcast.com/broadcast/?id=686014"


def game(link, tip="2026-12-12T00:00:00Z", **kw):
    return {"link": link, "tip": tip, "date": "2026-12-11", **kw}


def ago(minutes):
    return (NOW - datetime.timedelta(minutes=minutes)).isoformat(timespec="seconds")


def test_opens_presto_and_statbroadcast_games_under_way_with_no_score():
    games = [game(PRESTO), game(SB), game("https://example.edu/sports/womens-basketball/stats/2026-27/x/boxscore/1")]
    assert o.to_open(games, {}, {}, NOW) == [PRESTO, SB]


EVENTS = "https://www.statbroadcast.com/events/statbroadcast.php?gid=ccmm"


def test_opens_an_events_page_with_the_game_date_and_teams_until_the_game_page_is_known():
    g = game(EVENTS, date="2026-12-11", home="Concordia (MN)", away="Hamline")
    assert o.to_open([g], {}, {}, NOW) == [EVENTS + "#date=2026-12-11&teams=Hamline%7CConcordia+%28MN%29"]
    K = "statbroadcast.com/events/statbroadcast.php?gid=ccmm#Hamline|Concordia (MN)"
    follows = {K: {"to": SB, "date": "2026-12-11"}}
    assert o.to_open([g], {}, {}, NOW, follows=follows) == [SB]
    # A link found for another day's game is not this game's.
    follows[K]["date"] = "2026-12-07"
    assert o.to_open([g], {}, {}, NOW, follows=follows)[0].startswith(EVENTS + "#date=2026-12-11")
    # A fresh read of the game page found there means no tab.
    follows[K]["date"] = "2026-12-11"
    assert o.to_open([g], {"stats.statbroadcast.com/broadcast?id=686014": {"at": ago(2)}}, {}, NOW, follows=follows) == []


def test_opens_one_presto_page_per_run():
    other = "https://westfieldstateowls.com/sports/wbkb/2026-27/boxscores/20261212_7uus.xml"
    assert o.to_open([game(PRESTO), game(other), game(SB)], {}, {}, NOW) == [PRESTO, SB]


def test_skips_a_page_whose_tab_sent_no_box_lately():
    key = "gocentenary.com/sports/wbkb/2026-27/boxscores/20261211_lck6.xml"
    assert o.to_open([game(PRESTO)], {key: {"at": ago(40)}}, {key: ago(19)}, NOW, {key: ago(1)}) == []
    assert o.to_open([game(PRESTO)], {key: {"at": ago(40)}}, {key: ago(19)}, NOW, {key: ago(12)}) == [PRESTO]


def test_skips_games_not_under_way_final_off_or_opened_lately():
    games = [game(PRESTO, tip="2026-12-12T01:00:00Z"), game(PRESTO, tip="2026-12-11T19:00:00Z"),
             game(PRESTO, final={"home": 60, "away": 50}), game(PRESTO, off="Postponed"), game(SB)]
    # A StatBroadcast tab opened 3 minutes ago is still loading (SB_REOPEN is 4 minutes).
    assert o.to_open(games, {}, {"stats.statbroadcast.com/broadcast?id=686014": ago(3)}, NOW) == []


def test_reopens_a_page_whose_tab_stopped_reading():
    key = "stats.statbroadcast.com/broadcast?id=686014"
    assert o.to_open([game(SB)], {key: {"at": ago(12)}}, {key: ago(19)}, NOW) == [SB]
    assert o.to_open([game(SB)], {key: {"at": ago(2)}}, {key: ago(19)}, NOW) == []


def test_skips_games_with_a_fresh_snapshot_or_chrome_read_and_opens_stale_ones():
    key = "gocentenary.com/sports/wbkb/2026-27/boxscores/20261211_lck6.xml"
    assert o.to_open([game(PRESTO, snapshot={"at": ago(3)})], {}, {}, NOW) == []
    assert o.to_open([game(PRESTO)], {key: {"at": ago(3)}}, {}, NOW) == []
    assert o.to_open([game(PRESTO, snapshot={"at": ago(12)})], {key: {"at": ago(15)}}, {}, NOW) == [PRESTO]


@pytest.mark.parametrize("minutes, saved, sport, opens", [
    (241, True, None, True), (719, True, None, True), (721, True, None, False),
    (241, False, None, False), (241, False, "mbb", True), (721, False, "mbb", False)])
def test_a_game_with_a_score_gets_a_tab_until_the_night_ends(minutes, saved, sport, opens):
    # The tip is at 21:00 UTC, so the night ends 720 minutes later. d3-bball-npi chooses the men's games.
    tip = datetime.datetime(2026, 12, 11, 21, 0, tzinfo=datetime.UTC)
    now = tip + datetime.timedelta(minutes=minutes)
    snapshot = {"at": (now - datetime.timedelta(hours=1)).isoformat()} if saved else None
    g = game(SB, tip="2026-12-11T21:00:00Z", snapshot=snapshot)
    assert o.to_open([g], {}, {}, now, sport=sport) == ([SB] if opens else [])


def test_two_games_on_one_events_page_each_open_their_own_tab():
    # Rollins's page listed Emory vs DePauw and Scranton vs Bethel on 2026-12-20. The first game's page was found.
    first = game(EVENTS, date="2026-12-11", home="DePauw", away="Emory")
    second = game(EVENTS, date="2026-12-11", home="Bethel", away="Scranton")
    follows = {"statbroadcast.com/events/statbroadcast.php?gid=ccmm#Emory|DePauw": {"to": SB, "date": "2026-12-11"}}
    urls = o.to_open([first, second], {}, {}, NOW, follows=follows)
    assert urls == [SB, EVENTS + "#date=2026-12-11&teams=Scranton%7CBethel"]
    # The first game's events tab, opened a minute ago, does not stop the second game's tab.
    opened = {o.tab_key(EVENTS + "#date=2026-12-11&teams=Emory%7CDePauw"): ago(1), o.f.page_key(SB): ago(1)}
    assert o.to_open([first, second], {}, opened, NOW, follows=follows) == [urls[1]]


def test_a_statbroadcast_game_gets_a_new_tab_three_minutes_after_its_last_read():
    # Scranton vs Bethel, 2026-12-20: the tab closed at 18:37 UTC, and the card kept that read until 18:52.
    g = game(SB, date="2026-12-11", home="Bethel", away="Scranton")
    key = "stats.statbroadcast.com/broadcast?id=686014"
    assert o.to_open([g], {key: {"at": ago(2)}}, {}, NOW) == []
    assert o.to_open([g], {key: {"at": ago(4)}}, {}, NOW) == [SB]
    # The same holds for the card's snapshot, which has the read's time.
    assert o.to_open([{**g, "snapshot": {"at": ago(4)}}], {}, {}, NOW) == [SB]
    # A tab opened 3 minutes ago is still loading.
    assert o.to_open([g], {}, {key: ago(3)}, NOW) == []
    assert o.to_open([g], {}, {key: ago(5)}, NOW) == [SB]


def test_the_readme_states_the_opener_limits():
    # The README described a 10-minute limit after the StatBroadcast limit became 3 minutes (2026-12-20). A change to
    # a limit must change the README in the same commit.
    readme = (Path(__file__).resolve().parent.parent / "README.md").read_text()
    mins = lambda t: int(t.total_seconds() // 60)
    # The README states the two limits in two sentences since commit 8776895c.
    assert f"no score from the last {mins(o.FRESH)} minutes" in readme
    assert f"For a StatBroadcast game, whose tab posts each minute, the limit is {mins(o.SB_FRESH)} minutes" in readme
