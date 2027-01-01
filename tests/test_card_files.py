"""The files in docs/card/: the facts of each game card, from the page's own functions."""
import json
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone

import pytest

import build_site as b
from test_live_model import CONSTS, FUNCS, source

needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")


def sat(team, name, mpg, ppg, **more):
    return {"team": team, "name": name, "class": "JR", "mpg": mpg, "ppg": ppg, "rpg": 3.9, "apg": 1.6, "out": 0, **more}


# Rochester at Hamilton, 2026-12-04: a win at a 33.2% chance. The interest score is 54.48. The card shows 54, and a
# score rounded to 54.5 shows as 55.
FINISHED = {"id": "2026-12-04-rochester-at-hamilton", "date": "2026-12-04", "tip": "2026-12-05T00:00:00Z", "neutral": False,
            "home": "Hamilton", "away": "Rochester", "home_rank": 82, "away_rank": 20, "home_lev": 4.99, "away_lev": 18.7,
            "home_tourn": 0.029, "away_tourn": 0.809, "pregame_wp": 0.332, "pregame_margin": -4.8, "final": [73, 65],
            "home_wl": [3, 2], "away_wl": [8, 0], "feed": None, "link": "https://example.com/box", "video": "https://example.com/watch",
            "ripple": ["Rochester"], "height_gap": {"team": "Hamilton", "inches": 2.1}, "label": None, "off": None,
            "home_roster": ["Jane Doe"], "top_lines": [{"team": "Hamilton", "name": "Jane Doe", "class": "SR", "gmsc": 20.0}],
            "sat": [sat("Hamilton", "At Limit", 10.0, 4.0), sat("Rochester", "Below Limit", 9.9, 12.0),
                    sat("Rochester", "Honor Below", 9.9, 5.0, honors=["2025-26 All-Region, 3rd team"], out=2),
                    sat("Hamilton", "Equal Minutes", 10.0, 6.0),
                    dict(sat("Hamilton", "All Season", 0.0, 0.0, last={"mpg": 28.2, "ppg": 8.4}, out=1), rpg=0.0, apg=0.0)],
            "newcomer_games": []}
FUTURE = dict(FINISHED, id="2099-01-02-calvin-at-hope", date="2099-01-02", tip="2099-01-02T00:00:00Z", home="Hope", away="Calvin",
              home_rank=7, away_rank=71, home_lev=18.31, away_lev=-0.24, pregame_wp=0.8, pregame_margin=9.0, final=None,
              home_wl=None, away_wl=[0, 3], sat=[sat("Hope", "Old List", 30.0, 9.0)], link="https://www.statbroadcast.com/events/x", ripple=[], height_gap=None)
OFF = dict(FUTURE, id="2099-01-02-trine-at-alma", home="Alma", away="Trine", off="Postponed")
# UW-Whitewater at WashU, 2026-11-07: a win by the away team, so results.json has two entries in different orders.
AWAY_WIN = dict(FINISHED, id="2026-11-07-uwwhitewater-at-washu", tip="2026-11-07T22:00:00Z", home="WashU", away="UW-Whitewater",
                home_rank=4, away_rank=27, home_lev=0, away_lev=0, home_tourn=0.995, away_tourn=0.732, pregame_wp=0.859,
                pregame_margin=11.9, final=[56, 58], home_wl=[1, 0], away_wl=[1, 0], ripple=[], height_gap=None, sat=[])
# Division II Union had the rank of the Division III team with the same name in the slate of 2026-10-31. The record here is
# for the test: a slate can also give the other team a record.
OTHER_HOME = dict(FINISHED, id="2026-10-31-lagrange-at-union", home="Union", away="LaGrange", division=2, d3="LaGrange",
                  neutral=True, label="Exhibition", home_rank=150, away_rank=237, final=[70, 60], pregame_wp=0.5,
                  pregame_margin=0.0, home_wl=[2, 1], away_wl=[1, 2],
                  sat=[sat("Union", "Division Two", 25.0, 9.0), sat("LaGrange", "Ann Lee", 20.0, 7.0)])
