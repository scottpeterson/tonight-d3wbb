"""The browser model in build_site.LIVE_JS (win probability, interest, wait, clock, newcomers), run in Node."""
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from build_site import LIVE_JS, team_colors

FUNCS = ["lastLook", "logoSlug", "phi", "oddsShare", "rippleTerm", "recordTerm", "scoreWp", "winProb", "teamQuality", "quality", "stakes", "dogSurprise", "finalInterest", "interest", "waitMs", "tipMs", "nextCheck", "partSeconds", "progressOf", "clockToSec", "periodName",
         "statusText", "gameScore", "played", "lineName", "topLines", "lineRank", "matchNewcomer", "tags", "rippleTag", "isUpset", "isClose", "rankLimit", "rank", "sideTag", "winCell",
         "num", "ma", "espnState", "espnLines", "teamTokens", "overlap", "initials", "codeHit", "sideFit", "orientFit", "repair", "feedJson", "unaccent", "nameWords", "lineLast", "rosterOf", "rosterHits", "namesTeam", "feedIsGame", "otherGame",
         "remembered", "remember", "newcomerLines", "initState", "canBeFinal", "clockFinal", "todayET", "siblingFeeds", "siblingLink", "probeFeeds", "modeled", "dogChance", "feedMovedOn", "groupOf", "snapLive", "snapState", "statsLabel", "newerSnap", "liveSeen", "rememberLive", "classOf", "lineWords", "newcomerOf", "winnerChance", "relSet", "satOrder", "satMpg", "heightGap", "halfUpdate", "halfText", "atHalf", "halfStart", "icon", "wpElapsed", "wpPoints", "wpSmooth", "wpCurve", "wpLum", "wpRatio", "wpLch", "wpHex", "wpColor", "wpFit", "wpBoxed", "wpChartable", "mdy", "feedDateOk", "wpFromSaved"]
CONSTS = ["KEY", "CP1252", "words", "GENERIC_WORDS", "TOP_N", "boxLine", "GAME_MS", "SD", "esc", "WAIT_CURVE", "norm", "GIVE_UP_MS", "SIBLING_FEEDS", "UPSET_MAX_DOG",
          "QUALITY_GATE", "ODDS_FROM", "RIPPLE_WEIGHT", "SCORE_DECIDED", "CLOSE_WP", "SNAP_LIVE_MS", "SORTS", "SAT_N", "HALF_MS", "ICONS", "OUR_SHARE", "CLOCK_FINAL_MS"]

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")


def source(name):
    """One top-level function or const statement from LIVE_JS."""
    m = re.search(r"^(?:async )?function " + name + r"\(", LIVE_JS, re.M) or re.search(r"^const (?:[A-Z_]+=[^,;]+,)*" + name + r"\b", LIVE_JS, re.M)
    assert m, name
    if LIVE_JS[m.start():].startswith("const"):
        line = LIVE_JS[m.start():LIVE_JS.index("\n", m.start())]
        if not line.rstrip().endswith("{"):
            return line  # a const statement on one line. SORTS opens a brace and closes it below
    depth, i = 0, LIVE_JS.index("{", m.start())
    while True:
        depth += {"{": 1, "}": -1}.get(LIVE_JS[i], 0)
        i += 1
        if depth == 0:
            return LIVE_JS[m.start():i]


def run(expr, teams=411):
    js = f"const TEAMS={teams};\n" + "\n".join(source(n) for n in CONSTS + FUNCS) + f"\nconsole.log(JSON.stringify({expr}));"
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


GAME = {"home": "Smith", "away": "Amherst", "home_rank": 4, "away_rank": 10, "home_lev": 8, "away_lev": 7,
        "home_tourn": 0.9, "away_tourn": 0.85, "pregame_wp": 0.6, "pregame_margin": 2.8, "feed": {"type": "sidearm"},
        "tip": "2026-11-14T19:00:00Z"}
DEAD = dict(GAME, home_rank=350, away_rank=360, home_lev=0, away_lev=0, home_tourn=0, away_tourn=0)


def test_win_chance_at_tipoff_matches_the_pregame_chance():
    # At 0-0 before tipoff the live chance equals the card's pregame chance, phi(margin / SD), so the win
    # probability chart starts at the card's number (Plattsburgh St., 2026-12-19).
    assert run(f"winProb({json.dumps(GAME)},0,0)") == pytest.approx(run("phi(2.8/SD)"))
    platts = json.dumps(dict(GAME, pregame_margin=-3.1, pregame_wp=0.389))
    assert run(f"winProb({platts},0,0)") == pytest.approx(0.389, abs=0.002)
    # #2 NYU (35.5-point line) up one after a quarter: the line counts in full for the time left.
    nyu = json.dumps(dict(GAME, pregame_margin=35.5, pregame_wp=0.999))
    assert run(f"winProb({nyu},1,0.25)") == pytest.approx(0.998, abs=0.001)
    assert run(f"winProb({nyu},1,0.75)") < run(f"winProb({nyu},1,0.25)")
    # An even game, up 3 with 2 minutes left: 89%.
    even = json.dumps(dict(GAME, pregame_margin=0))
    assert run(f"winProb({even},3,0.95)") == pytest.approx(0.89, abs=0.01)


def test_win_chance_up_30_at_half_is_near_certain():
    assert run(f"winProb({json.dumps(GAME)},30,0.5)") > 0.9999
    assert run(f"winProb({json.dumps(GAME)},-1,1)") == 0


def test_interest_ranks_close_elite_game_above_blowout_and_dead_game():
    g = json.dumps(GAME)
    close = run(f"interest({g},{{progress:0.85,wp:0.5}})")
    blowout = run(f"interest({g},{{progress:0.85,wp:0.999}})")
    dead = run(f"interest({json.dumps(DEAD)},{{progress:0.85,wp:0.5}})")
    assert close > 60 and blowout < close / 2 and dead == 0


def test_interest_lifts_a_close_finish_between_good_teams_only():
    # 2026-11-18: #159 Bethany Lutheran trailed #30 St. Mary's (MN) 67-65 with 3:07 left. It ranked under games in their first
    # minutes.
    bl = dict(GAME, home_rank=159, away_rank=30, pregame_wp=0.293, pregame_margin=-6.0, home_lev=4.76, away_lev=17.65)
    late = lambda g, score, left: run(f"(()=>{{const g={json.dumps(g)},P=1-{left}/2400;return interest(g,{{progress:P,wp:winProb(g,{score[0] - score[1]},P),score:{json.dumps(score)}}})}})()")
    close = late(bl, [65, 67], 187)
    assert close > 70 and close > run(f"interest({json.dumps(bl)},{{progress:0.1,wp:0.293,score:[4,6]}})") + 20
    # Not close: no lift in the fourth quarter.
    assert late(bl, [55, 67], 187) < 12 and late(bl, [57, 67], 60) < 10
    # Low-ranked teams: the same score and clock gain little.
    low = dict(bl, home_rank=300, away_rank=280)
    assert late(low, [65, 67], 187) < late(low, [4, 6], 2200) + 8
    # 2026-12-28: #22 Ripon led #200 UW-Platteville 63-60 with 30 seconds left, and the game scored 33. A lead of 3 or less
    # is one shot, so it counts in full.
    ripon = dict(GAME, home_rank=22, away_rank=200, pregame_wp=0.939, pregame_margin=17, home_lev=1.19, away_lev=0, home_tourn=0.999, away_tourn=0)
    got = [late(*x) for x in ((ripon, [63, 59], 89), (ripon, [63, 60], 30), (ripon, [63, 53], 60),
                              (bl, [61, 67], 60), (bl, [57, 67], 60), (low, [63, 60], 30))]
    assert got == pytest.approx([74.3, 81.9, 1.7, 41.6, 2.0, 6.5], abs=0.1)


def test_interest_rewards_an_upset_in_progress():
    g = json.dumps(dict(GAME, pregame_wp=0.9))
    assert run(f"interest({g},{{progress:0.6,wp:0.3}})") > run(f"interest({g},{{progress:0.6,wp:0.9}})")


def test_wait_follows_the_interest_score_and_stretches_with_the_margin():
    g = json.dumps(GAME)
    assert run(f"waitMs({g},{{interest:100,wp:0.5}})/60000") == pytest.approx(1)
    assert run(f"waitMs({g},{{interest:0,wp:0.5}})/60000") == pytest.approx(5)
    assert run(f"waitMs({g},{{interest:50,wp:0.5}})/60000") == pytest.approx(5 ** 0.25)
    assert run(f"waitMs({g},{{interest:50,wp:0.1}})/waitMs({g},{{interest:50,wp:0.5}})") == pytest.approx(5 ** 0.2)
    # A certain result keeps the difference between a low and a high score.
    assert [round(run(f"waitMs({g},{{interest:{i},wp:1}})/60000"), 1) for i in (0, 20, 50, 90)] == [10.9, 6.1, 3.3, 2.2]


def test_next_check_waits_for_tipoff_then_caps_at_the_expected_end():
    g = json.dumps(GAME)
    tip = "Date.parse('2026-11-14T19:00:00Z')"
    assert run(f"(nextCheck({g},{{interest:50,wp:0.5}},{tip}-3600000)-{tip})/60000") == 0
    assert run(f"(nextCheck({g},{{live:true,interest:0,wp:0.0001}},{tip}+6900000)-{tip})/60000") == 120
    assert run(f"(nextCheck({g},{{live:true,interest:0,wp:0.5}},{tip}+7800000)-{tip})/60000") == 135
    assert run(f"(nextCheck({g},{{interest:0,wp:0.5}},{tip}+7800000)-{tip})/60000") == 145
    assert run(f"nextCheck({g},{{final:true}},{tip})") is None


