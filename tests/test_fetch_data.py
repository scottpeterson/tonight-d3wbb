"""Parsers in fetch_data.py, run against saved pages and feeds in tests/fixtures/."""
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

import fetch_data as f

FIX = Path(__file__).parent / "fixtures"


def rows_from(monkeypatch, reader, fixture, url, tz):
    page = (FIX / fixture).read_text()
    monkeypatch.setattr(f, "get", lambda *a, **k: page)
    return reader(url, tz)


# ---------------------------------------------------------------- times and dates

@pytest.mark.parametrize("label,expected", [
    ("7 PM", (19, 0, "America/Chicago", False)),
    ("7:30 PM EST", (19, 30, "America/New_York", True)),
    ("6:00 P.M.", (18, 0, "America/Chicago", False)),
    ("12 PM (PT)", (12, 0, "America/Los_Angeles", True)),
    ("12:15 AM", (0, 15, "America/Chicago", False)),
    ("5:00 PM Central", (17, 0, "America/Chicago", True)),
    ("7 PM Eastern", (19, 0, "America/New_York", True)),
    ("5 p.m.", (17, 0, "America/Chicago", False)),
    # "AT" before the opponent is not a zone (Concordia (WI) at Messiah in San Juan, 2026-12-19).
    ("2:30 PM AT", (14, 30, "America/Chicago", False)),
    ("TBA", None),
    # Maryville's page (Trinity (TX) at Maryville, 2026-12-20).
    ("Noon", (12, 0, "America/Chicago", False)),
    ("Midnight", (0, 0, "America/Chicago", False)),
])
def test_parse_time(label, expected):
    assert f.parse_time(label, "America/Chicago") == expected


def test_parse_month_day_puts_spring_in_the_next_year():
    assert f.parse_month_day("Nov 14 (Sat)") == date(2026, 11, 14)
    assert f.parse_month_day("Jan. 3") == date(2027, 1, 3)
    assert f.parse_month_day("TBA") is None


def test_season_url_points_presto_paths_at_this_season():
    assert f.season_url("https://athletics.carlow.edu/sports/wbkb/2025-26/schedule") == \
        "https://athletics.carlow.edu/sports/wbkb/2026-27/schedule"


# ---------------------------------------------------------------- schedule pages

def test_sidearm_list_page(monkeypatch):
    rows = rows_from(monkeypatch, f.sidearm_rows, "sidearm_hope.html",
                     "https://athletics.hope.edu/sports/womens-basketball/schedule", "America/New_York")
    assert len(rows) == 25
    first = rows[0]
    assert first["day"] == date(2026, 11, 6)
    assert first["home"] and not first["neutral"]
    # The time is in its own HTML element after a "/" element, outside the
    # date element.
    assert first["time"] == (17, 30, "America/New_York", False)
    assert first["opponent"] == "University of Wisconsin-Platteville"
    assert first["links"]["live_stats"] == "https://athletics.hope.edu/sidearmstats/wbball/summary"
    assert first["links"]["video"] == "https://youtube.com/hopeathletics"
    neutral = [r for r in rows if r["neutral"]]
    assert [(r["day"], r["opponent"], r["home"]) for r in neutral] == [(date(2026, 12, 29), "Manchester University", False)]


def test_sidearm_table_page_falls_back_to_the_table_reader(monkeypatch):
    rows = rows_from(monkeypatch, f.sidearm_rows, "sidearm_table_brandywine.html",
                     "https://gounitedeast.com/schedule.aspx?schedule=3832", "America/New_York")
    assert len(rows) == 26
    away, home = rows[0], rows[2]
    assert (away["day"], away["opponent"], away["home"], away["time"]) == \
        (date(2026, 11, 11), "Neumann University", False, (18, 0, "America/New_York", False))
    assert (home["day"], home["opponent"], home["home"], home["time"]) == \
        (date(2026, 11, 16), "Cairn University", True, (19, 0, "America/New_York", False))
    assert not any(r["neutral"] or r["exhibition"] for r in rows)


def test_sidearm_component_page_reads_the_json_and_the_text_schedule(monkeypatch):
    # rhodeslynx.com, 2026-11-14: the page embeds its games as JSON and draws them in the browser. The list reader
    # found nothing, so Rhodes's result and box score link for Babson at Dallas never reached the finals pass.
    page, txt = (FIX / "sidearm_component_rhodes.html").read_text(), (FIX / "sidearm_txt_rhodes.txt").read_text()
    asked = []
    def get(url, *a, **k):
        asked.append(url)
        return txt if "schedule_txt" in url else page
    monkeypatch.setattr(f, "get", get)
    rows = f.sidearm_rows("https://rhodeslynx.com/sports/womens-basketball/schedule", "America/Chicago")
    assert asked == ["https://rhodeslynx.com/sports/womens-basketball/schedule", "https://rhodeslynx.com/services/schedule_txt.ashx?schedule=507"]
    assert len(rows) == 26 and [r["day"] for r in rows] == sorted(r["day"] for r in rows)
    babson = f.find_row(rows, date(2026, 11, 14), "Babson")
    assert (babson["opponent"], babson["home"], babson["neutral"], babson["time"], babson["result"]) == \
        ("Babson College", False, True, (13, 0, "America/Chicago", False), "L, 52-83")
    assert babson["links"] == {"live_stats": "https://udallasathletics.com/sidearmstats/wbball/summary", "video": "https://flosports.link/4BkatMw",
                               "boxscore": "https://rhodeslynx.com/boxscore.aspx?id=10654"}
    assert f.result_score(babson, False) == (83, 52)
    # The JSON stops at the season's first games. The rest come from the text schedule, without links.
    lyon = f.find_row(rows, date(2027, 2, 10), "Lyon")
    assert (lyon["opponent"], lyon["home"], lyon["neutral"], lyon["time"], lyon["links"]) == ("Lyon College", True, False, (18, 0, "America/Chicago", False), {})
    saa = f.find_row(rows, date(2027, 2, 25), "SAA")
    assert saa["neutral"] and saa["time"] is None
    # A postponed game's result comes from the text.
    assert f.find_row(rows, date(2026, 11, 7), "Hendrix")["result"] == "Postponed"
    # The text alone, without the JSON, gives nothing. The JSON identifies the layout.
    assert f.sidearm_component_rows("<html></html>", "https://rhodeslynx.com/x", "America/Chicago") == []


def test_sidearm_table_reader_handles_neutral_and_results():
    page = ('<table class="sidearm-table sidearm-schedule-table"><tr><th>Date</th></tr>'
            '<tr><td>1/2/2027</td><td>vs. Wilson College</td><td>W, 70-61</td></tr>'
            '<tr><td>TBA</td><td>at Nowhere</td><td></td></tr></table>')
    rows = f.sidearm_table_rows(page, "https://x.example/schedule.aspx", "America/New_York")
    assert len(rows) == 1
    r = rows[0]
    assert (r["day"], r["opponent"], r["home"], r["neutral"], r["result"]) == \
        (date(2027, 1, 2), "Wilson College", False, True, "W, 70-61")


def test_presto_page(monkeypatch):
    # The fixture is a 2025-26 page. The reader dates it in the 2026-27 season, which is fine for
    # the structure.
    rows = rows_from(monkeypatch, f.presto_rows, "presto_willamette_2025.html",
                     "https://www.wubearcats.com/sports/wbkb/2025-26/schedule", "America/Los_Angeles")
    assert len(rows) == 27
    assert all(r["time"] for r in rows)
    exhibitions = [r["opponent"] for r in rows if r["exhibition"]]
    assert exhibitions == ["Portland", "Portland St."]
    home = next(r for r in rows if r["opponent"] == "Warner Pacific")
    assert home["home"] and home["time"] == (19, 30, "America/Los_Angeles")
    assert home["links"]["live_stats"] == "https://prestolivestats.com/tgs3oan3uncvzvyq/0l0bfk44c4a4jpst"
    assert home["links"]["video"] == "https://www.wubearcats.com/links/raf9dn"
    assert f.result_score(home, True) == (64, 48)


def test_presto_row_with_a_numeric_date_and_no_links(monkeypatch):
    # Regis's page, 2027-01-01: the month heading and the first number of the date made January 23 into January 1.
    page = """<div class="month-title">January 2027</div>
      <div class="event-row away"><span class="team-name">Colby-Sawyer</span>
      <div class="date">01/23/2027</div> 1:00 PM EST
      <a aria-label="Event details for Women's Basketball at Colby-Sawyer on 01/23/2027">Details</a></div>"""
    monkeypatch.setattr(f, "get", lambda url: page)
    (row,) = f.presto_rows("https://www.goregispride.com/sports/wbkb/2026-27/schedule", "America/New_York")
    assert (row["day"], row["opponent"], row["time"][:2]) == (date(2027, 1, 23), "Colby-Sawyer", (13, 0))


def test_find_row_prefers_the_named_opponent_on_a_two_game_day():
    day = date(2026, 11, 14)
    rows = [f.row(day, (13, 0, "America/New_York"), True, False, "Smith College", {}, "", ""),
            f.row(day, (15, 0, "America/New_York"), True, False, "Mount Holyoke College", {}, "", ""),
            f.row(day, (11, 0, "America/New_York"), True, False, "Exhibition: Alumni", {}, "", "")]
    assert f.find_row(rows, day, "Mt. Holyoke")["opponent"] == "Mount Holyoke College"
    assert f.find_row(rows, day, "Alumni", exhibition=True)["opponent"] == "Exhibition: Alumni"
    assert f.find_row(rows, date(2026, 11, 15), "Smith") is None


def test_live_feed_maps_links_to_feeds(monkeypatch):
    f._feed_cache.clear()
    assert f.live_feed("https://sidearmstats.com/nyu/wbball/") == \
        {"type": "sidearm", "url": "https://sidearmstats.com/nyu/wbball/game.json"}
    assert f.live_feed("https://prestolivestats.com/tgs3oan3uncvzvyq/0l0bfk44c4a4jpst") == \
        {"type": "presto", "url": "https://data.prestolivestats.com/xml/tgs3oan3uncvzvyq/events/0l0bfk44c4a4jpst.xml"}
    monkeypatch.setattr(f, "get", lambda *a, **k: 'var client_shortname = "hopeathletics";')
    assert f.live_feed("https://athletics.hope.edu/sidearmstats/wbball/summary") == \
        {"type": "sidearm", "url": "https://sidearmstats.com/hopeathletics/wbball/game.json"}
    assert f.live_feed("https://www.statbroadcast.com/events/statmonitr.php?gid=x") is None


def test_live_feed_reads_a_hosts_client_once(monkeypatch):
    f._feed_cache.clear()
    f._client_cache.clear()
    calls = []

    def get(url, as_json=False, timeout=30):
        calls.append(url)
        return 'var client_shortname = "hopecollege";'

    monkeypatch.setattr(f, "get", get)
    assert f.live_feed("https://athletics.hope.edu/sidearmstats/wbball/summary")["url"] == "https://sidearmstats.com/hopecollege/wbball/game.json"
    assert f.live_feed("https://athletics.hope.edu/sidearmstats/wbball2/summary")["url"] == "https://sidearmstats.com/hopecollege/wbball2/game.json"
    assert calls == ["https://athletics.hope.edu/sidearmstats/wbball/summary"]


def test_sibling_feeds_name_the_hosts_other_courts():
    one = {"type": "sidearm", "url": "https://sidearmstats.com/hopecollege/wbball/game.json"}
    two = {"type": "sidearm", "url": "https://sidearmstats.com/hopecollege/wbball2/game.json"}
    assert [x["url"] for x in f.sibling_feeds(one)] == \
        ["https://sidearmstats.com/hopecollege/wbball2/game.json", "https://sidearmstats.com/hopecollege/wbball3/game.json"]
    assert [x["url"] for x in f.sibling_feeds(two)] == \
        ["https://sidearmstats.com/hopecollege/wbball/game.json", "https://sidearmstats.com/hopecollege/wbball3/game.json"]
    assert f.sibling_feeds({"type": "presto", "url": "https://data.prestolivestats.com/xml/a/events/b.xml"}) == []
    assert f.sibling_feeds(None) == []
    assert f.sibling_link("https://athletics.hope.edu/sidearmstats/wbball/summary", two) == "https://athletics.hope.edu/sidearmstats/wbball2/summary"
    assert f.sibling_link("https://www.youtube.com/hopeathletics", two) == "https://www.youtube.com/hopeathletics"
    assert f.sibling_link(None, two) is None


def test_read_final_adopts_the_hosts_other_feed(monkeypatch):
    # Hope's Michele Schoon Tournament, 2026-11-07. The slate named wbball, where Hope's own game was unstarted.
    # The game ran on wbball2. The pass adopts wbball2 and reads the final there.
    full = json.loads((FIX / "sidearm_full_nyu.json").read_text())
    idle = {"Game": {"HasStarted": False, "IsComplete": False, "Date": full["Game"]["Date"],
                     "HomeTeam": {"Name": "Hope", "Id": "TB", "Score": 0}, "VisitingTeam": {"Name": "Illinois Wesleyan", "Id": "TA", "Score": 0}}}
    calls = []

    def get(url, as_json=False, timeout=30):
        calls.append(url)
        return full if "/wbball2/" in url else idle

    monkeypatch.setattr(f, "get", get)
    game = nyu_game(link="https://gonyuathletics.com/sidearmstats/wbball/summary")
    out = f.read_final(game)
    assert (out["home"], out["away"]) == (80, 58)
    assert game["feed"]["url"] == "https://sidearmstats.com/nyu/wbball2/game.json"
    assert game["link"] == "https://gonyuathletics.com/sidearmstats/wbball2/summary"
    # The primary's full read, one small read of the sibling, then the sibling's full read.
    assert calls == ["https://sidearmstats.com/nyu/wbball/game.json?detail=full", "https://sidearmstats.com/nyu/wbball2/game.json",
                     "https://sidearmstats.com/nyu/wbball2/game.json?detail=full"]
    # No sibling shows the game: nothing changes.
    monkeypatch.setattr(f, "get", lambda *a, **k: idle)
    game = nyu_game()
    assert f.read_final(game) is None and game["feed"]["url"].endswith("/wbball/game.json")


def not_found(url):
    import urllib.error
    return urllib.error.HTTPError(url, 404, "Not Found", {}, None)


def test_read_final_looks_past_a_feed_that_answers_404(monkeypatch):
    # Piedmont at Spalding, 2026-12-15: Spalding's wbball answered 404 after tipoff. A 404 now gets the same search
    # as a feed that shows another game: the host's other courts, then the alternative feeds.
    full = json.loads((FIX / "sidearm_full_nyu.json").read_text())

    def get(url, as_json=False, timeout=30):
        if "/wbball/" in url:
            raise not_found(url)
        return full

    monkeypatch.setattr(f, "get", get)
    game = nyu_game()
    out = f.read_final(game)
    assert (out["home"], out["away"]) == (80, 58)
    assert game["feed"]["url"] == "https://sidearmstats.com/nyu/wbball2/game.json"
    assert "feed_404" not in game

    # No folder has the game: the pass records the 404 and returns nothing.
    def none(url, as_json=False, timeout=30):
        raise not_found(url)

    monkeypatch.setattr(f, "get", none)
    monkeypatch.setattr(f, "house_feed", lambda school: None)
    game = nyu_game()
    assert f.read_final(game) is None and game["feed_404"] is True

    # Another HTTP error is still an error.
    import urllib.error

    def busy(url, as_json=False, timeout=30):
        raise urllib.error.HTTPError(url, 500, "Server Error", {}, None)

    monkeypatch.setattr(f, "get", busy)
    with pytest.raises(urllib.error.HTTPError):
        f.read_final(nyu_game())


def test_no_stats_reason_reads_both_schedule_pages_and_the_feed(monkeypatch):
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 12, 15, 23, 46, tzinfo=timezone.utc))
    row = lambda links: {"day": date(2026, 12, 15), "exhibition": False, "opponent": "x", "links": links}
    bare = {"Spalding": [row({"video": "v"})], "Piedmont": [row({"video": "v"})]}
    linked = {"Spalding": [row({"live_stats": "https://spaldingathletics.com/sidearmstats/wbball/summary"})], "Piedmont": []}
    game = lambda **over: {"date": "2026-12-15", "tip": "2026-12-15T22:00:00Z", "home": "Spalding", "away": "Piedmont",
                           "feed": {"type": "sidearm", "url": "https://sidearmstats.com/spalding/wbball/game.json"},
                           "feed_404": True, **over}
    assert f.no_stats_reason(game(), bare, False) == "no live stats link on either schedule page"
    assert f.no_stats_reason(game(feed=None, feed_404=None), bare, False) == "no live stats link on either schedule page"
    assert f.no_stats_reason(game(), linked, False) == "live stats feed not started"
    # A feed that answers, a score, a final, a postponement, or a StatBroadcast link: no reason.
    assert f.no_stats_reason(game(feed_404=None), bare, False) is None
    assert f.no_stats_reason(game(), bare, True) is None
    assert f.no_stats_reason(game(final=[60, 50]), bare, False) is None
    assert f.no_stats_reason(game(off="Postponed"), bare, False) is None
    assert f.no_stats_reason(game(feed=None, link="https://stats.statbroadcast.com/broadcast/?id=1"), bare, False) is None
    # Before 20 minutes past tipoff a late crew can still start.
    assert f.no_stats_reason(game(tip="2026-12-15T23:30:00Z"), bare, False) is None


def test_refresh_feed_takes_a_link_a_page_added_on_game_day(monkeypatch):
    f._feed_cache.clear()
    f._client_cache.clear()
    monkeypatch.setattr(f, "get", lambda url, *a, **k: 'var client_shortname = "' + ("hopecollege" if "hope.edu" in url else "owu") + '";')
    day = date(2026, 11, 7)
    game = {"id": "2026-11-07-ohiowesleyan-at-uwplatteville", "date": "2026-11-07", "home": "UW-Platteville", "away": "Ohio Wesleyan",
            "link": "https://athletics.hope.edu/sidearmstats/wbball/summary",
            "feed": {"type": "sidearm", "url": "https://sidearmstats.com/hopecollege/wbball/game.json"}}
    moved = {"UW-Platteville": [f.row(day, (12, 0, "America/Chicago"), False, True, "Ohio Wesleyan",
                                      {"live_stats": "https://athletics.hope.edu/sidearmstats/wbball2/summary"}, "", "")]}
    assert f.refresh_feed(game, moved)
    assert game["feed"]["url"] == "https://sidearmstats.com/hopecollege/wbball2/game.json"
    assert game["link"] == "https://athletics.hope.edu/sidearmstats/wbball2/summary"
    # The same link again: no change. Another school's own stats page does not replace the host's.
    assert not f.refresh_feed(game, moved)
    own = {"Ohio Wesleyan": [f.row(day, (13, 0, "America/New_York"), False, True, "UW-Platteville",
                                   {"live_stats": "https://battlingbishops.com/sidearmstats/wbball/summary"}, "", "")]}
    assert not f.refresh_feed(game, own)
    # A game with no feed takes the first link a page offers.
    bare = {k: v for k, v in game.items() if k not in ("link", "feed")}
    assert f.refresh_feed(bare, own) and bare["feed"]["url"] == "https://sidearmstats.com/owu/wbball/game.json"
    # A feed that the finals pass skipped for showing another game is not taken back.
    back = {"UW-Platteville": [f.row(day, (12, 0, "America/Chicago"), False, True, "Ohio Wesleyan",
                                     {"live_stats": "https://athletics.hope.edu/sidearmstats/wbball/summary"}, "", "")]}
    passed = dict(game, passed_over=["https://sidearmstats.com/hopecollege/wbball/game.json"])
    assert not f.refresh_feed(passed, back) and passed["feed"]["url"].endswith("/wbball2/game.json")
    assert f.refresh_feed(dict(game), back)
    # A link set by hand in extra_games.json stays.
    pinned = {k: v for k, v in game.items() if k != "feed"}
    assert not f.refresh_feed(pinned, moved, {game["id"]: "http://stats.statbroadcast.com/x"})
    # A short link the Mac resolved to StatBroadcast replaces the short link. The card then says where the stats
    # are.
    sb = "https://www.statbroadcast.com/events/statbroadcast.php?gid=ccmm"
    monkeypatch.setattr(f, "_presto_cache", {"links": {"https://gocobbers.com/links/rsensu": sb}})
    cobbers = {"Concordia (MN)": [f.row(day, (17, 30, "America/Chicago"), True, False, "Minn.-Morris", {"live_stats": sb}, "", "")]}
    game = {"id": "x", "date": "2026-11-07", "home": "Concordia (MN)", "away": "Minnesota Morris", "link": "https://gocobbers.com/links/rsensu", "feed": None}
    assert f.refresh_feed(game, cobbers) and game["link"] == sb and game["feed"] is None
    assert not f.refresh_feed(game, cobbers)
    # A StatBroadcast link never replaces a real stats page link.
    game = {"id": "y", "date": "2026-11-07", "home": "Concordia (MN)", "away": "Minnesota Morris", "link": "https://sidearmstats.com/morris/wbball/", "feed": None}
    assert not f.refresh_feed(game, cobbers) and game["link"] == "https://sidearmstats.com/morris/wbball/"



def test_refresh_feed_takes_a_host_link_over_a_teams_own_page(monkeypatch):
    # SUNY Canton vs Pomona-Pitzer at Claremont-Mudd-Scripps, 2026-11-27. The full run took Pomona-Pitzer's own
    # page. SUNY Canton's page then linked the host's stats page.
    f._feed_cache.clear()
    f._client_cache.clear()
    monkeypatch.setattr(f, "get", lambda url, *a, **k: 'var client_shortname = "'
                        + ("claremontmuddscrippsc" if "cmsathletics" in url else "pomapitzer") + '";')
    day = date(2026, 11, 27)
    game = {"id": "2026-11-27-sunycanton-at-pomonapitzer", "date": "2026-11-27", "home": "Pomona-Pitzer",
            "away": "SUNY Canton", "neutral": True, "link": "https://sagehens.com/sidearmstats/wbball/summary",
            "feed": {"type": "sidearm", "url": "https://sidearmstats.com/pomapitzer/wbball/game.json"}}
    pages = {"SUNY Canton": [f.row(day, (18, 0, "America/New_York"), False, False, "Pomona-Pitzer",
                                   {"live_stats": "https://cmsathletics.org/sidearmstats/wbball/summary"}, "", "")]}
    assert f.refresh_feed(game, pages)
    assert game["feed"]["url"] == "https://sidearmstats.com/claremontmuddscrippsc/wbball/game.json"
    assert game["link"] == "https://cmsathletics.org/sidearmstats/wbball/summary"
    # The team's own page does not take the game back from the host's page. It stays as an alternative.
    back = {"Pomona-Pitzer": [f.row(day, (15, 0, "America/Los_Angeles"), False, True, "SUNY Canton",
                                    {"live_stats": "https://sagehens.com/sidearmstats/wbball/summary"}, "", "")]}
    assert not f.refresh_feed(game, back)
    assert game["feed"]["url"].endswith("/claremontmuddscrippsc/wbball/game.json")
    assert [a["feed"]["url"] for a in game["alt_feeds"]] == ["https://sidearmstats.com/pomapitzer/wbball/game.json"]


def test_sidearm_date_matches_a_wrong_year():
    day = date(2026, 11, 27)
    assert f.sidearm_date_matches("11/27/2026", day)
    assert f.sidearm_date_matches("11/27/1926", day)
    assert not f.sidearm_date_matches("11/26/2026", day)
    assert not f.sidearm_date_matches("1/1/0001", day)
    assert not f.sidearm_date_matches(None, day)

# ---------------------------------------------------------------- box scores and newcomers

LINE = {"first": "", "last": "", "abbr": "", "min": 30, "pts": 0, "fgm": 0, "fga": 0, "ftm": 0, "fta": 0, "oreb": 0,
        "dreb": 0, "reb": 0, "ast": 0, "to": 0, "stl": 0, "blk": 0, "pf": 0}


def test_game_score_and_played():
    line = dict(LINE, pts=18, fgm=8, fga=14, oreb=3, dreb=3, reb=6, ast=1, to=1, stl=3, blk=2, pf=2)
    assert round(f.game_score(line), 1) == 17.7
    # Olivia Corson at Eastern Illinois, 2026-10-27: game score 11.1.
    corson = dict(LINE, pts=18, fgm=5, fga=14, ftm=4, fta=4, oreb=2, dreb=2, reb=4, to=2, stl=1, blk=1, pf=2)
    assert round(f.game_score(corson), 1) == 11.1
    assert f.played(corson)
    assert not f.played(dict(LINE, min=0))
    assert f.played(dict(LINE, min=0, pf=1))  # a crew that leaves minutes blank
    assert f.played(dict(LINE, min=3))


