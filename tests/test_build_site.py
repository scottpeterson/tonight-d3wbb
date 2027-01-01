"""The season top 10 lists build_site.py renders under the games."""
import json
import re
import shutil

import build_site as b


def line(name, team, gmsc, reason="", cls=None, pts=20):
    x = {"team": team, "name": name, "reason": reason, "gmsc": gmsc,
         "line": {"min": 30, "pts": pts, "reb": 5, "ast": 2, "stl": 1, "blk": 0, "fgm": 8, "fga": 12}}
    if cls is not None:
        x["class"] = cls
    return x


def game(home, away, top, nc, home_def=1.0, away_def=1.0):
    return {"home": home, "away": away, "home_def": home_def, "away_def": away_def, "final": [70, 60],
            "top_lines": top, "newcomer_games": nc}


def write_slates(tmp_path):
    # Night one: a Hope senior's 30 against a weak defense (factor 0.8) and a Smith freshman's 24 against a strong one (1.2).
    one = {"date": "2026-11-06", "games": [game("Hope", "Smith",
            [line("Ava Jones", "Hope", 30.0), line("B. Lee", "Smith", 24.0)],
            [line("B. Lee", "Smith", 24.0, "Freshman"), line("Cara Park", "Smith", 10.0, "Transfer from Hope", cls="JR")],
            home_def=1.0, away_def=0.8)]}
    two = {"date": "2026-11-07", "games": [game("Smith", "Hope",
            [line("Ava Jones", "Hope", 26.0)] + [line(f"Player {i}", "Smith", 6.0 + i) for i in range(17)],
            [], home_def=1.2, away_def=1.0)]}
    for s in (one, two):
        (tmp_path / f"{s['date']}.json").write_text(json.dumps(s))


def test_season_lists_rank_by_adjusted_score_keep_season_n_and_fill_in_the_class(tmp_path, monkeypatch):
    write_slates(tmp_path)
    monkeypatch.setattr(b, "SLATES", tmp_path)
    monkeypatch.setattr(b, "SEASON_N", 15)  # the fixture offers 20 lines, so a list of 15 shows the cut
    rosters = b.roster_classes([("Hope", "Ava Jones", "SR"), ("Smith", "Bianca Lee", "FR"), ("Smith", "Cara Perry", "SO")])
    monkeypatch.setattr(b, "roster_classes", lambda rows=None: rosters)
    s = b.season_lines()
    # A line meets the opponent's defense. Ava's 30 at home against Smith (0.8) is 24.0. Her 26 at Smith (1.2) is 31.2.
    # The freshman's 24 at Hope (1.0) ties the 24.0. The raw score breaks that tie.
    assert [(x["name"], x["adj"], x["date"]) for x in s["top"][:3]] == [("Ava Jones", 31.2, "2026-11-07"), ("Ava Jones", 24.0, "2026-11-06"), ("Bianca Lee", 24.0, "2026-11-06")]
    # Twenty lines offered, fifteen kept: the cut falls at 11.0 and drops the five below it.
    assert len(s["top"]) == b.SEASON_N and s["top"][-1]["adj"] == 11.0
    # Class comes from a full-name roster match, then from first initial plus last name. The lookup never
    # replaces a stored class.
    assert [x["class"] for x in s["top"][:3]] == ["SR", "SR", "FR"]
    # The roster name is canonical: "B. Lee" shows as Bianca Lee. A stored class keeps its stored name.
    assert [(x["name"], x["class"]) for x in s["nc"]] == [("Bianca Lee", "FR"), ("Cara Park", "JR")]
    assert [x["name"] for x in s["fr"]] == ["Bianca Lee"]


def test_roster_player_maps_a_stored_name_to_the_roster_only_when_one_player_fits():
    rosters = b.roster_classes([("Hope", "Amy Lee", "JR"), ("Hope", "Ann Lee", "SO"), ("Hope", "Zoe Park", "FR"),
                                ("Hope", "Judith Vila", "SR"), ("Hope", "Sierra Jean", "FR")])
    assert b.roster_player("Hope", "Z. Park", rosters) == ("Zoe Park", "FR")
    assert b.roster_player("Hope", "A. Lee", rosters) == ("A. Lee", "")
    assert b.roster_player("Hope", "Amy Lee", rosters) == ("Amy Lee", "JR")
    # A box score spelling maps to the roster name: extra word, swapped order.
    assert b.roster_player("Hope", "Judith Vila Marti", rosters) == ("Judith Vila", "SR")
    assert b.roster_player("Hope", "Jean Sierra", rosters) == ("Sierra Jean", "FR")
    # A name the roster lacks stands as written.
    assert b.roster_player("Smith", "Zoe Park", rosters) == ("Zoe Park", "")