def test_clock_and_status():
    assert run("progressOf(3,300,4)") == pytest.approx(0.625)
    assert run("progressOf(5,120,4)") == 1
    assert run("clockToSec('04:12')") == 252
    assert run("[statusText(2,0,4),statusText(3,0,4),statusText(4,65,4),statusText(5,10,4)]") == \
        ["Halftime", "End Q3", "1:05 Q4", "0:10 OT"]


def test_newcomer_matching_and_played():
    roster = json.dumps([{"name": "Brooke Batchelor"}, {"name": "Ann Lee"}, {"name": "Amy Lee"}])
    assert run(f"matchNewcomer({{first:'',last:'',abbr:'B. BATCHELOR'}},{roster}).name") == "Brooke Batchelor"
    assert run(f"matchNewcomer({{first:'',last:'',abbr:'A. LEE'}},{roster})") is None
    line = "{pts:18,fgm:8,fga:14,ftm:0,fta:0,oreb:3,dreb:3,reb:6,ast:1,to:1,stl:3,blk:2,pf:2}"
    assert run(f"Math.round(gameScore({line})*10)/10") == 17.7
    corson = "{pts:18,fgm:5,fga:14,ftm:4,fta:4,oreb:2,dreb:2,reb:4,ast:0,to:2,stl:1,blk:1,pf:2,min:30}"
    assert run(f"played({corson})") is True
    assert run("played({min:0,pts:0,reb:0,ast:0,stl:0,blk:0,fga:0,fta:0,to:0,pf:0})") is False
    assert run("played({min:0,pts:0,reb:0,ast:0,stl:0,blk:0,fga:0,fta:0,to:0,pf:1})") is True


def test_top_lines_keep_the_best_fifteen_of_each_team():
    line = "{min:30,pts:%d,fgm:0,fga:0,ftm:0,fta:0,oreb:0,dreb:0,reb:0,ast:0,to:0,stl:0,blk:0,pf:0,first:'',last:'',abbr:'DOE,JANE'}"
    home = ",".join(line % p for p in range(21, 38))
    away = ",".join(line % p for p in range(1, 4))
    s = "{lines:{H:[%s],V:[%s]}}" % (home, away)
    top = run(f"topLines({{home:'NYU',away:'Brandeis'}},{s},'final')")
    # NYU's 15 best fill an unfiltered list, and Brandeis keeps its 3 for a filter that hides NYU.
    assert len(top) == 18 and top[0]["gmsc"] == 37 and top[14]["gmsc"] == 23
    assert [x["gmsc"] for x in top if x["team"] == "Brandeis"] == [3, 2, 1]
    assert top[0]["name"] == "Jane Doe" and top[0]["team"] == "NYU"


def test_line_rank_reads_the_players_team():
    g = "{home:'NYU',away:'Brandeis',home_rank:12,away_rank:250}"
    assert run(f"lineRank({{team:'NYU',game:{g}}})") == 12
    assert run(f"lineRank({{team:'Brandeis',game:{g}}})") == 250
    # A Division I opponent has no rank, so every cut omits it.
    assert run("lineRank({team:'Army',game:{home:'Army',away:'NYU',home_rank:null,away_rank:12}})===Infinity") is True


def test_cards_tag_upsets_only_and_the_chips_find_close_games_and_upsets():
    # Card tags state facts the card's numbers do not show (2026-12-19). The win percentage shows a close or a
    # decided game, and the interest score ranks a game with no tournament stakes low, so none of them has a tag.
    g = json.dumps(dict(GAME, pregame_wp=0.9))
    upset = run(f"tags({g},{{live:true,wp:0.45,progress:0.6}})")
    assert "upset alert" in upset and "close" not in upset
    assert "decided" not in run(f"tags({json.dumps(GAME)},{{live:true,wp:0.995,score:[45,35],progress:0.5}})")
    assert "tournament stakes" not in run(f"tags({json.dumps(DEAD)},{{wp:0.5}})")
    assert "upset" not in run(f"tags({json.dumps(GAME)},{{final:true,wp:1}})")
    assert run(f"isUpset({g},{{live:true,wp:0.45}})") is True
    assert run(f"isUpset({g},{{final:true,wp:0}})") is True
    assert run(f"isUpset({json.dumps(GAME)},{{live:true,wp:0.45}})") is False
    # Close: live, second half or later, and the trailing team at 30% or better.
    assert run(f"isClose({g},{{live:true,wp:0.6,progress:0.5}})") is True
    assert run(f"isClose({g},{{live:true,wp:0.6,progress:0.3}})") is False
    assert run(f"isClose({g},{{live:true,wp:0.75,progress:0.8}})") is False
    assert run(f"isClose({g},{{final:true,wp:0.5,progress:1}})") is False


D1 = dict(GAME, home="Old Dominion", away="Christopher Newport", d3="Christopher Newport", division=1, label="Exhibition",
          home_rank=None, away_rank=9, home_lev=0, away_lev=0, pregame_wp=0.5, pregame_margin=0)


def test_the_number_of_teams_sets_the_rank_badges():
    # Ice hockey has 82 women's teams: 6% and 25% of them, to the nearest 5, are 5 and 20.
    assert run("[5,6,20,21].map(rank)", teams=82) == [
        '<span class="rk top">#5</span>', '<span class="rk mid">#6</span>',
        '<span class="rk mid">#20</span>', '<span class="rk">#21</span>']


def test_division_one_game_shows_a_badge_and_no_model_cells():
    g = json.dumps(D1)
    tags = run(f"tags({g},{{live:true,wp:0.2}})")
    assert "exhibition" in tags and "upset" not in tags and "not an NPI game" not in tags
    assert run(f"sideTag({g},'home')") == '<span class="dv">D1</span>'
    assert run(f"sideTag({g},'away')") == '<span class="rk top">#9</span>'
    assert run("rank(26)") == '<span class="rk mid">#26</span>'   # 26 to 105: outlined
    assert run("rank(105)") == '<span class="rk mid">#105</span>'
    assert run("rank(106)") == '<span class="rk">#106</span>'     # past 105: plain
    assert run(f"winCell({g},{{wp:0.3}})") == "-"
    # No upset term: a D3 team leading a D1 team does not raise interest past an even game.
    assert run(f"interest({g},{{progress:0.5,wp:0.2}})") < run(f"interest({g},{{progress:0.5,wp:0.5}})")


def test_espn_light_feed_and_summary():
    fix = Path(__file__).parent / "fixtures"
    event, summary = (fix / "espn_event.json").read_text(), (fix / "espn_summary.json").read_text()
    s = run(f"espnState({event})")
    assert (s["home"], s["away"], s["sides"]["H"]["name"], s["complete"], s["progress"], s["lines"]) == (56, 71, "Marquette", True, 1, None)
    s = run(f"espnState({summary})")
    strong = next(l for l in s["lines"]["V"] if l["last"] == "Strong")
    assert (strong["first"], strong["pts"], strong["fgm"], strong["fga"], strong["min"]) == ("Sarah", 22, 9, 20, 27)
    pre = json.loads(event)
    pre["status"]["type"]["state"] = "pre"
    pre["competitions"][0]["status"]["type"]["state"] = "pre"
    assert run(f"espnState({json.dumps(pre)})") is None


def test_espn_summary_clock_and_dead_games():
    summary = json.loads((Path(__file__).parent / "fixtures" / "espn_summary.json").read_text())
    st = summary["header"]["competitions"][0]["status"]
    st.pop("clock", None)
    st.update(period=3, displayClock="4:12", type=dict(st["type"], state="in", completed=False, name="STATUS_IN_PROGRESS"))
    s = run(f"espnState({json.dumps(summary)})")
    assert (s["status"], s["progress"]) == ("4:12 Q3", pytest.approx(0.645))
    st["type"].update(state="post", name="STATUS_POSTPONED")
    assert run(f"espnState({json.dumps(summary)})") is None


def test_checks_stop_when_a_feed_never_shows_the_game():
    g = json.dumps(dict(GAME, home_rank=350, away_rank=360, home_lev=0, away_lev=0))
    tip = "Date.parse('2026-11-14T19:00:00Z')"
    # Before the feed shows the game, the wait ends by 45 minutes after tipoff.
    # Unseen after tipoff: by the interest score, 5 minutes at most, until 45 minutes (crews start feeds late).
    assert run(f"(nextCheck({g},{{interest:0,wp:0.5}},{tip}+600000)-{tip})/60000") == 15
    assert run(f"(nextCheck({g},{{interest:0,wp:0.5}},{tip}+2520000)-{tip})/60000") == 45
    assert run(f"(nextCheck({g},{{seen:true,live:true,interest:100,wp:0.5}},{tip}+600000)-{tip})/60000") == 11
    assert run(f"(nextCheck({g},{{interest:100,wp:0.5}},{tip}+600000)-{tip})/60000") == 11
    # A lopsided game waits 11 minutes by its interest score. A feed that has not started gets a look after 5.
    assert run(f"waitMs({g},{{interest:0,wp:0.001}})/60000") > 10
    assert run(f"(nextCheck({g},{{interest:0,wp:0.001}},{tip}+600000)-{tip})/60000") == 15
    # After that, a look every 10 minutes until 4 hours past tipoff: a tournament feed shows the earlier game first.
    assert run(f"(nextCheck({g},{{noStats:true,interest:0,wp:0.5}},{tip}+3600000)-{tip})/60000") == 70
    assert run(f"nextCheck({g},{{noStats:true,interest:0,wp:0.5}},{tip}+4*3600000)") is None