OTHER_AWAY = dict(OTHER_HOME, id="2026-11-01-union-at-lagrange", home="LaGrange", away="Union", division=1, home_rank=237, away_rank=150, sat=[])
IN_PROGRESS = dict(FUTURE, id="2099-01-02-olivet-at-adrian", home="Adrian", away="Olivet",
                   snapshot={"home": 50, "away": 49, "status": "02:00 Q4", "at": "2099-01-02T01:30:00+00:00"})
# A game with no tipoff time and no stats link, and a home team with punctuation in its name.
# Its slate has no ratings for it (`modeled` false), so its margin of 0.0 is a placeholder.
NO_TIME = dict(FUTURE, id="2099-01-02-husson-at-stjosephsme", tip=None, home="St. Joseph's (ME)", away="Husson", link=None,
               modeled=False, pregame_margin=0.0)
POLL = {"name": "D3hoops.com", "edition": "Week 4", "url": "https://example.com/week4", "ranked": 25, "voted": 44}
GAMES = [FINISHED, AWAY_WIN, FUTURE, OFF, OTHER_HOME, OTHER_AWAY, IN_PROGRESS, NO_TIME]
GAME_KEYS = {"id", "tip", "neutral", "away", "home", "final", "off", "label", "homeChance", "winnerChance", "interest", "leverage",
             "upset", "ripple", "heightGap", "watch", "stats", "statsLabel", "chart", "parts", "status", "noMinutes"}


@pytest.fixture
def site(tmp_path, monkeypatch):
    """Two slates, one with no games, and a schedule of three nights. Only the first slate is a night of the schedule."""
    slates = tmp_path / "data"
    slates.mkdir()
    for day, games in (("2026-12-04", GAMES), ("2026-10-26", [])):
        (slates / f"{day}.json").write_text(json.dumps({"date": day, "built": "2026-12-05T02:17:04+00:00", "games": games}))
    logos = tmp_path / "docs" / "logos"
    logos.mkdir(parents=True)
    for name in ("hamilton", "st-joseph-s-me"):
        (logos / f"{name}.webp").write_text("")
    monkeypatch.setattr(b, "SLATES", slates)
    plays = tmp_path / "plays"
    plays.mkdir()
    # The first game has plays. The second has an entry with no plays, which copy_slates() leaves out of plays/.
    (plays / "2026-12-04.json").write_text(json.dumps({FINISHED["id"]: {"regulation": 4, "plays": [[1, 589, 2, 0]]},
                                                        AWAY_WIN["id"]: {"regulation": 4, "plays": []}}))
    monkeypatch.setattr(b, "PLAYS", plays)
    monkeypatch.setattr(b, "LATER", tmp_path / "later.json")
    monkeypatch.setattr(b, "team_colors", lambda: {"Hamilton": "#002F86", "Rochester": "#FFD100", "Union": "#880000", "LaGrange": "#111111"})
    monkeypatch.setattr(b, "OUT", tmp_path / "docs" / "index.html")
    monkeypatch.setattr(b, "DATA", {"fetched_at": "2026-12-05T02:17:04+00:00",
                                    "dates": {"2027-01-05": 9, "2026-12-04": 4, "2027-01-02": 1},
                                    "conferences": {"Hope": "MIAA", "Hamilton": "NESCAC"},
                                    "field": {"tags": {"Hope": "AQ"}}, "quality": {"Hope": 1.0},
                                    "rankings": {"poll": {"Rochester": 3, "Hamilton": 60, "LaGrange": 250, "Union": 5},
                                                 "npi": {"Rochester": 1, "Hamilton": 30, "LaGrange": 9, "Union": 4}, "source": POLL},
                                    "matchups": {"2026-12-04": [["Calvin", "Hope"]], "2027-01-02": [["Hope", None]]}})
    return tmp_path / "docs" / "card"