def test_sidearm_lines_from_full_feed():
    full = json.loads((FIX / "sidearm_full_nyu.json").read_text())
    lines = f.sidearm_lines(full)
    assert (len(lines["H"]), len(lines["V"])) == (14, 12)
    top = max(lines["H"], key=f.game_score)
    assert (top["first"], top["last"], top["abbr"], top["pts"], top["fgm"], top["fga"], top["reb"]) == \
        ("Brooke", "Batchelor", "B. BATCHELOR", 18, 8, 14, 6)


ROSTER = [{"name": "Brooke Batchelor", "reason": "Freshman"}, {"name": "Ann Lee", "reason": "Freshman"},
          {"name": "Amy Lee", "reason": "Transfer from Hope"}]


def test_match_newcomer():
    assert f.match_newcomer(dict(LINE, first="Brooke", last="Batchelor", abbr="B. BATCHELOR"), ROSTER)["name"] == "Brooke Batchelor"
    assert f.match_newcomer(dict(LINE, abbr="B. BATCHELOR"), ROSTER)["name"] == "Brooke Batchelor"
    assert f.match_newcomer(dict(LINE, abbr="Batchelor, Brooke"), ROSTER)["name"] == "Brooke Batchelor"
    # Two newcomers share the initial and last name: no guess.
    assert f.match_newcomer(dict(LINE, abbr="A. LEE"), ROSTER) is None
    assert f.match_newcomer(dict(LINE, first="Amy", last="Lee", abbr="A. LEE"), ROSTER)["name"] == "Amy Lee"
    assert f.match_newcomer(dict(LINE, first="Zoe", last="Park", abbr="Z. PARK"), ROSTER) is None
    # The roster name is canonical: a box score spelling with an extra word or the words swapped maps to it.
    roster = ROSTER + [{"name": "Judith Vila", "reason": ""}, {"name": "Sierra Jean", "reason": ""}, {"name": "MJ van der Horst", "reason": ""}]
    assert f.match_newcomer(dict(LINE, first="Judith", last="Vila Marti", abbr="J. VILA MARTI"), roster)["name"] == "Judith Vila"
    assert f.match_newcomer(dict(LINE, abbr="Vila Marti, Judith"), roster)["name"] == "Judith Vila"
    assert f.match_newcomer(dict(LINE, first="Jean", last="Sierra", abbr="J. SIERRA"), roster)["name"] == "Sierra Jean"
    assert f.match_newcomer(dict(LINE, first="Mj", last="van der Horst", abbr="M. VAN DER HORST"), roster)["name"] == "MJ van der Horst"
    # Two roster players share the words: no guess. A name the roster lacks gives None. The feed's spelling then
    # stays.
    assert f.match_newcomer(dict(LINE, first="Lee", last="Ann Amy", abbr="L. ANN AMY"), ROSTER) is None
    assert f.roster_player(dict(LINE, first="Nia", last="Brown", abbr="N. BROWN"), ROSTER) == ("Nia Brown", "")


def test_newcomer_of_matches_against_the_whole_roster_first():
    # Maine Farmington, 2026-11-14: Jaydn Pingree scored 34 points and is not a newcomer. Her sister Jazmine is.
    # Against the newcomer list alone, the initial-and-last-name step gave Jaydn's line to Jazmine.
    roster = [{"name": "Jaydn Pingree", "class": "JR"}, {"name": "Jazmine Pingree", "class": "JR"}]
    newcomers = [{"name": "Jazmine Pingree", "reason": "No 2025-26 minutes", "class": "JR"}]
    assert f.newcomer_of(dict(LINE, abbr="Pingree, Jaydn"), newcomers, roster) is None
    assert f.newcomer_of(dict(LINE, abbr="Pingree, Jazmine"), newcomers, roster)["name"] == "Jazmine Pingree"
    # A newcomer the roster page lacks still matches through the newcomer list. No roster at all, the same.
    assert f.newcomer_of(dict(LINE, abbr="Park, Zoe"), [{"name": "Zoe Park", "reason": "Freshman"}], roster)["name"] == "Zoe Park"
    assert f.newcomer_of(dict(LINE, abbr="Pingree, Jaydn"), newcomers, [])["name"] == "Jazmine Pingree"


def test_presto_lines_skip_team_rows():
    root = ET.fromstring(
        '<bbgame><team vh="H" name="Home"><player name="Lee, Ann" code="12"><stats tp="21" fgm="8" fga="15" ftm="5" fta="6" '
        'oreb="2" dreb="5" treb="7" ast="3" to="2" stl="1" blk="0" pf="2" min="31"/></player>'
        '<player name="TEAM" code="TM"><stats tp="0"/></player></team>'
        '<team vh="V" name="Away"><player name="Zoe Park" code="3"><stats tp="4" treb="2" min="20"/></player></team></bbgame>')
    lines = f.presto_lines(root)
    assert len(lines["H"]) == 1 and len(lines["V"]) == 1
    ann = lines["H"][0]
    assert (ann["first"], ann["last"], ann["pts"], ann["reb"], ann["min"]) == ("Ann", "Lee", 21, 7, 31)
    assert (lines["V"][0]["first"], lines["V"][0]["last"]) == ("Zoe", "Park")


def nyu_game(**over):
    g = {"date": "2026-02-28", "home": "NYU", "away": "Brandeis",
         "feed": {"type": "sidearm", "url": "https://sidearmstats.com/nyu/wbball/game.json"},
         "newcomers_home": [{"name": "Brooke Batchelor", "reason": "Freshman"}], "newcomers_away": []}
    g.update(over)
    return g


def test_read_final_records_score_and_newcomer(monkeypatch):
    full = json.loads((FIX / "sidearm_full_nyu.json").read_text())
    monkeypatch.setattr(f, "get", lambda *a, **k: full)
    out = f.read_final(nyu_game())
    assert (out["home"], out["away"]) == (80, 58)
    assert [(n["name"], n["gmsc"], n["line"]["pts"]) for n in out["newcomers"]] == [("Brooke Batchelor", 17.7, 18)]
    # The top list covers every player in the game, best first, at most 15 per team.
    top = out["top"]
    assert 0 < len(top) and all(sum(x["team"] == t for x in top) <= f.TOP_N for t in ("NYU", "Brandeis"))
    assert [x["gmsc"] for x in top] == sorted((x["gmsc"] for x in top), reverse=True)
    assert top[0]["gmsc"] >= 17.7 and {x["team"] for x in top} <= {"NYU", "Brandeis"}


def test_read_final_stores_each_line_s_class_year(monkeypatch):
    full = json.loads((FIX / "sidearm_full_nyu.json").read_text())
    monkeypatch.setattr(f, "get", lambda *a, **k: full)
    out = f.read_final(nyu_game(home_classes=[{"name": "Brooke Batchelor", "class": "FR"}, {"name": "Ella Fay Smith", "class": "SO"}]))
    assert out["newcomers"][0]["class"] == "FR"
    by_name = {x["name"]: x["class"] for x in out["top"]}
    assert by_name["Brooke Batchelor"] == "FR" and set(by_name.values()) == {"FR", ""}
    # The top list has the roster's spelling for a matched player and the feed's spelling for the
    # rest.
    assert "Brooke Batchelor" in by_name and "Ella Fay Smith" not in by_name
    # A newcomer list entry that has its own class (the Stat Lab's) needs no roster lookup.
    out = f.read_final(nyu_game(newcomers_home=[{"name": "Brooke Batchelor", "reason": "Freshman", "class": "FR"}]))
    assert out["newcomers"][0]["class"] == "FR"


def test_read_final_records_the_top_list_with_no_newcomers(monkeypatch):
    full = json.loads((FIX / "sidearm_full_nyu.json").read_text())
    monkeypatch.setattr(f, "get", lambda *a, **k: full)
    out = f.read_final(nyu_game(newcomers_home=[]))
    assert out["newcomers"] == [] and len(out["top"]) > f.TOP_N


def test_read_final_flips_when_the_feed_lists_our_away_team_as_home(monkeypatch):
    full = json.loads((FIX / "sidearm_full_nyu.json").read_text())
    monkeypatch.setattr(f, "get", lambda *a, **k: full)
    out = f.read_final(nyu_game(home="Brandeis", away="New York", newcomers_home=[],
                                newcomers_away=[{"name": "Brooke Batchelor", "reason": "Freshman"}]))
    assert (out["home"], out["away"]) == (58, 80)
    assert out["newcomers"][0]["team"] == "New York"


@pytest.mark.parametrize("line,name", [({"first": "Jane", "last": "Doe", "abbr": "J. Doe"}, "Jane Doe"),
                                       ({"first": "", "last": "", "abbr": "DOE,JANE"}, "Jane Doe"),
                                       ({"first": "", "last": "", "abbr": "McDonald, Ann-Marie"}, "Ann-Marie McDonald")])
def test_line_name(line, name):
    assert f.line_name(line) == name


def test_read_final_ignores_another_days_game(monkeypatch):
    full = json.loads((FIX / "sidearm_full_nyu.json").read_text())
    monkeypatch.setattr(f, "get", lambda *a, **k: full)
    assert f.read_final(nyu_game(date="2026-03-01")) is None


# ---------------------------------------------------------------- Division I and II opponents

MEMBERS = {"site": {"odusports.com": {"name": "Old Dominion University", "division": 1, "site": "odusports.com"},
                    "eiupanthers.com": {"name": "Eastern Illinois University", "division": 1, "site": "eiupanthers.com"},
                    "cnusports.com": {"name": "Christopher Newport University", "division": 3, "site": "cnusports.com"}},
           "name": {}}
for _m in [*MEMBERS["site"].values(), {"name": "Wayne State University", "division": 2, "site": ""},
           {"name": "Wayne State College", "division": 2, "site": ""}, {"name": "University of Indianapolis", "division": 2, "site": "uindy.edu"}]:
    MEMBERS["name"].setdefault(f.name_key(_m["name"]), []).append(_m)


@pytest.mark.parametrize("raw,clean", [
    ("Old Dominion University (Exhibition)", "Old Dominion"),
    ("#12 Eastern Illinois", "Eastern Illinois"),
    ("at The University of Southern Mississippi", "University of Southern Mississippi"),
    ("vs. Wayne State College", "Wayne State"),
])
def test_opponent_name(raw, clean):
    assert f.opponent_name(raw) == clean


def test_opponent_division_by_site_then_by_unique_name():
    by_site = f.row(date(2026, 10, 27), None, False, False, "ODU (Exhibition)", {}, "", "", "http://www.odusports.com/")
    assert f.opponent_division(by_site, MEMBERS)[0] == 1
    by_name = f.row(date(2026, 10, 27), None, False, False, "University of Indianapolis", {}, "", "")
    assert f.opponent_division(by_name, MEMBERS)[0] == 2
    # Two members share the name key: no guess.
    assert f.opponent_division(f.row(date(2026, 10, 27), None, True, False, "Wayne State", {}, "", ""), MEMBERS) == (None, None)
    assert f.opponent_division(f.row(date(2026, 10, 27), None, True, False, "Huntington (Ind.)", {}, "", ""), MEMBERS) == (None, None)


def test_other_games_keeps_division_one_and_two_opponents_only():
    day = date(2026, 10, 27)
    pages = {
        "Christopher Newport": [
            f.row(day, (18, 30, "America/New_York"), False, False, "Old Dominion University (Exhibition)", {}, "", "", "http://www.odusports.com/"),
            f.row(date(2026, 10, 30), None, False, False, "William & Mary (Exhibition)", {}, "", "", "http://www.tribeathletics.com/")],
        "Illinois Wesleyan": [f.row(day, (18, 0, "America/Chicago"), True, False, "Christopher Newport", {}, "", "", "https://cnusports.com/")],
        "Hope": [f.row(day, (19, 0, "America/New_York"), True, False, "Indianapolis", {}, "", "")],
        "Calvin": [f.row(day, (19, 0, "America/New_York"), False, False, "Old Dominion", {}, "", "", "https://odusports.com")],
    }
    schools = {t: {"team": t, "type": "Sidearm", "schedule": "https://x.example/", "tz": "America/New_York"} for t in pages}
    games, hosts = f.other_games(day, schools, pages, MEMBERS, {"Christopher Newport": 9, "Hope": 30}, {("2026-10-27", "Calvin")})
    by_d3 = {g["d3"]: g for g in games}
    # Illinois Wesleyan's opponent is Division III. Calvin's game is covered by an extra game.
    assert set(by_d3) == {"Christopher Newport", "Hope"}
    hope = by_d3["Hope"]
    assert (hope["home"], hope["away"], hope["label"], hope["division"], hope["home_rank"]) == ("Hope", "Indianapolis", None, 2, 30)
    cnu = by_d3["Christopher Newport"]
    assert (cnu["home"], cnu["away"], cnu["label"], cnu["division"], cnu["away_rank"], cnu["home_rank"]) == \
        ("Old Dominion", "Christopher Newport", "Exhibition", 1, 9, None)
    assert hosts["Old Dominion"]["schedule"] == "https://odusports.com/sports/womens-basketball/schedule"


def test_sidearm_promotion_line_marks_an_exhibition(monkeypatch):
    page = ('<ul><li class="sidearm-schedule-game sidearm-schedule-away-game">'
            '<div class="sidearm-schedule-game-opponent-date"><span>Oct 28 (Wed)</span><span>7 PM</span></div>'
            '<div class="sidearm-schedule-game-opponent-name"><a href="http://butlersports.com" target="_blank">Butler</a></div>'
            '<span class="sidearm-schedule-game-promotion-name"> <br> Exhibition </span></li></ul>')
    monkeypatch.setattr(f, "get", lambda *a, **k: page)
    r = f.sidearm_rows("https://franklingrizzlies.com/sports/womens-basketball/schedule", "America/New_York")[0]
    assert (r["day"], r["opponent"], r["home"], r["exhibition"], r["opponent_url"]) == \
        (date(2026, 10, 28), "Butler", False, True, "http://butlersports.com")


# ---------------------------------------------------------------- host pages, the Sidearm hub, and ESPN

def test_sidearm_card_page(monkeypatch):
    rows = rows_from(monkeypatch, f.sidearm_rows, "sidearm_cards_radford.html",
                     "https://radfordathletics.com/sports/womens-basketball/schedule", "America/New_York")
    svu, bluefield = rows
    assert (svu["day"], svu["time"], svu["home"], svu["opponent"], svu["exhibition"], svu["opponent_url"], svu["links"]) == \
        (date(2026, 10, 28), (19, 0, "America/New_York", False), True, "Southern Virginia", True, "https://knightathletics.com/", {})
    assert (bluefield["day"], bluefield["exhibition"]) == (date(2026, 11, 4), False)
    assert bluefield["links"] == {"video": "https://www.espn.com/watch/player/_/id/3f47c8ab-48e5-451c-9356-fd9905dab350",
                                  "live_stats": "https://radfordathletics.com/sidearmstats/wbball/summary"}


def test_find_row_with_no_exhibition_filter_takes_either_label():
    day = date(2026, 10, 28)
    rows = [f.row(day, (18, 30, "America/Chicago"), True, False, "UW-Stevens Point (Exh.)", {}, "", "exhibition")]
    assert f.find_row(rows, day, "UW-Stevens Point", False) is None
    assert f.find_row(rows, day, "UW-Stevens Point", None) is rows[0]


def test_house_feed_guesses_the_hosts_feed_without_reading_it(monkeypatch):
    # A feed answers 404 until the school's first game starts, so house_feed reads only the stats page.
    f._feed_cache.clear()
    seen = []

    def get(url, as_json=False, timeout=30):
        seen.append(url)
        return 'var client_shortname = "' + ("wmich" if "wmubroncos" in url else "wisconsin") + '";'

    monkeypatch.setattr(f, "get", get)
    host = {"type": "Sidearm", "schedule": "https://wmubroncos.com/sports/womens-basketball/schedule"}
    assert f.house_feed(host) == {"type": "sidearm", "url": "https://sidearmstats.com/wmich/wbball/game.json"}
    assert f.house_feed(dict(host, schedule="https://uwbadgers.com/sports/womens-basketball/schedule")) == \
        {"type": "sidearm", "url": "https://sidearmstats.com/wisconsin/wbball/game.json"}
    assert f.house_feed(dict(host, type="Presto")) is None
    assert all(not u.endswith("game.json") for u in seen)


HUB_SCHOOLS = {t: {"team": t, "type": "Sidearm", "schedule": f"https://{site}/sports/womens-basketball/schedule", "tz": "America/New_York"}
               for t, site in [("SUNY Geneseo", "geneseoknights.com"), ("Franklin", "franklingrizzlies.com"),
                               ("Oswego St.", "oswegolakers.com"), ("Utica", "uticapioneers.com"), ("Pacific", "goboxers.com")]}
HUB_MEMBERS = {"site": {"butlersports.com": {"name": "Butler University", "division": 1, "site": "butlersports.com"},
                        "bubearcats.com": {"name": "Binghamton University", "division": 1, "site": "bubearcats.com"},
                        "rockathletics.com": {"name": "Slippery Rock University of Pennsylvania", "division": 2, "site": "rockathletics.com"},
                        "kentstatesports.com": {"name": "Kent State University", "division": 1, "site": "kentstatesports.com"},
                        "pacifictigers.com": {"name": "University of the Pacific", "division": 1, "site": "pacifictigers.com"}},
               "name": {}}
for _m in HUB_MEMBERS["site"].values():
    HUB_MEMBERS["name"].setdefault(f.name_key(_m["name"]), []).append(_m)


def hub(monkeypatch):
    data = json.loads((FIX / "sidearm_hub.json").read_text())
    monkeypatch.setattr(f, "get", lambda *a, **k: data)
    return f.hub_games(date(2026, 10, 28))


def test_hub_games_keep_one_days_womens_basketball(monkeypatch):
    games = hub(monkeypatch)
    assert len(games) == 4  # the soccer game drops out
    geneseo = next(g for g in games if g["home"] == "SUNY Geneseo")
    assert (geneseo["tip"], geneseo["home_site"], geneseo["away_site"], geneseo["livestats"], geneseo["listing_home"]) == \
        ("2026-10-28T21:30:00Z", "knights.geneseo.edu", "binghamtonbearcats.com", "https://geneseoknights.com/sidearmstats/wbball/summary", True)
    assert next(g for g in games if g["home"] == "Oswego State")["exhibition"]  # "Scrimmage"


def test_hub_games_skip_canceled_and_malformed_listings_and_keep_tba(monkeypatch):
    data = json.loads((FIX / "sidearm_hub.json").read_text())
    wbb = [g for g in data["data"] if g["sport"]["shortname"] == "wbball"]
    canceled, broken, tba, away = (json.loads(json.dumps(g)) for g in wbb[:4])
    canceled["status"] = "C"
    broken["home_team"] = None
    tba["date_info"].update(tbd=True, datetime_utc="2026-10-28T00:00:00Z")
    away["location"]["han"] = "A"
    monkeypatch.setattr(f, "get", lambda *a, **k: {"data": [canceled, broken, tba, away]})
    games = f.hub_games(date(2026, 10, 28))
    assert [(g["home"], g["tip"], g["listing_home"]) for g in games] == [(tba["home_team"]["name"], None, True), (away["home_team"]["name"], away["date_info"]["datetime_utc"], False)]


def test_hub_matches_by_stats_link_or_name_when_sites_differ(monkeypatch):
    games = hub(monkeypatch)
    sites, keys = f.team_sites(HUB_SCHOOLS), f.d3_keys(HUB_SCHOOLS)
    teams = {g["home"]: f.hub_teams(g, sites, keys, f.upper_sites(HUB_MEMBERS)) for g in games}
    assert teams["SUNY Geneseo"] == ("SUNY Geneseo", None)       # by the live stats link's site
    assert teams["Oswego State"] == ("Oswego St.", "Utica")       # by site, then by name ("ucpioneers.com" is not ours)
    assert teams["Butler University"] == (None, "Franklin")
    assert teams["Kent State University"] == (None, None)
    # Sites only: Utica's hub site is not ours, so Utica stays unknown.
    oswego = next(g for g in games if g["home"] == "Oswego State")
    assert f.hub_teams(oswego, sites, keys, by_name=False) == ("Oswego St.", None)
    # The live stats link belongs to the school that posted the listing.
    geneseo = next(g for g in games if g["home"] == "SUNY Geneseo")
    assert f.hub_teams(dict(geneseo, listing_home=False), sites, keys, by_name=False) == (None, "SUNY Geneseo")
    # A Division I school's site rules out a name match with a D3 school of the same name.
    pacific = {"home": "Pacific", "away": "x", "home_site": "pacifictigers.com", "away_site": "", "livestats": None}
    assert f.hub_teams(pacific, sites, keys, f.upper_sites(HUB_MEMBERS)) == (None, None)


def test_listed_games_add_a_division_one_game_from_the_hub(monkeypatch):
    listing = hub(monkeypatch)
    games, hosts = f.listed_games(date(2026, 10, 28), listing, [], HUB_SCHOOLS, HUB_MEMBERS, {"SUNY Geneseo": 75}, {"Franklin"}, set())
    # Franklin already has a game. Utica's hub site is not ours. Kent State's guest is Division II.
    assert [(g["home"], g["away"], g["division"], g["d3"], g["tip"], g["home_rank"]) for g in games] == \
        [("SUNY Geneseo", "Binghamton", 1, "SUNY Geneseo", "2026-10-28T21:30:00Z", 75)]
    assert hosts == {"Binghamton": {"team": "Binghamton", "type": "Sidearm", "schedule": "https://bubearcats.com/sports/womens-basketball/schedule",
                                    "tz": "America/New_York", "extra": True}}


ESPN_SCHOOLS = {"Swarthmore": {"team": "Swarthmore", "type": "Sidearm", "schedule": "https://swarthmoreathletics.com/x", "tz": "America/New_York"}}
ESPN_MEMBERS = {"site": {}, "name": {f.name_key("University of Pennsylvania"): [{"name": "University of Pennsylvania", "division": 1, "site": "pennathletics.com"}]}}


def espn(monkeypatch):
    data = json.loads((FIX / "espn_scoreboard.json").read_text())
    monkeypatch.setattr(f, "get", lambda *a, **k: data)
    return f.espn_games(date(2026, 11, 3))


def test_espn_games_and_a_blocked_teams_game(monkeypatch):
    games = espn(monkeypatch)
    swat = next(e for e in games if e["away"]["name"] == "Swarthmore")
    assert (swat["home"], swat["away"]["d1"], swat["tip"]) == ({"name": "Pennsylvania", "d1": True}, False, "2026-11-03T23:00:00Z")
    # Only a team whose page could not be read gets games from ESPN.
    assert f.listed_games(date(2026, 11, 3), [], games, ESPN_SCHOOLS, ESPN_MEMBERS, {}, set(), set())[0] == []
    listed, hosts = f.listed_games(date(2026, 11, 3), [], games, ESPN_SCHOOLS, ESPN_MEMBERS, {}, set(), {"Swarthmore"})
    assert [(g["home"], g["away"], g["division"], g["tip"]) for g in listed] == [("Pennsylvania", "Swarthmore", 1, "2026-11-03T23:00:00Z")]
    assert hosts["Pennsylvania"]["schedule"] == "https://pennathletics.com/sports/womens-basketball/schedule"
    # A game from a schedule page finds its ESPN listing when the other team's name shares a word.
    g = {"home": "University of Pennsylvania", "away": "Swarthmore"}
    assert f.find_espn(g, games, f.d3_keys(ESPN_SCHOOLS))["id"] == swat["id"]
    assert f.find_espn(dict(g, home="Drexel"), games, f.d3_keys(ESPN_SCHOOLS)) is None


@pytest.mark.parametrize("name,key", [("Fitchburg St.", "fitchburgstate"), ("Westfield St.", "westfieldstate"),
                                      ("Centenary (LA)", "centenaryla"), ("Swarthmore", "swarthmore")])
def test_name_keys(name, key):
    assert key in f.name_keys(name)