def _default_night(dates, today, boot_night="2026-11-01"):
    js = (f"const BOOT={json.dumps({'dates': dates, 'night': boot_night})};function todayET(){{return '{today}'}}\n"
          + source("defaultNight") + "\nconsole.log(JSON.stringify(defaultNight()));")
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_default_night_comes_from_the_device_clock_not_the_build():
    dates = ["2026-10-30", "2026-11-01", "2026-11-06", "2026-11-07"]
    assert _default_night(dates, "2026-11-01") == "2026-11-01"      # tonight has games
    assert _default_night(dates, "2026-11-02") == "2026-11-06"      # a page built Sunday, opened Monday
    assert _default_night(dates, "2027-03-01") == "2026-11-07"      # after the season: the last night
    assert _default_night([], "2026-11-02") == "2026-11-01"         # no dates at all: whatever the build chose


def test_logo_slug_matches_the_file_names():
    from tools.make_logos import slug
    for name in ("Hope", "St. John's", "Frank. & Mar.", "Trinity (CT)", "UW-La Crosse", "Mass-Boston"):
        assert run(f"logoSlug({json.dumps(name)})") == slug(name)


# Medgar Evers vs St. Joseph's Long Island, 2026-11-06: the crew typed each team's name on the other side.
SWAPPED_NAMES = {"home": 1, "away": 24, "sides": {"H": {"name": "St. Joseph's Long Island", "id": "MEDGAR"},
                                                   "V": {"name": "Medgar Evers", "id": "SJLI"}}}
MEDGAR_GAME = {"home": "Medgar Evers", "away": "St. Joseph's Long Island", "newcomers_home": [], "newcomers_away": []}


def test_team_code_beats_swapped_names():
    keep, swap = run(f"[orientFit({json.dumps(MEDGAR_GAME)},{json.dumps(SWAPPED_NAMES)},false),"
                     f"orientFit({json.dumps(MEDGAR_GAME)},{json.dumps(SWAPPED_NAMES)},true)]")
    assert keep > swap


def test_name_alone_still_flips_a_crew_home_side():
    s = {"sides": {"H": {"name": "St. Joseph's Long Island"}, "V": {"name": "Medgar Evers"}}}
    keep, swap = run(f"[orientFit({json.dumps(MEDGAR_GAME)},{json.dumps(s)},false),orientFit({json.dumps(MEDGAR_GAME)},{json.dumps(s)},true)]")
    assert swap > keep


def test_code_hits():
    assert run("[codeHit('MEDGAR','Medgar Evers'),codeHit('SJLI',\"St. Joseph's Long Island\"),codeHit('WPI','WPI'),"
               "codeHit('CALV','Calvin'),codeHit('SJLI','Medgar Evers'),codeHit('M','Medgar Evers')]") == [1, 1, 1, 1, 0, 0]


def tourney(home, away, home_roster, away_roster, home_names, away_names):
    return {"home": home, "away": away, "home_names": home_names, "away_names": away_names,
            "home_roster": home_roster, "away_roster": away_roster, "newcomers_home": [], "newcomers_away": []}


ME = [f"Ann Medg{c}" for c in "abcdef"]
SJLI = [f"Bea Long{c}" for c in "abcdef"]
FEED = {"sides": {"H": {"name": "St. Joseph's Long Island", "id": "MEDGAR"}, "V": {"name": "Medgar Evers", "id": "SJLI"}},
        "lines": {"H": [{"first": "Ann", "last": n.split()[1], "abbr": "Medg, Ann"} for n in ME],
                  "V": [{"first": "", "last": "", "abbr": n.split()[1].upper() + ",BEA"} for n in SJLI]}}


def test_feed_is_game_on_the_page():
    ours = tourney("Medgar Evers", "St. Joseph's Long Island", ME, SJLI, ["Medgar Evers"], ["St. Joseph's Long Island", "St. Joseph's (LI)"])
    other = tourney("St. Joseph's Brooklyn", "Pratt", [f"Cy Bk{c}" for c in "abcdef"], [f"Di Pr{c}" for c in "abcdef"],
                    ["St. Joseph's Brooklyn", "St. Josephs (Bklyn.)"], ["Pratt", "Pratt Institute"])
    light = {"sides": FEED["sides"], "lines": None}
    assert run(f"[feedIsGame({json.dumps(ours)},{json.dumps(FEED)}),feedIsGame({json.dumps(other)},{json.dumps(FEED)}),"
               f"feedIsGame({json.dumps(ours)},{json.dumps(light)}),feedIsGame({json.dumps(other)},{json.dumps(light)})]") == [True, False, True, False]


def test_a_team_with_no_player_on_the_feed_is_not_playing():
    aur, west, prin = [f"Ann Aur{c}" for c in "abcdef"], [f"Bea West{c}" for c in "abcdef"], [f"Cy Prin{c}" for c in "abcdef"]
    feed = {"sides": {"H": {"name": "Aurora"}, "V": {"name": "Westminster"}},
            "lines": {"H": [{"first": "Ann", "last": n.split()[1], "abbr": ""} for n in aur], "V": [{"first": "Bea", "last": n.split()[1], "abbr": ""} for n in west]}}
    real = tourney("Aurora", "Westminster (MO)", aur, west, ["Aurora"], ["Westminster (MO)", "Westminster"])
    phantom = tourney("Principia", "Aurora", prin, aur, ["Principia"], ["Aurora"])
    one_side = dict(feed, lines={"H": feed["lines"]["H"]})
    assert run(f"[feedIsGame({json.dumps(real)},{json.dumps(feed)}),feedIsGame({json.dumps(phantom)},{json.dumps(feed)}),"
               f"feedIsGame({json.dumps(phantom)},{json.dumps(one_side)})]") == [True, False, True]


# Real box scores of 2026-27: another game of the same day, and the last game of a team, share common last names with ours.
SHARED = json.loads((Path(__file__).parent / "fixtures" / "shared_last_names.json").read_text())


def shared_feed(number, names=True, first=99):
    """The feed of one game of SHARED, with the first players that each side lists."""
    g = SHARED["games"][number]
    lines = {side: [{"first": "", "last": "", "abbr": n} for n in g["players"][side][:first]] for side in "HV"}
    return {"sides": {"H": {"name": g["home"]}, "V": {"name": g["away"]}} if names else {}, "lines": lines}


def is_ours(number, feed):
    g, rosters = SHARED["games"][number], SHARED["rosters"]
    ours = tourney(g["home"], g["away"], rosters[g["home"]], rosters[g["away"]], [g["home"]], [g["away"]])
    return run(f"feedIsGame({json.dumps(ours)},{json.dumps(feed)})")


@pytest.mark.parametrize("ours, other", [(0, 1), (2, 3)])
def test_shared_last_names_do_not_make_another_game_ours(ours, other):
    assert is_ours(ours, shared_feed(other)) is False


@pytest.mark.parametrize("ours", [0, 2])
@pytest.mark.parametrize("first", [99, 5, 3])
def test_the_real_game_counts_from_its_first_players_on_and_with_no_team_names(ours, first):
    assert is_ours(ours, shared_feed(ours, first=first)) is True and is_ours(ours, shared_feed(ours, names=False, first=first)) is True


def test_a_box_score_with_half_wrong_names_is_ours_when_the_feed_names_both_teams():
    # SUNY Brockport's side of a box score listed 7 of 11 players under wrong names (2026-12-19).
    feed = shared_feed(0)
    for line in feed["lines"]["H"][4:]:
        line["abbr"] = "Some Stranger"
    assert is_ours(0, feed) is True and is_ours(0, dict(feed, sides={})) is False


def test_a_whole_name_in_the_last_name_field_still_matches_the_roster():
    feed = shared_feed(0)
    for line in feed["lines"]["H"]:
        line["last"] = line["abbr"]
    assert is_ours(0, feed) is True


def test_an_open_page_reads_a_game_at_zero_again_four_minutes_later():
    # Without IsComplete, the page needs two reads for a final. The usual wait past the expected end is 15 minutes.
    g = {"id": "2026-12-26-a-b", "feed": {"url": "x"}, "tip": "2026-12-26T18:00:00Z", "date": "2026-12-26"}
    s = {"home": 61, "away": 60, "period": 4, "newest": "a", "byClock": True, "complete": True}
    now = 1798315200000  # 2 hours and 40 minutes after tipoff
    assert run(f"(()=>{{const g={json.dumps(g)},st=g.st={{live:true}},n={now},read=(at,more)=>clockFinal(g,Object.assign({json.dumps(s)},more),at).complete;"
               "const first=read(n),next=nextCheck(g,st,n)-n,early=read(n+2*60000),other=read(n+4*60000,{newest:'b'}),again=read(n+8*60000,{newest:'b'});"
               "return [first,next,early,other,again]})()") == [False, 240000, False, False, True]


STORE = ("(()=>{const m={};globalThis.KEY='t';globalThis.localStorage={getItem:k=>k in m?m[k]:null,"
         "setItem:(k,v)=>{m[k]=String(v)}};return 0})()")