def test_season_table_matches_the_nightly_columns_and_sorts():
    x = dict(line("Ava Jones", "Hope", 30.0, cls="SR"), adj=24.0, date="2026-11-06", game={"home": "Hope", "away": "Smith"})
    html = b.nc_table([x], "none")
    assert html.count("<th ") == len(b.NC_HEADERS) and 'class="nc sortable"' in html and "aria-sort=none" in html
    assert '<td class="n">SR</td>' in html and '<span class="cls"> · SR</span>' in html and "Smith at Hope" in html and "Nov 6" in html
    assert b.nc_table([], "none") == '<p class="empty">none</p>'
    # A player with more than one line in the list shows the count beside her name. A single line shows nothing.
    assert "times" not in html
    twice = b.nc_table([x, dict(x, adj=20.0, date="2026-11-07")], "none")
    assert twice.count('<span class="times"> · 2 lines</span>') == 2
    # Keyed by team and name: a namesake on another team is a different player.
    other = b.nc_table([x, dict(x, team="Smith")], "none")
    assert "times" not in other
    # LIVE_JS draws the nightly lists with the same column list.
    js = re.search(r"const NC_HEAD='<thead><tr>'\+\[(.*?)\]\.map", b.LIVE_JS).group(1)
    assert [h.strip("'") for h in js.split(",")] == b.NC_HEADERS


def test_published_slates_carry_the_class_on_old_lines_and_the_rosters(tmp_path, monkeypatch):
    write_slates(tmp_path)
    monkeypatch.setattr(b, "SLATES", tmp_path)
    monkeypatch.setattr(b, "OUT", tmp_path / "docs" / "index.html")
    rosters = b.roster_classes([("Hope", "Ava Jones", "SR"), ("Smith", "Bianca Lee", "FR")])
    monkeypatch.setattr(b, "roster_classes", lambda rows=None: rosters)
    b.copy_slates()
    out = json.loads((tmp_path / "docs" / "slates" / "2026-11-06.json").read_text())
    g = out["games"][0]
    assert [(x["name"], x["class"]) for x in g["top_lines"]] == [("Ava Jones", "SR"), ("Bianca Lee", "FR")]
    assert [x["class"] for x in g["newcomer_games"]] == ["FR", "JR"]  # the stored "JR" stays
    assert g["home_classes"] == [{"name": "Ava Jones", "class": "SR"}] and g["away_classes"] == [{"name": "Bianca Lee", "class": "FR"}]
    assert b.load_slate("2026-11-06")["games"][0]["top_lines"][0]["class"] == "SR"


def test_season_results_list_each_division_iii_final_as_winner_then_loser(tmp_path, monkeypatch):
    games = [{"home": "Hope", "away": "Calvin", "final": [70, 60]}, {"home": "Alma", "away": "Hope", "final": [50, 61]},
             {"home": "Duke", "away": "Smith", "final": [90, 40], "division": 1}, {"home": "Trine", "away": "Hope", "final": None},
             {"home": "Olivet", "away": "Hope", "final": [0, 0], "off": "Postponed"}]
    (tmp_path / "2026-11-06.json").write_text(json.dumps({"date": "2026-11-06", "games": games}))
    monkeypatch.setattr(b, "SLATES", tmp_path)
    assert b.season_results() == [["Hope", "Calvin"], ["Hope", "Alma"]]


def test_ripple_teams_get_the_waves_and_a_definition():
    # The waves follow the ripple team's name on its team line, not the card's meta line (2026-12-19).
    assert "+rippleTag(g,side)+fieldTag(g,side)" in b.LIVE_JS
    assert '<dt id="ripple">Ripple games</dt>' in b.HOW
    assert "between 10% and 90%" in b.HOW


def test_the_definition_of_the_rank_badges_has_the_limits_of_the_badges():
    # With 409 teams, the outlined badge ends at 100, and with 411 at 105.
    assert b.badge_text(411) == ("The top 25 teams have a filled badge. "
                                 "Teams ranked 26 to 105 have an outlined badge.")
    assert "26 to 100 " in b.badge_text(409)
    assert b.badge_text(len(b.DATA["conferences"])) in b.HOW


def test_ripple_button_filters_to_ripple_games():
    page = b.LIVE_JS
    assert "if(onlyRipple&&!(g.ripple||[]).length)return false;" in page
    assert "save('ripple',onlyRipple)" in page
    assert "Ripple button" in b.HOW and b.icon("ripple") in b.HOW