def test_read_final_from_espn(monkeypatch):
    summary = json.loads((FIX / "espn_summary.json").read_text())
    monkeypatch.setattr(f, "get", lambda *a, **k: summary)
    game = {"date": "2026-02-14", "home": "Marquette", "away": "UConn", "feed": f.espn_feed("401825682"),
            "newcomers_home": [], "newcomers_away": [{"name": "Sarah Strong", "reason": "test"}]}
    out = f.read_final(game)
    assert (out["home"], out["away"]) == (56, 71)
    strong = next(n for n in out["newcomers"] if n["name"] == "Sarah Strong")
    assert (strong["team"], strong["line"]["pts"], strong["line"]["fgm"], strong["line"]["fga"]) == ("UConn", 22, 9, 20)


def test_hub_skips_naia_listings_and_other_states_namesakes():
    schools = {"Bethel": {"team": "Bethel", "type": "Sidearm", "schedule": "https://athletics.bethel.edu/x", "tz": "America/Chicago"},
               "Marian": {"team": "Marian", "type": "Sidearm", "schedule": "https://sabreathletics.com/x", "tz": "America/Chicago"}}
    members = {"site": {"iuhoosiers.com": {"name": "Indiana University", "division": 1, "site": "iuhoosiers.com"}},
               "name": {f.name_key("College of the Holy Cross"): [{"name": "College of the Holy Cross", "division": 1, "site": "goholycross.com"}]}}
    base = {"neutral": False, "tip": "2026-10-28T23:00:00Z", "livestats": None, "listing_home": True}
    hub = [
        # Two schools in the National Association of Intercollegiate
        # Athletics (NAIA): neither is the Bethel or the Holy Cross we
        # know.
        dict(base, home="Holy Cross College (Ind.)", home_site="hcsaints.com", away="Bethel University (Ind.)", away_site="bupilots.com",
             division="NAIA", home_id=1, away_id=2),
        # The live listings of 2026-10-28. Marian of Indiana lists its game at Indiana. Indiana's own listing
        # names "Marian" with Marian of Wisconsin's site and school ID.
        dict(base, home="Indiana University", home_site="iuhoosiers.com", away="Marian University (Ind.)", away_site="muknights.com",
             division="NAIA", listing_home=False, home_id=68, away_id=932),
        dict(base, home="Indiana University", home_site="iuhoosiers.com", away="Marian", away_site="sabreathletics.com",
             division="DI", home_id=68, away_id=1255),
    ]
    assert f.listed_games(date(2026, 10, 28), hub[:2], [], schools, members, {}, set(), set())[0] == []
    # Indiana faces two schools that night in the hub, so its listing adds nothing.
    assert f.listed_games(date(2026, 10, 28), hub, [], schools, members, {}, set(), set())[0] == []
    # Without the conflicting listing, the same Division I listing adds the game.
    games, _ = f.listed_games(date(2026, 10, 28), hub[2:], [], schools, members, {}, set(), set())
    assert [(g["home"], g["away"]) for g in games] == [("Indiana", "Marian")]
    assert f.hub_teams(dict(hub[0], division="DI"), f.team_sites(schools), f.d3_keys(schools)) == (None, None)
    assert f.hub_name("Slippery Rock (Exhibition)") == "Slippery Rock"
    assert f.hub_name("Bethel University (Ind.)") == "Bethel (Ind.)"


def test_find_hub_needs_the_other_team_to_agree(monkeypatch):
    listing = hub(monkeypatch)
    others = f.upper_sites(HUB_MEMBERS)
    assert f.find_hub({"home": "Butler", "away": "Franklin"}, listing, HUB_SCHOOLS, others)["home"] == "Butler University"
    # Franklin's listing is against Butler, so it is not the listing of a Franklin game against someone else.
    assert f.find_hub({"home": "DePauw", "away": "Franklin"}, listing, HUB_SCHOOLS, others) is None
    naia = [dict(h, division="NAIA") for h in listing]
    assert f.find_hub({"home": "Butler", "away": "Franklin"}, naia, HUB_SCHOOLS, others) is None


def test_espn_game_stays_only_when_the_hosts_page_links_the_d3_team():
    day = date(2026, 11, 3)
    g = {"home": "Pennsylvania", "away": "Swarthmore", "d3": "Swarthmore"}
    linked = [f.row(day, (18, 0, "America/New_York"), True, False, "Swarthmore", {}, "", "", "https://swarthmoreathletics.com/")]
    other = [f.row(day, (18, 0, "America/New_York"), True, False, "Drexel", {}, "", "", "https://drexeldragons.com/")]
    assert f.espn_confirmed(g, day, ESPN_SCHOOLS, {"Pennsylvania": linked})
    assert not f.espn_confirmed(g, day, ESPN_SCHOOLS, {"Pennsylvania": other})
    assert not f.espn_confirmed(g, day, ESPN_SCHOOLS, {})


ENDED = {"IsComplete": False, "Period": 4, "ClockSeconds": 0, "Rules": {"PeriodMinutes": 10},
         "HomeTeam": {"Score": 114}, "VisitingTeam": {"Score": 26}}


def over_after(monkeypatch, *reads, tip="2026-12-19T18:00:00Z"):
    """What sidearm_over() says for each (minutes after 19:40 UTC, feed game) of one slate game."""
    game, start, out = {"tip": tip, "date": "2026-12-19"}, datetime(2026, 12, 19, 19, 40, tzinfo=timezone.utc), []
    for minutes, feed in reads:
        monkeypatch.setattr(f, "now", lambda at=start + timedelta(minutes=minutes): at)
        out.append(f.sidearm_over(game, feed))
        game = json.loads(json.dumps(game))  # each pass reads the slate from its file
    return out


def test_a_clock_at_zero_is_a_final_in_a_pass_four_minutes_later(monkeypatch):
    # The last play can be above 0:00: 1,561 of 1,827 box scores of 2026-27 end that way.
    for last in ([], [{"Period": 4, "ClockSeconds": 3}], [{"Period": 4, "ClockSeconds": 0}]):
        feed = dict(ENDED, LastPlays=last)
        assert over_after(monkeypatch, (0, feed), (3, feed), (4, feed)) == [False, False, True]


def test_a_game_that_goes_on_after_a_clock_at_zero_is_no_final(monkeypatch):
    # St. Mary's (MD) vs Goucher read over at 64-38 with time left. The game ended 66-40 (2026-12-19).
    first = dict(ENDED, LastPlays=[{"Period": 4, "ClockSeconds": 75}])
    later = dict(first, HomeTeam={"Score": 116})
    play = dict(first, LastPlays=[{"Period": 4, "ClockSeconds": 30}])
    assert over_after(monkeypatch, (0, first), (5, later), (10, dict(later, ClockSeconds=20)), (15, later), (20, later)) == [False] * 4 + [True]
    assert over_after(monkeypatch, (0, first), (5, play)) == [False, False]


def test_a_clock_at_zero_that_is_no_end(monkeypatch):
    for change in ({"ClockSeconds": 39}, {"Period": 3}, {"VisitingTeam": {"Score": 114}}, {"ClockSeconds": None},
                   {"LastPlays": [{"Period": 3, "ClockSeconds": 0}]}):
        feed = {**ENDED, **change}
        assert over_after(monkeypatch, (0, feed), (5, feed)) == [False, False], change
    # In the first 45 minutes, the feed still shows the host's last game.
    early = "2026-12-19T19:30:00Z"
    assert over_after(monkeypatch, (0, ENDED), (5, ENDED), tip=early) == [False, False]


def finals_after(monkeypatch, tmp_path, *reads):
    """(final, box_read) of one game after each finals pass, for (minutes after 19:40 UTC, changes of the NYU feed)."""
    full, start, out = json.loads((FIX / "sidearm_full_nyu.json").read_text()), datetime(2026, 11, 7, 19, 40, tzinfo=timezone.utc), []
    full["Game"].update(Date="11/7/2026", IsComplete=False, Period=4, ClockSeconds=0, LastPlays=[{"Period": 4, "ClockSeconds": 75}])
    monkeypatch.setattr(f, "SLATES", tmp_path)
    monkeypatch.setattr(f, "record_plays", lambda *a: None)
    monkeypatch.setattr(f, "refresh_feed", lambda *a: None)
    monkeypatch.setattr(f, "box_link", lambda *a: (None, None))
    monkeypatch.setattr(f, "no_stats_reason", lambda *a: None)
    path = tmp_path / "2026-11-07.json"
    path.write_text(json.dumps({"date": "2026-11-07", "games": [nyu_game(id="g", date="2026-11-07", tip="2026-11-07T18:00:00Z")]}))
    for minutes, change in reads:
        monkeypatch.setattr(f, "now", lambda at=start + timedelta(minutes=minutes): at)
        monkeypatch.setattr(f, "get", lambda *a, feed={**full, "Game": {**full["Game"], **change}}, **k: feed)
        run = {"errors": []}
        f.record_finals(run, date(2026, 11, 7), {})
        assert run["errors"] == []
        game = json.loads(path.read_text())["games"][0]
        out.append((game.get("final"), bool(game.get("box_read"))))
    return out


def test_a_final_from_the_clock_is_read_again_and_goes_when_play_goes_on(monkeypatch, tmp_path):
    score = lambda n: {"HomeTeam": {**full["HomeTeam"], "Score": n}}
    full = json.loads((FIX / "sidearm_full_nyu.json").read_text())["Game"]
    # The feed stopped at 0:00 for 5 minutes. Then play went on, and the crew closed the feed at 84.
    assert finals_after(monkeypatch, tmp_path, (0, {}), (5, {}), (10, {"ClockSeconds": 40}), (15, {**score(84), "IsComplete": True})) == [
        (None, False), ([80, 58], False), (None, False), ([84, 58], True)]
    # The crew adds the end of the game as a play. A feed in an earlier period shows the host's next game. The final stays,
    # and its box score counts after 15 more minutes.
    end, following = {"LastPlays": [{"Period": 4, "ClockSeconds": 0}]}, {**score(0), "Period": 1, "ClockSeconds": 600}
    assert finals_after(monkeypatch, tmp_path, (0, {}), (5, {}), (10, end), (15, following), (25, following)) == [
        (None, False), ([80, 58], False), ([80, 58], False), ([80, 58], False), ([80, 58], True)]
    # The feed stays at 0:00: after 15 more minutes the final stands.
    assert finals_after(monkeypatch, tmp_path, (0, {}), (5, {}), (20, {})) == [(None, False), ([80, 58], False), ([80, 58], True)]


@pytest.mark.parametrize("game, pending, hours", [
    ({}, True, 2), ({"final": [80, 58]}, False, 2), ({"final": [80, 58], "clock_end": {"final": True}}, True, 2),
    ({"clock_end": {}, "off": "Postponed"}, False, 2), ({}, False, 5), ({"snapshot": {"home": 39, "away": 36}}, True, 5)])
def test_a_pass_starts_for_a_game_whose_final_came_from_the_clock(tmp_path, game, pending, hours):
    script = (Path(f.__file__).parent / "tools" / "dispatch_finals.sh").read_text().split("<<'PY'\n")[1].split("\nPY\n")[0]
    now = datetime.now(timezone.utc)
    tip = (now - timedelta(hours=hours)).isoformat()
    (tmp_path / "slate.json").write_text(json.dumps({"games": [{"tip": tip, "date": now.date().isoformat(), **game}]}))
    script = re.sub(r'urlopen\(f".*?", timeout=20\)', f'urlopen("{(tmp_path / "slate.json").as_uri()}")', script)
    assert "file://" in script
    assert (subprocess.run([sys.executable, "-c", script]).returncode == 0) is pending


def test_another_courts_feed_with_other_players_gives_no_final(monkeypatch):
    # The other court's feed names one of our teams. Its players are on neither roster.
    full = json.loads((FIX / "sidearm_full_nyu.json").read_text())
    idle = {"Game": {**full["Game"], "HasStarted": False, "IsComplete": False, "HomeTeam": {"Name": "Hope"}, "VisitingTeam": {"Name": "Calvin"}}}
    monkeypatch.setattr(f, "get", lambda url, **k: full if "/wbball2/" in url else idle)
    monkeypatch.setattr(f, "house_feed", lambda school: None)
    others = [f"Player Stranger{x}" for x in "abcdefgh"]
    game = nyu_game(home_roster=others, away_roster=others)
    assert f.read_final(game) is None and game["feed"]["url"].endswith("/wbball/game.json")


def test_a_complete_feed_is_a_final_at_once(monkeypatch):
    assert over_after(monkeypatch, (0, dict(ENDED, IsComplete=True))) == [True]


def test_should_flip_trusts_team_code_over_swapped_names():
    game = {"home": "Medgar Evers", "away": "St. Joseph's Long Island", "newcomers_home": [], "newcomers_away": []}
    swapped = {"H": {"name": "St. Joseph's Long Island", "id": "MEDGAR"}, "V": {"name": "Medgar Evers", "id": "SJLI"}}
    assert not f.should_flip(game, swapped, {})
    crew_home = {"H": {"name": "St. Joseph's Long Island", "id": "SJLI"}, "V": {"name": "Medgar Evers", "id": "MEDGAR"}}
    assert f.should_flip(game, crew_home, {})


def test_should_flip_counts_roster_players_first():
    roster = [{"name": "Ann Lee", "reason": "FR"}, {"name": "Bea Cole", "reason": "TR"}]
    game = {"home": "Calvin", "away": "Hope", "newcomers_home": roster, "newcomers_away": []}
    lines = [{"first": n.split()[0], "last": n.split()[1], "abbr": n} for n in ("Ann Lee", "Bea Cole")]
    sides = {"H": {"name": "Calvin", "id": "CALV"}, "V": {"name": "Hope", "id": "HOPE"}}
    # Names and codes say keep (3 each side). Two Calvin newcomers on the visiting side say flip.
    assert f.should_flip(game, sides, {"H": [], "V": lines})
    assert not f.should_flip(game, sides, {"H": lines, "V": []})


# Fredonia 71, Thiel 44 (2025-11-07): a Sidearm box score page, the permanent record once a feed moves on.
BOX_GAME = {"date": "2025-11-07", "home": "Fredonia St.", "away": "Thiel", "neutral": False, "tip": "2025-11-08T00:00:00Z",
            "newcomers_home": [], "newcomers_away": [{"name": "Issy Green", "reason": "FR"}]}


def box_page():
    return (Path(__file__).parent / "fixtures" / "sidearm_boxscore.html").read_text()


def test_sidearm_box_page():
    box = f.sidearm_box(box_page())
    assert box["date"] == "11/7/2025"
    assert box["sides"] == {"V": {"name": "Thiel", "id": "THI"}, "H": {"name": "Fredonia", "id": "Fred"}}
    assert box["score"] == {"V": 44, "H": 71}
    green = box["lines"]["V"][0]
    assert (green["first"], green["last"], green["min"], green["pts"], green["fgm"], green["fga"], green["ftm"], green["fta"],
            green["oreb"], green["dreb"], green["reb"], green["ast"], green["to"], green["stl"], green["pf"]) == (
            "Issy", "Green", 33, 14, 4, 9, 5, 10, 0, 4, 4, 3, 5, 5, 1)
    assert all(line["last"] != "TEAM" for side in "VH" for line in box["lines"][side])
    assert sum(line["pts"] for line in box["lines"]["H"]) == 71


def test_read_box_page_orients_and_finds_newcomers(monkeypatch):
    monkeypatch.setattr(f, "get", lambda *a, **k: box_page())
    result = f.read_box_page(BOX_GAME, "https://fredoniabluedevils.com/sports/womens-basketball/stats/2025-26/thiel-college/boxscore/9019")
    assert (result["home"], result["away"]) == (71, 44)
    assert [(n["team"], n["name"], n["line"]["pts"]) for n in result["newcomers"]] == [("Thiel", "Issy Green", 14)]
    assert {x["team"] for x in result["top"]} == {"Fredonia St.", "Thiel"} and result["top"][0]["gmsc"] >= result["top"][-1]["gmsc"]
    # The page's date has to be the game's.
    assert f.read_box_page({**BOX_GAME, "date": "2025-11-08"}, "https://x/boxscore/1") is None


def test_box_link_and_posted_result_from_either_page():
    day = date(2025, 11, 7)
    away_row = {"day": day, "exhibition": False, "opponent": "Fredonia", "result": "L, 44-71",
                "links": {"boxscore": "https://thiel.example/boxscore/1"}}
    link, posted = f.box_link(BOX_GAME, {"Thiel": [away_row]})
    assert link == "https://thiel.example/boxscore/1" and posted == (71, 44)
    assert f.box_link({**BOX_GAME, "boxscore": "https://saved/1"}, {}) == ("https://saved/1", None)


def test_is_over(monkeypatch):
    monkeypatch.setattr(f, "now", lambda: datetime(2025, 11, 8, 2, 0, tzinfo=timezone.utc))
    assert not f.is_over(BOX_GAME, date(2025, 11, 7))
    monkeypatch.setattr(f, "now", lambda: datetime(2025, 11, 8, 2, 31, tzinfo=timezone.utc))
    assert f.is_over(BOX_GAME, date(2025, 11, 7))
    assert f.is_over({"date": "2025-11-06"}, date(2025, 11, 7)) and not f.is_over({"date": "2025-11-07"}, date(2025, 11, 7))


def test_a_posted_final_reads_the_box_score_page_before_box_page_after(monkeypatch, tmp_path):
    # UW-Oshkosh vs Calvin at UW-Platteville, 2026-11-21: the pages posted the final an hour before BOX_PAGE_AFTER.
    # The host's feed was already on its next game. The box score page is read once a page posts the score.
    monkeypatch.setattr(f, "SLATES", tmp_path)
    monkeypatch.setattr(f, "now", lambda: datetime(2025, 11, 8, 2, 0, tzinfo=timezone.utc))   # 2 hours past tipoff
    assert not f.is_over(BOX_GAME, date(2025, 11, 7))
    (tmp_path / "2025-11-07.json").write_text(json.dumps({"date": "2025-11-07", "games": [{**BOX_GAME, "id": "g"}]}))
    monkeypatch.setattr(f, "get", lambda *a, **k: box_page())
    row = {"day": date(2025, 11, 7), "exhibition": False, "opponent": "Fredonia", "result": "L, 44-71",
           "links": {"boxscore": "https://thiel.example/boxscore/1"}}
    f.record_finals({"errors": []}, date(2025, 11, 7), {"Thiel": [row]})
    g = json.loads((tmp_path / "2025-11-07.json").read_text())["games"][0]
    assert g["final"] == [71, 44] and g["box_read"] and [n["name"] for n in g["newcomer_games"]] == ["Issy Green"]
    # With no posted score, the page waits for BOX_PAGE_AFTER.
    (tmp_path / "2025-11-07.json").write_text(json.dumps({"date": "2025-11-07", "games": [{**BOX_GAME, "id": "g"}]}))
    f.record_finals({"errors": []}, date(2025, 11, 7), {"Thiel": [{**row, "result": ""}]})
    g = json.loads((tmp_path / "2025-11-07.json").read_text())["games"][0]
    assert not g.get("box_read") and not g.get("final")


def test_result_score_reads_the_page_teams_side_from_w_or_l():
    # Centenary's page for its game at Louisiana-Monroe (ULM),
    # 2026-11-05: winner's score first.
    assert f.result_score({"result": "L , 106-26"}, False) == (106, 26)
    assert f.result_score({"result": "L 62-70"}, True) == (62, 70)
    assert f.result_score({"result": "W, 71-44"}, True) == (71, 44)
    assert f.result_score({"result": "W 44-71"}, False) == (44, 71)
    assert f.result_score({"result": ""}, True) is None


# St. Joseph's Brooklyn's crew ran one feed for its whole tournament on 2026-11-06. The first game was Pratt at
# St. Joseph's Brooklyn. The second was St. Joseph's Long Island vs Medgar Evers. The crew typed the names on the
# wrong sides.
def tourney_game(home, away):
    names, rosters = f.team_names(), f.team_rosters()
    return {"home": home, "away": away, "home_names": names[home], "away_names": names[away],
            "home_roster": rosters[home], "away_roster": rosters[away], "newcomers_home": [], "newcomers_away": []}


def box_lines(team, n):
    return [{"first": p.split()[0], "last": p.split()[-1], "abbr": p} for p in f.team_rosters()[team][:n]]


TOURNEY_SIDES = {"H": {"name": "St. Joseph's Long Island", "id": "MEDGAR"}, "V": {"name": "Medgar Evers", "id": "SJLI"}}


def test_feed_from_another_tournament_game_is_rejected():
    lines = {"H": box_lines("Medgar Evers", 8), "V": box_lines("St. Joseph's Long Island", 9)}
    assert f.feed_is_game(tourney_game("Medgar Evers", "St. Joseph's Long Island"), TOURNEY_SIDES, lines)
    assert not f.feed_is_game(tourney_game("St. Joseph's Brooklyn", "Pratt"), TOURNEY_SIDES, lines)


def test_without_players_the_names_and_codes_decide():
    assert f.feed_is_game(tourney_game("Medgar Evers", "St. Joseph's Long Island"), TOURNEY_SIDES, {})
    # "St. Joseph's Long Island" shares only generic words with St. Joseph's Brooklyn's names.
    assert not f.feed_is_game(tourney_game("St. Joseph's Brooklyn", "Pratt"), TOURNEY_SIDES, {})
    # A source's longer name still matches: Wis.-Platteville, University of Wisconsin-Platteville.
    game = tourney_game("UW-Platteville", "Hope")
    assert f.feed_is_game(game, {"H": {"name": "Wisconsin-Platteville"}, "V": {"name": "Hope College"}}, {})


def test_a_team_with_no_player_on_the_feed_is_not_playing():
    # Principia's tournament, 2026-11-07: the host's feed showed Aurora vs Westminster (MO). Aurora's players alone
    # made it count for the phantom "Aurora at Principia" too, so both lists showed each Aurora line twice.
    lines = {"H": box_lines("Aurora", 8), "V": box_lines("Westminster (MO)", 7)}
    sides = {"H": {"name": "Aurora"}, "V": {"name": "Westminster"}}
    assert f.feed_is_game(tourney_game("Aurora", "Westminster (MO)"), sides, lines)
    assert not f.feed_is_game(tourney_game("Principia", "Aurora"), sides, lines)
    # One side's lines missing: the rule waits for both sides.
    assert f.feed_is_game(tourney_game("Principia", "Aurora"), sides, {"H": box_lines("Aurora", 8)})


def test_lines_a_crew_named_after_the_other_team_are_dropped():
    # Rhodes's box score for Babson at Dallas, 2026-11-14, named six Babson players after Rhodes players with the
    # same jersey numbers. Menendez had 23 points for Babson and 7 for Rhodes.
    game = {**tourney_game("Babson", "Rhodes"), "date": "2026-11-14", "neutral": True}

    def stats(lines, pts):
        return [{**line, "min": 20, "pts": pts, "reb": 2, "ast": 1, "stl": 0, "blk": 0, "to": 1, "pf": 1, "fgm": 3, "fga": 6,
                 "ftm": 0, "fta": 0, "oreb": 1, "dreb": 1} for line in lines]
    menendez = {"first": "Macy", "last": "Menendez", "abbr": "Menendez , Macy"}
    assert "Macy Menendez" in f.team_rosters()["Rhodes"] and "Macy Menendez" not in f.team_rosters()["Babson"]
    lines = {"H": stats(box_lines("Babson", 8) + [menendez], 10), "V": stats(box_lines("Rhodes", 8), 6)}
    sides = {"H": {"name": "Babson", "id": "BAB"}, "V": {"name": "Rhodes", "id": "RHO"}}
    result = f.box_result(game, 83, 52, sides, lines)
    assert (result["home"], result["away"]) == (83, 52)
    assert [x["team"] for x in result["top"] if x["name"] == "Macy Menendez"] in ([], ["Rhodes"])
    assert len([x for x in result["top"] if x["team"] == "Babson"]) == 8
    # With one roster unpublished, the rule waits: the line stays.
    kept = f.box_result({**game, "away_roster": []}, 83, 52, sides, lines)
    assert len([x for x in kept["top"] if x["team"] == "Babson"]) == 9


SHARED = json.loads((Path(__file__).parent / "fixtures" / "shared_last_names.json").read_text())


def shared_game(number, first=99):
    """A game of SHARED as (the slate's game, the feed's sides, the feed's lines), with the first players of each side."""
    g = SHARED["games"][number]
    game = {"home": g["home"], "away": g["away"], "home_names": [g["home"]], "away_names": [g["away"]],
            "home_roster": SHARED["rosters"].get(g["home"], []), "away_roster": SHARED["rosters"].get(g["away"], [])}
    lines = {k: [{"first": "", "last": "", "abbr": n} for n in g["players"][k][:first]] for k in "HV"}
    return game, {"H": {"name": g["home"]}, "V": {"name": g["away"]}}, lines