def test_two_top_25_teams_with_high_leverage_outrank_a_closer_mid_table_game():
    # 2026-11-07: while quality was linear in rank, Concordia (MN) at Wartburg ranked below RIT at Rochester. Concordia
    # at Wartburg was 22 at 13, with leverage 23.21 and 4.43 and home win probability 0.68. RIT at Rochester was 39 at
    # 54, with leverage 10.31 and 12.93 and 0.55.
    wartburg = dict(GAME, home="Wartburg", away="Concordia (MN)", home_rank=13, away_rank=22, pregame_wp=0.68,
                    home_lev=4.43, away_lev=23.21, home_tourn=0.97, away_tourn=0.515)
    rochester = dict(GAME, home="Rochester", away="RIT", home_rank=54, away_rank=39, pregame_wp=0.55,
                     home_lev=12.93, away_lev=10.31, home_tourn=0.9, away_tourn=0.9)
    pregame = lambda g: run(f"interest({json.dumps(g)},{{progress:0,wp:{g['pregame_wp']}}})")
    assert pregame(wartburg) > pregame(rochester)
    # The top of the ranking is steep and the middle is flat.
    q = lambda h, a: run(f"quality({json.dumps(dict(GAME, home_rank=h, away_rank=a))})")
    assert q(13, 39) - q(39, 39) > 4 * (q(213, 239) - q(239, 239))
    assert q(None, None) == pytest.approx(0.125) and q(1, 1) == 1


def test_a_final_read_from_the_feed_survives_a_reload():
    # The feed moves on to the host's next game before the slate has a final. The card shows the browser's own read.
    g = json.dumps(dict(GAME, id="2026-11-06-union-at-catholic", date="2026-11-06", tip="2026-11-06T23:00:00Z"))
    st = run(f"[{STORE},remember('2026-11-06-union-at-catholic',[93,52],'Final'),initState({g})][2]")
    assert st["final"] is True and st["score"] == [93, 52] and st["status"] == "Final"


def test_no_final_counts_before_the_game_can_have_ended():
    # UW-Stevens Point vs St. Scholastica, 2026-11-07: the slate had a final from a 2026-10-27 build. A slate
    # final, a remembered final, and a feed read showing a complete game all wait until 45 minutes after tipoff.
    g = json.dumps(dict(GAME, id="2099-01-01-a-at-b", date="2099-01-01", tip="2099-01-01T19:00:00Z", final=[64, 53]))
    st = run(f"[{STORE},remember('2099-01-01-a-at-b',[64,53],'Final'),initState({g})][2]")
    assert st["final"] is False and st["score"] is None and st["status"] is None
    tbd = json.dumps(dict(GAME, id="2099-01-01-a-at-b", date="2099-01-01", tip=None, final=[64, 53]))
    assert run(f"initState({tbd}).final") is False
    assert run(f"canBeFinal({json.dumps(dict(GAME, tip='2020-01-01T19:00:00Z'))})") is True


def test_the_slate_final_wins_and_old_finals_drop_out():
    g = json.dumps(dict(GAME, id="2026-11-06-union-at-catholic", date="2026-11-06", tip="2026-11-06T23:00:00Z", final=[90, 50]))
    assert run(f"[{STORE},remember('2026-11-06-union-at-catholic',[93,52],'Final'),initState({g}).score][2]") == [90, 50]
    old = "remember('2020-01-01-a-at-b',[1,0],'Final'),remember('2099-01-01-c-at-d',[2,0],'Final'),Object.keys(remembered())"
    assert run(f"[{STORE},{old}][3]") == ["2099-01-01-c-at-d"]


def final_score(game, score, status="Final"):
    return run(f"interest({json.dumps(game)},{{final:true,score:{json.dumps(score)},status:{json.dumps(status)},wp:1,progress:1}})")


WJ = dict(GAME, home="Washington & Jefferson", away="Transylvania", home_rank=44, away_rank=50, pregame_wp=0.629,
          pregame_margin=3.6, home_lev=13.74, away_lev=12.05, home_tourn=0.712, away_tourn=0.78)


def test_a_close_final_between_good_teams_scores_without_an_upset():
    # Washington & Jefferson 62, Transylvania 58 on 2026-11-06 scored 0 under the live formula.
    assert 45 < final_score(WJ, [62, 58]) < 65
    assert final_score(WJ, [62, 58]) > final_score(WJ, [80, 50]) > 0


def test_an_upset_final_beats_the_same_game_won_by_the_favorite():
    assert final_score(WJ, [58, 62]) > final_score(WJ, [62, 58])
    # A big underdog that loses close beats the spread too, at a discount from winning.
    big = dict(WJ, pregame_margin=20)
    assert final_score(big, [70, 68]) > final_score(big, [90, 70]) and final_score(big, [68, 70]) > final_score(big, [70, 68])


def test_overtime_counts_as_the_closest_finish_and_dead_teams_rank_lower():
    assert final_score(WJ, [70, 62], "Final (OT)") > final_score(WJ, [70, 62])
    dead = dict(WJ, home_tourn=0, away_tourn=0)
    assert 0 < final_score(dead, [62, 58]) < final_score(WJ, [62, 58])


def test_sibling_feeds_name_the_hosts_other_courts():
    # Hope's Michele Schoon Tournament, 2026-11-07: Hope's game on wbball, Ohio Wesleyan vs UW-Platteville on wbball2.
    one = {"type": "sidearm", "url": "https://sidearmstats.com/hopecollege/wbball/game.json"}
    two = {"type": "sidearm", "url": "https://sidearmstats.com/hopecollege/wbball2/game.json"}
    assert run(f"siblingFeeds({json.dumps(one)}).map(x=>x.url)") == \
        ["https://sidearmstats.com/hopecollege/wbball2/game.json", "https://sidearmstats.com/hopecollege/wbball3/game.json"]
    assert run(f"siblingFeeds({json.dumps(two)}).map(x=>x.url)") == \
        ["https://sidearmstats.com/hopecollege/wbball/game.json", "https://sidearmstats.com/hopecollege/wbball3/game.json"]
    assert run("siblingFeeds({type:'presto',url:'https://data.prestolivestats.com/xml/a/events/b.xml'})") == []
    assert run("siblingFeeds(null)") == []
    assert run(f"siblingLink('https://athletics.hope.edu/sidearmstats/wbball/summary',{json.dumps(two)})") == \
        "https://athletics.hope.edu/sidearmstats/wbball2/summary"
    assert run(f"siblingLink('https://www.youtube.com/hopeathletics',{json.dumps(two)})") == "https://www.youtube.com/hopeathletics"
    assert run(f"siblingLink(null,{json.dumps(two)})") is None


def test_a_win_by_a_near_even_team_is_no_upset():
    # The bar is 42% (Scott, 2026-11-20). Bates (46.6%) beat Babson 45-42 that night: no upset. Colby (40.2%) beat
    # Keene St. 71-45: an upset.
    babson = json.dumps(dict(GAME, home="Babson", away="Bates", pregame_wp=0.534, pregame_margin=0.9))
    assert "upset" not in run(f"tags({babson},{{final:true,wp:0}})")
    assert "upset" not in run(f"tags({babson},{{live:true,wp:0.2}})")
    colby = json.dumps(dict(GAME, home="Colby", away="Keene St.", pregame_wp=0.402, pregame_margin=-2.7))
    assert "upset" in run(f"tags({colby},{{final:true,wp:1}})")
    dog = json.dumps(dict(GAME, pregame_wp=0.7, pregame_margin=5.8))
    assert "upset" in run(f"tags({dog},{{final:true,wp:0}})")
    assert "upset alert" in run(f"tags({dog},{{live:true,wp:0.25}})")


def test_a_game_with_no_line_gets_no_upset_tag_or_upset_interest():
    # Ohio Wesleyan (#41) vs UW-Platteville (#136), 2026-11-07, came from the schedule pages at 50% and showed upset.
    g = json.dumps(dict(GAME, pregame_wp=0.5, pregame_margin=0, modeled=False))
    assert "upset" not in run(f"tags({g},{{final:true,wp:0}})")
    assert run(f"interest({g},{{progress:0.5,wp:0.1}})") == run(f"interest({g},{{progress:0.5,wp:0.9}})")


def test_a_postponed_game_is_never_checked_and_has_no_interest():
    g = json.dumps(dict(GAME, off="Postponed"))
    assert run(f"nextCheck({g},{{interest:50,wp:0.6}},Date.parse('2026-11-14T20:00:00Z'))") is None
    assert run(f"initState({g}).interest") == 0
    assert run(f"interest({json.dumps(GAME)},{{progress:0,wp:0.6}})") > 0


def test_a_close_upset_between_mid_table_teams_scores_below_a_close_game_between_good_ones():
    # 2026-11-07: Albright (#208) over Rutgers-Camden (#86) by one scored 53, level with Immaculata at #4 Smith.
    albright = dict(GAME, home="Albright", away="Rutgers-Camden", home_rank=208, away_rank=86, home_lev=5, away_lev=5,
                    home_tourn=0.02, away_tourn=0.1, pregame_wp=0.25, pregame_margin=-7.5)
    wj = dict(GAME, home="Washington & Jefferson", away="Case Western", home_rank=44, away_rank=40, home_lev=9, away_lev=8.4,
              home_tourn=0.5, away_tourn=0.4, pregame_wp=0.55, pregame_margin=1.5)
    assert 30 < final_score(albright, [58, 57]) < 42
    assert final_score(albright, [58, 57]) < final_score(wj, [65, 59])
    # A top game (#4 Smith) still scores above 50.
    smith = dict(GAME, home_rank=4, away_rank=57, home_tourn=0.9, away_tourn=0.1, home_lev=3, away_lev=0.4, pregame_wp=0.9, pregame_margin=14)
    assert final_score(smith, [56, 53]) > 50


