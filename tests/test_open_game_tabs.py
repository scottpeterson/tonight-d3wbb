import datetime
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import open_game_tabs as o

NOW = datetime.datetime(2026, 12, 12, 0, 20, tzinfo=datetime.UTC)
PRESTO = "https://gocentenary.com/sports/wbkb/2026-27/boxscores/20261211_lck6.xml"
SB = "https://stats.statbroadcast.com/broadcast/?id=686014"


def game(link, tip="2026-12-12T00:00:00Z", **kw):
    return {"link": link, "tip": tip, **kw}


def ago(minutes):
    return (NOW - datetime.timedelta(minutes=minutes)).isoformat(timespec="seconds")


def test_opens_presto_and_statbroadcast_games_under_way_with_no_score():
    games = [game(PRESTO), game(SB), game("https://www.statbroadcast.com/events/schedule.php?live=1&gid=msap"),
             game("https://example.edu/sports/womens-basketball/stats/2026-27/x/boxscore/1")]
    assert o.to_open(games, {}, {}, NOW) == [PRESTO, SB]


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
    assert o.to_open(games, {}, {"stats.statbroadcast.com/broadcast?id=686014": ago(14)}, NOW) == []


def test_reopens_a_page_whose_tab_stopped_reading():
    key = "stats.statbroadcast.com/broadcast?id=686014"
    assert o.to_open([game(SB)], {key: {"at": ago(12)}}, {key: ago(19)}, NOW) == [SB]
    assert o.to_open([game(SB)], {key: {"at": ago(3)}}, {key: ago(19)}, NOW) == []


def test_skips_games_with_a_fresh_snapshot_or_chrome_read_and_opens_stale_ones():
    key = "gocentenary.com/sports/wbkb/2026-27/boxscores/20261211_lck6.xml"
    assert o.to_open([game(PRESTO, snapshot={"at": ago(3)})], {}, {}, NOW) == []
    assert o.to_open([game(PRESTO)], {key: {"at": ago(3)}}, {}, NOW) == []
    assert o.to_open([game(PRESTO, snapshot={"at": ago(12)})], {key: {"at": ago(15)}}, {}, NOW) == [PRESTO]