def test_shared_last_names_do_not_make_another_game_ours():
    for ours, other in ((0, 1), (2, 3)):
        assert not f.feed_is_game(shared_game(ours)[0], *shared_game(other)[1:])


def test_the_real_game_counts_from_its_first_players_on():
    for number, first in ((0, 99), (0, 3), (2, 99), (2, 3)):
        game, sides, lines = shared_game(number, first)
        assert f.feed_is_game(game, sides, lines) and f.feed_is_game(game, {}, lines)
        assert f.feed_is_game(game, {"H": sides["V"], "V": sides["H"]}, {"H": lines["V"], "V": lines["H"]})


def test_a_box_score_with_half_wrong_names_needs_both_team_names():
    game, sides, lines = shared_game(0)
    for line in lines["H"][4:]:
        line["abbr"] = "Some Stranger"
    assert f.feed_is_game(game, sides, lines) and not f.feed_is_game(game, {}, lines)


def test_a_whole_name_in_the_last_name_field_still_matches_the_roster():
    # Cedar Crest at Gwynedd Mercy, 2026-11-06: the Presto page had no first names for the home team.
    game, sides, lines = shared_game(0)
    for line in lines["H"]:
        line["last"] = line["abbr"]
    assert f.feed_is_game(game, sides, lines)
    assert f.line_last({"first": "Ana", "last": "De La Cruz"}) == "cruz" and f.line_last({"abbr": ""}) == ""


def test_the_page_and_the_saved_finals_use_the_same_numbers():
    page = (Path(f.__file__).parent / "build_site.py").read_text()
    assert f"const OUR_SHARE={f.OUR_SHARE},OUR_SHARE_NAMED={f.OUR_SHARE_NAMED};" in page
    assert f"const CLOCK_WATCH_MS={f.CLOCK_WATCH // timedelta(minutes=1)}*60000" in (Path(f.__file__).parent / "live_card.js").read_text()
    assert f"const CLOCK_FINAL_MS={f.CLOCK_FINAL // timedelta(minutes=1)}*60000," in page


def test_players_outrank_names():
    # Right names, wrong players: the crew left the last game's teams on the feed.
    sides = {"H": {"name": "St. Joseph's Brooklyn"}, "V": {"name": "Pratt"}}
    lines = {"H": box_lines("Medgar Evers", 8), "V": box_lines("St. Joseph's Long Island", 9)}
    assert not f.feed_is_game(tourney_game("St. Joseph's Brooklyn", "Pratt"), sides, lines)
    # A roster not published yet (fewer than five players listed) leaves it to the names.
    game = {**tourney_game("St. Joseph's Brooklyn", "Pratt"), "home_roster": ["A B"], "away_roster": []}
    assert f.feed_is_game(game, sides, lines)


# Eastern Connecticut St. 95, Lasell 72 (2026-11-06): a Presto box score page. The first visiting row is rewritten
# in Eureka's template ("25 - Nudd,Marissa - F", with the name in a .player-name element).
PRESTO_URL = "https://laserpride.lasell.edu/sports/wbkb/2026-27/boxscores/20261106_h03q.xml"


def presto_page():
    return (Path(__file__).parent / "fixtures" / "presto_boxscore.html").read_text()


def test_presto_box_page():
    box = f.presto_box(presto_page())
    assert (box["status"], box["complete"]) == ("Final", True)
    assert box["sides"] == {"V": {"name": "Eastern Connecticut"}, "H": {"name": "Lasell"}}
    assert box["score"] == {"V": 95, "H": 72}
    nudd = box["lines"]["V"][0]
    assert (nudd["first"], nudd["last"], nudd["min"], nudd["pts"], nudd["fgm"], nudd["fga"], nudd["ftm"], nudd["fta"],
            nudd["oreb"], nudd["dreb"], nudd["reb"], nudd["ast"]) == ("Marissa", "Nudd", 37, 27, 10, 19, 6, 7, 3, 4, 7, 3)
    assert box["lines"]["H"][0]["first"] == "Bri" and box["lines"]["H"][0]["last"] == "Franklin"
    assert not any(line["last"].lower() in ("team", "totals") or line["first"].upper() == "STARTERS"
                   for side in "VH" for line in box["lines"][side])


def test_read_box_page_reads_presto_html_and_dates_it_by_the_link(monkeypatch):
    monkeypatch.setattr(f, "get", lambda *a, **k: presto_page())
    game = {"date": "2026-11-06", "home": "Lasell", "away": "Eastern Connecticut St.", "newcomers_home": [], "newcomers_away": []}
    result = f.read_box_page(game, PRESTO_URL)
    assert (result["home"], result["away"]) == (72, 95)
    assert result["top"][0]["team"] == "Eastern Connecticut St."
    assert f.presto_box_date(PRESTO_URL) == date(2026, 11, 6)
    assert f.read_box_page({**game, "date": "2026-11-07"}, PRESTO_URL) is None


def test_snapshot_orients_a_live_presto_score(monkeypatch):
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 11, 7, 1, 0, tzinfo=timezone.utc))
    box = f.presto_box(presto_page())
    box["status"], box["complete"] = "3rd Quarter", False
    game = {"home": "Lasell", "away": "Eastern Connecticut St.", "newcomers_home": [], "newcomers_away": []}
    assert f.snapshot(game, box) == {"home": 72, "away": 95, "status": "3rd Quarter", "at": "2026-11-07T01:00:00+00:00"}
    # At halftime the Chrome reader's start comes first. With none, the last halftime snapshot's start stays. With
    # neither, this pass's time stands, marked rough.
    box["status"] = "00:00 Q2"
    assert f.snapshot(game, dict(box, half_at="2026-11-07T00:58:00+00:00", half_rough=False))["half_at"] == "2026-11-07T00:58:00+00:00"
    first = f.snapshot(game, box)
    assert (first["half_at"], first["half_rough"]) == ("2026-11-07T01:00:00+00:00", True)
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 11, 7, 1, 5, tzinfo=timezone.utc))
    assert f.snapshot(dict(game, snapshot=first), box)["half_at"] == "2026-11-07T01:00:00+00:00"


def test_note_half_records_the_first_pass_at_halftime(monkeypatch):
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 12, 15, 23, 50, tzinfo=timezone.utc))
    game = {}
    f.note_half(game, {"HasStarted": True, "Period": 2, "ClockSeconds": 0, "Rules": {"PeriodMinutes": 10}})
    assert game["half_at"] == "2026-12-15T23:50:00+00:00"
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 12, 15, 23, 55, tzinfo=timezone.utc))
    f.note_half(game, {"HasStarted": True, "Period": 2, "ClockSeconds": 0, "Rules": {"PeriodMinutes": 10}})
    assert game["half_at"] == "2026-12-15T23:50:00+00:00"
    other = {}
    f.note_half(other, {"HasStarted": True, "Period": 2, "ClockSeconds": 40, "Rules": {"PeriodMinutes": 10}})
    assert other == {}


def test_a_cut_off_read_costs_one_game_not_the_finals_pass(monkeypatch, tmp_path):
    import http.client
    monkeypatch.setattr(f, "SLATES", tmp_path)
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 11, 7, 5, 0, tzinfo=timezone.utc))
    base = {"date": "2026-11-06", "tip": "2026-11-07T00:00:00Z", "neutral": False, "newcomers_home": [], "newcomers_away": []}
    games = [{**base, "id": "a", "home": "A", "away": "B", "feed": {"type": "sidearm", "url": "https://sidearmstats.com/a/wbball/game.json"}},
             {**base, "id": "c", "home": "C", "away": "D", "final": [70, 60], "box_read": True}]
    (tmp_path / "2026-11-06.json").write_text(json.dumps({"date": "2026-11-06", "games": games}))

    def cut_off(*a, **k):
        raise http.client.IncompleteRead(b"x", 10)
    monkeypatch.setattr(f, "get", cut_off)
    out = {"errors": []}
    f.record_finals(out, date(2026, 11, 7), {})
    assert len(out["errors"]) == 1 and "IncompleteRead" in out["errors"][0]
    assert json.loads((tmp_path / "2026-11-06.json").read_text())["games"][1]["final"] == [70, 60]


def test_a_final_the_game_cannot_have_yet_is_dropped(monkeypatch, tmp_path):
    # UW-Stevens Point vs St. Scholastica, 2026-11-07: a final from a 2026-10-27 build rode along in every slate
    # until the game day. A build and a finals pass both drop a final that predates 45 minutes after tipoff.
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 11, 7, 17, 0, tzinfo=timezone.utc))
    old = {"id": "2026-11-07-uwstevenspoint-at-stscholastica", "tip": "2026-11-07T19:00:00Z", "final": [64, 53],
           "top_lines": [{"team": "St. Norbert"}], "newcomer_games": [], "box_read": True}
    game = {"date": "2026-11-07", "home": "St. Scholastica", "away": "UW-Stevens Point", "neutral": True}
    built = f.build_slate(date(2026, 11, 7), [game], {}, {}, {}, {}, {"games": [old]})["games"][0]
    assert (built["final"], built["top_lines"], built["box_read"], built["tip"]) == (None, [], False, "2026-11-07T19:00:00Z")
    # The same stored final counts once the game can be over. A game with no tipoff keeps its final on its day.
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 11, 7, 19, 45, tzinfo=timezone.utc))
    assert f.build_slate(date(2026, 11, 7), [game], {}, {}, {}, {}, {"games": [old]})["games"][0]["final"] == [64, 53]
    assert f.final_can_exist({"date": "2026-11-07"}, date(2026, 11, 7)) and not f.final_can_exist({"date": "2026-11-08"}, date(2026, 11, 7))

    monkeypatch.setattr(f, "SLATES", tmp_path)
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 11, 7, 17, 0, tzinfo=timezone.utc))
    slate_game = {**old, "date": "2026-11-07", "home": "St. Scholastica", "away": "UW-Stevens Point", "neutral": True,
                  "newcomers_home": [], "newcomers_away": []}
    (tmp_path / "2026-11-07.json").write_text(json.dumps({"date": "2026-11-07", "games": [slate_game]}))
    f.record_finals({"errors": []}, date(2026, 11, 7), {})
    written = json.loads((tmp_path / "2026-11-07.json").read_text())["games"][0]
    assert written["final"] is None and written["box_read"] is False


def test_page_games_add_a_d3_game_the_stat_lab_list_lacks():
    # Hope vs Illinois Wesleyan on 2026-11-07 was a tournament's second-day game. The pages showed it as TBA (to be
    # announced) until the first day ended, so gameLeverages.json did not list it. Both pages list it now. The pair
    # joins once.
    day = date(2026, 11, 7)
    pages = {
        "Hope": [f.row(day, (15, 0, "America/New_York"), True, False, "Illinois Wesleyan University", {}, "", "", "https://www.iwusports.com/")],
        "Illinois Wesleyan": [f.row(day, (14, 0, "America/Chicago"), False, False, "Hope College", {}, "", "", "https://athletics.hope.edu/")],
        # A Division II opponent by name, and an exhibition, stay out.
        "Calvin": [f.row(day, (19, 0, "America/New_York"), True, False, "Indianapolis", {}, "", "")],
        "Ohio Wesleyan": [f.row(day, (13, 0, "America/New_York"), False, True, "Calvin (Exhibition)", {}, "", "")],
        # A placeholder row that links the host's site, and a host's listing of another game, name no opponent.
        "Benedictine": [f.row(day, (12, 0, "America/Chicago"), False, True, "WashU Tournament", {}, "", "", "http://washubears.com/")],
        "WashU": [f.row(day, (12, 0, "America/Chicago"), False, True, "Benedictine (Ill.) vs. Central College", {}, "", "")],
        # A neutral row whose link points at the tournament host (Principia) names a Westminster as the
        # opponent.
        "Aurora": [f.row(day, (14, 0, "America/Chicago"), False, True, "Westminster University", {}, "", "", "http://principiaathletics.com")],
        "Principia": [], "Westminster (MO)": [], "Westminster (PA)": [],
        # An undecided second-day opponent that links one of the two names the host (Dickinson, 2026-11-21).
        "Dickinson": [f.row(day, (13, 0, "America/New_York"), False, True, "Messiah or Gwynedd Mercy", {}, "", "", "http://gomessiah.com")],
        "Messiah": [],
    }
    schools = {t: {"team": t, "type": "Sidearm", "schedule": f"https://{t.lower().replace(' ', '')}.example/", "tz": "America/New_York"} for t in pages}
    schools["Hope"]["schedule"] = "https://athletics.hope.edu/sports/womens-basketball/schedule"
    schools["Illinois Wesleyan"]["schedule"] = "https://www.iwusports.com/sports/womens-basketball/schedule"
    schools["WashU"]["schedule"] = "https://washubears.com/sports/womens-basketball/schedule"
    schools["Principia"]["schedule"] = "https://principiaathletics.com/sports/womens-basketball/schedule"
    schools["Messiah"]["schedule"] = "https://gomessiah.com/sports/womens-basketball/schedule"
    ranks = {"Hope": 6, "Illinois Wesleyan": 41}
    games = f.page_games(day, schools, pages, [], ranks, MEMBERS)
    assert [(g["home"], g["away"], g["neutral"], g["home_rank"], g["away_rank"], g["pregame_wp"]) for g in games] == \
        [("Hope", "Illinois Wesleyan", False, 6, 41, 0.5)]
    # A game the Stat Lab already lists is not added again.
    assert f.page_games(day, schools, pages, [{"home": "Hope", "away": "Illinois Wesleyan"}], ranks, MEMBERS) == []


# ---------------------------------------------------------------- postponed games, projected pairings

HENDRIX_ROW = """<li class="sidearm-schedule-game sidearm-schedule-home-game sidearm-schedule-game-completed">
<div class="sidearm-schedule-game-row"><div class="sidearm-schedule-game-details"><div>
<span class="sidearm-schedule-game-opponent-date flex-item-1"><span>Nov 7 (Sat)</span></span><span>/</span>
<span class="sidearm-schedule-game-result-final">Final</span></div></div>
<div class="sidearm-schedule-game-opponent-text"><span class="sidearm-schedule-game-opponent-name">
<a aria-label="Rhodes College on November 7 1:00 PM" href="http://www.rhodeslynx.com/">Rhodes College</a></span></div>
<div class="sidearm-schedule-game-result "><span>Postponed</span></div></div></li>"""


def test_sidearm_result_reads_postponed_not_the_final_label(monkeypatch):
    # Hendrix vs Rhodes, 2026-11-07: the row has a result-final element that says Final before the result
    # "Postponed".
    monkeypatch.setattr(f, "get", lambda *a, **k: HENDRIX_ROW)
    r = f.sidearm_rows("https://hendrixwarriors.com/sports/womens-basketball/schedule", "America/Chicago")[0]
    assert (r["opponent"], r["result"]) == ("Rhodes College", "Postponed")
    assert f.off_status(r) == "Postponed"
    assert f.off_status({"result": "Cancelled"}) == "Canceled" and f.off_status({"result": "W, 70-62"}) is None


def test_postponed_on_either_page_wins_over_canceled():
    # Centenary (NJ) at Franklin & Marshall, 2026-12-04: F&M's page said Canceled, Centenary's said Postponed.
    canceled, postponed, time = {"result": "Canceled"}, {"result": "Postponed"}, {"result": ""}
    assert f.game_off_status(canceled, postponed) == "Postponed"
    assert f.game_off_status(postponed, canceled) == "Postponed"
    assert f.game_off_status(canceled, time) == "Canceled"
    assert f.game_off_status(None, canceled) == "Canceled"
    assert f.game_off_status(time, None) is None


def test_a_full_run_keeps_the_final_from_the_clock_and_its_state():
    game = {"date": "2026-11-07", "home": "Hendrix", "away": "Rhodes", "neutral": False}
    end = {"at": "2026-11-07T20:00:00+00:00", "read": [70, 60, 4, "{}"], "final": True}
    old = {"id": "2026-11-07-rhodes-at-hendrix", "final": [70, 60], "clock_end": end}
    built = f.build_slate(date(2026, 11, 7), [game], {}, {}, {}, {}, {"games": [old]})["games"][0]
    assert (built["final"], built["clock_end"]) == ([70, 60], end)


def test_a_postponed_game_shows_no_final_and_the_finals_pass_skips_it(monkeypatch, tmp_path):
    day = date(2026, 11, 7)
    pages = {"Hendrix": [f.row(day, (13, 0, "America/Chicago"), True, False, "Rhodes College", {}, "Postponed", "")]}
    game = {"date": "2026-11-07", "home": "Hendrix", "away": "Rhodes", "neutral": False, "pregame_margin": 18.0, "pregame_wp": 0.949}
    old = {"id": "2026-11-07-rhodes-at-hendrix", "final": [70, 60], "box_read": True, "top_lines": [{"team": "Hendrix"}], "newcomer_games": []}
    built = f.build_slate(day, [game], {}, pages, {}, {}, {"games": [old]})["games"][0]
    assert (built["off"], built["final"], built["box_read"], built["modeled"]) == ("Postponed", None, False, True)
    # The finals pass reads nothing for it and drops any final it still has.
    monkeypatch.setattr(f, "SLATES", tmp_path)
    monkeypatch.setattr(f, "get", lambda *a, **k: (_ for _ in ()).throw(AssertionError("read a postponed game")))
    slate_game = {**built, "feed": {"type": "sidearm", "url": "https://sidearmstats.com/hendrix/wbball/game.json"}, "final": [70, 60],
                  "newcomers_home": [], "newcomers_away": []}
    (tmp_path / "2026-11-07.json").write_text(json.dumps({"date": "2026-11-07", "games": [slate_game]}))
    out = {"errors": []}
    f.record_finals(out, day, {})
    written = json.loads((tmp_path / "2026-11-07.json").read_text())["games"][0]
    assert out["errors"] == [] and written["final"] is None


def test_page_games_are_unmodeled_and_stat_lab_games_are_modeled():
    day = date(2026, 11, 7)
    added = {"date": "2026-11-07", "home": "UW-Platteville", "away": "Ohio Wesleyan", "neutral": True, "pregame_wp": 0.5,
             "pregame_margin": 0.0, "modeled": False}
    priced = {"date": "2026-11-07", "home": "Roanoke", "away": "William Peace", "neutral": False, "pregame_wp": 0.59, "pregame_margin": 2.5}
    built = f.build_slate(day, [added, priced], {}, {}, {}, {}, {})["games"]
    assert [g["modeled"] for g in built] == [False, True]


def test_slate_games_carry_the_ripple_teams_from_the_stat_lab():
    day = date(2026, 11, 28)
    game = {"date": "2026-11-28", "home": "Trine", "away": "WashU", "neutral": False, "pregame_wp": 0.534,
            "pregame_margin": 0.9, "ripple": ["Trine", "WashU"]}
    plain = {"date": "2026-11-28", "home": "Roanoke", "away": "William Peace", "neutral": False, "pregame_wp": 0.59,
             "pregame_margin": 2.5}
    built = f.build_slate(day, [game, plain], {}, {}, {}, {}, {})["games"]
    assert {g["home"]: g["ripple"] for g in built} == {"Trine": ["Trine", "WashU"], "Roanoke": []}


def widener_pages():
    day = date(2026, 11, 7)
    return {
        "Salisbury": [f.row(day, (15, 0, "America/New_York"), False, True, "Widener", {}, "L, 60-85", "", "https://widenerpride.com/")],
        "Marywood": [f.row(day, None, False, True, "Centenary University", {}, "Final", "", "https://centenarycyclones.com/")],
        "Widener": [f.row(day, None, True, False, "Centenary vs Marywood", {}, "Final", ""),
                    f.row(day, None, True, False, "Salisbury", {}, "Final", "", "https://suseagulls.com/")],
        "Centenary (NJ)": [f.row(day, (13, 0, "America/New_York"), False, True, "Marywood University", {}, "L, 49-70", "", "https://marywoodpacers.com/")],
    }


WIDENER_SCHOOLS = {t: {"team": t, "type": "Sidearm", "schedule": f"https://{s}/sports/womens-basketball/schedule", "tz": "America/New_York"}
                   for t, s in (("Salisbury", "suseagulls.com"), ("Marywood", "marywoodpacers.com"), ("Widener", "widenerpride.com"),
                                ("Centenary (NJ)", "centenarycyclones.com"))}


def test_a_projected_pairing_both_pages_contradict_is_left_out():
    # Salisbury at Marywood, 2026-11-07, from the Stat Lab's list. Salisbury's page said Widener, and Marywood's
    # said Centenary. Both of those pages named them back.
    day, pages = date(2026, 11, 7), widener_pages()
    resolve = f.opponent_resolver(WIDENER_SCHOOLS, MEMBERS)
    assert f.contradicted({"home": "Marywood", "away": "Salisbury"}, day, pages, resolve)
    # The games the pages agree on stay, and so does a game one page lists under a name nobody resolves.
    assert not f.contradicted({"home": "Widener", "away": "Salisbury"}, day, pages, resolve)
    assert not f.contradicted({"home": "Marywood", "away": "Centenary (NJ)"}, day, pages, resolve)
    pages["Salisbury"] = [f.row(day, None, False, True, "Marywood Pacers (exact name unknown)", {}, "", "")]
    assert not f.contradicted({"home": "Marywood", "away": "Salisbury"}, day, pages, resolve)
    # A team with no row that day is not contradicted.
    assert not f.contradicted({"home": "Marywood", "away": "Hope"}, day, pages, resolve)


YORK_SCHOOLS = {t: {"team": t, "type": "Sidearm", "schedule": f"https://{s}/sports/womens-basketball/schedule", "tz": "America/New_York"}
                for t, s in (("Mary Washington", "umweagles.com"), ("DeSales", "athletics.desales.edu"), ("TCNJ", "tcnjathletics.com"),
                             ("York (PA)", "ycpspartans.com"), ("Colorado College", "cctigers.com"))}


def test_a_page_name_from_team_names_csv_resolves():
    # Mary Washington's page listed "The College of New Jersey" (TCNJ) on 2026-11-14. The name TCNJ never
    # matched it. So the Stat Lab's projected Mary Washington at DeSales pairing stood while the pages said
    # TCNJ and York (PA).
    day = date(2026, 11, 14)
    resolve = f.opponent_resolver(YORK_SCHOOLS, MEMBERS)
    assert resolve(f.row(day, None, False, True, "The College of New Jersey", {}, "", "")) == "TCNJ"
    # A neutral row's link counts when the name fits one of the school's names.
    assert resolve(f.row(day, None, False, True, "The College of New Jersey", {}, "", "", "https://tcnjathletics.com/")) == "TCNJ"
    # An alias keeps its "College": a page's bare "Colorado" is not Colorado College.
    assert resolve(f.row(day, None, False, True, "Colorado College", {}, "", "")) == "Colorado College"
    assert resolve(f.row(day, None, False, True, "Colorado", {}, "", "")) is None
    pages = {"Mary Washington": [f.row(day, (15, 0, "America/New_York"), False, True, "The College of New Jersey", {}, "", "")],
             "DeSales": [f.row(day, (13, 0, "America/New_York"), False, False, "York College (PA)", {}, "W, 59-52", "")],
             "TCNJ": [f.row(day, (15, 0, "America/New_York"), False, True, "Mary Washington", {}, "", "")],
             "York (PA)": [f.row(day, (13, 0, "America/New_York"), True, False, "DeSales", {}, "L, 52-59", ""),
                           f.row(day, (15, 0, "America/New_York"), True, False, "TCNJ vs. Mary Washington", {}, "", "")]}
    assert f.contradicted({"home": "DeSales", "away": "Mary Washington"}, day, pages, resolve)
    assert not f.contradicted({"home": "TCNJ", "away": "Mary Washington"}, day, pages, resolve)