def test_a_hosts_feed_on_its_next_game_ends_ours():
    # St. John Fisher at Susquehanna, 2026-11-07: the host's one feed showed the 8 PM game, and the card sat under
    # Not started with "no live stats". Seen live, the switch ends the game at once. Unseen, at the expected end.
    g, tip = json.dumps(dict(GAME, date="2026-11-14")), "Date.parse('2026-11-14T19:00:00Z')"
    assert run(f"feedMovedOn({g},{{other:true,seen:true,live:true}},{tip}+600000)") is True
    assert run(f"feedMovedOn({g},{{other:true}},{tip}+3600000)") is False
    assert run(f"feedMovedOn({g},{{other:true}},{tip}+2*3600000)") is True
    assert run(f"feedMovedOn({g},{{other:false,seen:true,live:true}},{tip}+3*3600000)") is False
    assert run("groupOf({ended:true})") == 2 and run("groupOf({})") == 1 and run("groupOf({live:true})") == 0
    # An ended game keeps checking every 10 minutes, so one bad read cannot freeze it. If it never showed a score, the
    # checks stop 4 hours after tipoff. With a score they stop when the night ends, at 09:00 UTC.
    assert run(f"(nextCheck({g},{{ended:true,interest:20,wp:0.6}},{tip}+2*3600000)-{tip})/60000") == 130
    assert run(f"nextCheck({g},{{ended:true,interest:20,wp:0.6}},{tip}+4*3600000)") is None
    assert run(f"(nextCheck({g},{{ended:true,seen:true,interest:20,wp:0.6}},{tip}+4*3600000)-{tip})/60000") == 250
    assert run(f"nextCheck({g},{{ended:true,seen:true,interest:20,wp:0.6}},Date.parse('2026-11-15T09:00:00Z'))") is None


def test_a_feed_naming_our_teams_with_strangers_in_the_box_is_a_bad_read_not_the_hosts_next_game():
    # York (PA)'s wbball feed, 2026-11-13: one read named York and Mary Washington but showed a 97-51 game with
    # players on neither roster. The read is unusable. The host did not move on to another game.
    york, umw = [f"Ann York{c}" for c in "abcdef"], [f"Bea Wash{c}" for c in "abcdef"]
    g = tourney("York (PA)", "Mary Washington", york, umw, ["York (PA)", "York"], ["Mary Washington"])
    strangers = {"sides": {"H": {"name": "York", "id": "BSU"}, "V": {"name": "Mary Washington", "id": "GROVE"}},
                 "lines": {"H": [{"first": "K", "last": f"Dileo{c}", "abbr": ""} for c in "abcdef"], "V": [{"first": "A", "last": f"Huds{c}", "abbr": ""} for c in "abcdef"]}}
    next_game = dict(strangers, sides={"H": {"name": "York", "id": "YORK"}, "V": {"name": "Grove City", "id": "GROVE"}})
    assert run(f"[feedIsGame({json.dumps(g)},{json.dumps(strangers)}),otherGame({json.dumps(g)},{json.dumps(strangers)}),"
               f"otherGame({json.dumps(g)},{json.dumps(next_game)}),otherGame({json.dumps(g)},{{sides:{{}}}})]") == [False, False, True, False]


def test_probe_feeds_add_the_pages_other_feeds_after_the_hosts_courts():
    g = {"feed": {"type": "sidearm", "url": "https://sidearmstats.com/cnu/wbball/game.json"}, "link": "http://www.sidearmstats.com/cnu/wbball",
         "alt_feeds": [{"feed": {"type": "sidearm", "url": "https://sidearmstats.com/susquehanna/wbball/game.json"},
                        "link": "https://suriverhawks.com/sidearmstats/wbball/summary"},
                       {"feed": {"type": "sidearm", "url": "https://sidearmstats.com/cnu/wbball/game.json"}, "link": None}]}
    out = run(f"probeFeeds({json.dumps(g)}).map(p=>[p.feed.url,p.link])")
    assert out == [["https://sidearmstats.com/cnu/wbball2/game.json", "http://www.sidearmstats.com/cnu/wbball"],
                   ["https://sidearmstats.com/cnu/wbball3/game.json", "http://www.sidearmstats.com/cnu/wbball"],
                   ["https://sidearmstats.com/susquehanna/wbball/game.json", "https://suriverhawks.com/sidearmstats/wbball/summary"]]
    assert run("probeFeeds({feed:null,alt_feeds:[{feed:{type:'sidearm',url:'https://sidearmstats.com/x/wbball/game.json'},link:null}],link:'l'}).map(p=>p.link)") == ["l"]


def test_a_fresh_presto_snapshot_puts_the_game_in_the_live_group_with_a_clock_based_win_chance():
    # Bryn Mawr at SUNY Delhi, 2026-11-08: the card showed "45-41, 04:55 Q4" from the box score page but was under Not started.
    at = "2026-11-08T19:47:00+00:00"
    now = "Date.parse('2026-11-08T20:00:00Z')"
    snap = json.dumps({"home": 45, "away": 41, "status": "04:55 Q4", "at": at})
    assert run(f"snapLive({{snap:{snap}}},{now})") is True
    assert run("groupOf({snap:{home:45,away:41,status:'04:55 Q4',at:new Date().toISOString()}})") == 0
    assert run("groupOf({snap:{home:45,away:41,status:'04:55 Q4',at:new Date(Date.now()-3*3600000).toISOString()}})") == 1
    assert run(f"snapLive({{snap:{snap}}},{now}+3*3600000)") is False
    assert run(f"snapLive({{snap:{snap},final:true}},{now})") is False
    st = run(f"(()=>{{const st={{wp:0.6}};snapState({json.dumps(GAME)},st,{snap});return st;}})()")
    assert st["score"] == [45, 41] and st["progress"] == pytest.approx((3 * 600 + (600 - 295)) / 2400)
    assert 0.8 < st["wp"] < 0.99
    # An older status text keeps the pregame chance.
    st = run(f"(()=>{{const st={{wp:0.6}};snapState({json.dumps(GAME)},st,{json.dumps({'home': 45, 'away': 41, 'status': '3rd Quarter', 'at': at})});return st;}})()")
    assert st["wp"] == 0.6 and st["score"] == [45, 41]


def test_a_game_between_two_low_ranked_teams_scores_below_a_decided_game_between_ranked_teams():
    # #327 Curry led #254 Elmira 49-35 in the third quarter on 2026-11-08. That upset in progress scored 9. #104
    # Carroll at #119 UW-Eau Claire, decided in the fourth, scored 1. The upset term alone made the difference.
    curry = {"home_rank": 327, "away_rank": 254, "home_lev": 0.2, "away_lev": 0, "home_tourn": 0, "away_tourn": 0.011, "pregame_wp": 0.392, "pregame_margin": -3.1, "modeled": True}
    uwec = {"home_rank": 119, "away_rank": 104, "home_lev": 2.4, "away_lev": 0, "home_tourn": 0.089, "away_tourn": 0.002, "pregame_wp": 0.576, "pregame_margin": 2.1, "modeled": True}
    live = lambda g, h, a, p: run(f"(g=>interest(g,{{progress:{p},wp:winProb(g,{h - a},{p}),live:true,score:[{h},{a}]}}))({json.dumps(g)})")
    # Since 2026-12-19 the line counts in full for the time left, so Curry's lead looks less safe and the two games
    # score within 0.01 of each other. Both cards show 2.
    assert round(live(curry, 49, 35, 0.6)) <= round(live(uwec, 67, 51, 0.93)) <= 2
    assert live(curry, 49, 35, 0.6) < 2
    # A close game and an upset still count between good teams: #150 upsetting #20 late scores far above both.
    upset = {"home_rank": 150, "away_rank": 20, "home_lev": 1, "away_lev": 8, "home_tourn": 0.05, "away_tourn": 0.9, "pregame_wp": 0.2, "pregame_margin": -10, "modeled": True}
    assert live(upset, 60, 52, 0.875) > 25


def test_a_statbroadcast_link_is_labeled_from_the_start_and_an_unseen_feed_after_give_up_says_no_live_stats():
    sb = json.dumps(dict(GAME, link="https://stats.statbroadcast.com/broadcast/?id=688484"))
    assert run(f"statsLabel({sb},{{}})") == "stats on StatBroadcast"
    assert run(f"statsLabel({sb},{{seen:true,live:true}})") is None
    sidearm = json.dumps(dict(GAME, link="https://hollinssports.com/sidearmstats/wbball/summary"))
    assert run(f"statsLabel({sidearm},{{}})") is None
    assert run(f"statsLabel({sidearm},{{noStats:true}})") == "no live stats"
    assert run(f"statsLabel({json.dumps(dict(GAME, feed=None))},{{}})") == "no live stats"
    assert run(f"statsLabel({json.dumps(dict(GAME, feed=None))},{{snap:{{home:1,away:0}}}})") is None