def read(path):
    return json.loads(path.read_text())


def card_games(site):
    """The games of the first slate's card file, by the fixture's order."""
    return read(site / "2026-12-04.json")["games"]


def page_cards(games):
    """card() of the page for each game, as the browser draws it before it reads a live score."""
    js = "\n".join(source(n) for n in dict.fromkeys(CONSTS + FUNCS + ["card", "line", "logo", "fieldTag", "wlTag", "rootFor", "fmtTime", "ago"])) + """
const TEAMS=411,BOOT={},LOGOS=new Set(),stars=new Set(),focusTeam='';
const games=JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(games.map(g=>{g.st=initState(g);return card(g);})));"""
    out = subprocess.run(["node", "-e", js], input=json.dumps(games), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_each_slate_has_a_card_file_with_its_games_in_order(site):
    b.write_card_files()
    assert sorted(p.name for p in site.iterdir()) == ["2026-10-26.json", "2026-12-04.json", "index.json", "matchups.json", "results.json", "upcoming.json"]
    day = read(site / "2026-12-04.json")
    assert (day["date"], day["built"]) == ("2026-12-04", "2026-12-05T02:17:04+00:00")
    assert [g["id"] for g in day["games"]] == [g["id"] for g in GAMES]
    assert read(site / "2026-10-26.json")["games"] == []


def test_the_index_lists_the_nights_and_teams_of_the_page(site):
    b.write_card_files()
    assert read(site / "index.json") == {
        "season": "2026-27", "poll": POLL,
        # The count comes from the card file. A night with no file has the count of the schedule.
        "days": [{"date": "2026-12-04", "games": 8, "file": True}, {"date": "2027-01-02", "games": 1, "file": False},
                 {"date": "2027-01-05", "games": 9, "file": False}],
        "teams": {"Hope": {"conference": "MIAA", "field": "AQ", "above54": 1.0},
                  "Hamilton": {"conference": "NESCAC", "field": None, "above54": None}}}
    assert read(site / "results.json") == [["Hamilton", "Rochester"], ["UW-Whitewater", "WashU"]]


def test_a_later_day_has_a_card_file_until_it_has_a_slate(site):
    later = dict(FUTURE, id="2027-01-02-calvin-at-hope", date="2027-01-02", tip=None)
    old = dict(FUTURE, id="2026-12-04-old", date="2026-12-04")
    b.LATER.write_text(json.dumps([{"date": day, "built": "2026-12-26T17:07:00+00:00", "games": [g]} for day, g in (("2026-12-04", old), ("2027-01-02", later))]))
    b.write_card_files()
    assert [(g["id"], g["tip"], g["homeChance"]) for g in read(site / "2027-01-02.json")["games"]] == [("2027-01-02-calvin-at-hope", None, 0.8)]
    assert [g["id"] for g in card_games(site)] == [g["id"] for g in GAMES]
    assert [d["file"] for d in read(site / "index.json")["days"]] == [True, True, False]


def test_the_matchups_come_from_the_card_file_and_then_from_the_schedule(site):
    b.write_card_files()
    # The schedule of 2026-12-04 has Calvin at Hope, and the card file has other games. 2027-01-05 has no teams yet.
    assert read(site / "matchups.json") == {
        "2026-12-04": [["Rochester", "Hamilton"], ["UW-Whitewater", "WashU"], ["Calvin", "Hope"], ["Trine", "Alma"],
                       ["LaGrange", None], [None, "LaGrange"], ["Olivet", "Adrian"], ["Husson", "St. Joseph's (ME)"]],
        "2027-01-02": [["Hope", None]]}


def test_the_remaining_games_come_from_the_cards_and_then_from_the_schedule(site, monkeypatch):
    # The time of the fetch is still 2026-12-04 in New York.
    past = dict(FUTURE, id="2026-12-03-calvin-at-hope", date="2026-12-03")
    at_union = dict(OTHER_HOME, id="2026-12-05-lagrange-at-union", final=None, tip="2026-12-05T20:00:00Z")
    for day, g in (("2026-12-03", past), ("2026-12-05", at_union)):
        (b.SLATES / f"{day}.json").write_text(json.dumps({"date": day, "built": "2026-12-05T02:17:04+00:00", "games": [g]}))
    later = [{"away": "Trine", "home": "Hope", "homeChance": 0.9}, {"away": "Yale", "home": "Alma", "awayDivision": 1}]
    monkeypatch.setitem(b.DATA, "upcoming", {"2027-01-02": later, "2026-12-03": later, "2026-12-04": later, "2027-01-05": []})
    b.write_card_files()
    assert read(site / "upcoming.json") == {"season": "2026-27", "days": {
        "2026-12-04": [
            {"away": "Olivet", "home": "Adrian", "homeChance": 0.8, "tip": "2099-01-02T00:00:00Z", "card": "2099-01-02-olivet-at-adrian"},
            {"away": "Calvin", "home": "Hope", "homeChance": 0.8, "tip": "2099-01-02T00:00:00Z", "card": "2099-01-02-calvin-at-hope"},
            {"away": "Husson", "home": "St. Joseph's (ME)", "card": "2099-01-02-husson-at-stjosephsme"}],
        "2026-12-05": [{"away": "LaGrange", "home": "Union", "homeDivision": 2, "neutral": True, "tip": "2026-12-05T20:00:00Z",
                        "card": "2026-12-05-lagrange-at-union"}],
        "2027-01-02": [{"away": "Yale", "home": "Alma", "awayDivision": 1}, {"away": "Trine", "home": "Hope", "homeChance": 0.9}]}}


@needs_node
def test_the_scores_and_flags_are_the_ones_on_the_page(site):
    b.write_card_files()
    games = card_games(site)
    # A score read during a game stays out of the card file, so the page's card has none either.
    cards = page_cards([dict(g, snapshot=None) for g in GAMES])
    for g, card in zip(games, cards):
        assert int(g["interest"]["rating"] + 0.5) == int(re.search(r'class="int">(\d+)<', card)[1]), g["id"]
        assert g["upset"] == ('class="tag upset"' in card), g["id"]
        assert "Lev " not in card, g["id"]
        assert (g["statsLabel"] or "") == "".join(re.findall(r'class="tag quiet">(stats on [^<]+|no live stats)<', card)), g["id"]
    # Older versions of the phone app show it.
    assert [g["leverage"] for g in games] == pytest.approx([23.69, 0, 18.55, 18.55, None, None, 18.55, 18.55])
    assert [g["upset"] for g in games] == [True, True, False, False, False, False, False, False]
    assert [g["winnerChance"] for g in games] == [0.332, pytest.approx(0.141), None, None, None, None, None, None]
    assert [g["statsLabel"] for g in games] == [None, None, "stats on StatBroadcast", None, None, None, "stats on StatBroadcast", "no live stats"]


def test_a_game_has_only_the_facts_of_its_card(site):
    b.write_card_files()
    games = card_games(site)
    for g in games:
        assert g["status"] == ("final" if g["final"] else "scheduled")
        assert set(g) == GAME_KEYS and set(g["interest"]) == {"rating", "poll", "npi"}
        for side in ("away", "home"):
            assert set(g[side]) == {"name", "division", "logo", "ranks", "record"} and set(g[side]["ranks"]) == {"rating", "poll", "npi"}
    assert [g["final"] for g in games] == [[73, 65], [56, 58], None, None, [70, 60], [70, 60], None, None]  # 50-49 is a live score
    first = games[0]
    assert [g["tip"] for g in games] == ["2026-12-05T00:00:00Z", "2026-11-07T22:00:00Z", "2099-01-02T00:00:00Z", "2099-01-02T00:00:00Z",
                                         "2026-12-05T00:00:00Z", "2026-12-05T00:00:00Z", "2099-01-02T00:00:00Z", None]
    assert [g["homeChance"] for g in games] == [0.332, 0.859, 0.8, 0.8, None, None, 0.8, 0.8]
    assert (first["ripple"], first["heightGap"]) == (["Rochester"], {"team": "Hamilton", "inches": 2.1})
    assert (first["watch"], first["stats"], games[3]["off"]) == ("https://example.com/watch", "https://example.com/box", "Postponed")
    assert [g["neutral"] for g in games] == [False, False, False, False, True, True, False, False]
    assert [g["label"] for g in games] == [None, None, None, None, "Exhibition", "Exhibition", None, None]
    assert (first["away"]["name"], first["away"]["division"], first["away"]["ranks"], first["away"]["record"]) == ("Rochester", 3, {"rating": 20, "poll": 3, "npi": 1}, [8, 0])


def test_a_game_has_the_values_of_its_win_probability_chart(site):
    b.write_card_files()
    games = card_games(site)
    assert games[0]["chart"] == {"margin": -4.8, "plays": True, "awayColor": "#FFD100", "homeColor": "#002F86"}
    # No plays were saved for this game, and its teams have no listed color.
    assert games[1]["chart"] == {"margin": 11.9, "plays": False, "awayColor": None, "homeColor": None}
    # The page draws no chart for a game with a Division I or II team, so the game has no margin. Division II Union does
    # not get the color of the Division III team with the same name.
    assert games[4]["chart"] == {"margin": None, "plays": False, "awayColor": "#111111", "homeColor": None}
    assert games[5]["chart"] == {"margin": None, "plays": False, "awayColor": None, "homeColor": "#111111"}
    # A real margin of 0.0 stays. The placeholder of a game without ratings does not.
    assert b.card_chart(dict(FUTURE, pregame_margin=0.0), False, {})["margin"] == 0.0
    assert games[7]["chart"]["margin"] is None


@needs_node
def test_a_final_from_the_first_45_minutes_does_not_count(site):
    # canBeFinal() on the page: such a score is from the earlier game of the same feed.
    tip = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    early = dict(FINISHED, tip=tip)
    (b.SLATES / "2026-12-04.json").write_text(json.dumps({"date": "2026-12-04", "built": tip, "games": [early]}))
    b.write_card_files()
    g = card_games(site)[0]
    assert (g["final"], g["upset"], g["winnerChance"]) == (None, False, None)
    assert FINISHED["sat"] and g["noMinutes"] == []


def test_a_finished_game_lists_its_key_players_with_no_minutes(site):
    b.write_card_files()
    games = card_games(site)
    season = {"rebounds": 3.9, "assists": 1.6}
    assert games[0]["noMinutes"] == [
        {"team": "Rochester", "name": "Honor Below", "class": "JR", "averages": {"minutes": 9.9, "points": 5.0, **season},
         "honors": ["2025-26 All-Region, 3rd team"], "last": None, "gamesInRow": 3},
        {"team": "Hamilton", "name": "All Season", "class": "JR", "averages": None, "honors": [],
         "last": {"season": "2025-26", "minutes": 28.2, "points": 8.4}, "gamesInRow": 2},
        {"team": "Hamilton", "name": "Equal Minutes", "class": "JR", "averages": {"minutes": 10.0, "points": 6.0, **season},
         "honors": [], "last": None, "gamesInRow": 1},
        {"team": "Hamilton", "name": "At Limit", "class": "JR", "averages": {"minutes": 10.0, "points": 4.0, **season},
         "honors": [], "last": None, "gamesInRow": 1}]
    assert [[p["name"] for p in g["noMinutes"]] for g in games[1:]] == [[], [], [], ["Ann Lee"], [], [], []]


@needs_node
def test_a_player_with_no_minutes_all_season_has_no_numbers_on_the_page():
    names = ["esc", "SAT_N", "SAT_HEAD", "satRun", "satMpg", "satLast", "satOrder", "renderSat"]
    players = [dict(sat("Hope", "All Season", 0.0, 0.0, last={"mpg": 28.2, "ppg": 8.4}, out=1), rpg=0.0, apg=0.0), sat("Alma", "Riley Allen", 22.9, 8.9)]
    js = "\n".join(source(n) for n in names) + """
const part={querySelector:()=>({})},list={innerHTML:'',querySelectorAll:()=>[]},$=s=>s==='#sat'?part:list;
const window={},rankCut=0,games=[{away:'Alma',home:'Hope',st:{sat:JSON.parse(require('fs').readFileSync(0,'utf8'))}}];
renderSat();console.log(list.innerHTML);"""
    out = subprocess.run(["node", "-e", js], input=json.dumps(players), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    game = '<td class="lead gm">Alma at Hope<span class="reason">Final</span></td></tr>'
    blank = '<td class="n num" data-sort="0"></td>'
    assert re.findall(r"<tr>.*?</tr>", out.stdout.split("<tbody>")[1]) == [
        '<tr><td class="lead p">All Season<span class="reason">2025-26: 28.2 minutes, 8.4 points per game</span><span class="reason">No minutes in 2026-27</span></td>'
        '<td class="lead t">Hope<span class="cls"> · JR</span></td><td class="n">JR</td>' + blank * 4 + '<td class="m"></td>' + game,
        '<tr><td class="lead p">Riley Allen<span class="reason">1 game with no minutes</span></td>'
        '<td class="lead t">Alma<span class="cls"> · JR</span></td><td class="n">JR</td><td class="gs num">22.9</td><td class="n num">8.9</td>'
        '<td class="n num">3.9</td><td class="n num">1.6</td><td class="m">8.9 PTS · 3.9 REB · 1.6 AST per game</td>' + game]


@needs_node
def test_a_team_without_a_logo_file_has_no_logo(site):
    b.write_card_files()
    games = card_games(site)
    assert (games[0]["home"]["logo"], games[0]["away"]["logo"]) == ("hamilton.webp", None)
    assert (games[-1]["home"]["name"], games[-1]["home"]["logo"]) == ("St. Joseph's (ME)", "st-joseph-s-me.webp")


def test_a_division_i_or_ii_team_has_no_rank_or_record_and_its_game_has_no_model(site):
    b.write_card_files()
    at_union, at_lagrange = card_games(site)[4:6]
    lagrange = {"name": "LaGrange", "division": 3, "ranks": {"rating": 237, "poll": 250, "npi": 9}}
    assert at_union["home"] == {"name": "Union", "division": 2, "logo": None, "ranks": {"rating": None, "poll": None, "npi": None}, "record": None}
    assert at_union["away"] == {**lagrange, "logo": None, "record": [1, 2]}
    assert at_lagrange["away"] == {"name": "Union", "division": 1, "logo": None, "ranks": {"rating": None, "poll": None, "npi": None}, "record": None}
    assert at_lagrange["home"] == {**lagrange, "logo": None, "record": [2, 1]}
    for g in (at_union, at_lagrange):
        assert (g["homeChance"], g["winnerChance"], g["leverage"]) == (None, None, None)


@needs_node
def test_each_ranking_has_its_interest_score(site):
    """The score of the poll and of the NPI is the page's score of the same game with those ranks."""
    b.write_card_files()
    finished, at_union = card_games(site)[0], card_games(site)[4]
    for ranking, home, away in (("poll", 60, 3), ("npi", 30, 1)):
        same = b.card_values([dict(FINISHED, home_rank=home, away_rank=away)])[0]["interest"]
        assert finished["interest"][ranking] == same
    assert finished["interest"]["rating"] < finished["interest"]["poll"] < finished["interest"]["npi"]
    # Division II Union must not get the rank of the Division III team with its name.
    assert at_union["interest"]["poll"] == b.card_values([dict(OTHER_HOME, home_rank=None, away_rank=250)])[0]["interest"]


def test_the_files_have_no_other_ranks_before_the_first_fetch(site, monkeypatch):
    monkeypatch.delitem(b.DATA, "rankings")
    b.write_card_files()
    first = card_games(site)[0]
    assert (first["home"]["ranks"], first["interest"]["poll"]) == ({"rating": 82, "poll": None, "npi": None}, None)
    assert read(site / "index.json")["poll"] is None


@pytest.mark.parametrize("regulation, plays, final, expected", [
    # Overtime, and no points in the second quarter.
    (4, [[1, 5, 10, 8], [3, 9, 12, 20], [4, 0, 30, 30], [5, 1, 35, 38]], [35, 38], ("quarter", [[10, 8], [0, 0], [2, 12], [18, 10], [5, 8]])),
    (2, [[1, 5, 10, 8], [2, 0, 30, 29]], [30, 29], ("half", [[10, 8], [20, 21]])),
    (4, [[1, 5, 10, 8]], [35, 38], None),   # the plays end before the final score
    (4, [[1, 5, 10, 8], [4, 0, 8, 30]], [8, 30], None),   # a correction gives a quarter with fewer than 0 points
    (4, [], [35, 38], None),
    (4, [[1, 5, 10, 8]], None, None),
])
def test_the_points_of_each_quarter(regulation, plays, final, expected):
    parts = b.card_parts({"regulation": regulation, "plays": plays}, final)
    assert parts == (expected and {"part": expected[0], "regulation": regulation, "scores": expected[1]})
    assert b.card_parts(None, final) is None


@pytest.mark.parametrize("fault", ["missing", "error", "slow"])
def test_the_build_writes_the_files_when_node_fails(site, monkeypatch, capsys, fault):
    if fault == "missing":
        monkeypatch.setenv("PATH", "")
    else:
        def broken(args, **kw):
            if fault == "slow":
                raise subprocess.TimeoutExpired(args, 60)
            return subprocess.CompletedProcess(args, 1, "", "SyntaxError")
        monkeypatch.setattr(b.shutil, "which", lambda name: "/usr/bin/node")
        monkeypatch.setattr(b.subprocess, "run", broken)
    b.write_card_files()
    message = {"missing": "", "error": "interest: node failed: SyntaxError\n", "slow": "interest: node took more than 60 seconds\n"}
    assert capsys.readouterr().out == message[fault]
    first = card_games(site)[0]
    assert set(first) == GAME_KEYS
    assert (first["interest"], first["upset"], first["leverage"], first["winnerChance"]) == ({"rating": None, "poll": None, "npi": None}, False, pytest.approx(23.69), None)
    assert (first["statsLabel"], first["home"]["logo"], first["final"]) == (None, None, [73, 65])


def test_a_second_build_writes_the_same_files_and_deletes_a_day_without_a_slate(site):
    b.write_card_files()
    before = {p.name: p.read_bytes() for p in site.iterdir()}
    (site / "2026-12-01.json").write_text("{}")
    b.write_card_files()
    assert {p.name: p.read_bytes() for p in site.iterdir()} == before


def test_the_files_have_no_spaces_and_end_with_a_line_break(site):
    b.write_card_files()
    for path in site.iterdir():
        assert path.read_text() == json.dumps(read(path), separators=(",", ":")) + "\n", path.name


def test_the_build_writes_the_card_files(site, monkeypatch):
    for name in ("copy_slates", "head", "sections", "footer"):
        monkeypatch.setattr(b, name, lambda: "")
    b.main()
    assert (site / "2026-12-04.json").exists() and (site / "index.json").exists()


@needs_node
def test_the_live_file_keeps_its_interest_scores():
    # The scores that write_live() got before run_page_js() existed: one before tipoff, one from the last read.
    assert b.interests([dict(FUTURE, snapshot=None), IN_PROGRESS]) == [59.2, 95.5]