def test_a_game_neither_schedule_page_lists_is_left_out():
    # Massey listed Buena Vista at North Central (MN) on 2026-11-10. Both pages showed only Nov 7 and Nov 14.
    day, other = date(2026, 11, 10), date(2026, 11, 14)
    pages = {"Buena Vista": [f.row(other, None, False, False, "Carleton College", {}, "", "")],
             "North Central (MN)": [f.row(other, None, True, False, "Trinity Bible College", {}, "", "")]}
    g = {"date": "2026-11-10", "home": "North Central (MN)", "away": "Buena Vista"}
    assert f.unlisted(g, day, pages)
    notes = []
    resolve = f.opponent_resolver({}, MEMBERS)
    assert f.place_games([g], [day], pages, resolve, notes) == {day: []}
    assert notes == ["Buena Vista at North Central (MN) 2026-11-10: neither schedule page lists a game that day, left out"]
    # A page that failed to load keeps the game, and so does a row that day with a TBA opponent.
    assert not f.unlisted(g, day, {**pages, "Buena Vista": []})
    tba = {**pages, "Buena Vista": pages["Buena Vista"] + [f.row(day, None, False, True, "TBA", {}, "", "")]}
    assert not f.unlisted(g, day, tba)
    # An exhibition row that day does not count as a
    # listing.
    exhib = {**pages, "Buena Vista": pages["Buena Vista"] + [f.row(day, None, True, False, "Alumni", {}, "", "Exhibition")]}
    assert f.unlisted(g, day, exhib)


# ---------------------------------------------------------------- the Mac's Presto cache

PRESTO_SCHOOL = {"team": "Lasell", "type": "Presto", "schedule": "https://laserpride.lasell.edu/sports/wbkb/2025-26/schedule", "tz": "America/New_York"}


def refused(*a, **k):
    import urllib.error
    raise urllib.error.HTTPError(a[0] if a else "", 405, "Not Allowed", {}, None)


def test_schedule_rows_fall_back_to_the_macs_copy_when_presto_refuses(monkeypatch):
    day = date(2026, 11, 6)
    cache = {"pages": {"Lasell": [f.row_to_json(f.row(day, (19, 0, "America/New_York"), True, False, "Emerson", {}, "W, 70-60", ""))]}}
    monkeypatch.setattr(f, "_presto_cache", cache)
    monkeypatch.setattr(f, "get", refused)
    rows = f.schedule_rows(PRESTO_SCHOOL)
    assert [(r["day"], r["time"], r["opponent"]) for r in rows] == [(day, (19, 0, "America/New_York"), "Emerson")]
    # A Sidearm page, and a Presto school the Mac has no copy of, still raise.
    with pytest.raises(f.FETCH_ERRORS):
        f.schedule_rows({**PRESTO_SCHOOL, "team": "Emerson"})
    with pytest.raises(f.FETCH_ERRORS):
        f.schedule_rows({**PRESTO_SCHOOL, "type": "Sidearm"})
    # The Mac's own run never reads the cache.
    with pytest.raises(f.FETCH_ERRORS):
        f.schedule_rows(PRESTO_SCHOOL, fallback=False)


def test_read_presto_page_uses_the_cached_box_when_presto_refuses(monkeypatch):
    box = f.presto_box(presto_page())
    game = {"date": "2026-11-06", "home": "Lasell", "away": "Emerson", "neutral": False}
    at = f.now().isoformat(timespec="seconds")
    monkeypatch.setattr(f, "_presto_cache", {"boxes": {PRESTO_URL: {"at": at, "box": box}}})
    monkeypatch.setattr(f, "get", refused)
    assert f.read_presto_page(game, PRESTO_URL)["score"] == box["score"]
    # A score in progress counts only while the Mac's copy is fresh. A final counts at any age.
    stale = (f.now() - f.PRESTO_CACHE_LIVE - f.timedelta(minutes=1)).isoformat(timespec="seconds")
    monkeypatch.setattr(f, "_presto_cache", {"boxes": {PRESTO_URL: {"at": stale, "box": {**box, "complete": False}}}})
    with pytest.raises(f.FETCH_ERRORS):
        f.read_presto_page(game, PRESTO_URL)
    monkeypatch.setattr(f, "_presto_cache", {"boxes": {PRESTO_URL: {"at": stale, "box": box}}})
    assert f.read_presto_page(game, PRESTO_URL)["complete"] is True


def test_presto_snapshot_writes_rows_and_boxes_for_unread_games(monkeypatch, tmp_path):
    schedule = (FIX / "presto_willamette_2025.html").read_text()

    def served(url, *a, **k):
        if "/boxscores/" in url:
            return presto_page()
        if "schedule" in url:
            return schedule
        raise AssertionError(url)
    monkeypatch.setattr(f, "get", served)
    monkeypatch.setattr(f, "load_schools", lambda: {"Lasell": PRESTO_SCHOOL, "Hope": {"team": "Hope", "type": "Sidearm", "schedule": "https://x/", "tz": "America/New_York"}})
    monkeypatch.setattr(f, "SLATES", tmp_path)
    monkeypatch.setattr(f, "PRESTO_CACHE", tmp_path / "presto_cache.json")
    monkeypatch.setattr(f, "EXTRA", tmp_path / "none.json")
    monkeypatch.setattr(f, "_presto_cache", None)
    monkeypatch.setattr(f, "TODAY", "2026-11-06")
    games = [{"id": "a", "date": "2026-11-06", "home": "Lasell", "away": "Emerson", "neutral": False, "link": PRESTO_URL},
             {"id": "b", "date": "2026-11-06", "home": "Lasell", "away": "Hope", "neutral": False, "boxscore": PRESTO_URL.replace("h03q", "zzzz"), "box_read": True}]
    (tmp_path / "2026-11-06.json").write_text(json.dumps({"date": "2026-11-06", "games": games}))
    out = f.presto_snapshot()
    cache = json.loads((tmp_path / "presto_cache.json").read_text())
    assert out["errors"] == [] and set(cache["pages"]) == {"Lasell"} and list(cache["boxes"]) == [PRESTO_URL]
    assert cache["boxes"][PRESTO_URL]["box"]["complete"] is True
    assert f.row_from_json(cache["pages"]["Lasell"][0])["day"].year in (2025, 2026)


def test_page_games_skip_a_scrimmage_the_other_page_labels():
    # Merchant Marine at Lehman, 2026-11-07: Lehman's row said nothing, Merchant Marine's said "Lehman (Scrimmage)".
    day = date(2026, 11, 7)
    pages = {
        "Lehman": [f.row(day, None, True, False, "United States Merchant Marine Academy", {}, "", "", "http://www.usmmasports.com/")],
        "Merchant Marine": [f.row(day, (11, 0, "America/New_York"), False, False, "Lehman (Scrimmage)", {}, "Final", "", "http://www.lehmanathletics.com/")],
    }
    schools = {"Lehman": {"team": "Lehman", "type": "Sidearm", "schedule": "https://lehmanathletics.com/sports/womens-basketball/schedule", "tz": "America/New_York"},
               "Merchant Marine": {"team": "Merchant Marine", "type": "Sidearm", "schedule": "https://usmmasports.com/sports/womens-basketball/schedule", "tz": "America/New_York"}}
    assert f.page_games(day, schools, pages, [], {}, MEMBERS) == []
    # Without the label, the same pair joins once.
    pages["Merchant Marine"][0]["exhibition"] = False
    assert [(g["home"], g["away"]) for g in f.page_games(day, schools, pages, [], {}, MEMBERS)] == [("Lehman", "Merchant Marine")]


def test_a_game_the_pages_date_differently_moves_or_goes():
    # The Stat Lab listed La Verne vs Pacific on 2026-11-07 and 11-08. La Verne's page said Sunday the 8th.
    nov7, nov8 = date(2026, 11, 7), date(2026, 11, 8)
    pages = {"La Verne": [f.row(nov8, (11, 0, "America/Los_Angeles"), True, False, "Pacific University", {}, "", "", "http://www.goboxers.com/")],
             "Pacific": []}
    schools = {"La Verne": {"team": "La Verne", "type": "Sidearm", "schedule": "https://leopardathletics.com/x", "tz": "America/Los_Angeles"},
               "Pacific": {"team": "Pacific", "type": "Sidearm", "schedule": "https://goboxers.com/x", "tz": "America/Los_Angeles"}}
    resolve = f.opponent_resolver(schools, MEMBERS)
    game = {"date": "2026-11-07", "home": "La Verne", "away": "Pacific", "neutral": False}
    assert f.rescheduled(game, nov7, pages, resolve) == nov8
    # With the pair on the 8th in the list too, the 7th copy goes. Alone, it moves to the 8th.
    notes = []
    twice = f.place_games([game, {**game, "date": "2026-11-08"}], [nov7, nov8], pages, resolve, notes)
    assert ([g["date"] for g in twice[nov7]], [g["date"] for g in twice[nov8]]) == ([], ["2026-11-08"]) and "left out" in notes[0]
    once = f.place_games([game], [nov7, nov8], pages, resolve, [])
    assert ([g["date"] for g in once[nov7]], [g["date"] for g in once[nov8]]) == ([], ["2026-11-08"])
    # A page that lists the partner on the day, or says nothing, leaves the game where the list has it.
    pages["La Verne"].append(f.row(nov7, None, True, False, "Pacific University", {}, "", "", "http://www.goboxers.com/"))
    assert f.rescheduled(game, nov7, pages, resolve) is None
    assert f.rescheduled(game, nov7, {"La Verne": [], "Pacific": []}, resolve) is None
    # A row more than three days off is another game.
    far = {"La Verne": [f.row(date(2026, 11, 20), None, True, False, "Pacific University", {}, "", "", "http://www.goboxers.com/")]}
    assert f.rescheduled(game, nov7, far, resolve) is None


def host_schools():
    return {t: {"team": t, "type": "Sidearm", "schedule": f"https://{site}/sports/womens-basketball/schedule", "tz": "America/New_York"}
            for t, site in [("Christopher Newport", "www.cnusports.com"), ("SUNY Cobleskill", "fightingtigers.cobleskill.edu"),
                            ("Susquehanna", "suriverhawks.com")]}


def host_pages(cnu_link="http://www.sidearmstats.com/cnu/wbball", host_row=True):
    day = date(2026, 11, 7)
    base = {"day": day, "time": (20, 0, "America/New_York"), "exhibition": False, "result": None, "score": None, "status": ""}
    pages = {"Christopher Newport": [{**base, "opponent": "SUNY Cobleskill", "neutral": True, "home": False, "links": {"live_stats": cnu_link}}],
             "SUNY Cobleskill": [{**base, "opponent": "Christopher Newport", "neutral": True, "home": False,
                                  "links": {"live_stats": "https://suriverhawks.com/sidearmstats/wbball/summary"}}],
             "Susquehanna": [{**base, "opponent": "St. John Fisher", "neutral": False, "home": True,
                              "links": {"live_stats": "https://suriverhawks.com/sidearmstats/wbball/summary"}}]}
    if host_row:
        pages["Susquehanna"].append({**base, "opponent": "SUNY Cobleskill vs. Christopher Newport", "neutral": True, "home": False,
                                     "links": {"live_stats": "https://suriverhawks.com/sidearmstats/wbball/summary"}})
    return pages


def feeds_by_client(monkeypatch):
    f._feed_cache.clear()
    clients = {"cnusports": "cnu", "cobleskill": "cobleskill", "suriverhawks": "susquehanna"}
    monkeypatch.setattr(f, "get", lambda url, **k: 'var client_shortname = "' + next(v for k, v in clients.items() if k in url) + '";')


def test_a_host_listing_of_a_vs_b_gives_the_neutral_game_its_feed(monkeypatch):
    # Christopher Newport vs SUNY Cobleskill at Susquehanna, 2026-11-07: Christopher Newport's page linked its own idle
    # feed. Cobleskill's page and Susquehanna's "SUNY Cobleskill vs. Christopher Newport" row linked the host's feed.
    feeds_by_client(monkeypatch)
    schools, pages = host_schools(), host_pages()
    hosted = f.host_listings(date(2026, 11, 7), pages, schools)
    assert list(hosted) == [frozenset({"Christopher Newport", "SUNY Cobleskill"})]
    assert f.host_listings(date(2026, 11, 8), pages, schools) == {}
    game = {"date": "2026-11-07", "home": "Christopher Newport", "away": "SUNY Cobleskill", "neutral": True}
    built = f.build_slate(date(2026, 11, 7), [game], schools, pages, {}, {}, {}, hosted=hosted)["games"][0]
    assert built["feed"] == {"type": "sidearm", "url": "https://sidearmstats.com/susquehanna/wbball/game.json"}
    assert built["link"] == "https://suriverhawks.com/sidearmstats/wbball/summary"
    assert [a["feed"]["url"] for a in built["alt_feeds"]] == ["https://sidearmstats.com/cnu/wbball/game.json"]
    # Without the host's row, the away page's link to a site that is neither team's own still wins for a neutral game.
    built = f.build_slate(date(2026, 11, 7), [game], schools, pages, {}, {}, {})["games"][0]
    assert built["feed"]["url"] == "https://sidearmstats.com/susquehanna/wbball/game.json"
    # A home game keeps the home page's link first and keeps the rest as alternatives.
    built = f.build_slate(date(2026, 11, 7), [dict(game, neutral=False)], schools, pages, {}, {}, {})["games"][0]
    assert built["feed"]["url"] == "https://sidearmstats.com/cnu/wbball/game.json"
    assert [a["feed"]["url"] for a in built["alt_feeds"]] == ["https://sidearmstats.com/susquehanna/wbball/game.json"]


def test_the_finals_pass_tries_the_alternative_feeds(monkeypatch):
    game = {"home": "Christopher Newport", "away": "SUNY Cobleskill", "date": "2026-11-07", "link": "http://www.sidearmstats.com/cnu/wbball",
            "feed": {"type": "sidearm", "url": "https://sidearmstats.com/cnu/wbball/game.json"},
            "alt_feeds": [{"feed": {"type": "sidearm", "url": "https://sidearmstats.com/susquehanna/wbball/game.json"},
                           "link": "https://suriverhawks.com/sidearmstats/wbball/summary"}]}
    live = {"Game": {"HasStarted": True, "Date": "11/7/2026", "HomeTeam": {"Name": "SUNY Cobleskill"}, "VisitingTeam": {"Name": "Christopher Newport"}}}
    seen = []

    def get(url, **k):
        seen.append(url)
        if "susquehanna" in url:
            return live
        raise f.FETCH_ERRORS[0]("404")
    monkeypatch.setattr(f, "get", get)
    found, full = f.find_sibling(game, date(2026, 11, 7))
    assert full is live
    assert found == game["alt_feeds"][0]["feed"]
    assert seen[:2] == ["https://sidearmstats.com/cnu/wbball2/game.json", "https://sidearmstats.com/cnu/wbball3/game.json"]
    f.adopt_feed(game, found)
    assert (game["feed"], game["link"]) == (found, "https://suriverhawks.com/sidearmstats/wbball/summary")


def test_the_finals_pass_tries_the_home_schools_own_feed_last(monkeypatch):
    # TCNJ's schedule linked sidearmstats/wbb, which showed a 2021 game. The crew ran the game on wbball (2026-12-12).
    game = {"home": "TCNJ", "away": "Montclair St.", "date": "2026-12-12", "neutral": False,
            "feed": {"type": "sidearm", "url": "https://sidearmstats.com/tcnj/wbb/game.json"}, "alt_feeds": []}
    live = {"Game": {"HasStarted": True, "Date": "12/12/2026", "HomeTeam": {"Name": "TCNJ"},
                     "VisitingTeam": {"Name": "Montclair State"}}}
    house = {"type": "sidearm", "url": "https://sidearmstats.com/tcnj/wbball/game.json"}
    seen = []

    def get(url, **k):
        seen.append(url)
        if url.startswith(house["url"]):
            return live
        raise f.FETCH_ERRORS[0]("404")
    monkeypatch.setattr(f, "get", get)
    monkeypatch.setattr(f, "house_feed", lambda school: house if school and school["team"] == "TCNJ" else None)
    monkeypatch.setattr(f, "_SCHOOLS", {"TCNJ": {"team": "TCNJ", "type": "Sidearm"}})
    assert f.find_sibling(game, date(2026, 12, 12)) == (house, live)
    f.adopt_feed(game, house)
    assert game["feed"] == house and game["passed_over"] == ["https://sidearmstats.com/tcnj/wbb/game.json"]
    assert seen[-2:] == [house["url"], house["url"] + "?detail=full"] and seen[:2] == ["https://sidearmstats.com/tcnj/wbb2/game.json",
                                                     "https://sidearmstats.com/tcnj/wbb3/game.json"]


def test_get_treats_a_waf_challenge_as_a_fetch_error(monkeypatch):
    # Presto's CloudFront answers a JavaScript challenge after about six requests a minute (2026-11-08). The
    # challenge is status 202 with x-amzn-waf-action, or a 200 with a short page that loads challenge.js. Neither
    # may pass as the page.
    import contextlib

    class Resp:
        def __init__(self, status, headers, body):
            self.status, self.headers, self._body = status, headers, body

        def read(self):
            return self._body

    answers = iter([Resp(202, {"x-amzn-waf-action": "challenge"}, b""),
                    Resp(200, {}, b"<html><script src='https://x.token.awswaf.com/challenge.js'></script></html>"),
                    Resp(200, {}, b"<html>" + b"x" * 6000 + b"</html>")])
    monkeypatch.setattr(f.urllib.request, "urlopen", lambda req, timeout=30: contextlib.nullcontext(next(answers)))
    with pytest.raises(f.http.client.HTTPException, match="WAF challenge from delhibroncos.com"):
        f.get("https://delhibroncos.com/sports/wbkb/2026-27/boxscores/20261108_ppt8.xml")
    with pytest.raises(f.http.client.HTTPException):
        f.get("https://delhibroncos.com/sports/wbkb/2026-27/schedule")
    assert len(f.get("https://delhibroncos.com/sports/wbkb/2026-27/schedule")) == 6013


def test_presto_snapshot_paces_requests_and_keeps_old_copies(monkeypatch, tmp_path):
    # Box scores of games past tipoff first, then the schedule pages of schools with games, then the rest. A failed
    # or empty read keeps the last copy. PRESTO_BUDGET caps the run.
    schedule = (FIX / "presto_willamette_2025.html").read_text()
    seen, sleeps = [], []

    def served(url, *a, **k):
        seen.append(url)
        if "idle" in url:
            raise f.http.client.HTTPException("WAF challenge from idle")
        if "/boxscores/" in url:
            return presto_page()
        return schedule
    monkeypatch.setattr(f, "get", served)
    monkeypatch.setattr(f.time, "sleep", lambda s: sleeps.append(s))
    idle = {"team": "Idle", "type": "Presto", "schedule": "https://idle.example/sports/wbkb/2026-27/schedule", "tz": "America/New_York"}
    other = {"team": "Other", "type": "Presto", "schedule": "https://other.example/sports/wbkb/2026-27/schedule", "tz": "America/New_York"}
    monkeypatch.setattr(f, "load_schools", lambda: {"Lasell": PRESTO_SCHOOL, "Idle": idle, "Other": other})
    monkeypatch.setattr(f, "SLATES", tmp_path)
    monkeypatch.setattr(f, "PRESTO_CACHE", tmp_path / "presto_cache.json")
    monkeypatch.setattr(f, "EXTRA", tmp_path / "none.json")
    monkeypatch.setattr(f, "_presto_cache", None)
    monkeypatch.setattr(f, "TODAY", "2026-11-06")
    (tmp_path / "presto_cache.json").write_text(json.dumps({"fetched_at": "x", "pages": {"Idle": [{"old": True}]}, "boxes": {}}))
    games = [{"id": "a", "date": "2026-11-06", "home": "Lasell", "away": "Emerson", "neutral": False, "link": PRESTO_URL}]
    (tmp_path / "2026-11-06.json").write_text(json.dumps({"date": "2026-11-06", "games": games}))
    out = f.presto_snapshot()
    assert [u.split("/")[2] for u in seen] == ["laserpride.lasell.edu", "laserpride.lasell.edu", "idle.example", "other.example"]
    assert "/boxscores/" in seen[0] and sleeps == [f.PRESTO_PACE] * 3 and out["requests"] == 4
    cache = json.loads((tmp_path / "presto_cache.json").read_text())
    assert set(cache["pages"]) == {"Lasell", "Idle", "Other"} and cache["pages"]["Idle"] == [{"old": True}]
    assert list(cache["boxes"]) == [PRESTO_URL] and out["errors"] == ["Idle schedule: WAF challenge from idle"]
    # The budget stops the run.
    monkeypatch.setattr(f, "PRESTO_BUDGET", 2)
    seen.clear()
    assert f.presto_snapshot()["requests"] == 2 and len(seen) == 2
    # A game before tipoff has no box score to read. Its school's schedule page still comes before the rest.
    monkeypatch.setattr(f, "PRESTO_BUDGET", 45)
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 11, 6, 17, 0, tzinfo=timezone.utc))
    games[0]["tip"] = "2026-11-06T23:00:00Z"
    (tmp_path / "2026-11-06.json").write_text(json.dumps({"date": "2026-11-06", "games": games}))
    seen.clear()
    f.presto_snapshot()
    assert [u.split("/")[2] for u in seen] == ["laserpride.lasell.edu", "idle.example", "other.example"]
    assert all("/boxscores/" not in u for u in seen)


PT3_PAGE = """<html><script>var conf = new Object(); conf.eventId = 'ppt8tzpj1kv2o45s';
conf.eventIdHashCode = '71Litwy1GJxIOms5xBRQPMnD8QKvJYUz'; conf.visitor = 'Bryn Mawr'; conf.home = 'SUNY Delhi';
conf.gamedayServiceEntryPointUrl = '/action/sports/liveupdate?e=ppt8tzpj1kv2o45s&';</script>
<div class="linescore"><table><tr><th>Time</th></tr></table></div>
<table><thead><tr><th>#</th><th>Player</th><th>Min</th></tr></thead><tbody></tbody></table></html>"""
PT3_URL = "https://delhibroncos.com/sports/wbkb/2026-27/boxscores/20261108_ppt8.xml"
PT3_LIVE = "https://delhibroncos.com/action/sports/liveupdate?e=ppt8tzpj1kv2o45s&h=71Litwy1GJxIOms5xBRQPMnD8QKvJYUz"


def pt3_data():
    return json.loads((FIX / "presto_pt3_live.json").read_text())


def test_new_template_presto_page_names_its_live_json_and_the_json_gives_the_box():
    # Bryn Mawr at SUNY Delhi, 2026-11-08: the page's tables are empty. The numbers come from the school's own
    # /action/sports/liveupdate JSON. The old template still parses from the HTML.
    assert f.presto_box(PT3_PAGE) is None
    assert f.pt3_source(PT3_PAGE, PT3_URL) == PT3_LIVE
    assert f.pt3_source(presto_page(), PRESTO_URL) is None
    box = f.pt3_box(pt3_data())
    assert (box["status"], box["complete"], box["score"]) == ("00:31 Q3", False, {"V": 28, "H": 35})
    assert (box["sides"]["V"]["name"], box["sides"]["H"]["name"]) == ("Bryn Mawr", "SUNY Delhi")
    jenna = box["lines"]["V"][0]
    assert (jenna["first"], jenna["last"], jenna["pts"], jenna["reb"], jenna["fgm"], jenna["fga"], jenna["min"]) == ("Jenna", "Vollor", 7, 11, 3, 6, 24)
    assert [p["last"] for p in box["lines"]["H"]][:2] == ["Allen", "Gaetano"] and all(p["last"] != "TEAM" for p in box["lines"]["H"])
    done = pt3_data()
    done["status"] = {"complete": "Y", "period": ["5"], "clock": "00:00", "running": "F"}
    assert (f.pt3_box(done)["status"], f.pt3_box(done)["complete"]) == ("Final (OT)", True)