def test_a_presto_box_score_link_without_a_feed_says_stats_on_presto():
    box = json.dumps(dict(GAME, feed=None, link="https://blufftonbeavers.com/sports/wbkb/2026-27/boxscores/20261124_ft9y.xml"))
    assert run(f"statsLabel({box},{{}})") == "stats on Presto"
    assert run(f"statsLabel({box},{{snap:{{home:1,away:0}}}})") is None
    short = json.dumps(dict(GAME, feed=None, link="https://gocobbers.com/links/rsensu"))
    assert run(f"statsLabel({short},{{}})") == "stats on Presto"
    # A Presto game with a prestolivestats.com feed is read live, so its link does not set the label.
    fed = json.dumps(dict(GAME, link="https://blufftonbeavers.com/sports/wbkb/2026-27/boxscores/20261124_ft9y.xml"))
    assert run(f"statsLabel({fed},{{}})") is None


def test_a_reload_keeps_the_last_live_score_and_a_moved_on_feed_then_means_final_pending():
    # The browser's own last read is newer than the slate's snapshot, so it wins. The game stays in the Live group.
    now = "new Date().toISOString()"
    older = "new Date(Date.now()-30*60000).toISOString()"
    game = dict(GAME, id="2026-11-08-cms-hsu", snapshot={"home": 20, "away": 18, "status": "05:00 Q2", "at": "OLDER"}, tip="2026-11-08T21:00:00Z")
    stub = ("globalThis.localStorage={_d:{},getItem(k){return this._d[k]||null},setItem(k,v){this._d[k]=v}};"
            f"const g={json.dumps(game)};g.snapshot.at={older};"
            f"rememberLive(g.id,{{home:45,away:59,status:'02:00 Q4',at:{now}}});"
            "const st=initState(g);"
            "return [st.score,st.snap.status,groupOf(st),feedMovedOn(g,Object.assign({other:true},st),Date.now())]")
    assert run(f"(()=>{{{stub}}})()") == [[45, 59], "02:00 Q4", 0, True]
    # Nothing remembered: the slate's snapshot stands, and a stale one no longer says the feed moved on.
    stale = dict(game, snapshot={"home": 20, "away": 18, "status": "05:00 Q2", "at": "2026-11-08T10:00:00Z"})
    assert run(f"(()=>{{globalThis.localStorage={{getItem(){{return null}},setItem(){{}}}};const g={json.dumps(stale)};const st=initState(g);"
               f"return [st.score,feedMovedOn(g,Object.assign({{other:true}},st),Date.parse('2026-11-08T21:30:00Z'))]}})()") == [[20, 18], False]
    assert run("newerSnap(null,null)") is None


def test_live_lines_carry_the_class_year_from_the_slate_roster():
    g = {"home": "Smith", "away": "Amherst", "home_classes": [{"name": "Zoe Park", "class": "FR"}], "away_classes": [],
         "newcomers_home": [{"name": "Zoe Park", "reason": "Freshman", "class": "FR"}], "newcomers_away": []}
    line = {"first": "", "last": "", "abbr": "Z. PARK", "min": 20, "pts": 12, "fgm": 5, "fga": 9, "ftm": 2, "fta": 2, "oreb": 1, "dreb": 3, "reb": 4, "ast": 1, "to": 1, "stl": 1, "blk": 0, "pf": 2}
    other = dict(line, abbr="A. LEE")
    s = {"lines": {"H": [line, other], "V": []}}
    # The roster name is canonical: the matched line shows "Zoe Park", the unmatched one keeps the feed's spelling.
    assert run(f"topLines({json.dumps(g)},{json.dumps(s)},'live').map(x=>[x.name,x.class])") == [["Zoe Park", "FR"], ["A. Lee", ""]]
    roster = json.dumps([{"name": "Judith Vila", "class": "SR"}, {"name": "Sierra Jean", "class": "FR"}, {"name": "Amy Lee", "class": "JR"}, {"name": "Ann Lee", "class": "SO"}])
    assert run(f"matchNewcomer({{first:'Judith',last:'Vila Marti',abbr:'J. VILA MARTI'}},{roster}).name") == "Judith Vila"
    assert run(f"matchNewcomer({{first:'',last:'',abbr:'Vila Marti, Judith'}},{roster}).name") == "Judith Vila"
    assert run(f"matchNewcomer({{first:'Jean',last:'Sierra',abbr:'J. SIERRA'}},{roster}).name") == "Sierra Jean"
    assert run(f"matchNewcomer({{first:'',last:'',abbr:'A. LEE'}},{roster})") is None
    assert run(f"newcomerLines({json.dumps(g)},{json.dumps(s)},'live').map(x=>[x.name,x.class])") == [["Zoe Park", "FR"]]
    # Sisters on one roster, one of them a newcomer. The line names Jaydn in full, so Jazmine's newcomer entry does not
    # take it (Maine Farmington, 2026-11-14). Without a roster, the newcomer list is the only source.
    g = {"home": "Maine Farmington", "away": "Springfield", "home_classes": [{"name": "Jaydn Pingree", "class": "JR"}, {"name": "Jazmine Pingree", "class": "JR"}],
         "away_classes": [], "newcomers_home": [{"name": "Jazmine Pingree", "reason": "No 2025-26 minutes", "class": "JR"}], "newcomers_away": []}
    s = {"lines": {"H": [dict(line, abbr="Pingree, Jaydn"), dict(line, abbr="Pingree, Jazmine", min=10)], "V": []}}
    assert run(f"newcomerLines({json.dumps(g)},{json.dumps(s)},'live').map(x=>[x.name,x.line.min])") == [["Jazmine Pingree", 10]]
    assert run(f"newcomerLines({json.dumps({**g, 'home_classes': []})},{json.dumps(s)},'live').map(x=>[x.name,x.line.min])") == [["Jazmine Pingree", 20], ["Jazmine Pingree", 10]]


def test_progress_sort_puts_the_game_furthest_along_first_then_the_earliest_tipoff():
    games = [{"st": {"progress": 0.25}, "tip": "2026-11-12T00:00:00Z"}, {"st": {"progress": 0.9}, "tip": "2026-11-12T01:00:00Z"},
             {"st": {}, "tip": "2026-11-12T00:30:00Z"}, {"st": {}, "tip": "2026-11-11T23:00:00Z"}, {"st": {}, "tip": None}]
    assert run(f"{json.dumps(games)}.sort(SORTS.progress).map(g=>g.tip)") == \
        ["2026-11-12T01:00:00Z", "2026-11-12T00:00:00Z", "2026-11-11T23:00:00Z", "2026-11-12T00:30:00Z", None]
    assert "closest" not in run("Object.keys(SORTS)")


def test_upset_sort_puts_the_winner_with_the_lowest_pregame_chance_first():
    # A 20% home team that won and a 70% home team that lost (the 30% visitor won). Then a 70% home team that
    # won, and a game against a Division II team. The Division II game has no line and goes last.
    games = [{"id": "a", "pregame_wp": 0.2, "st": {"score": [60, 55], "interest": 50}}, {"id": "b", "pregame_wp": 0.7, "st": {"score": [55, 60], "interest": 40}},
             {"id": "c", "pregame_wp": 0.7, "st": {"score": [70, 50], "interest": 90}}, {"id": "d", "division": "II", "pregame_wp": 0.5, "st": {"score": [40, 80], "interest": 10}}]
    assert run(f"{json.dumps(games)}.sort((a,b)=>SORTS.upset(a,b)||b.st.interest-a.st.interest).map(g=>g.id)") == ["a", "b", "c", "d"]
    assert run(f"{json.dumps(games)}.map(g=>winnerChance(g,g.st))") == [0.2, pytest.approx(0.3), 0.7, None]


RESULTS = [["Hope", "Calvin"], ["Hope", "Trine"], ["Albion", "Hope"], ["Calvin", "Alma"], ["Wittenberg", "Trine"], ["Smith", "Amherst"]]
CONF = {"Hope": "MIAA", "Calvin": "MIAA", "Trine": "MIAA", "Albion": "MIAA", "Alma": "MIAA", "Wittenberg": "NCAC", "Smith": "NEWMAC", "Amherst": "NESCAC"}


def test_team_filter_sets():
    rel = lambda team, key: run(f"[...(relSet({json.dumps(team)},{json.dumps(key)},{json.dumps(RESULTS)},{json.dumps(CONF)})||['ALL'])].sort()")
    assert rel("Hope", "played") == ["Albion", "Calvin", "Trine"]
    # A browser that saved the old "beat" choice gets the same set.
    assert rel("Hope", "beat") == ["Albion", "Calvin", "Trine"]
    # Opponents of Hope's opponents (Calvin, Trine, Albion), without Hope itself.
    assert rel("Hope", "oo") == ["Alma", "Wittenberg"]
    assert rel("Hope", "conf") == ["Albion", "Alma", "Calvin", "Hope", "Trine"]
    assert rel("Hope", "") == ["ALL"] and rel("", "played") == ["ALL"]
    assert rel("Albion", "played") == ["Hope"] and rel("Alma", "played") == ["Calvin"] and rel("Smith", "played") == ["Amherst"]


def test_honorees_lead_the_sat_out_list_and_all_stay_past_the_cap():
    plain = [{"name": f"P{i}", "mpg": 30 - i * 0.1, "ppg": 10} for i in range(40)]
    stars = [{"name": "Star", "mpg": 5.0, "ppg": 2, "honors": ["2026-27 preseason All-American, 1st team"]},
             {"name": "Hurt", "mpg": 0.0, "ppg": 0, "honors": ["2025-26 All-Region, 1st team"]}]
    out = run(f"satOrder({json.dumps(plain + stars)}).map(x=>x.name)")
    # Honorees first by minutes per game, then the plain list by minutes per game, 35 in all.
    assert out[:3] == ["Star", "Hurt", "P0"] and len(out) == 35
    many = [dict(stars[0], name=f"S{i}") for i in range(37)]
    assert len(run(f"satOrder({json.dumps(many + plain)})")) == 37