def test_root_for_names_the_team_the_picked_team_wants_to_win(tmp_path):
    import shutil
    import subprocess

    import pytest

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    fn = re.search(r"const ROOT_SEASON_GAMES=.*?;", b.LIVE_JS).group(0) + re.search(
        r"function rootFor\(team,g,results,q\)\{.*?\n\}\n", b.LIVE_JS, re.S).group(0)
    results = [["Hope", "Carthage"], ["Luther", "Carthage"], ["Hope", "Alma"], ["Calvin", "Alma"], ["Calvin", "Luther"]]
    quality = {"Alma": 0.9, "Carthage": 0.2}
    cases = [
        ("Hope", "Luther", "Wartburg", quality, "Hope wants Luther to win. Luther played Carthage."),
        ("Hope", "Carthage", "Wartburg", quality, "Hope wants Carthage to win. Hope beat Carthage."),
        ("Carthage", "Alma", "Zeta", quality, "Carthage wants Alma to win. Alma played Hope."),
        # Hope beat both. Alma is likelier to end above 54, so its win is worth more to Hope.
        ("Hope", "Carthage", "Alma", quality, "Hope wants Alma to win. Hope beat Alma and Carthage. "
         "Alma is more likely to end above 54 NPI, where a win over it earns a quality bonus."),
        ("Hope", "Carthage", "Alma", {}, "Hope beat Alma and Carthage. Hope gains about the same from either result."),
        ("Hope", "Calvin", "Zeta", quality, "Hope wants Calvin to win. Calvin played Alma."),
        ("Luther", "Calvin", "Zeta", quality, "Luther wants Calvin to win. Calvin beat Luther."),
        ("Hope", "Hope", "Luther", quality, None),
        ("Hope", "Zeta", "Omega", quality, None),
    ]
    script = tmp_path / "root.js"
    script.write_text(fn + f"const R={json.dumps(results)};const C={json.dumps(cases)};"
                      "console.log(JSON.stringify(C.map(c=>rootFor(c[0],{home:c[1],away:c[2]},R,c[3]))));")
    out = json.loads(subprocess.run([node, str(script)], capture_output=True, text=True, check=True).stdout)
    assert out == [c[4] for c in cases]


def test_card_symbols_are_svg_icons_not_emoji():
    # Emoji fonts place glyphs differently per platform (Android drew the TV low, 2026-12-10).
    for ch in ("\U0001F534", "\U0001F525", "\U0001F6A8", "\U0001F30A", "\U0001F512", "\U0001F4A4", "⚡", "\U0001F4CF", "\U0001F4FA"):
        assert ch not in b.LIVE_JS and ch not in b.HOW
    assert all(name in b.ICONS for name in ("live", "upset", "close", "ripple", "lev", "height", "watch"))


def short_game(home, away, home_n=10, away_n=10, off=None):
    lines = [{"team": home, "name": f"H{i}"} for i in range(home_n)] + [{"team": away, "name": f"A{i}"} for i in range(away_n)]
    if off:
        return {"home": home, "away": away, "off": off, "final": None, "box_read": False, "top_lines": []}
    return {"home": home, "away": away, "final": [60, 50], "box_read": True, "top_lines": lines}


def test_short_handed_lists_teams_with_off_games_or_few_players():
    from datetime import date
    d = date.fromisoformat
    slates = [
        (d("2026-11-14"), {"games": [short_game("Keystone", "Centenary (NJ)", home_n=8, away_n=6)]}),
        (d("2026-11-21"), {"games": [short_game("Penn St. Berks", "Centenary (NJ)", off="Postponed")]}),
        (d("2026-12-01"), {"games": [short_game("Centenary (NJ)", "York (NY)", home_n=6, away_n=9)]}),
        (d("2026-12-04"), {"games": [short_game("Franklin & Marshall", "Centenary (NJ)", off="Postponed")]}),
        # Old enough that the 21-day window omits it.
        (d("2026-11-10"), {"games": [short_game("Lakeland", "Elmhurst", off="Canceled")]}),
        # 7 players two games back still lists the team. A 3-line side lost its lines and counts for nothing.
        (d("2026-12-05"), {"games": [short_game("Cairn", "Pratt", home_n=6, away_n=3)]}),
        (d("2026-12-06"), {"games": [short_game("Cairn", "Wilson", home_n=9)]}),
        (d("2026-12-20"), {"games": [short_game("Wilson", "Cairn", off="Postponed")]}),
    ]
    teams = {"Centenary (NJ)", "Keystone", "Penn St. Berks", "York (NY)", "Franklin & Marshall", "Lakeland", "Elmhurst",
             "Cairn", "Pratt", "Wilson"}
    rows = b.short_handed(d("2026-12-12"), slates, teams, reports={})
    assert [r["team"] for r in rows] == ["Centenary (NJ)", "Cairn"]
    cent = rows[0]
    assert [k for _, k in cent["off"]] == ["Postponed", "Postponed"]
    assert [n for _, n in cent["players"]] == [6, 6]
    assert [n for _, n in rows[1]["players"]] == [9, 6]
    # 7 players no longer lists a team. A school story does, with its link.
    slates[5] = (d("2026-12-05"), {"games": [short_game("Cairn", "Pratt", home_n=7, away_n=3)]})
    story = {"date": "2026-11-23", "note": "Postponed Elmhurst", "url": "https://lakelandmuskies.com/news/x"}
    rows = b.short_handed(d("2026-12-12"), slates, teams, reports={"Lakeland": [story]})
    assert [r["team"] for r in rows] == ["Centenary (NJ)", "Lakeland"]
    assert rows[1]["reports"] == [story]