def test_presto_snapshot_reads_the_live_json_as_its_own_paced_request(monkeypatch, tmp_path):
    seen = []

    def served(url, *a, **k):
        seen.append(url)
        if url == PT3_LIVE:
            return pt3_data()
        if "/boxscores/" in url:
            return PT3_PAGE
        return (FIX / "presto_willamette_2025.html").read_text()
    monkeypatch.setattr(f, "get", served)
    monkeypatch.setattr(f.time, "sleep", lambda s: None)
    delhi = {"team": "SUNY Delhi", "type": "Presto", "schedule": "https://delhibroncos.com/sports/wbkb/2026-27/schedule", "tz": "America/New_York"}
    monkeypatch.setattr(f, "load_schools", lambda: {"SUNY Delhi": delhi})
    monkeypatch.setattr(f, "SLATES", tmp_path)
    monkeypatch.setattr(f, "PRESTO_CACHE", tmp_path / "presto_cache.json")
    monkeypatch.setattr(f, "EXTRA", tmp_path / "none.json")
    monkeypatch.setattr(f, "_presto_cache", None)
    monkeypatch.setattr(f, "TODAY", "2026-11-08")
    games = [{"id": "a", "date": "2026-11-08", "home": "SUNY Delhi", "away": "Bryn Mawr", "neutral": False, "link": PT3_URL}]
    (tmp_path / "2026-11-08.json").write_text(json.dumps({"date": "2026-11-08", "games": games}))
    out = f.presto_snapshot()
    assert seen[:2] == [PT3_URL, PT3_LIVE] and out["requests"] == 3 and out["errors"] == []
    cache = json.loads((tmp_path / "presto_cache.json").read_text())
    assert cache["boxes"][PT3_URL]["box"]["score"] == {"V": 28, "H": 35} and cache["boxes"][PT3_URL]["box"]["complete"] is False
    # The runner's page reader takes the same path when it can reach the page.
    game = {"home": "SUNY Delhi", "away": "Bryn Mawr", "date": "2026-11-08", "newcomers_home": [], "newcomers_away": []}
    assert f.read_presto_page(game, PT3_URL)["score"] == {"V": 28, "H": 35}
    # The runner can get the page and still be refused the live update JSON. The Mac's copy stands in.
    def page_only(url, *a, **k):
        if url == PT3_LIVE:
            refused(url)
        return PT3_PAGE
    monkeypatch.setattr(f, "get", page_only)
    monkeypatch.setattr(f, "_presto_cache", None)
    assert f.read_presto_page(game, PT3_URL)["score"] == {"V": 28, "H": 35}
    monkeypatch.setattr(f, "_presto_cache", {"boxes": {}})
    with pytest.raises(f.FETCH_ERRORS):
        f.read_presto_page(game, PT3_URL)


SHORT = "https://gocobbers.com/links/rsensu"
SHORT_TARGET = "https://gocobbers.com/sports/wbkb/2026-27/boxscores/20261111_ab12.xml"


def test_short_target_reads_the_location_of_a_redirect_without_following_it(monkeypatch):
    class Found:
        def open(self, req, timeout=None):
            raise f.urllib.error.HTTPError(req.full_url, 302, "Found", {"Location": "/sports/wbkb/2026-27/boxscores/20261111_ab12.xml"}, None)

    class Page:
        status, headers = 200, {}

        def open(self, req, timeout=None):
            return self

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"<html><body>stats</body></html>"

    class Challenge(Page):
        status = 202

    monkeypatch.setattr(f.urllib.request, "build_opener", lambda *h: Found())
    assert f.short_target(SHORT) == SHORT_TARGET
    monkeypatch.setattr(f.urllib.request, "build_opener", lambda *h: Page())
    assert f.short_target(SHORT) is None
    monkeypatch.setattr(f.urllib.request, "build_opener", lambda *h: Challenge())
    with pytest.raises(f.http.client.HTTPException):
        f.short_target(SHORT)


def test_live_feed_and_links_read_a_short_link_through_the_cache(monkeypatch):
    monkeypatch.setattr(f, "_presto_cache", {"links": {SHORT: "https://prestolivestats.com/tgs3oan3uncvzvyq/0l0bfk44c4a4jpst"}})
    monkeypatch.setattr(f, "_feed_cache", {})
    assert f.unshorten(SHORT) == "https://prestolivestats.com/tgs3oan3uncvzvyq/0l0bfk44c4a4jpst"
    assert f.unshorten("https://gocobbers.com/links/other") == "https://gocobbers.com/links/other"
    assert f.live_feed(SHORT) == {"type": "presto", "url": "https://data.prestolivestats.com/xml/tgs3oan3uncvzvyq/events/0l0bfk44c4a4jpst.xml"}
    block = f'<a href="{SHORT}">Live Stats</a><a href="/links/zz">Watch</a>'
    assert f.links_in(block, "https://gocobbers.com/") == {"live_stats": "https://prestolivestats.com/tgs3oan3uncvzvyq/0l0bfk44c4a4jpst",
                                                            "video": "https://gocobbers.com/links/zz"}


def test_presto_snapshot_resolves_the_short_links_of_games_in_the_window_once(monkeypatch, tmp_path):
    # Concordia (MN) vs Minnesota Morris, 2026-11-11: both schedule pages gave gocobbers.com/links/rsensu. No
    # reader could turn that link into a feed or a box score page.
    seen = []

    def served(url, *a, **k):
        seen.append(url)
        if "/boxscores/" in url:
            return presto_page()
        raise AssertionError(url)
    monkeypatch.setattr(f, "get", served)
    monkeypatch.setattr(f, "short_target", lambda u: seen.append(u) or SHORT_TARGET)
    monkeypatch.setattr(f.time, "sleep", lambda s: None)
    row = f.row(date(2026, 11, 11), (17, 30, "America/Chicago"), True, False, "Minn.-Morris", {"live_stats": SHORT, "video": "https://gocobbers.com/links/s4lrsj"}, "", "")
    monkeypatch.setattr(f, "presto_rows", lambda url, tz: [row])
    cobbers = {"team": "Concordia (MN)", "type": "Presto", "schedule": "https://gocobbers.com/sports/wbkb/2025-26/schedule", "tz": "America/Chicago"}
    monkeypatch.setattr(f, "load_schools", lambda: {"Concordia (MN)": cobbers})
    monkeypatch.setattr(f, "SLATES", tmp_path)
    monkeypatch.setattr(f, "PRESTO_CACHE", tmp_path / "presto_cache.json")
    monkeypatch.setattr(f, "EXTRA", tmp_path / "none.json")
    monkeypatch.setattr(f, "_presto_cache", None)
    monkeypatch.setattr(f, "TODAY", "2026-11-11")
    games = [{"id": "a", "date": "2026-11-11", "home": "Concordia (MN)", "away": "Minnesota Morris", "neutral": False, "link": SHORT}]
    (tmp_path / "2026-11-11.json").write_text(json.dumps({"date": "2026-11-11", "games": games}))
    out = f.presto_snapshot()
    assert seen == [SHORT, SHORT_TARGET] and out["requests"] == 3 and out["errors"] == []
    cache = json.loads((tmp_path / "presto_cache.json").read_text())
    assert cache["links"] == {SHORT: SHORT_TARGET} and list(cache["boxes"]) == [SHORT_TARGET]
    assert cache["pages"]["Concordia (MN)"][0]["links"] == {"live_stats": SHORT_TARGET, "video": "https://gocobbers.com/links/s4lrsj"}
    # The runner reads the answer through the cache, and the next Mac run does not ask again.
    monkeypatch.setattr(f, "_presto_cache", None)
    assert f.unshorten(SHORT) == SHORT_TARGET and f.cached_box(SHORT_TARGET)["complete"] is True
    seen.clear()
    # The box score is under 5 minutes old, so the full pass reads only the schedule page (2026-11-24).
    assert f.presto_snapshot()["requests"] == 1 and seen == []
    # The live pass reads the box score of a game under way and nothing else.
    seen.clear()
    out = f.presto_snapshot(live_only=True)
    assert out["requests"] == 1 and seen == [SHORT_TARGET]
    # An hour later the box score is stale. The full pass
    # reads it again.
    cache = json.loads((tmp_path / "presto_cache.json").read_text())
    cache["boxes"][SHORT_TARGET]["at"] = "2026-11-11T00:00:00+00:00"
    (tmp_path / "presto_cache.json").write_text(json.dumps(cache))
    monkeypatch.setattr(f, "_presto_cache", None)
    seen.clear()
    assert f.presto_snapshot()["requests"] == 2 and seen == [SHORT_TARGET]


def test_a_mens_stats_folder_on_a_womens_page_means_the_hosts_womens_folder(monkeypatch):
    # Alvernia's page linked ursinusathletics.com/sidearmstats/mbball for its game at Ursinus, 2026-11-11.
    f._feed_cache.clear()
    f._client_cache.clear()
    monkeypatch.setattr(f, "get", lambda url, *a, **k: 'var client_shortname = "ursinuscollege";')
    assert f.womens("https://ursinusathletics.com/sidearmstats/mbball/summary") == "https://ursinusathletics.com/sidearmstats/wbball/summary"
    assert f.womens("https://sidearmstats.com/ursinuscollege/mbball2/game.json") == "https://sidearmstats.com/ursinuscollege/wbball2/game.json"
    assert f.womens("https://example.edu/mbball/notes") == "https://example.edu/mbball/notes" and f.womens(None) is None
    assert f.live_feed("https://ursinusathletics.com/sidearmstats/mbball/summary") == \
        {"type": "sidearm", "url": "https://sidearmstats.com/ursinuscollege/wbball/game.json"}
    block = '<a href="/sidearmstats/mbball/summary">Live Stats</a>'
    assert f.links_in(block, "https://ursinusathletics.com/") == {"live_stats": "https://ursinusathletics.com/sidearmstats/wbball/summary"}


def test_restamp_defense_rewrites_old_slates_with_the_current_factors(monkeypatch, tmp_path):
    monkeypatch.setattr(f, "SLATES", tmp_path)
    old = {"date": "2026-11-06", "games": [{"id": "a", "home": "A", "away": "B", "home_def": 1.05, "away_def": 0.96},
                                           {"id": "c", "home": "C", "away": "Outside", "home_def": 1.0, "away_def": None}]}
    today = {"date": "2026-11-15", "games": [{"id": "x", "home": "A", "away": "C", "home_def": 1.05, "away_def": 1.0}]}
    (tmp_path / "2026-11-06.json").write_text(json.dumps(old))
    (tmp_path / "2026-11-15.json").write_text(json.dumps(today))
    f.restamp_defense({"A": 1.16, "B": 0.89, "C": 1.0}, {"2026-11-15"})
    games = json.loads((tmp_path / "2026-11-06.json").read_text())["games"]
    assert (games[0]["home_def"], games[0]["away_def"]) == (1.16, 0.89)
    assert (games[1]["home_def"], games[1]["away_def"]) == (1.0, None)   # a team outside the ratings stays average
    assert json.loads((tmp_path / "2026-11-15.json").read_text()) == today   # written this run already
    stamp = (tmp_path / "2026-11-06.json").stat().st_mtime_ns
    f.restamp_defense({}, set())
    assert (tmp_path / "2026-11-06.json").stat().st_mtime_ns == stamp   # no factors: nothing rewritten


def test_a_division_ii_team_gets_no_values_of_the_division_iii_team_with_its_name(monkeypatch, tmp_path):
    # LaGrange at Division II Union, 2026-10-31. Union of Division III had a factor of 1.391.
    monkeypatch.setattr(f, "SLATES", tmp_path)
    slate = {"date": "2026-11-10", "games": [{"id": "x", "home": "Union", "away": "LaGrange", "division": 2, "d3": "LaGrange"},
                                             {"id": "y", "home": "Hope", "away": "Union"}]}
    (tmp_path / "2026-11-10.json").write_text(json.dumps(slate))
    f.restamp_defense({"Union": 1.391, "LaGrange": 0.736, "Hope": 0.9}, set())
    f.stamp_records([{"date": "2026-11-06", "home": "Union", "away": "LaGrange", "final": [70, 60]}])
    other, league = json.loads((tmp_path / "2026-11-10.json").read_text())["games"]
    assert (other["home_def"], other["away_def"], other["home_wl"], other["away_wl"]) == (None, 0.736, None, [0, 1])
    assert (league["away_def"], league["away_wl"]) == (1.391, [1, 0])


def test_a_link_to_another_members_site_overrules_the_name_match():
    # NC Wesleyan's page listed "Johnson & Wales (N.C.)" linking charlotte.jwuathletics.com on 2026-11-15. Without
    # its parenthetical, the name fit Johnson & Wales Providence. The slate then had a game Providence never
    # played. The link names Johnson & Wales Charlotte, a member outside the NPI list.
    day = date(2026, 11, 15)
    schools = dict(YORK_SCHOOLS, **{"Johnson & Wales Providence": {"team": "Johnson & Wales Providence", "type": "Sidearm",
                                     "schedule": "https://providence.jwuathletics.com/sports/womens-basketball/schedule",
                                     "tz": "America/New_York"}})
    members = {"site": dict(MEMBERS["site"]), "name": {k: list(v) for k, v in MEMBERS["name"].items()}}
    for m in ({"name": "Johnson & Wales University (Providence)", "division": 3, "site": "providence.jwuathletics.com"},
              {"name": "Johnson & Wales University Charlotte", "division": 3, "site": "charlotte.jwuathletics.com"},
              {"name": "Alvernia University", "division": 3, "site": "athletics.alvernia.edu"}):
        members["site"][m["site"]] = m
        members["name"].setdefault(f.name_key(m["name"]), []).append(m)
    resolve = f.opponent_resolver(schools, members)
    charlotte = f.row(day, (15, 15, "America/New_York"), True, False, "Johnson & Wales (N.C.)", {}, "", "",
                      "https://charlotte.jwuathletics.com/landing/index")
    assert resolve(charlotte) is None
    # The same name linking Providence's own site still resolves.
    assert resolve(f.row(day, None, True, False, "Johnson & Wales (N.C.)", {}, "", "", "https://providence.jwuathletics.com/")) == "Johnson & Wales Providence"
    # A name that fits Johnson & Wales Charlotte too (data/other_d3_names.csv) names no one. Hollins listed
    # "Johnson & Wales University" at Decatur, Ga. on 2026-11-21, linking jwuathletics.com. Providence played Smith.
    assert resolve(f.row(day, None, True, False, "Johnson & Wales", {}, "", "")) is None
    assert resolve(f.row(day, None, True, False, "Johnson & Wales University", {}, "", "", "http://www.jwuathletics.com")) is None
    # Providence's own qualified names still fit only Providence.
    assert resolve(f.row(day, None, True, False, "Johnson & Wales (RI)", {}, "", "")) == "Johnson & Wales Providence"
    assert resolve(f.row(day, None, True, False, "JWU Providence", {}, "", "")) == "Johnson & Wales Providence"
    # A member site that differs from the schedule site is still the team's own (Alvernia).
    schools["Alvernia"] = {"team": "Alvernia", "type": "Sidearm", "schedule": "https://alverniaathletics.com/sports/womens-basketball/schedule", "tz": "America/New_York"}
    resolve = f.opponent_resolver(schools, members)
    assert resolve(f.row(day, None, True, False, "Alvernia", {}, "", "", "https://athletics.alvernia.edu/")) == "Alvernia"
    # The game stays off the slate.
    pages = {"NC Wesleyan": [charlotte]}
    schools["NC Wesleyan"] = {"team": "NC Wesleyan", "type": "Sidearm", "schedule": "https://ncwsports.com/sports/womens-basketball/schedule", "tz": "America/New_York"}
    assert f.page_games(day, schools, pages, [], {}, members) == []


def test_conferences_and_tournament_chance_read_the_simulation_rows():
    import fetch_data as f
    rows = [{"Team": "Hope", "Conf": "MIAA", "Tourn%": "41.5%"}, {"Team": "Alverno", "Conf": "", "Tourn%": "-"}]
    assert f.conferences(rows) == {"Hope": "MIAA"}
    assert f.tournament_chance(rows) == {"Hope": 0.415, "Alverno": 0.0}


def test_a_home_page_linking_statbroadcast_keeps_the_house_feed_as_an_alternative(monkeypatch):
    # Texas Lutheran at Millsaps, 2026-11-20: Millsaps's page linked StatBroadcast, and its Sidearm feed still showed
    # the 2026-02-21 game against Oglethorpe.
    f._feed_cache.clear()
    monkeypatch.setattr(f, "get", lambda url, **k: 'var client_shortname = "millsaps";')
    day = date(2026, 11, 20)
    schools = {"Millsaps": {"team": "Millsaps", "type": "Sidearm", "tz": "America/Chicago",
                            "schedule": "https://gomajors.com/sports/womens-basketball/schedule"}}
    sb = "https://stats.statbroadcast.com/broadcast/?id=686892"
    pages = {"Millsaps": [f.row(day, (17, 30, "America/Chicago"), True, False, "Texas Lutheran", {"live_stats": sb}, "", "")]}
    game = {"date": "2026-11-20", "home": "Millsaps", "away": "Texas Lutheran", "neutral": False}
    built = f.build_slate(day, [game], schools, pages, {}, {}, {})["games"][0]
    assert built["feed"] is None
    assert built["link"] == sb
    assert built["alt_feeds"] == [{"feed": {"type": "sidearm", "url": "https://sidearmstats.com/millsaps/wbball/game.json"},
                                   "link": None}]
    # With no live stats link yet, the house feed is still the guess.
    pages = {"Millsaps": [f.row(day, (17, 30, "America/Chicago"), True, False, "Texas Lutheran", {}, "", "")]}
    built = f.build_slate(day, [game], schools, pages, {}, {}, {})["games"][0]
    assert built["feed"] == {"type": "sidearm", "url": "https://sidearmstats.com/millsaps/wbball/game.json"}
    # A page that drops its StatBroadcast link after the game keeps the stored link, with no house feed
    # (Trinity (TX) at Maryville, 2026-12-20).
    stored = {"games": [{**built, "feed": None, "link": sb}]}
    built = f.build_slate(day, [game], schools, pages, {}, {}, stored)["games"][0]
    assert built["feed"] is None and built["link"] == sb
    # Maryville's page linked the game as statb.us/b/686646, which is a StatBroadcast game page.
    short = "https://stats.statbroadcast.com/broadcast/?id=686646"
    pages = {"Millsaps": [f.row(day, (17, 30, "America/Chicago"), True, False, "Texas Lutheran",
                                f.links_in('<a href="http://statb.us/b/686646">Live Stats</a>', "https://gomajors.com/"), "", "")]}
    built = f.build_slate(day, [game], schools, pages, {}, {}, {})["games"][0]
    assert built["feed"] is None and built["link"] == short


def regular(name, mpg):
    return {"name": name, "class": "SR", "mpg": mpg, "ppg": 10.0, "rpg": 4.0, "apg": 2.0}


def floor_line(first, last, minutes=20):
    return {"first": first, "last": last, "abbr": f"{first} {last}", "min": minutes, "pts": 4 if minutes else 0}


SAT_ROSTER = [{"name": n, "class": "SR"} for n in
              ("Ana Boyd", "Bea Cole", "Cam Dunn", "Dee Ford", "Eve Gray", "Fay Hale", "Gia Irons", "Hal Jones")]


def test_a_regular_with_a_zero_minute_line_or_no_line_sat_out():
    regs = [regular("Ana Boyd", 32.0), regular("Bea Cole", 30.5), regular("Gia Irons", 28.0)]
    lines = [floor_line(*p["name"].split()) for p in SAT_ROSTER[2:6]] + [floor_line("Ana", "Boyd", 0),
                                                                          floor_line("Gia", "Irons")]
    out = f.sat_out("Hope", regs, lines, SAT_ROSTER)
    # Ana Boyd has a 0-minute line, Bea Cole has no line, Gia Irons played.
    assert [p["name"] for p in out] == ["Ana Boyd", "Bea Cole"]
    assert out[0] == {"team": "Hope", **regs[0]}


def test_an_unmatched_line_with_her_last_name_keeps_a_regular_off_the_list():
    # "Bee Cole" fits no one on the roster, so it may be Bea Cole under another spelling.
    regs = [regular("Bea Cole", 30.5)]
    lines = [floor_line(*p["name"].split()) for p in SAT_ROSTER[2:7]] + [floor_line("Bee", "Cole")]
    assert f.sat_out("Hope", regs, lines, SAT_ROSTER) == []


def test_an_accented_roster_name_matches_its_unaccented_box_line():
    # Johnson & Wales Providence, 2026-12-14: the roster wrote "Tahlia Peña", the box score "Tahlia Pena".
    roster = SAT_ROSTER + [{"name": "Tahlia Peña"}]
    regs = [regular("Tahlia Peña", 15.8)]
    lines = [floor_line(*p["name"].split()) for p in SAT_ROSTER[2:6]] + [floor_line("Tahlia", "Pena")]
    assert f.sat_out("Johnson & Wales Providence", regs, lines, roster) == []
    assert f.norm("Tahlia Peña") == f.norm("TAHLIA PENA") == "tahliapena"


def test_a_double_encoded_box_name_matches_its_roster_player():
    # Sidearm, Connecticut College at Johnson & Wales Providence, 2026-12-14: "Santiago DedÃ³s" for "Santiago Dedós".
    roster = SAT_ROSTER + [{"name": "Valeria Santiago Dedós"}]
    regs = [regular("Valeria Santiago Dedós", 31.9)]
    lines = [floor_line(*p["name"].split()) for p in SAT_ROSTER[2:6]] + [floor_line("Valeria", "Santiago DedÃ³s")]
    assert f.sat_out("Connecticut College", regs, lines, roster) == []


def test_repair_fixes_double_encoded_text_and_leaves_correct_text_alone():
    from player_names import repair, repair_all
    assert repair("Santiago DedÃ³s") == "Santiago Dedós"
    assert repair("Adriana HernÃ¡ndez Feliciano") == "Adriana Hernández Feliciano"
    assert repair("Itâ€™s") == "It’s"
    for good in ("José", "Peña", "Zoë", "Ana Boyd", "", None, 7):
        assert repair(good) == good
    feed = {"Players": [{"FirstName": "Valeria", "LastName": "Santiago DedÃ³s", "Minutes": 24}]}
    assert repair_all(feed) == {"Players": [{"FirstName": "Valeria", "LastName": "Santiago Dedós", "Minutes": 24}]}


def test_get_repairs_every_string_in_a_json_feed(monkeypatch):
    class Response:
        headers = {}
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self):
            return '{"Game":{"VisitingTeam":{"Players":[{"LastName":"Santiago DedÃ³s"}]}}}'.encode()

        def getheader(self, *args):
            return None

    monkeypatch.setattr(f.urllib.request, "urlopen", lambda *a, **k: Response())
    monkeypatch.setattr(f, "waf_challenged", lambda *a: False)
    data = f.get("https://sidearmstats.com/jowa/wbball/game.json?detail=full", as_json=True)
    assert data["Game"]["VisitingTeam"]["Players"][0]["LastName"] == "Santiago Dedós"


def test_a_side_with_fewer_than_five_players_on_the_floor_lists_no_one():
    lines = [floor_line(*p["name"].split()) for p in SAT_ROSTER[2:6]]
    assert f.sat_out("Hope", [regular("Ana Boyd", 32.0)], lines, SAT_ROSTER) == []


def test_box_result_lists_each_teams_regulars_who_sat_out():
    game = {**tourney_game("Babson", "Rhodes"), "date": "2026-11-14", "neutral": True}
    home, away = f.team_rosters()["Babson"], f.team_rosters()["Rhodes"]

    def stats(lines):
        return [{**line, "min": 20, "pts": 6, "reb": 2, "ast": 1, "stl": 0, "blk": 0, "to": 1, "pf": 1, "fgm": 3, "fga": 6,
                 "ftm": 0, "fta": 0, "oreb": 1, "dreb": 1} for line in lines]
    game.update(regulars_home=[regular(home[0], 30.0), regular(home[9], 25.0)],
                regulars_away=[regular(away[0], 33.0)])
    lines = {"H": stats(box_lines("Babson", 8)), "V": stats(box_lines("Rhodes", 8))}
    sides = {"H": {"name": "Babson", "id": "BAB"}, "V": {"name": "Rhodes", "id": "RHO"}}
    sat = f.box_result(game, 70, 60, sides, lines)["sat"]
    assert [(p["team"], p["name"]) for p in sat] == [("Babson", home[9])]


def test_a_streak_counts_earlier_games_with_no_minutes_and_stops_at_an_unread_box(tmp_path, monkeypatch):
    monkeypatch.setattr(f, "SLATES", tmp_path)

    def night(day, read, sat, final=(60, 50)):
        game = {"date": day, "home": "Hope", "away": "Calvin", "final": list(final) if final else None, "box_read": read,
                "sat": [{"team": "Hope", "name": n} for n in sat]}
        (tmp_path / f"{day}.json").write_text(json.dumps({"games": [game]}))
    night("2026-11-10", True, ["Ana Boyd"])
    night("2026-11-12", False, [])                   # unread box: the count stops here
    night("2026-11-14", True, ["Ana Boyd", "Bea Cole"])
    night("2026-11-15", False, [], final=None)       # never played: omitted
    night("2026-11-16", True, ["Ana Boyd"])
    night("2026-11-20", True, ["Ana Boyd"])          # this night and later: not history
    history = f.team_history(date(2026, 11, 20))
    regs = {"Hope": [regular("Ana Boyd", 30.0), regular("Bea Cole", 25.0), regular("Cam Dunn", 20.0)]}
    out = {r["name"]: r["out"] for r in f.with_streaks(regs, history)["Hope"]}
    assert out == {"Ana Boyd": 2, "Bea Cole": 0, "Cam Dunn": 0}
    assert [len(s) for _, s in history["Calvin"]] == [0, 0, 0, 0]