def test_a_returning_regular_sorts_by_last_seasons_minutes():
    plain = [{"name": f"P{i}", "mpg": 30 - i * 0.1, "ppg": 10} for i in range(40)]
    back = {"name": "Virginia Johnson", "mpg": 0.0, "ppg": 0, "last": {"mpg": 27.2, "ppg": 12.5}}
    out = run(f"satOrder({json.dumps(plain + [back])}).map(x=>x.name)")
    # 27.2 minutes per game last season places her after P28 (27.2) and before P29 (27.1).
    assert out.index("Virginia Johnson") == 29 and len(out) == 35


def test_height_tag_shows_the_slate_height_gap():
    g = dict(GAME, home="Merchant Marine", away="St. Joseph's Long Island")
    tall = json.dumps(dict(g, height_gap={"team": "Merchant Marine", "inches": 2.2}))
    assert "Merchant Marine +2.2 in" in run(f"tags({tall},{{wp:0.5}})")
    assert "height" not in run(f"tags({json.dumps(dict(g, height_gap=None))},{{wp:0.5}})")
    assert "height" not in run(f"tags({json.dumps(g)},{{wp:0.5}})")


def test_halftime_starts_at_the_first_read_only_after_a_recent_second_quarter_read():
    q2 = {"period": 2, "clock": 15, "regulation": 4, "status": "0:15 Q2", "complete": False}
    half = {"period": 2, "clock": 0, "regulation": 4, "status": "Halftime", "complete": False}
    q3 = {"period": 3, "clock": 600, "regulation": 4, "status": "10:00 Q3", "complete": False}
    seq = f"const st={{}};halfUpdate(st,{json.dumps(q2)},1000);halfUpdate(st,{json.dumps(half)},31000);"
    assert run(f"(()=>{{{seq}return st.halfAt??null}})()") == 31000
    assert run(f"(()=>{{{seq}halfUpdate(st,{json.dumps(half)},61000);return st.halfAt??null}})()") == 31000
    assert run(f"(()=>{{{seq}halfUpdate(st,{json.dumps(q3)},900000);return st.halfAt??null}})()") is None
    late = f"const st={{}};halfUpdate(st,{json.dumps(q2)},0);halfUpdate(st,{json.dumps(half)},181000);"
    assert run(f"(()=>{{{late}return st.halfAt??null}})()") is None
    cold = f"const st={{}};halfUpdate(st,{json.dumps(half)},5000);"
    assert run(f"(()=>{{{cold}return st.halfAt??null}})()") is None


def test_halftime_count_and_checks():
    st = {"halfAt": 1000, "status": "Halftime", "live": True, "interest": 50, "wp": 0.5, "period": 2, "clock": 0, "regulation": 4}
    g = json.dumps(dict(GAME, tip="1970-01-01T00:00:00Z"))
    assert run(f"halfText({g},{json.dumps(st)},61000)") == "1 min in · 14 min left"
    assert run(f"halfText({g},{json.dumps(st)},900000)") == "14 min in · 1 min left"
    assert run(f"halfText({g},{json.dumps(st)},901000)") == "15 min in"
    # A page loaded during halftime counts from the finals pass's time, which can be 5 minutes late.
    cold = dict(st, halfAt=None)
    late = json.dumps(dict(GAME, tip="1970-01-01T00:00:00Z", half_at="1970-01-01T00:01:00Z"))
    assert run(f"halfText({late},{json.dumps(cold)},421000)") == "about 6 min in · 9 min left"
    assert run(f"halfText({g},{json.dumps(cold)},421000)") == ""
    # A Chrome snapshot at "00:00 Q2" is halftime. Its start is exact when the reader saw the second quarter.
    snap = {"snap": {"home": 30, "away": 28, "status": "00:00 Q2", "at": "1970-01-01T00:05:00Z",
                     "half_at": "1970-01-01T00:02:00Z", "half_rough": False}}
    assert run(f"halfText({g},{json.dumps(snap)},302000)") == "3 min in · 12 min left"
    assert run(f"halfText({g},{json.dumps({'snap': dict(snap['snap'], status='05:10 Q3')})},302000)") == ""
    assert run(f"nextCheck({g},{json.dumps(dict(st, seen=True))},61000)") == 841000
    assert run(f"nextCheck({g},{json.dumps(dict(st, seen=True))},851000)") == 881000
    near = dict(st, halfAt=None, status="1:40 Q2", clock=100, seen=True, interest=0)
    assert run(f"nextCheck({g},{json.dumps(near)},3000000)") == 3030000


# Names a feed sent on 2026-12-14 against the roster's spelling. Sidearm sent "Santiago DedÃ³s" (UTF-8 read as
# Latin-1) and a box score sent "Pena" for "Peña".
FEED_NAMES = [("Valeria", "Santiago DedÃ³s", "Valeria Santiago Dedós"), ("Tahlia", "Pena", "Tahlia Peña"),
              ("ZoÃ«", "Thompson", "Zoë Thompson"), ("Gabby", "PeÃ±a-Hilzen", "Gabby Peña-Hilzen")]


def test_page_repairs_double_encoded_text_and_leaves_correct_text_alone():
    assert run("repair('Santiago DedÃ³s')") == "Santiago Dedós"
    assert run("repair('Adriana HernÃ¡ndez Feliciano')") == "Adriana Hernández Feliciano"
    assert run("repair('Itâ€™s')") == "It’s"
    for good in ("José", "Peña", "Zoë", "Ana Boyd"):
        assert run(f"repair({json.dumps(good)})") == good


def test_page_matches_garbled_and_unaccented_box_names_to_the_roster():
    for first, last, roster_name in FEED_NAMES:
        line = {"first": first, "last": last, "abbr": f"{first} {last}"}
        roster = [{"name": roster_name}, {"name": "Ana Boyd"}]
        assert run(f"(matchNewcomer({json.dumps(line)},{json.dumps(roster)})||{{}}).name") == roster_name
    assert run("[norm('Tahlia Peña'),lineLast({last:'PEÑA'}),lineLast({abbr:'T. Pena'}),lineLast({last:'DedÃ³s'})]") == [
        "tahliapena", "pena", "pena", "dedos"]


def test_win_probability_chart_points_follow_the_scoring_plays():
    # Brandeis at NYU, 2026-02-28, 80-58: the full Sidearm feed lists every play. The chart has one point at tipoff,
    # one for each scoring play, and one for the feed's last state.
    full = json.loads((Path(__file__).parent / "fixtures" / "sidearm_full_nyu.json").read_text())
    plays = [[p["Period"], p["ClockSeconds"], p["Score"]["HomeTeam"], p["Score"]["VisitingTeam"]] for p in full["Plays"] if p.get("Score")]
    s = {"plays": plays, "regulation": 4, "period": 4, "clock": 0, "home": 80, "away": 58, "complete": True, "progress": 1}
    g = dict(GAME, pregame_margin=12.0)
    pts = run(f"wpPoints({json.dumps(g)},{json.dumps(s)})")
    assert len(pts) == len(plays) + 2
    assert pts[0] == [0, pytest.approx(run(f"winProb({json.dumps(g)},0,0)"))]
    assert pts[-1] == [2400, 1]
    assert all(a[0] <= b[0] for a, b in zip(pts, pts[1:]))
    assert all(0 <= p[1] <= 1 for p in pts)


# The home team's chance goes up and down by 20 points, two times each minute.
JAGGED = [[t, 0.4 if t % 30 == 0 else 0.6] for t in range(0, 2701, 15)]


def test_drawn_line_has_no_small_jumps_early_and_stays_exact_at_the_end():
    drawn = run(f"wpSmooth({json.dumps(JAGGED)},2400)")
    early = [p for t, p in drawn if 300 <= t <= 1300]
    assert len(early) > 60 and all(abs(p - 0.5) < 0.01 for p in early)
    assert [p for p in drawn if p[0] >= 2100] == [p for p in JAGGED if p[0] >= 2100]
    assert drawn[0] == JAGGED[0]
    assert all(a[0] <= b[0] for a, b in zip(drawn, drawn[1:]))


def test_drawn_line_of_a_game_in_progress_ends_at_the_latest_chance():
    # After 20 minutes, the last 2.5 minutes stay exact.
    played = [p for p in JAGGED if p[0] <= 1200]
    drawn = run(f"wpSmooth({json.dumps(played)},2400)")
    assert [p for p in drawn if p[0] >= 1050] == [p for p in played if p[0] >= 1050]
    # At tipoff, no time is played.
    assert run("wpSmooth([[0,.6],[0,.6]],2400)") == [[0, 0.6], [0, 0.6]]


def test_elapsed_seconds_count_quarters_halves_and_overtime():
    assert run("wpElapsed(1,600,4)") == 0
    assert run("wpElapsed(3,300,4)") == 1500
    assert run("wpElapsed(5,0,4)") == 2700
    assert run("wpElapsed(2,1200,2)") == 1200


def test_only_a_team_with_no_listed_color_gets_the_fallback():
    assert run("wpColor('','#ffffff','#1f5fbf')") == "#1f5fbf"
    assert run("wpColor(undefined,'#1d2128','#1f5fbf')") == "#1f5fbf"
    assert run("wpColor('#8B0000','#ffffff','#1f5fbf')") == "#8B0000"