def test_hand_reports_keep_stories_from_the_last_21_days(tmp_path, monkeypatch):
    from datetime import date
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "extra_games.json").write_text(json.dumps({"short_handed": [
        {"team": "Lakeland", "date": "2026-11-23", "note": "n", "url": "u"},
        {"team": "Eureka", "date": "2026-11-01", "note": "n", "url": "u"}]}))
    monkeypatch.setattr(b, "BASE", tmp_path)
    assert list(b.hand_reports(date(2026, 12, 12))) == ["Lakeland"]
    assert b.hand_reports(date(2026, 12, 15)) == {}


def test_short_section_sorts_players_and_next_game_by_their_keys():
    from datetime import date
    rows = [{"team": "Centenary (NJ)", "off": [(date(2026, 12, 4), "Postponed")], "players": [(date(2026, 12, 1), 6)]}]
    out = b.short_section(rows, {"Centenary (NJ)": {"date": "2026-12-17", "opponent": "Washington College", "site": "away"}})
    assert 'data-sort="6">6<span class="reason"> on Dec 1</span>' in out
    assert 'data-sort="2026-12-17">Dec 17 at Washington College' in out
    assert "Postponed Dec 4" in out and 'id="short"' in out
    out = b.short_section([{**rows[0], "reports": [{"date": "2026-11-23", "note": "Postponed Elmhurst", "url": "https://x.test/s"}]}], {})
    assert '<a href="https://x.test/s" target="_blank" rel="noopener">Postponed Elmhurst</a>' in out
    assert b.short_section([], {}).count("No team meets either condition.") == 1


def test_the_live_file_gives_chrome_read_games_an_interest_tier(tmp_path):
    # Washington & Jefferson at Wittenberg (2026-12-19) gets its score from a Presto tab. Its card was 9 minutes
    # old, so the page polls a small live file, and the tier sets how often.
    top = {"id": "top", "home": "A", "away": "B", "home_rank": 3, "away_rank": 8, "home_lev": 9, "away_lev": 8,
           "home_tourn": 0.9, "away_tourn": 0.9, "pregame_wp": 0.55, "pregame_margin": 1.5,
           "link": "https://a.com/sports/wbkb/2026-27/boxscores/x.xml",
           "snapshot": {"home": 50, "away": 49, "status": "02:00 Q4", "at": "2026-12-19T20:00:00+00:00"}}
    low = dict(top, id="low", home_rank=400, away_rank=405, home_lev=0, away_lev=0, home_tourn=0.01, away_tourn=0.01,
               snapshot={"home": 70, "away": 30, "status": "05:00 Q4", "at": "2026-12-19T20:00:00+00:00"})
    sidearm = dict(top, id="feed", feed={"type": "sidearm", "url": "https://sidearmstats.com/a/wbball/game.json"})
    done = dict(top, id="done", final=[60, 50])
    # A feed can start late, so a game with a StatBroadcast page is in the file too.
    late = dict(sidearm, id="late", link="https://www.statbroadcast.com/events/central.php?tid=886")
    b.write_live({"date": "2026-12-19", "games": [top, low, sidearm, late, done]}, tmp_path)
    live = json.loads((tmp_path / "2026-12-19.json").read_text())
    assert set(live["games"]) == {"top", "low", "late"} and live["finals"] == ["done"]
    assert live["games"]["late"]["snapshot"] == top["snapshot"]
    if shutil.which("node"):
        assert live["games"]["top"]["tier"] == live["games"]["late"]["tier"] == "hot" and live["games"]["low"]["tier"] == "cold"
    assert b.tier(b.HOT_INTEREST) == "hot" and b.tier(b.COLD_INTEREST - 0.1) == "cold" and b.tier(b.COLD_INTEREST) == "warm"
    assert "const LIVE_POLL={" in b.LIVE_JS and "refreshLive()" in b.LIVE_JS