def test_an_honorees_honors_ride_along_onto_the_sat_out_list():
    star = dict(regular("Bea Cole", 12.0), honors=["2025-26 All-American, 2nd team"])
    lines = [floor_line(*p["name"].split()) for p in SAT_ROSTER[2:7]]
    assert f.sat_out("Hope", [star], lines, SAT_ROSTER) == [{"team": "Hope", **star}]



def test_quality_chance_reads_the_simulated_final_npi():
    rows = [{"Team": "Illinois Wesleyan", "Med-NPI": 55.45, "Min": 47.65, "Max": 64.35},
            {"Team": "DePauw", "Med-NPI": 54.27, "Min": 47.57, "Max": 60.99},
            {"Team": "Wartburg", "Med-NPI": 63.7, "Min": 58.3, "Max": 66.9},
            {"Team": "Flat", "Med-NPI": 50, "Min": 50, "Max": 50}, {"Team": "Bad", "Med-NPI": "-"}]
    q = f.quality_chance(rows)
    assert 0.5 < q["DePauw"] < q["Illinois Wesleyan"] < 0.9
    assert q["Wartburg"] > 0.99 and q["Flat"] == 0.0 and "Bad" not in q


def test_stamp_records_counts_finals_before_each_slate_date(monkeypatch, tmp_path):
    monkeypatch.setattr(f, "SLATES", tmp_path)
    games = [
        {"date": "2026-11-06", "home": "A", "away": "B", "final": [70, 60]},
        {"date": "2026-11-08", "home": "C", "away": "A", "final": [55, 66]},
        {"date": "2026-11-10", "home": "B", "away": "C", "final": [80, 50]},   # same day as the slate: not counted
        {"date": "2026-11-12", "home": "A", "away": "C", "final": None},
    ]
    slate = {"date": "2026-11-10", "games": [{"id": "x", "home": "B", "away": "C"}, {"id": "y", "home": "A", "away": "D"}]}
    (tmp_path / "2026-11-10.json").write_text(json.dumps(slate))
    f.stamp_records(games)
    out = json.loads((tmp_path / "2026-11-10.json").read_text())["games"]
    assert (out[0]["home_wl"], out[0]["away_wl"]) == ([0, 1], [0, 1])
    assert (out[1]["home_wl"], out[1]["away_wl"]) == ([2, 0], None)   # a team with no final has no record
    stamp = (tmp_path / "2026-11-10.json").stat().st_mtime_ns
    f.stamp_records(games)
    assert (tmp_path / "2026-11-10.json").stat().st_mtime_ns == stamp   # unchanged records: nothing rewritten


def test_field_tags_follow_the_at_large_rules():
    rows = [
        {"Team": "A", "Conf": "X", "AQ%": "60.0%", "ALWYNI%": "90.0%"},
        {"Team": "B", "Conf": "X", "AQ%": "40.0%", "ALWYNI%": "95.0%"},
        {"Team": "C", "Conf": "Y", "AQ%": "50.0%", "ALWYNI%": "10.0%"},
        {"Team": "D", "Conf": "Y", "AQ%": "50.0%", "ALWYNI%": "20.0%"},   # AQ tie: the better ALWYNI wins
        {"Team": "E", "Conf": "Z", "AQ%": "-", "ALWYNI%": "95.0%"},       # ALWYNI tie: the team name decides
        {"Team": "F", "Conf": "Z", "AQ%": "-", "ALWYNI%": "-"},
    ]
    out = f.field_tags(rows)
    assert out["bids"] == 62
    assert out["tags"] == {"A": "AQ", "D": "AQ", "B": "AL-01", "E": "AL-02", "C": "AL-03", "F": "AL-04"}


def test_field_tags_call_teams_outside_the_field_bubble_from_5_percent(monkeypatch):
    monkeypatch.setattr(f, "FIELD_SIZE", 3)
    alwyni = [90, 80, 70, 40, 5, 4.9, 0]
    rows = [{"Team": f"T{i}", "Conf": "X", "AQ%": "100.0%" if i == 0 else "0.0%", "ALWYNI%": f"{a}%"}
            for i, a in enumerate(alwyni)]
    tags = f.field_tags(rows)["tags"]
    assert tags == {"T0": "AQ", "T1": "AL-01", "T2": "AL-02", "T3": "Bubble", "T4": "Bubble"}   # 2 bids; 4.9% and 0% get none


# ---------------------------------------------------------------- reads from Scott's Chrome

SB_URL = "https://stats.statbroadcast.com/broadcast/?id=695450"
SB_GAME = {"date": "2026-12-11", "tip": "2026-12-12T00:00:00Z", "home": "Trinity (TX)", "away": "Oglethorpe",
           "neutral": False, "link": SB_URL}


def chrome(monkeypatch, *entries):
    monkeypatch.setattr(f, "_chrome_reads", {"boxes": {f.page_key(e["url"]): e for e in entries}})


def test_page_key_drops_scheme_www_query_and_keeps_the_statbroadcast_event():
    assert f.page_key("https://www.curryathletics.com/sports/wbkb/2026-27/boxscores/20261108_pykt.xml?view=box#t") \
        == "curryathletics.com/sports/wbkb/2026-27/boxscores/20261108_pykt.xml"
    assert f.page_key(SB_URL + "&t=1#main") == "stats.statbroadcast.com/broadcast?id=695450"
    assert f.page_key("https://www.statbroadcast.com/events/statbroadcast.php?gid=agns#main") \
        == "statbroadcast.com/events/statbroadcast.php?gid=agns"


def test_statbroadcast_read_uses_the_game_page_found_on_an_events_page(monkeypatch):
    events = "https://www.statbroadcast.com/events/statbroadcast.php?gid=ttu"
    game = {**SB_GAME, "link": events}
    entry = {"at": "2026-12-12T00:30:00+00:00", "url": SB_URL, "source": "statbroadcast",
             "box": {"complete": False, "status": "05:00 Q2", "sides": {"V": {"name": "X", "id": "X"}, "H": {"name": "Y", "id": "Y"}},
                     "score": {"V": 10, "H": 12}, "lines": {"V": [], "H": []}}}
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 12, 12, 0, 35, tzinfo=timezone.utc))
    monkeypatch.setattr(f, "_chrome_reads", {"boxes": {f.page_key(SB_URL): entry},
                                             "follow": {f.follow_key(events, game["away"], game["home"]): {"to": SB_URL, "date": "2026-12-11"}}})
    # The read's team names fit neither team, so only the recorded link ties it to the game.
    assert f.statbroadcast_read(game)["score"] == {"V": 10, "H": 12}
    # The snapshot has the time of the read, not of the run (Scranton vs Bethel, 2026-12-20).
    assert f.snapshot(game, f.statbroadcast_read(game))["at"] == "2026-12-12T00:30:00+00:00"
    # Another game on the same events page does not take this game's page.
    assert f.statbroadcast_read({**game, "home": "Bethel", "away": "Scranton"}) is None
    f._chrome_reads["follow"][f.follow_key(events, game["away"], game["home"])]["date"] = "2026-12-10"
    assert f.statbroadcast_read(game) is None


def test_statbroadcast_box_reads_the_title_and_the_full_names():
    box = f.statbroadcast_box("OGLE 41, TRIN 38 - 2nd 4:12",
                              "OGLETHORPE VS. TRINITY UNIV.\nOglethorpe vs. Trinity Univ.\nTRINITY UNIVERSITY")
    assert box["sides"] == {"V": {"name": "Oglethorpe", "id": "OGLE"}, "H": {"name": "Trinity Univ.", "id": "TRIN"}}
    assert box["score"] == {"V": 41, "H": 38} and box["status"] == "2nd 4:12" and box["complete"] is False
    assert f.statbroadcast_box("UNT 38, UTSA 39 - FINAL", "")["complete"] is True
    # Before the game the title is "Visitor vs. Home" with no score.
    assert f.statbroadcast_box("Oglethorpe vs. Trinity Univ.", "") is None


def test_statbroadcast_box_takes_the_sides_from_the_title_codes_not_a_tournament_header():
    # Waynesburg at Marietta, 2026-12-18: the header names the home team first. Marietta won 74-48.
    box = f.statbroadcast_box("WAY 48, MAR 74 - FINAL",
                              "DIII Orlando Classic: Marietta vs. Waynesburg\nWAYNESBURG VS. MARIETTA\nWaynesburg vs. Marietta")
    assert box["sides"] == {"V": {"name": "Waynesburg", "id": "WAY"}, "H": {"name": "Marietta", "id": "MAR"}}
    header_only = f.statbroadcast_box("WAY 48, MAR 74 - FINAL", "DIII Orlando Classic: Marietta vs. Waynesburg")
    assert header_only["sides"]["H"]["name"] == "Marietta" and header_only["score"]["H"] == 74


def test_statbroadcast_box_drops_the_paused_mark_from_the_title():
    text = "DIII ORLANDO CLASSIC: ALLEGHENY VS. CARTHAGE\nCarthage\n50\nAllegheny\n24\n"
    box = f.statbroadcast_box("[Paused] CAR 50, ALL 24 - 00:00 (PRD 2)", text)
    assert box["sides"]["V"] == {"name": "CARTHAGE", "id": "CAR"}
    assert box["sides"]["H"] == {"name": "ALLEGHENY", "id": "ALL"}
    assert f.oriented({"home": "Allegheny", "away": "Carthage"}, box) == (24, 50)


def test_statbroadcast_box_is_complete_at_the_horn_of_the_4th_or_an_overtime_without_a_tie():
    # Mount Union at Marymount, 2026-12-20: the title stayed at 00:00 (PRD 4) after the game ended 76-57.
    assert f.statbroadcast_box("UMU 76, MAY 57 - 00:00 (PRD 4)", "")["complete"] is True
    assert f.statbroadcast_box("UMU 80, MAY 78 - 0:00 (PRD 6)", "")["complete"] is True
    # A tie at the horn of the 4th means overtime.
    assert f.statbroadcast_box("UMU 70, MAY 70 - 00:00 (PRD 4)", "")["complete"] is False
    # Halftime and the end of the 3rd quarter are not the end of the game.
    assert f.statbroadcast_box("UMU 40, MAY 30 - 00:00 (PRD 2)", "")["complete"] is False
    assert f.statbroadcast_box("UMU 60, MAY 50 - 00:00 (PRD 3)", "")["complete"] is False
    # Time left in the 4th quarter.
    assert f.statbroadcast_box("UMU 76, MAY 57 - 00:04 (PRD 4)", "")["complete"] is False


def test_statbroadcast_read_takes_a_fresh_read_of_this_game_only(monkeypatch):
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 12, 12, 1, 0, tzinfo=timezone.utc))
    box = f.statbroadcast_box("OGLE 41, TRIN 38 - 2nd 4:12", "Oglethorpe vs. Trinity Univ.")
    entry = {"at": "2026-12-12T00:55:00+00:00", "url": SB_URL, "source": "statbroadcast", "box": box}
    chrome(monkeypatch, entry)
    read = f.statbroadcast_read(SB_GAME)
    assert {k: v for k, v in read.items() if k != "read_at"} == box and read["read_at"] == entry["at"]
    assert f.snapshot(SB_GAME, box)["home"] == 38
    # A game whose card links a StatBroadcast schedule page matches by both team names.
    assert f.statbroadcast_read({**SB_GAME, "link": "https://www.statbroadcast.com/events/statbroadcast.php?gid=trin"})["score"] == box["score"]
    assert f.statbroadcast_read({**SB_GAME, "away": "Centre", "link": None}) is None
    # A read in progress older than CHROME_LIVE, or from before tipoff, is not a snapshot.
    chrome(monkeypatch, {**entry, "at": "2026-12-12T00:40:00+00:00"})
    assert f.statbroadcast_read(SB_GAME) is None
    chrome(monkeypatch, {**entry, "at": "2026-12-11T23:00:00+00:00"})
    assert f.statbroadcast_read(SB_GAME) is None


def test_a_game_whose_feed_has_not_started_gets_the_chrome_score_from_its_tipoff(monkeypatch, tmp_path):
    # WashU vs Redlands, 2026-12-29: Chrome had a score from 18:01 UTC, and the card had none until 18:16 UTC.
    monkeypatch.setattr(f, "SLATES", tmp_path)
    monkeypatch.setattr(f, "PLAYS", tmp_path / "plays")
    monkeypatch.setattr(f, "_presto_cache", {})
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 12, 29, 18, 7, tzinfo=timezone.utc))
    feed = "https://sidearmstats.com/washingtonustlouis/wbball/game.json"
    asked = []
    monkeypatch.setattr(f, "get", lambda url, **_: asked.append(url) or {"Game": {"HasStarted": False}})
    chrome(monkeypatch, {"at": "2026-12-29T18:06:28+00:00", "url": "https://stats.statbroadcast.com/broadcast/?id=1", "source": "statbroadcast",
                         "box": {"complete": False, "status": "05:39 Q1", "sides": {"V": {"name": "WashU", "id": "WASH"}, "H": {"name": "Redlands", "id": "RED"}},
                                 "score": {"V": 8, "H": 9}, "lines": {"V": [], "H": []}}})
    game = {"id": "g", "date": "2026-12-29", "tip": "2026-12-29T18:00:00Z", "home": "Redlands", "away": "WashU", "neutral": True, "division": None,
            "feed": {"type": "sidearm", "url": feed}, "link": "https://www.statbroadcast.com/events/central.php?tid=886"}
    (tmp_path / "2026-12-29.json").write_text(json.dumps({"date": "2026-12-29", "games": [game]}))
    out = {"errors": []}
    f.record_finals(out, date(2026, 12, 29), {})
    written = json.loads((tmp_path / "2026-12-29.json").read_text())["games"][0]
    assert written.get("snapshot") == {"home": 9, "away": 8, "status": "05:39 Q1", "at": "2026-12-29T18:06:28+00:00"}
    assert not written.get("final") and out["errors"] == [] and any(url.startswith(feed) for url in asked)


def test_statbroadcast_final_counts_only_after_final_earliest(monkeypatch):
    final = f.statbroadcast_box("OGLE 60, TRIN 64 - FINAL", "Oglethorpe vs. Trinity Univ.")
    chrome(monkeypatch, {"at": "2026-12-12T00:20:00+00:00", "url": SB_URL, "source": "statbroadcast", "box": final})
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 12, 12, 0, 30, tzinfo=timezone.utc))
    assert f.statbroadcast_read(SB_GAME) is None
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 12, 13, 3, 0, tzinfo=timezone.utc))
    assert f.oriented(SB_GAME, f.statbroadcast_read(SB_GAME)) == (64, 60)


def test_cached_box_takes_the_newest_copy_from_the_mac_or_chrome(monkeypatch):
    box = f.presto_box(presto_page())
    older = (f.now() - f.timedelta(minutes=10)).isoformat(timespec="seconds")
    newer = (f.now() - f.timedelta(minutes=1)).isoformat(timespec="seconds")
    live = {**box, "complete": False, "status": "2nd"}
    monkeypatch.setattr(f, "_presto_cache", {"boxes": {PRESTO_URL: {"at": older, "box": live}}})
    chrome(monkeypatch, {"at": newer, "url": PRESTO_URL.replace("https://", "https://www."), "source": "presto", "box": box})
    assert f.cached_box(PRESTO_URL)["complete"] is True
    # A Chrome read of a game in progress older than CHROME_LIVE gives way to the Mac's copy.
    stale = (f.now() - f.CHROME_LIVE - f.timedelta(minutes=1)).isoformat(timespec="seconds")
    chrome(monkeypatch, {"at": stale, "url": PRESTO_URL, "source": "presto", "box": {**live, "status": "1st"}})
    assert f.cached_box(PRESTO_URL)["status"] == "2nd"


def test_cached_box_takes_a_final_over_a_newer_score_in_progress(monkeypatch):
    box = f.presto_box(presto_page())
    older = (f.now() - f.timedelta(minutes=10)).isoformat(timespec="seconds")
    newer = (f.now() - f.timedelta(minutes=1)).isoformat(timespec="seconds")
    monkeypatch.setattr(f, "_presto_cache", {"boxes": {PRESTO_URL: {"at": older, "box": box}}})
    live = {**box, "complete": False, "status": "00:12 Q4", "lines": {"V": [], "H": []}}
    chrome(monkeypatch, {"at": newer, "url": PRESTO_URL, "source": "presto", "box": live})
    assert f.cached_box(PRESTO_URL)["complete"] is True


PRIMETIME = """<div class="pt-match-scoreboard clearfix">
 <p class="team-score visitor-team-score">{v}</p><p class="team-score home-team-score">{h}</p>
 <div class="pt-mtach-info"><span class="time scoreboard-time">5:30</span><br/>
 <span class="period scoreboard-period">2nd</span></div></div>
<table id="scoreByPeriod"><tbody>
 <tr class="visitor"><td><span class="team-name visitor-team-name">Fitchburg St.</span></td><td>17</td></tr>
 <tr class="home"><td><span class="team-name home-team-name">Curry</span></td><td>27</td></tr>
</tbody></table>"""


@pytest.mark.parametrize("away, home, live", [(0, 0, False), (1, 0, True), (0, 2, True)])
def test_a_game_has_no_live_score_until_a_team_scores(away, home, live):
    stat = f.statbroadcast_box(f"OGLE {away}, TRIN {home} - 09:25 (PRD 1)", "Oglethorpe vs. Trinity Univ.")
    presto = f.presto_live_box(PRIMETIME.format(v=away, h=home))
    for game, box in ((SB_GAME, stat), ({"home": "Curry", "away": "Fitchburg St.", "neutral": False}, presto)):
        snap = f.snapshot(game, box)
        assert (snap and (snap["away"], snap["home"])) == ((away, home) if live else None)


def test_presto_live_box_reads_the_rendered_scoreboard():
    box = f.presto_live_box(PRIMETIME.format(v=17, h=27))
    assert box == {"status": "05:30 Q2", "complete": False,
                   "sides": {"V": {"name": "Fitchburg St."}, "H": {"name": "Curry"}},
                   "score": {"V": 17, "H": 27}, "lines": {"V": [], "H": []}}
    # The page as fetched, before its script fills the scoreboard, gives no box. The live update JSON reads it.
    assert f.presto_live_box(PRIMETIME.format(v="", h="")) is None
    assert f.presto_box(PRIMETIME.format(v=17, h=27)) is None


# ---------------------------------------------------------------- link labels

@pytest.mark.parametrize("label,key", [
    ("watch", "video"), ("watch ($)", "video"), ("watch (s)", "video"), ("watch (paid)", "video"),
    ("flosports ($)", "video"), ("live stats (opens in new window)", "live_stats"), ("box score", "boxscore"),
    ("history", None), ("tickets", None),
])
def test_link_key_ignores_parenthesized_note(label, key):
    assert f.link_key(label, f.LINK_KEYS) == key


def test_links_in_reads_flosports_label():
    block = '<a href="https://www.flocollege.com/teams/1-whitman">FloSports ($)</a><a href="/sidearmstats/wbball/summary">Live Stats</a>'
    links = f.links_in(block, "https://athletics.hope.edu/sports/womens-basketball/schedule")
    assert links["video"] == "https://www.flocollege.com/teams/1-whitman"
    assert links["live_stats"] == "https://athletics.hope.edu/sidearmstats/wbball/summary"


def test_sb_status_turns_periods_into_quarters_and_overtimes():
    assert f.sb_status("07:50 (PRD 1)") == "07:50 Q1"
    assert f.sb_status("2:05 (PRD 4)") == "02:05 Q4"
    assert f.sb_status("01:00 (PRD 5)") == "01:00 OT"
    assert f.sb_status("01:00 (PRD 6)") == "01:00 OT2"
    assert f.sb_status("FINAL") == "FINAL"
    box = f.statbroadcast_box("OGLETHORPE 3, TRINITY UNIV. 4 - 07:50 (PRD 1)", "")
    assert (box["status"], box["complete"], box["score"]) == ("07:50 Q1", False, {"V": 3, "H": 4})


def test_next_games_takes_the_first_unplayed_row_and_keeps_a_failed_page():
    def r(day, opp, result="", home=True, neutral=False, exhibition=False):
        return {"day": date.fromisoformat(day), "opponent": opp, "result": result, "home": home, "neutral": neutral,
                "exhibition": exhibition}
    pages = {
        "Centenary (NJ)": [r("2026-12-12", "Muhlenberg College", "Canceled"), r("2026-12-01", "York College (NY)", "W, 45-35"),
                           r("2026-12-17", "Washington College (Md.)", home=False)],
        "Eureka": [r("2026-12-13", "Scrimmage", exhibition=True), r("2026-12-19", "Monmouth (Ill.)")],
        "Lakeland": [],
    }
    resolve = lambda row: "Monmouth (IL)" if "Monmouth" in row["opponent"] else None
    out = f.next_games(pages, date(2026, 12, 12), resolve, {"Lakeland": {"date": "2026-12-14", "opponent": "Carroll", "site": "home"}})
    assert out["Centenary (NJ)"] == {"date": "2026-12-17", "opponent": "Washington College", "site": "away"}
    assert out["Eureka"] == {"date": "2026-12-19", "opponent": "Monmouth (IL)", "site": "home"}
    assert out["Lakeland"]["opponent"] == "Carroll"


def test_height_gap_names_the_taller_team_at_1_75_inches():
    tall = {"Merchant Marine": 69.89, "St. Joseph's Long Island": 67.67}
    assert f.height_gap("Merchant Marine", "St. Joseph's Long Island", tall) == {"team": "Merchant Marine", "inches": 2.2}
    near = {"Merchant Marine": 69.3, "St. Joseph's Long Island": 67.67}
    assert f.height_gap("Merchant Marine", "St. Joseph's Long Island", near) is None
    # 1.8 inches clears the 1.75-inch threshold.
    just = {"Merchant Marine": 69.47, "St. Joseph's Long Island": 67.67}
    assert f.height_gap("Merchant Marine", "St. Joseph's Long Island", just) == {"team": "Merchant Marine", "inches": 1.8}
    assert f.height_gap("Merchant Marine", "St. Joseph's Long Island", {}) is None
    assert f.height_gap("Merchant Marine", "St. Joseph's Long Island", tall, division=1) is None


def test_a_mail_filter_wrapped_link_resolves_past_its_own_hops(monkeypatch):
    # Carthage's page linked Marietta vs Carthage through Mimecast (2026-12-19): two hops inside Mimecast, then the
    # StatBroadcast events page.
    wrapped = "https://url.us.m.mimecastprotect.com/s/nBDXCQWlQNSj3G2ySMi9quGsun2?domain=statbroadcast.com"
    hops = {wrapped: "https://url.us.m.mimecastprotect.com/r/abc",
            "https://url.us.m.mimecastprotect.com/r/abc": "https://www.statbroadcast.com/events/statbroadcast.php?t=1&gid=roll"}
    monkeypatch.setattr(f, "_redirect", lambda u, timeout: hops.get(u))
    assert f.is_short(wrapped) and not f.is_short("https://www.statbroadcast.com/events/statbroadcast.php?gid=roll")
    assert f.short_target(wrapped) == "https://www.statbroadcast.com/events/statbroadcast.php?t=1&gid=roll"
    # A wrapper that never leaves Mimecast resolves to nothing.
    monkeypatch.setattr(f, "_redirect", lambda u, timeout: "https://url.us.m.mimecastprotect.com/r/loop")
    assert f.short_target(wrapped) is None


def test_the_reader_reloads_a_hot_presto_tab_sooner(tmp_path, monkeypatch):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import chrome_receiver as c
    day = datetime.now(f.EASTERN).date().isoformat()
    (tmp_path / f"{day}.json").write_text(json.dumps({"date": day, "games": {
        "hot": {"tier": "hot", "link": "https://a.com/sports/wbkb/2026-27/boxscores/hot.xml"},
        "cold": {"tier": "cold", "link": "https://b.com/sports/wbkb/2026-27/boxscores/cold.xml"}}}))
    monkeypatch.setattr(c, "LIVE", tmp_path)
    monkeypatch.setattr(c, "OUT", tmp_path / "reads.json")
    assert c.tab_tier("https://a.com/sports/wbkb/2026-27/boxscores/hot.xml") == "hot"
    assert c.tab_tier("https://b.com/sports/wbkb/2026-27/boxscores/cold.xml") == "cold"
    assert c.tab_tier("https://c.com/other.xml") == "warm"
    assert c.RELOAD_MS["hot"] < c.RELOAD_MS["warm"] < c.RELOAD_MS["cold"]