def test_every_team_color_is_visible_and_keeps_its_hue_in_both_themes():
    # Scranton's purple (#47176B) is 1.23:1 on the dark surface, and the chart drew it in the fallback red (2026-12-21).
    colors = json.dumps(team_colors())
    rows = run(f"Object.entries({colors}).flatMap(([t,c])=>['#1d2128','#ffffff'].map(s=>{{const o=wpColor(c,s,'none');"
               "return [t,c,s,o,o==='none'?0:wpRatio(o,s),wpRatio(c,s),wpLch(c),o==='none'?[0,0,0]:wpLch(o)];}))")
    assert len(rows) == 2 * len(team_colors()) > 800
    for team, color, surface, out, ratio, before, (_, c0, h0), (_, c1, h1) in rows:
        least = 3 if surface == '#1d2128' else 1.3
        assert ratio >= least, (team, surface, out)
        if before >= least:
            assert out.lower() == color.lower(), (team, surface, out)
        elif c0 > 0.03 and c1 > 0.03:
            turn = abs((h1 - h0 + math.pi) % (2 * math.pi) - math.pi)
            assert math.degrees(turn) < 5, (team, surface, color, out)
        elif c0 > 0.03:
            raise AssertionError(f"{team} lost its hue on {surface}: {color} to {out}")


def test_a_light_surface_keeps_the_exact_brand_color_and_darkens_white():
    assert run("wpColor('#FCD205','#ffffff','none')") == "#FCD205"
    white = run("wpColor('#FFFFFF','#ffffff','none')")
    assert white not in ("none", "#FFFFFF") and run(f"wpRatio('{white}','#ffffff')") >= 1.3


def test_time_labels_never_overlap():
    # "End Reg" and "End OT" overlapped on a phone (Emory at DePauw, 2026-12-20).
    assert run("wpFit([[37,65,0],[140,165,1],[240,285,1],[279,319,0]])") == [0, 1, 3]
    assert run("wpFit([[37,65,0],[140,165,1],[243,288,1],[302,319,0]])") == [0, 1, 2, 3]


def test_only_a_logo_on_a_filled_rectangle_is_left_out_behind_the_chart():
    # The old test read one corner, so it left out Oberlin and St. Olaf, whose art reaches the corner.
    Image = pytest.importorskip("PIL.Image")
    logos = Path(__file__).parent.parent / "docs" / "logos"
    want = {"bethel": False, "oberlin": False, "st-olaf": False, "scranton": False, "mt-holyoke": False, "ramapo": False, "middlebury": True}
    data = {n: list(Image.open(logos / f"{n}.webp").convert("RGBA").tobytes()) for n in want}
    assert run(f"Object.fromEntries(Object.entries({json.dumps(data)}).map(([n,a])=>[n,wpBoxed(a,64)]))") == want


def test_a_small_logo_fills_its_file():
    # Bethel's art filled 26 of 64 pixels, so its logo was a speck beside the other team's (2026-12-21).
    Image = pytest.importorskip("PIL.Image")
    for team in ("bethel", "occidental", "illinois-college"):
        im = Image.open(Path(__file__).parent.parent / "docs" / "logos" / f"{team}.webp").convert("RGBA")
        box = im.getchannel("A").point(lambda v: 255 * (v > 40)).getbbox()
        assert im.size == (64, 64) and max(box[2] - box[0], box[3] - box[1]) >= 56, team


def test_only_a_started_sidearm_game_with_a_line_offers_the_chart():
    live = dict(GAME, st={"live": True})
    assert run(f"wpChartable({json.dumps(live)})") is True
    assert run(f"wpChartable({json.dumps(dict(GAME, st={'live': False}))})") is False
    assert run(f"wpChartable({json.dumps(dict(live, feed={'type': 'presto'}))})") is False
    assert run(f"wpChartable({json.dumps(dict(live, division=1))})") is False


def test_chart_curve_is_smooth_and_never_swings_past_a_point():
    P = [[0, 50], [10, 40], [20, 40], [30, 80], [40, 10]]
    segs = run(f"wpCurve({json.dumps(P)})")
    assert len(segs) == 4
    for (x0, y0), (x1, y1), c in zip(P, P[1:], segs):
        assert c[4:] == [x1, y1]
        lo, hi = min(y0, y1), max(y0, y1)
        assert lo - 1e-9 <= c[1] <= hi + 1e-9 and lo - 1e-9 <= c[3] <= hi + 1e-9
    # Each inner point has one tangent: the curve leaves it along the line it arrived on, so no corner.
    for a, b, p in zip(segs, segs[1:], P[1:]):
        assert (p[1] - a[3]) * (b[0] - p[0]) == pytest.approx((b[1] - p[1]) * (p[0] - a[2]))


def test_the_ripple_waves_follow_the_ripple_team_only():
    g = json.dumps(dict(GAME, ripple=["Smith"]))
    assert "Ripple team" in run(f"rippleTag({g},'home')")
    assert run(f"rippleTag({g},'away')") == ""
    assert "ripple" not in run(f"tags({g},{{wp:0.5}})")


def test_interest_ranks_a_lopsided_game_below_a_fair_one_between_lesser_teams():
    # 2026-12-20: #13 UW-Whitewater at #233 Whitworth (99%) and #28 Drew vs #346 St. Elizabeth (99.9%) scored above
    # #93 Chapman vs #146 Lawrence (72%). Scott wanted the two mismatches lower.
    def pre(home, away, wp, lev):
        g = json.dumps({"home_rank": home, "away_rank": away, "home_lev": lev, "away_lev": 0, "home_tourn": 0.5,
                        "away_tourn": 0.5, "pregame_wp": wp, "pregame_margin": 1})
        return run(f"interest({g},{{progress:0,wp:{wp}}})")
    chapman = pre(93, 146, 0.725, 5.3)
    assert chapman > pre(233, 13, 0.012, 2.6) + 5
    assert chapman > pre(28, 346, 0.999, 8.8) + 5


def test_odds_share_cuts_team_quality_only_for_big_favorites():
    assert run("oddsShare(0.5)") == 1 and run("oddsShare(0.72)") == 1 and run("oddsShare(0.15)") == 1
    assert run("oddsShare(0.92)") == pytest.approx(0.75)
    assert run("oddsShare(0.995)") == 0.5 and run("oddsShare(0.005)") == 0.5


def test_ripple_and_record_terms_raise_interest_outside_the_tournament_multiplier():
    g = {"home_rank": 60, "away_rank": 70, "home_lev": 0, "away_lev": 0, "home_tourn": 0, "away_tourn": 0,
         "pregame_wp": 0.5, "pregame_margin": 0}
    plain = run(f"interest({json.dumps(g)},{{progress:0,wp:0.5}})")
    single = run(f"interest({json.dumps({**g, 'ripple_swing': 12})},{{progress:0,wp:0.5}})")
    double = run(f"interest({json.dumps({**g, 'ripple_swing': 24})},{{progress:0,wp:0.5}})")
    assert plain == 0
    assert single == pytest.approx(100 * 0.15 * (1 - math.exp(-1)))
    assert double > single
    unbeaten = {**g, "home_wl": [9, 0], "away_wl": [4, 4]}
    # The unbeaten home team loses 30% of the time: 10 points x 0.3.
    assert run(f"interest({json.dumps(unbeaten)},{{progress:0,wp:0.7}})") == pytest.approx(3)
    assert run(f"recordTerm({{home_wl:[0,5],away_wl:[3,0]}},0.4)") == pytest.approx(0.08)


def test_quality_counts_the_weaker_team_more():
    assert run("quality({home_rank:1,away_rank:300})") < run("quality({home_rank:60,away_rank:60})")


def test_feed_date_with_a_wrong_year_counts_only_when_both_teams_match():
    # Christopher Newport's feed said 12/19/1926 for the 2026-12-19 game with Bates.
    assert run("feedDateOk('12/19/2026','2026-12-19',false)") is True
    assert run("feedDateOk('12/19/1926','2026-12-19',true)") is True
    assert run("feedDateOk('12/19/1926','2026-12-19',false)") is False
    assert run("feedDateOk('12/18/2026','2026-12-19',true)") is False
    assert run("feedDateOk('1/1/0001','2026-12-19',true)") is False


def test_chart_button_shows_for_a_final_with_saved_plays_and_no_feed():
    g = "{pregame_wp:.6,plays:true,st:{final:true}}"
    assert run(f"wpChartable({g})") is True
    assert run("wpChartable({pregame_wp:.6,plays:false,st:{final:true}})") is False
    assert run("wpChartable({pregame_wp:.6,plays:true,st:{final:false}})") is False
    assert run("wpChartable({pregame_wp:.6,plays:true,division:'NAIA',st:{final:true}})") is False


def test_saved_plays_give_a_finished_chart_that_ends_on_the_final_score():
    g = "{pregame_wp:.6,pregame_margin:3,final:[69,38],st:{}}"
    e = "{regulation:4,plays:[[1,585,0,2],[4,32,69,38]]}"
    s = run(f"wpFromSaved({g},{e})")
    assert (s["home"], s["away"], s["complete"], s["regulation"]) == (69, 38, True, 4)
    pts = run(f"wpPoints({g},wpFromSaved({g},{e}))")
    assert len(pts) == 4 and pts[-1] == [2400, 1]