def test_a_page_that_names_its_zone_sets_the_tipoff():
    # Messiah vs Concordia (WI) in San Juan (2026-12-19): Concordia's page printed "2:30 PM", Puerto Rico time, and
    # the site read it as Central, 3:30 PM ET. Messiah's page said "1:30 PM EST".
    day = date(2026, 12, 19)
    concordia = {"time": f.parse_time("2:30 PM", "America/Chicago")}
    messiah = {"time": f.parse_time("1:30 PM EST", "America/New_York")}
    first = f.named_first([concordia, messiah])[0]
    assert first is messiah
    assert f.tip_time(first, day) == ("2026-12-19T18:30:00Z", False)
    # A row from a cache written before the flag existed still gives a tip.
    assert f.tip_time({"time": (19, 0, "America/New_York")}, day) == ("2026-12-20T00:00:00Z", False)


def test_a_neutral_site_game_takes_the_earlier_tip_when_no_page_names_its_zone():
    # UMass Boston vs Concordia (WI) in San Juan (2026-12-20): UMass Boston's page said "1:30 PM" (Eastern) and
    # Concordia's said "2:30 PM" (Puerto Rico time), which the site read as Central. The game tipped at 1:30 PM ET.
    day = date(2026, 12, 20)
    concordia = {"time": f.parse_time("2:30 PM", "America/Chicago")}
    umb = {"time": f.parse_time("1:30 PM", "America/New_York")}
    rows = f.named_first([concordia, umb])
    assert f.first_tip(rows, day, True) == ("2026-12-20T18:30:00Z", False)
    # On a team's home court the first row still decides.
    assert f.first_tip(rows, day, False) == ("2026-12-20T20:30:00Z", False)
    # A page that names its zone still wins at a neutral site, even when the other page's time reads earlier.
    named = {"time": f.parse_time("3:00 PM EST", "America/New_York")}
    assert f.first_tip(f.named_first([umb, named]), day, True) == ("2026-12-20T20:00:00Z", False)
    # A time in a zone the site does not know counts only when no other page has a time.
    unknown = {"time": f.parse_time("11 AM (XYZ)", "America/New_York")}
    assert f.first_tip(f.named_first([concordia, unknown]), day, True) == ("2026-12-20T20:30:00Z", False)
    assert f.first_tip([unknown], day, True) == ("2026-12-20T16:00:00Z", False)
    assert f.first_tip([], day, True) == (None, True)


def test_a_live_stats_button_that_points_at_a_video_is_not_a_stats_link():
    # FDU-Florham's Live Stats button went to the YouTube stream of its game with Roanoke (2026-12-19).
    yt = "https://www.youtube.com/live/nq17O2ApS6c"
    block = f'<a href="{yt}">Watch</a><a href="{yt}">Live Stats</a>'
    assert f.links_in(block, "https://fdudevils.com/") == {"video": yt}
    # A stat.center page for a whole tournament is no game's stats link. The game's own page is.
    block = '<a href="https://stat.center/scorerstable-live.html?event=Music%20City%20Classic">Live Stats</a>'
    assert f.links_in(block, "https://roanokemaroons.com/") == {}
    block = '<a href="https://stat.center/view.html?e=owuvk24">Live Stats</a>'
    assert f.links_in(block, "https://roanokemaroons.com/") == {"live_stats": "https://stat.center/view.html?e=owuvk24"}


def test_public_shorteners_and_tournament_pages_are_resolved():
    # East Texas Baptist vs La Verne (2026-12-19): bit.ly to the Daytona Beach Shootout's StatBroadcast page.
    assert f.is_short("https://bit.ly/WBBdaytonaBEACHliveSTATS26")
    assert f.is_short("https://tinyurl.com/abc123")
    assert not f.is_short("https://stats.statbroadcast.com/broadcast/?id=691440")
    assert f.SB_EVENTS.search("https://www.statbroadcast.com/events/central.php?tid=885")
    assert f.SB_EVENTS.search("https://www.statbroadcast.com/events/statbroadcast.php?gid=ccmm")
    assert not f.SB_EVENTS.search("https://stats.statbroadcast.com/broadcast/?id=691440")


def test_atlantic_zone_and_unknown_zone_order():
    # North Central (IL)'s page listed its game with Gettysburg in San Juan at "6 PM (AST)" (2026-12-19).
    assert f.parse_time("6 PM (AST)", "America/Chicago") == (18, 0, "America/Puerto_Rico", True)
    assert f.parse_time("7 PM HST", "America/Chicago") == (19, 0, "Pacific/Honolulu", True)
    assert f.parse_time("6 PM (XYZ)", "America/Chicago") == (18, 0, "America/Chicago", None)
    rows = [{"time": (18, 0, "America/Chicago", None)}, {"time": (17, 0, "America/New_York", False)},
            {"time": (13, 30, "America/New_York", True)}]
    assert [r["time"][3] for r in f.named_first(rows)] == [True, False, None]


# ---------------------------------------------------------------- play-by-play for the win probability chart

def test_scoring_plays_keep_only_score_changes_and_carry_the_clock():
    rows = [(1, "09:45", 2, 0), (1, "--", None, None), (1, "09:27", 2, 2), (1, "09:20", 2, 2), (2, "--", 4, 2)]
    assert f.scoring_plays(rows) == [[1, 585, 2, 0], [1, 567, 2, 2], [2, 560, 4, 2]]


SIDEARM_PBP = """<table class="sidearm-table play-by-play"><caption>Play By Play - {cap}</caption><tbody>{rows}</tbody></table>"""
SIDEARM_ROW = "<tr><td>{t}</td><td>x</td><td>{v} <span>(+2)</span></td><td></td><td>{h}</td><td></td></tr>"


def test_sidearm_plays_number_the_periods_in_page_order():
    page = (SIDEARM_PBP.format(cap="1st", rows=SIDEARM_ROW.format(t="09:45", v=2, h=0) + "<tr><td>--</td><td>a</td><td></td><td></td><td></td><td></td></tr>")
            + SIDEARM_PBP.format(cap="2nd", rows=SIDEARM_ROW.format(t="00:30", v=2, h=3)))
    got = f.sidearm_plays(f.BeautifulSoup(page, "html.parser"))
    assert got == {"regulation": 4, "plays": [[1, 585, 2, 0], [2, 30, 2, 3]]}
    assert f.sidearm_plays(f.BeautifulSoup("<table></table>", "html.parser")) is None


def test_presto_plays_read_the_period_from_the_caption_id():
    row = '<tr class="row"><td class="time">{t}</td><td class="score"><span class="v-score">{v}</span> - <span class="h-score">{h}</span></td></tr>'
    page = ('<table><caption><h2><span id="prd1">1st Half</span></h2></caption>' + row.format(t="19:48", v=0, h=2) + row.format(t="19:17", v=0, h=2) + "</table>"
            '<table><caption><h2><span id="prd3">Overtime</span></h2></caption>' + row.format(t="04:00", v=3, h=2) + "</table>")
    got = f.presto_plays(f.BeautifulSoup(page, "html.parser"))
    assert got == {"regulation": 2, "plays": [[1, 1188, 0, 2], [3, 240, 3, 2]]}


def test_chartable_needs_a_d3_final():
    g = {"final": [60, 50], "boxscore": "https://x.com/boxscore/1", "division": None, "modeled": True}
    assert f.chartable(g)
    assert not f.chartable({**g, "final": None})
    assert not f.chartable({**g, "division": "NAIA"})
    assert not f.chartable({**g, "off": "Postponed"})


def test_record_plays_saves_plays_and_counts_tries(tmp_path, monkeypatch):
    day = date(2026, 12, 19)
    monkeypatch.setattr(f, "SLATES", tmp_path / "slates")
    monkeypatch.setattr(f, "PLAYS", tmp_path / "plays")
    f.SLATES.mkdir()
    game = {"id": "a", "home": "H", "away": "V", "final": [60, 50], "boxscore": "https://x.com/boxscore/1", "division": None}
    other = {**game, "id": "b", "boxscore": "https://x.com/boxscore/2"}
    (f.SLATES / "2026-12-19.json").write_text(json.dumps({"games": [game, other]}))
    monkeypatch.setattr(f, "get", lambda url: url)
    monkeypatch.setattr(f, "_presto_cache", {})
    monkeypatch.setattr(f, "page_plays", lambda page, url: {"regulation": 4, "plays": [[4, 0, 60, 50]]} if url.endswith("1") else None)
    out = {"errors": []}
    assert f.record_plays(out, [day]) == 1
    stored = json.loads((f.PLAYS / "2026-12-19.json").read_text())
    assert stored == {"a": {"regulation": 4, "plays": [[4, 0, 60, 50]]}, "b": {"tries": 1}}
    for _ in range(5):
        f.record_plays(out, [day])
    assert json.loads((f.PLAYS / "2026-12-19.json").read_text())["b"] == {"tries": f.PLAY_TRIES}


def test_game_plays_orient_the_plays_by_the_final_score():
    page = SIDEARM_PBP.format(cap="1st", rows=SIDEARM_ROW.format(t="09:45", v=2, h=0) + SIDEARM_ROW.format(t="00:10", v=50, h=60))
    found = f.page_plays(page, "https://x.com/sports/womens-basketball/stats/2026-27/y/boxscore/1")
    assert f.game_plays({"final": [60, 50]}, found)["plays"] == [[1, 585, 0, 2], [1, 10, 60, 50]]
    assert f.game_plays({"final": [50, 60]}, found)["plays"] == [[1, 585, 2, 0], [1, 10, 50, 60]]
    assert f.game_plays({"final": [61, 50]}, found) is None
    assert f.game_plays({"final": [60, 50]}, None) is None
    assert f.game_plays({"final": [60, 50]}, {"tries": 2}) is None


def test_record_plays_uses_the_macs_copy_of_a_presto_play_by_play(tmp_path, monkeypatch):
    monkeypatch.setattr(f, "SLATES", tmp_path / "slates")
    monkeypatch.setattr(f, "PLAYS", tmp_path / "plays")
    f.SLATES.mkdir()
    url = "https://x.com/sports/wbkb/2026-27/boxscores/20261219_00t2.xml"
    game = {"id": "a", "home": "H", "away": "V", "final": [53, 60], "boxscore": url, "division": None}
    (f.SLATES / "2026-12-19.json").write_text(json.dumps({"games": [game]}))
    monkeypatch.setattr(f, "_presto_cache", {"plays": {url: {"regulation": 4, "plays": [[4, 17, 60, 53]]}}})

    def refused(u):
        raise AssertionError("the page is not requested when the cache has the plays")
    monkeypatch.setattr(f, "get", refused)
    assert f.record_plays({"errors": []}, [date(2026, 12, 19)]) == 1
    assert json.loads((f.PLAYS / "2026-12-19.json").read_text())["a"]["plays"] == [[4, 17, 53, 60]]


def test_presto_snapshot_reads_the_plays_of_a_finished_game_no_run_has_saved(monkeypatch, tmp_path):
    row = '<tr class="row"><td class="time">{t}</td><td class="score"><span class="v-score">{v}</span> - <span class="h-score">{h}</span></td></tr>'
    pbp = '<table><caption><h2><span id="prd4">4th Quarter</span></h2></caption>' + row.format(t="00:17", v=53, h=60) + "</table>"
    asked = []

    def served(url, *a, **k):
        asked.append(url)
        return pbp if "/boxscores/" in url else (FIX / "presto_willamette_2025.html").read_text()
    monkeypatch.setattr(f, "get", served)
    monkeypatch.setattr(f, "load_schools", lambda: {"Lasell": PRESTO_SCHOOL})
    monkeypatch.setattr(f, "SLATES", tmp_path)
    monkeypatch.setattr(f, "PLAYS", tmp_path / "plays")
    monkeypatch.setattr(f, "PRESTO_CACHE", tmp_path / "presto_cache.json")
    monkeypatch.setattr(f, "EXTRA", tmp_path / "none.json")
    monkeypatch.setattr(f, "_presto_cache", None)
    monkeypatch.setattr(f, "TODAY", "2026-11-06")
    monkeypatch.setattr(f.time, "sleep", lambda s: None)
    done, saved = PRESTO_URL.replace("h03q", "zzzz"), PRESTO_URL.replace("h03q", "yyyy")
    games = [{"id": "b", "date": "2026-11-06", "home": "Lasell", "away": "Hope", "final": [60, 53], "boxscore": done, "box_read": True},
             {"id": "c", "date": "2026-11-06", "home": "Lasell", "away": "Hope", "final": [70, 50], "boxscore": saved, "box_read": True}]
    (tmp_path / "2026-11-06.json").write_text(json.dumps({"date": "2026-11-06", "games": games}))
    (tmp_path / "plays").mkdir()
    (tmp_path / "plays" / "2026-11-06.json").write_text(json.dumps({"c": {"regulation": 4, "plays": [[4, 0, 70, 50]]}}))
    f.presto_snapshot()
    cache = json.loads((tmp_path / "presto_cache.json").read_text())
    assert cache["plays"] == {done: {"regulation": 4, "plays": [[4, 17, 53, 60]]}}
    assert saved not in asked


def test_feed_plays_keep_each_change_of_score():
    full = {"Game": {"Rules": {"PeriodMinutes": 10}},
            "Plays": [{"Period": 1, "ClockSeconds": 585, "Score": {"VisitingTeam": 2, "HomeTeam": 0}}, {"Period": 1, "ClockSeconds": 570},
                      {"Period": 1, "ClockSeconds": 560, "Score": {"VisitingTeam": 2, "HomeTeam": 0}},
                      {"Period": 4, "ClockSeconds": 3, "Score": {"VisitingTeam": 2, "HomeTeam": 3}}]}
    assert f.feed_plays(full) == {"regulation": 4, "plays": [[1, 585, 2, 0], [4, 3, 2, 3]]}
    assert f.feed_plays({"Game": {}, "Plays": []}) is None


def test_record_plays_takes_the_feed_read_at_the_final_and_a_link_from_a_schedule_page(tmp_path, monkeypatch):
    day = date(2026, 12, 19)
    monkeypatch.setattr(f, "SLATES", tmp_path / "slates")
    monkeypatch.setattr(f, "PLAYS", tmp_path / "plays")
    monkeypatch.setattr(f, "_presto_cache", {})
    f.SLATES.mkdir()
    fed = {"id": "a", "date": "2026-12-19", "home": "H", "away": "V", "final": [3, 2], "division": None}
    linked = {"id": "b", "date": "2026-12-19", "home": "Hope", "away": "Calvin", "final": [60, 50], "division": None}
    (f.SLATES / "2026-12-19.json").write_text(json.dumps({"games": [fed, linked]}))
    monkeypatch.setattr(f, "FEED_PLAYS", {"a": {"regulation": 4, "plays": [[4, 3, 2, 3]]}})
    monkeypatch.setattr(f, "get", lambda url: url)
    monkeypatch.setattr(f, "page_plays", lambda page, url: {"regulation": 4, "plays": [[4, 0, 50, 60]]} if url == "https://x.com/box" else None)
    out = {"errors": []}
    # The finals pass has no schedule pages, so the game with no link waits.
    assert f.record_plays(out, [day]) == 1
    assert json.loads((f.PLAYS / "2026-12-19.json").read_text()) == {"a": {"regulation": 4, "plays": [[4, 3, 3, 2]]}}
    pages = {"Hope": [f.row(day, None, True, False, "Calvin", {"boxscore": "https://x.com/box"}, "W 60-50", "", "")]}
    assert f.record_plays(out, [day], every_try=True, pages=pages) == 1
    assert json.loads((f.PLAYS / "2026-12-19.json").read_text())["b"]["plays"] == [[4, 0, 60, 50]]


def test_record_finals_applies_a_link_set_by_hand(tmp_path, monkeypatch):
    # A finals run that started before a full run replaced its slate, and the hand-set link was lost (2026-12-20).
    monkeypatch.setattr(f, "SLATES", tmp_path)
    monkeypatch.setattr(f, "PLAYS", tmp_path / "plays")
    monkeypatch.setattr(f, "_presto_cache", {})
    game = {"id": "g", "date": "2026-12-20", "home": "Bethel", "away": "Scranton", "tip": "2026-12-20T18:00:00Z", "off": "Postponed",
            "link": "https://www.statbroadcast.com/events/statbroadcast.php?t=1&gid=roll"}
    (tmp_path / "2026-12-20.json").write_text(json.dumps({"date": "2026-12-20", "games": [game]}))
    monkeypatch.setattr(f, "now", lambda: datetime(2026, 12, 20, 18, 30, tzinfo=timezone.utc))
    sb = "https://stats.statbroadcast.com/broadcast/?id=695465"
    f.record_finals({"errors": []}, date(2026, 12, 20), {}, {"g": sb})
    assert json.loads((tmp_path / "2026-12-20.json").read_text())["games"][0]["link"] == sb


def test_trinity_at_maryville_tips_at_noon_eastern():
    # Trinity (TX) at Maryville, 2026-12-20: Maryville's page said "Noon", Trinity's "12:00 PM". The site read
    # Trinity's time as Central (18:00 UTC), so the 87-84 final looked too early to be real and was dropped.
    day = date(2026, 12, 20)
    maryville = {"time": f.parse_time("Noon", "America/New_York")}
    trinity = f.at_venue({"time": f.parse_time("12:00 PM", "America/Chicago")}, "America/New_York")
    assert f.tip_time(maryville, day) == f.tip_time(trinity, day) == ("2026-12-20T17:00:00Z", False)
    # A time that names its zone keeps it.
    named = {"time": f.parse_time("11:00 AM CT", "America/Chicago")}
    assert f.at_venue(named, "America/New_York") == named
    # A passed tipoff changes to an earlier time, and stays against a later time or none.
    at = datetime(2026, 12, 20, 18, 45, tzinfo=timezone.utc)
    assert f.kept_tip("2026-12-20T18:00:00Z", "2026-12-20T17:00:00Z", at) == ("2026-12-20T17:00:00Z", None)
    assert f.kept_tip("2026-12-20T18:00:00Z", "2026-12-20T20:00:00Z", at) == ("2026-12-20T18:00:00Z", False)
    assert f.kept_tip("2026-12-20T18:00:00Z", None, at) == ("2026-12-20T18:00:00Z", False)
    # A tipoff still to come follows the page.
    assert f.kept_tip("2026-12-20T20:00:00Z", "2026-12-20T21:00:00Z", at) == ("2026-12-20T21:00:00Z", None)


def test_statbroadcast_short_links_are_game_pages():
    # Maryville's page linked Trinity (TX) at Maryville as statb.us/b/686646 (2026-12-20).
    assert f.unshorten("http://statb.us/b/686646") == "https://stats.statbroadcast.com/broadcast/?id=686646"
    block = '<a href="http://statb.us/b/686646">Live Stats</a>'
    assert f.links_in(block, "https://mcscots.com/") == {"live_stats": "https://stats.statbroadcast.com/broadcast/?id=686646"}


def test_matchups_by_day_leaves_out_the_name_of_a_team_of_another_division():
    games = [{"date": "2027-01-02", "away": "Calvin", "home": "Hope"},
             {"date": "2027-01-02", "away": "Union", "home": "LaGrange", "division": 2, "d3": "LaGrange"},
             {"date": "2027-01-05", "away": "Hope", "home": "Alma", "division": None}]
    assert f.matchups_by_day(games) == {"2027-01-02": [["Calvin", "Hope"], [None, "LaGrange"]], "2027-01-05": [["Hope", "Alma"]]}


def test_the_remaining_games_start_today():
    games = [{"date": "2027-01-05", "away": "Trine", "home": "Hope", "pregame_wp": 0.91236, "neutral": True},
             {"date": "2027-01-01", "away": "Alma", "home": "Hope", "pregame_wp": 0.9, "neutral": False},
             {"date": "2027-01-02", "away": "Calvin", "home": "Hope", "pregame_wp": 0.81, "neutral": False},
             {"date": "2027-01-02", "away": "Union", "home": "LaGrange", "division": 2, "d3": "LaGrange", "pregame_wp": 0.4}]
    assert f.upcoming_by_day(games, "2027-01-02") == {
        "2027-01-02": [{"away": "Calvin", "home": "Hope", "homeChance": 0.81}, {"away": "Union", "home": "LaGrange", "awayDivision": 2}],
        "2027-01-05": [{"away": "Trine", "home": "Hope", "homeChance": 0.912, "neutral": True}]}


def test_the_last_remaining_games_stay_when_the_stat_lab_does_not_answer(monkeypatch, tmp_path):
    def fail(name):
        raise TimeoutError("no answer")
    monkeypatch.setattr(f, "SLATES", tmp_path)
    monkeypatch.setattr(f, "load_schools", dict)
    monkeypatch.setattr(f, "statlab", fail)
    last = {"2027-01-05": [{"away": "Trine", "home": "Hope", "homeChance": 0.9}]}
    out = f.collect({"upcoming": last})
    assert (out["upcoming"], len(out["errors"])) == (last, 1)


def test_the_poll_numbers_continue_with_the_team_rating():
    source = {"poll": {"source": "D3hoops.com", "edition": "Week 4", "url": "https://example.com/week4", "teams": [
                  {"team": "NYU", "order": 1, "rank": 1, "votes": 617}, {"team": "Trine", "order": 2, "rank": None, "votes": 3}]},
              "npi": {"teams": [{"team": "Bowdoin", "rank": 1}, {"team": "NYU", "rank": 2}]}}
    games = [{"home": "NYU", "away": "Alma", "home_rank": 1, "away_rank": 90}, {"home": "Trine", "away": "Bowdoin", "home_rank": 200, "away_rank": 2}]
    out = f.team_rankings(source, games)
    assert out["poll"] == {"NYU": 1, "Trine": 2, "Bowdoin": 3, "Alma": 4}
    assert out["npi"] == {"Bowdoin": 1, "NYU": 2}
    assert out["source"] == {"name": "D3hoops.com", "edition": "Week 4", "url": "https://example.com/week4", "ranked": 1, "voted": 2}


def test_a_later_slate_has_the_games_of_both_sources_with_times_and_records(monkeypatch, tmp_path):
    monkeypatch.setattr(f, "LATER", tmp_path / "later.json")
    day = date(2027, 1, 2)
    schools = {t: {"team": t, "type": "Presto", "schedule": f"https://{t.lower()}.example.com/sports/womens-basketball/schedule", "tz": "America/New_York"}
               for t in ("Hope", "Calvin", "Alma", "Trine")}
    pages = {"Hope": [f.row(day, (15, 0, "America/New_York"), True, False, "Calvin", {}, "", "")],
             "Alma": [f.row(day, None, True, False, "Trine", {}, "", "")]}
    listed = {"date": "2027-01-02", "home": "Hope", "away": "Calvin", "neutral": False, "pregame_wp": 0.8, "pregame_margin": 9.0}
    finals = [{"date": "2026-12-01", "home": "Calvin", "away": "Alma", "final": [70, 60]},
              {"date": "2027-01-02", "home": "Calvin", "away": "Alma", "final": [70, 60]}]
    f.write_later([day], {day: [listed]}, schools, pages, {}, {}, MEMBERS, None, finals)
    [slate] = json.loads(f.LATER.read_text())
    assert [(g["away"], g["home"], g["tip"], g["pregame_wp"], g["modeled"], g["away_wl"], g["home_wl"]) for g in slate["games"]] == [
        ("Calvin", "Hope", "2027-01-02T20:00:00Z", 0.8, True, [1, 0], None), ("Trine", "Alma", None, 0.5, False, None, [0, 1])]


# ---------------------------------------------------------------- the exit code, which update.yml reads

@pytest.mark.parametrize("errors,code", [(["Huntingdon schedule: HTTP Error 405: Not Allowed"], 3), ([], 0)])
def test_a_page_that_fails_is_not_a_crash(monkeypatch, tmp_path, errors, code):
    monkeypatch.setattr(f, "BASE", tmp_path)
    monkeypatch.setattr(f, "DATA", tmp_path)
    monkeypatch.setattr(f, "OUT", tmp_path / "data.json")
    monkeypatch.setattr(f, "finals_only", lambda previous: {"errors": errors})
    monkeypatch.setattr(sys, "argv", ["fetch_data.py", "--finals"])
    assert f.main() == code
