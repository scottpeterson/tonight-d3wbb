"""live_card.py: a night of games in simulated time, with feeds made from tests/fixtures/sidearm_full_nyu.json."""
import copy
import fcntl
import json
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import live_card
from test_live_model import run as page

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")

FULL = json.loads((Path(__file__).parent / "fixtures" / "sidearm_full_nyu.json").read_text())
DAY, TIP = "2026-02-28", datetime(2026, 2, 28, 20, tzinfo=timezone.utc)
FEED = "https://sidearmstats.com/nyu/wbball/game.json"
GAME = {"id": "2026-02-28-brandeis-at-nyu", "date": DAY, "tip": "2026-02-28T20:00:00Z", "neutral": False, "home": "NYU", "away": "Brandeis",
        "home_rank": 2, "away_rank": 90, "home_lev": 5.0, "away_lev": 9.0, "home_tourn": 0.99, "away_tourn": 0.2, "pregame_wp": 0.9,
        "pregame_margin": 14.0, "final": None, "feed": {"type": "sidearm", "url": FEED}, "link": "https://gonyuathletics.com/sidearmstats/wbball/summary",
        "home_wl": [20, 1], "away_wl": [14, 8]}
# What happens in the browser's place: the clock runs only as the script's timer ticks, `feeds` has the answer of each
# address from a minute after tipoff on, and the run prints each request and each file that it renamed into place.
STAGE = """
const S=%s,Real=Date,startMs=Real.parse(S.start);let clock=startMs;
Date=class extends Real{constructor(...a){a.length?super(...a):super(clock);}static now(){return clock;}};
const minute=()=>(clock-Real.parse(S.tip))/60000,requests=[],files=[],lines=[];
const FS=require('fs'),rename=FS.renameSync;
FS.renameSync=(a,b)=>{if(b.endsWith(S.day+'.json'))(b.includes('/lines/')?lines:files).push([minute(),JSON.parse(FS.readFileSync(a,'utf8'))]);rename(a,b);};
globalThis.fetch=(url,options)=>{
  requests.push([minute(),url]);
  const now=(S.feeds[url.split('?')[0]]||[]).filter(x=>x[0]<=minute()).pop();
  if(now&&now[1]==='hang')return new Promise((_,no)=>{const at=clock,t=realInterval(()=>{if(options.signal.ms<=clock-at){clearInterval(t);no(new Error('timeout'));}},1);});
  if(!now||now[1]==='fail')return Promise.reject(new Error('refused'));
  return Promise.resolve(new Response(JSON.stringify(now[1])));
};
const realInterval=setInterval;
AbortSignal.timeout=ms=>({ms});
setInterval=async(f,ms)=>{while(minute()<S.until){clock+=ms;
  for(const [m,action] of S.events.splice(0)){if(m>minute()){S.events.push([m,action]);continue;}
    if(action==='lock')FS.chmodSync(S.out,0o500);else for(const [file,text] of action)FS.writeFileSync(file,text);}
  f();await new Promise(r=>setImmediate(()=>setTimeout(r,0)));}
  process.exit(9);};
process.on('exit',()=>FS.writeFileSync(S.result,JSON.stringify({requests,files,lines,end:minute()})));
"""


def feed(home, away, period, clock, done=False, **teams):
    """The Sidearm feed of NYU and Brandeis at one moment."""
    j = copy.deepcopy(FULL)
    j["Game"].update(HasStarted=True, IsComplete=done, Period=period, ClockSeconds=clock)
    j["Game"]["HomeTeam"]["Score"], j["Game"]["VisitingTeam"]["Score"] = home, away
    for side, name in teams.items():
        j["Game"][side].update(Name=name, Id=name[:3].upper())
        for player in j["Game"][side].get("Players") or []:
            player.update(FirstName="Someone", LastName="Else")
    return j


def play(tmp_path, feeds, games=(GAME,), live=None, start=-10, until=400, events=(), change=None, cards=None, **more):
    """One run of the script. `start` and `until` are in minutes after tipoff. An event is a minute and the files that
    change then, or `lock`: nobody can write to the output folder. `change` replaces text of the script, and `cards`
    replaces fields of each card."""
    site, out = tmp_path / "site", tmp_path / "out"
    for folder in ("slates", "card", "live"):
        (site / folder).mkdir(parents=True, exist_ok=True)
    out.mkdir(exist_ok=True)
    (site / "slates" / f"{DAY}.json").write_text(json.dumps({"date": DAY, "games": list(games)}))
    made = [{"id": g["id"], "home": {"ranks": {"rating": g["home_rank"], "poll": 1, "npi": 3}}, "away": {"ranks": {"rating": g["away_rank"], "poll": None, "npi": 80}},
              "final": g["final"], "off": g.get("off"), "upset": False, "winnerChance": None, "stats": g["link"], "statsLabel": None, **(cards or {})} for g in games]
    (site / "card" / f"{DAY}.json").write_text(json.dumps({"date": DAY, "built": "x", "games": made}))
    if live:
        (site / "live" / f"{DAY}.json").write_text(json.dumps(live))
    stage = STAGE % json.dumps({"start": (TIP + timedelta(minutes=start)).isoformat(), "tip": TIP.isoformat(), "day": DAY, "feeds": feeds, "until": until, "result": str(tmp_path / "result.json"),
                                "events": events, "out": str(out)})
    options = {"day": DAY, "out": str(out), "source": str(site), "state": str(tmp_path / "state.json"), "agent": "test", "ifDue": False, "tryLater": 75, **more}
    script = live_card.script(options)
    if change:
        assert change[0] in script
        script = script.replace(*change)
    done = subprocess.run(["node", "-"], input=stage + script, capture_output=True, text=True, timeout=60)
    out.chmod(0o755)
    assert done.returncode in (0, 1, 9), done.stderr
    assert change or "is not defined" not in done.stdout, done.stdout[-500:]
    return dict(json.loads((tmp_path / "result.json").read_text()), exit=done.returncode, log=done.stdout)


def at(result, minute, number=0):
    """The game in the newest file at one minute after tipoff."""
    return [f for m, f in result["files"] if m <= minute][-1]["games"][number]


# The page reads this game about every 7 minutes, and more often near the half and the end.
NIGHT = [[0, feed(0, 0, 1, 600)], [6, feed(9, 8, 1, 300)], [31, feed(38, 30, 2, 60)], [34, feed(40, 30, 2, 0)], [58, feed(44, 41, 3, 400)],
         [100, feed(60, 60, 4, 0)], [103, feed(64, 66, 5, 150)], [115, feed(66, 71, 5, 0, True)]]


def test_a_game_from_before_tipoff_to_an_overtime_final(tmp_path):
    r = play(tmp_path, {FEED: NIGHT})
    before, start, first, half, extra, last = (at(r, m) for m in (-1, 1, 12, 45, 114, 400))
    # Six men's games of 2:00 PM became live at 2:05 (2026-12-29). The first read is at tipoff.
    assert before["status"] == "scheduled" and (start["status"], start["live"]["score"]) == ("live", [0, 0])
    assert {k: first["live"][k] for k in ("score", "period", "clock")} == {"score": [9, 8], "period": "1st quarter", "clock": "5:00"}
    assert TIP + timedelta(minutes=5) < datetime.fromisoformat(first["live"]["updated"]) <= TIP + timedelta(minutes=12)
    assert (half["live"]["score"], half["live"]["period"], half["live"]["clock"]) == ([40, 30], "Halftime", None)
    assert (extra["live"]["score"], extra["live"]["period"], extra["live"]["clock"]) == ([64, 66], "Overtime", "2:30")
    assert {f["games"][0]["live"]["over"] for _, f in r["files"] if "live" in f["games"][0]} == {False}
    # Brandeis had a 10% chance, so its win is an upset.
    assert last["status"] == "final" and last["final"] == [66, 71] and last["upset"] is True and last["winnerChance"] == pytest.approx(0.1)
    for game in (f["games"][0] for _, f in r["files"]):
        assert (game["status"] == "live") == ("live" in game) and (game["status"] == "final") == (game["final"] is not None)
        assert "live" not in game or set(game["live"]) == {"score", "period", "clock", "over", "updated", "interest", "homeChance"}
    # The script ends at the final, long before the night does.
    assert r["exit"] == 0 and r["end"] < 130


def test_a_live_game_keeps_each_value_of_its_card(tmp_path):
    # The slate has no link for the game, and the card of the site has one.
    card = {"stats": "https://gonyuathletics.com/sidearmstats/wbball/summary", "statsLabel": "stats on Presto"}
    r = play(tmp_path, {FEED: NIGHT}, [dict(GAME, link=None)], cards=card)
    before, live, last = (at(r, m) for m in (-1, 12, 400))
    assert [g["status"] for g in (before, live, last)] == ["scheduled", "live", "final"]
    assert [g["stats"] for g in (before, live, last)] == ["https://gonyuathletics.com/sidearmstats/wbball/summary"] * 3
    assert before["statsLabel"] == "stats on Presto"


def test_a_game_with_a_presto_feed_keeps_the_label_of_its_card(tmp_path):
    # The program cannot read a Presto feed and the page can, so "no live stats" would be wrong.
    r = play(tmp_path, {}, [dict(GAME, feed={"type": "presto", "url": "https://x.prestolivestats.com/1"}, alt_feeds=[])], until=30)
    assert (at(r, 20)["status"], at(r, 20)["statsLabel"]) == ("scheduled", None)


def test_a_link_that_comes_during_a_game_is_on_the_card(tmp_path):
    later = [str(tmp_path / "site" / "slates" / f"{DAY}.json"), json.dumps({"date": DAY, "games": [GAME]})]
    r = play(tmp_path, {FEED: NIGHT}, [dict(GAME, link=None)], until=30, events=[[20, [later]]])
    assert (at(r, 19)["status"], at(r, 19)["stats"]) == ("live", None)
    assert at(r, 21)["stats"] == "https://gonyuathletics.com/sidearmstats/wbball/summary"


@pytest.mark.parametrize("status, period, clock", [
    ("statusText(3,400,4)", "3rd quarter", "6:40"), ("statusText(1,0,4)", "End of 1st quarter", None), ("statusText(2,0,4)", "Halftime", None),
    ("statusText(6,90,4)", "2nd overtime", "1:30"), ("statusText(2,65,2)", "2nd half", "1:05"), ("'04:55 Q4'", "4th quarter", "4:55"),
    ("'Top 7th'", "Top 7th", None)])
def test_period_and_clock_text(status, period, clock):
    source = (live_card.ROOT / "live_card.js").read_text()
    text = source[source.index("const ordinal"):source.index("// The live values")]
    js = f"{text}\nconsole.log(JSON.stringify(periodText({json.dumps(page(status))})))"
    assert json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout) == {"period": period, "clock": clock}


def test_live_interest_equals_the_page(tmp_path):
    live = at(play(tmp_path, {FEED: NIGHT}), 75)["live"]
    game = json.dumps(GAME)
    progress = page("progressOf(3,400,4)")
    state = json.dumps({"live": True, "score": [44, 41], "progress": progress, "wp": page(f"winProb({game},3,{progress})")})
    assert live["interest"]["rating"] == page(f"interest({game},{state})")
    # The NPI ranks of the card file are 3 and 80.
    assert live["interest"]["npi"] == page(f"interest({json.dumps(dict(GAME, home_rank=3, away_rank=80))},{state})")
    assert live["interest"]["npi"] != live["interest"]["rating"]


def test_a_live_game_has_the_win_probability_of_the_page(tmp_path):
    r = play(tmp_path, {FEED: NIGHT})
    assert at(r, 45)["live"]["homeChance"] == pytest.approx(0.9856, abs=0.0001)
    assert at(r, 75)["live"]["homeChance"] == pytest.approx(0.8933, abs=0.0001)
    # The ratings do not include one of the teams.
    (tmp_path / "other").mkdir()
    other = at(play(tmp_path / "other", {FEED: NIGHT}, [dict(GAME, modeled=False)]), 75)["live"]
    assert other["score"] == [44, 41] and other["homeChance"] is None


def test_a_saved_score_never_has_the_chance_of_an_older_score(tmp_path):
    path = tmp_path / "site" / "slates" / f"{DAY}.json"
    saved = dict(GAME, feed=None, link="https://stats.statbroadcast.com/broadcast/?id=680455")

    def slate(minute, home, away, status):
        snap = {"home": home, "away": away, "status": status, "at": (TIP + timedelta(minutes=minute)).isoformat()}
        return [minute, [[str(path), json.dumps({"date": DAY, "games": [dict(saved, snapshot=snap)]})]]]

    r = play(tmp_path, {}, [saved], events=[slate(30, 20, 28, "04:55 Q2"), slate(50, 30, 28, "Halftime"), slate(75, 44, 41, "06:40 Q3")], until=80)
    early, half, late = (at(r, m)["live"] for m in (32, 52, 77))
    assert early["score"] == [20, 28] and early["homeChance"] == pytest.approx(0.5331, abs=0.0001)
    assert half["score"] == [30, 28] and half["homeChance"] is None
    assert late["score"] == [44, 41] and late["homeChance"] == pytest.approx(0.8933, abs=0.0001)


def line(result, minute, game=GAME):
    """The line of a game in the newest file of lines at one minute after tipoff."""
    return [f for m, f in result["lines"] if m <= minute][-1][game["id"]]


def test_the_line_of_a_game_grows_until_its_final(tmp_path):
    r = play(tmp_path, {FEED: NIGHT})
    third, extra, last = (line(r, m) for m in (75, 114, 400))
    points = third.pop("points")
    assert third == {"part": "quarter", "regulation": 4, "starts": [0, 600, 1200, 1800], "end": 2400, "score": [44, 41], "complete": False}
    assert len(points) == 54 and points[:2] == [[0, 0.898], [69, 0.925]] and points[-1] == [1400, 0.893]
    assert points == sorted(points, key=lambda p: p[0])
    assert (extra["starts"][-1], extra["end"], extra["points"][-1], extra["score"], extra["complete"]) == (2400, 2700, [2550, 0], [64, 66], False)
    assert (last["starts"][-1], last["end"], last["points"][-1], last["score"], last["complete"]) == (2400, 2700, [2700, 0], [66, 71], True)
    # A reader that sees a new score finds the line of that score.
    seen = [(m, f["games"][0]) for m, f in r["files"]]
    scores = [(m, g["final"] or g["live"]["score"]) for m, g in seen if g["final"] or "live" in g]
    assert len(scores) > 5 and all(line(r, m)["score"] == score for m, score in scores)


def test_a_restart_keeps_the_line(tmp_path):
    play(tmp_path, {FEED: NIGHT}, until=75)
    path = tmp_path / "out" / "lines" / f"{DAY}.json"
    before = json.loads(path.read_text())
    play(tmp_path, {FEED: [[0, "fail"]]}, start=76, until=90)
    assert before[GAME["id"]]["score"] == [44, 41] and json.loads(path.read_text()) == before
    # A damaged file starts empty, and the next read writes the line again.
    path.write_text('{"2026')
    r = play(tmp_path, {FEED: NIGHT}, start=76, until=95)
    assert "are damaged" in r["log"] and line(r, 95)["score"] == [44, 41]


def test_a_game_with_no_model_or_no_plays_has_no_line(tmp_path):
    snap = {"home": 44, "away": 41, "status": "06:40 Q3", "at": "2026-02-28T21:15:00+00:00"}
    for name, game in (("a", dict(GAME, modeled=False)), ("b", dict(GAME, feed=None, snapshot=snap, link="https://nyu.example/boxscores/1.xml"))):
        (tmp_path / name).mkdir()
        r = play(tmp_path / name, {FEED: NIGHT}, [game], start=74, until=80)
        assert at(r, 80)["live"]["score"] == [44, 41]
        assert r["lines"] == [] and not (tmp_path / name / "out" / "lines").exists()


def test_a_line_goes_away_when_the_score_changes_and_the_feed_lists_no_plays(tmp_path):
    third = feed(44, 41, 3, 400)
    empty = copy.deepcopy(third)
    empty["Plays"] = []
    changed = copy.deepcopy(empty)
    changed["Game"]["HomeTeam"]["Score"] += 2
    r = play(tmp_path, {FEED: [[0, third], [80, empty], [90, changed]]}, start=74, until=100)
    assert line(r, 88)["score"] == [44, 41]
    assert at(r, 99)["live"]["score"] == [46, 41] and r["lines"][-1][1] == {}


def test_a_line_that_cannot_be_written_does_not_stop_the_scores(tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "lines").write_text("")
    r = play(tmp_path, {FEED: NIGHT}, until=80)
    assert at(r, 75)["live"]["score"] == [44, 41] and r["lines"] == [] and r["log"].count("win probability lines") == 1


def test_a_postponed_game_is_scheduled(tmp_path):
    # The slate can still have a score that was read before the teams stopped.
    snap = {"home": 4, "away": 2, "status": "08:00 Q1", "at": "2026-02-28T20:04:00+00:00"}
    game = at(play(tmp_path, {FEED: NIGHT}, [dict(GAME, off="Postponed", snapshot=snap)], start=5), 400)
    assert (game["status"], game["off"], game["final"]) == ("scheduled", "Postponed", None) and "live" not in game


def test_a_feed_of_another_game_gives_no_score_and_then_final_pending(tmp_path):
    other = feed(12, 2, 1, 100, HomeTeam="Hunter", VisitingTeam="Lehman")
    r = play(tmp_path, {FEED: [[0, other]]}, until=20)
    assert at(r, 20)["status"] == "scheduled"
    r = play(tmp_path, {FEED: [[0, feed(70, 66, 4, 60)], [95, other]]}, start=90, until=130)
    game = at(r, 130)
    assert (game["status"], game["live"]["score"], game["live"]["period"], game["live"]["clock"], game["live"]["over"]) == ("live", [70, 66], "Final pending", None, True)


@pytest.mark.parametrize("trouble", ["fail", "hang"])
def test_a_feed_that_fails_does_not_stop_the_others(tmp_path, trouble):
    bad = "https://sidearmstats.com/hope/wbball/game.json"
    broken = dict(GAME, id="2026-02-28-alma-at-hope", home="Hope", away="Alma", feed={"type": "sidearm", "url": bad})
    r = play(tmp_path, {FEED: NIGHT, bad: [[0, trouble]]}, [broken, GAME], until=30)
    assert at(r, 12, 1)["live"]["score"] == [9, 8] and "live" not in at(r, 30, 0)
    # The failed read ends, and the game gets another one. It never has two reads at once: a read has 10 seconds.
    reads = [m for m, u in r["requests"] if u.startswith(bad)]
    assert len(reads) >= 3 and min(b - a for a, b in zip(reads, reads[1:])) >= 10 / 60


def test_two_games_of_one_team_on_one_day(tmp_path):
    # One feed address shows the first game, and then the second. Only the second game has the second score.
    late = dict(GAME, id="2026-02-28-hunter-at-nyu", away="Hunter", tip="2026-02-28T23:00:00Z")
    second = feed(5, 7, 1, 300, VisitingTeam="Hunter")
    r = play(tmp_path, {FEED: NIGHT + [[180, second]]}, [GAME, late], until=190)
    assert at(r, 75, 0)["live"]["score"] == [44, 41] and "live" not in at(r, 75, 1)
    assert at(r, 190, 0)["final"] == [66, 71] and at(r, 190, 1)["live"]["score"] == [5, 7] and at(r, 190, 1)["final"] is None


@pytest.mark.parametrize("status, period, clock, chance", [("04:55 Q3", "3rd quarter", "4:55", 0.8588), ("00:00 Q2", "Halftime", None, 0.8764), ("Halftime", "Halftime", None, None)])
def test_a_presto_game_gets_the_saved_score_and_no_request(tmp_path, status, period, clock, chance):
    presto = dict(GAME, feed=None, link="https://nyu.example/sports/wbkb/2025-26/boxscores/20260228_x1y2.xml")
    # docs/live/ has no game with a Presto feed, so this game has no score until the slate has its final.
    direct = dict(GAME, id="2026-02-28-hunter-at-juniata", feed={"type": "presto", "url": "https://data.prestolivestats.com/x.xml"})
    snap = {"home": 30, "away": 28, "status": status, "at": "2026-02-28T21:10:00+00:00"}
    r = play(tmp_path, {}, [presto, direct], {"date": DAY, "games": {GAME["id"]: {"snapshot": snap}}, "finals": []}, start=71, until=90)
    live = at(r, 90)["live"]
    assert (live["score"], live["period"], live["clock"], live["updated"]) == ([30, 28], period, clock, "2026-02-28T21:10:00.000Z")
    assert r["requests"] == [] and at(r, 90, 1)["status"] == "scheduled"
    # A status with no clock gives no chance. The one from before the game is wrong next to a score.
    assert live["homeChance"] == (chance and pytest.approx(chance, abs=0.001))


def test_the_chrome_score_shows_until_the_feed_starts(tmp_path):
    # WashU vs Redlands, 2026-12-29: the feed had not started 6 minutes after tipoff, and Chrome had the score.
    game = dict(GAME, link="https://www.statbroadcast.com/events/central.php?tid=886")
    waiting = feed(0, 0, 1, 600)
    waiting["Game"]["HasStarted"] = False
    snap = {"home": 9, "away": 8, "status": "05:39 Q1", "at": (TIP + timedelta(minutes=6)).isoformat()}
    night = {"date": DAY, "games": {GAME["id"]: {"snapshot": snap}}, "finals": []}
    r = play(tmp_path, {FEED: [[0, waiting], [25, feed(12, 10, 1, 200)]]}, [game], night, start=6, until=50)
    early, late = at(r, 20), at(r, 50)
    assert (early["status"], early.get("live", {}).get("score")) == ("live", [9, 8])
    assert (late["status"], late["live"]["score"], late["live"]["clock"]) == ("live", [12, 10], "3:20")


def test_forty_requests_a_minute_at_most(tmp_path):
    # 60 games at one time. The page has a budget of 40 reads a minute (BUDGET_PER_MIN).
    games = [dict(GAME, id=f"{DAY}-game{i}", feed={"type": "sidearm", "url": f"https://sidearmstats.com/s{i}/wbball/game.json"}) for i in range(60)]
    r = play(tmp_path, {g["feed"]["url"]: [[0, feed(9, 8, 1, 300)]] for g in games}, games, until=30)
    minutes = [m for m, _ in r["requests"]]
    assert max(sum(1 for m in minutes if start <= m < start + 1) for start in minutes) <= 40
    assert all("live" in g for g in r["files"][-1][1]["games"])


OTHER_COURT = "https://sidearmstats.com/nyu/wbball2/game.json"


def test_a_feed_of_the_other_court_that_starts_after_tipoff_shows_at_the_next_check(tmp_path):
    other = feed(60, 50, 4, 100, HomeTeam="Hope", VisitingTeam="Alma")
    r = play(tmp_path, {FEED: [[-20, other]], OTHER_COURT: [[1, feed(9, 8, 1, 300)]]}, until=20)
    assert at(r, 1.2)["status"] == "scheduled" and at(r, 3)["live"]["score"] == [9, 8]


def test_the_search_of_other_feeds_stays_in_the_limit_of_forty_requests(tmp_path):
    # Every feed is late, so each check also looks at the second court.
    games = [dict(GAME, id=f"{DAY}-game{i}", feed={"type": "sidearm", "url": f"https://sidearmstats.com/s{i}/wbball/game.json"}) for i in range(60)]
    r = play(tmp_path, {g["feed"]["url"]: [[12, feed(9, 8, 1, 300)]] for g in games}, games, until=30)
    minutes = [m for m, _ in r["requests"]]
    assert any("wbball2" in url for _, url in r["requests"])
    assert max(sum(1 for m in minutes if start <= m < start + 1) for start in minutes) <= 40
    assert all("live" in g for g in r["files"][-1][1]["games"])


def test_a_feed_left_open_after_an_earlier_day_gives_no_score_at_tipoff(tmp_path):
    old = feed(70, 48, 4, 3, HomeTeam="NYU", VisitingTeam="Vassar")
    old["Game"]["Date"] = "2/26/2026"
    r = play(tmp_path, {FEED: [[-20, old], [6, feed(9, 8, 1, 300)]]}, until=30)
    assert {str((g.get("live") or {}).get("score")) for _, f in r["files"] for g in f["games"]} == {"None", "[9, 8]"}


def test_an_earlier_game_on_the_feed_does_not_end_a_game_that_chrome_shows(tmp_path):
    link = "https://stats.statbroadcast.com/broadcast/?id=1"
    snap = {"home": 2, "away": 0, "status": "09:20 Q1", "at": (TIP + timedelta(minutes=1)).isoformat()}
    live = json.dumps({"date": DAY, "games": {GAME["id"]: {"snapshot": snap}}, "finals": []})
    earlier = feed(70, 48, 4, 100, HomeTeam="Calvin", VisitingTeam="Olivet")
    r = play(tmp_path, {FEED: [[-20, earlier], [4.5, feed(9, 8, 1, 300)]]}, [dict(GAME, link=link)], until=20,
             events=[[1.5, [[str(tmp_path / "site" / "live" / f"{DAY}.json"), live]]]])
    assert not any((g.get("live") or {}).get("over") for _, f in r["files"] for g in f["games"])
    assert at(r, 4)["live"]["score"] == [2, 0] and at(r, 10)["live"]["score"] == [9, 8]


def test_a_game_that_joins_the_slate_during_the_night_is_live(tmp_path):
    site, url = tmp_path / "site", "https://sidearmstats.com/hope/wbball/game.json"
    late = dict(GAME, id="2026-02-28-alma-at-hope", home="Hope", away="Alma", feed={"type": "sidearm", "url": url})
    side = {"ranks": {"rating": 5, "poll": None, "npi": 9}}
    cards = [{"id": g["id"], "home": side, "away": side, "final": None, "off": None, "statsLabel": None} for g in (GAME, late)]
    files = [[str(site / "slates" / f"{DAY}.json"), json.dumps({"date": DAY, "games": [GAME, late]})],
             [str(site / "card" / f"{DAY}.json"), json.dumps({"date": DAY, "built": "y", "games": cards})]]
    r = play(tmp_path, {FEED: NIGHT, url: [[0, feed(30, 20, 2, 300, HomeTeam="Hope", VisitingTeam="Alma")]]}, until=40, events=[[15, files]])
    assert at(r, 40, 1)["live"]["score"] == [30, 20]


def test_a_fault_of_the_code_stops_the_script_and_a_strange_feed_does_not(tmp_path):
    r = play(tmp_path, {FEED: NIGHT}, until=20, change=("async function readFeed(g,full){", "async function readFeed(g,full){noSuchName;"))
    assert r["exit"] == 1 and "noSuchName is not defined" in r["log"]
    # A feed with no home team gives a TypeError. The other game still gets its score.
    url = "https://sidearmstats.com/hope/wbball/game.json"
    strange = dict(GAME, id="2026-02-28-alma-at-hope", home="Hope", away="Alma", feed={"type": "sidearm", "url": url})
    r = play(tmp_path, {FEED: NIGHT, url: [[0, {"Game": {"HasStarted": True}}]]}, [strange, GAME], until=20)
    assert r["exit"] == 9 and r["log"].count("TypeError") == 1 and at(r, 20, 1)["live"]["score"] == [9, 8]


def test_the_script_ends_with_a_fault_if_the_last_file_cannot_be_written(tmp_path):
    r = play(tmp_path, {FEED: NIGHT}, events=[[110, "lock"]])
    assert r["exit"] == 1 and "permission denied" in r["log"] and r["end"] < 130


def test_a_file_is_written_only_when_a_value_changed(tmp_path):
    r = play(tmp_path, {FEED: [[0, feed(9, 8, 1, 300)]]}, until=40)
    assert len([1 for _, u in r["requests"]]) >= 5
    # The first file has no live score, and the second has the one score of the night.
    assert ["live" in f["games"][0] for _, f in r["files"]] == [False, True]


def test_the_script_ends_when_no_game_can_be_live(tmp_path):
    # A feed that stops during the game: the game has a score, so the last look is at the end of the night, 09:00 UTC.
    r = play(tmp_path, {FEED: [[0, feed(9, 8, 1, 300)], [30, "fail"]]}, until=800)
    assert r["exit"] == 0 and 780 <= r["end"] <= 781
    assert at(r, 800)["live"]["period"] == "Final pending"


def test_a_game_that_never_starts_stops_after_4_hours(tmp_path):
    r = play(tmp_path, {FEED: [[0, "fail"]]})
    assert r["exit"] == 0 and 240 <= r["end"] <= 241
    assert r["requests"] and max(minute for minute, _ in r["requests"]) <= 240


def test_a_game_that_never_starts_stops_while_another_game_goes_on(tmp_path):
    # NYU has a score and no final, so the program runs until the morning. It reads its list again each minute.
    hope = "https://sidearmstats.com/hope/wbball/game.json"
    never = dict(GAME, id="2026-02-28-calvin-at-hope", home="Hope", away="Calvin", feed={"type": "sidearm", "url": hope}, link=None)
    r = play(tmp_path, {FEED: [[0, feed(9, 8, 1, 300)], [30, "fail"]]}, [GAME, never], until=800)
    assert r["exit"] == 0 and 780 <= r["end"] <= 781
    assert 230 <= max(minute for minute, url in r["requests"] if "/hope/" in url) <= 240


def test_a_game_that_starts_late_gets_its_final(tmp_path):
    # Ramapo at Worcester St. (men's), 2026-12-29, started more than 2 hours after its listed time.
    late = [[200, feed(0, 0, 1, 600)], [215, feed(18, 15, 1, 60)], [300, feed(60, 60, 4, 60)], [310, feed(66, 71, 4, 0, True)]]
    r = play(tmp_path, {FEED: late})
    assert (at(r, 230)["status"], at(r, 230)["live"]["score"]) == ("live", [18, 15])
    assert (at(r, 400)["status"], at(r, 400)["final"]) == ("final", [66, 71])
    assert r["exit"] == 0 and r["end"] < 312


def test_a_saved_score_stays_until_the_night_ends(tmp_path):
    # The men's game of 2026-12-29 had only the score of Chrome. Its card lost that score after 2 hours.
    snap = {"home": 39, "away": 36, "status": "00:00 1st half", "at": (TIP + timedelta(minutes=179)).isoformat()}
    game = dict(MEN_GAME, feed=None, link="https://stats.statbroadcast.com/broadcast/?id=680455", snapshot=snap)
    r = play(tmp_path, {}, [game], sport=MEN_NUMBERS, start=180, until=800)
    for minute in (181, 300, 600):
        card = at(r, minute)
        assert (card["status"], card["live"]["score"], card["live"]["period"], card["live"]["over"]) == ("live", [39, 36], "Halftime", False)
        assert card["live"]["updated"] == "2026-02-28T22:59:00.000Z"
    assert (at(r, 800)["live"]["period"], at(r, 800)["live"]["over"]) == ("Final pending", True)
    assert r["exit"] == 0 and 780 <= r["end"] <= 781


def test_a_restart_keeps_a_final_that_the_feed_no_longer_shows(tmp_path):
    play(tmp_path, {FEED: NIGHT})
    r = play(tmp_path, {FEED: [[0, "fail"]]}, start=125)
    assert r["requests"] == [] and r["exit"] == 0
    assert json.loads((tmp_path / "out" / f"{DAY}.json").read_text())["games"][0]["final"] == [66, 71]


@pytest.mark.parametrize("start, runs", [(-25, False), (-15, True), (235, True), (245, False)])
def test_with_if_due_the_script_runs_only_near_a_game(tmp_path, start, runs):
    # The game tips off at minute 0, and no read of it counts after minute 240.
    untimed = dict(GAME, id="2026-02-28-hunter-at-lehman", tip=None, feed=None, link=None)
    r = play(tmp_path, {FEED: [[0, "fail"]]}, [GAME, untimed], start=start, until=start + 2, ifDue=True)
    assert bool(r["files"]) == runs and (r["exit"] == 0) == (not runs)


def test_the_night_changes_at_four_in_the_morning():
    assert live_card.tonight(datetime(2026, 12, 29, 8, 59, tzinfo=timezone.utc)) == "2026-12-28"
    assert live_card.tonight(datetime(2026, 12, 29, 9, 0, tzinfo=timezone.utc)) == "2026-12-29"


def test_a_second_copy_stops_at_once(tmp_path):
    with (tmp_path / "state.lock").open("w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        done = subprocess.run([sys.executable, "live_card.py", "--out", str(tmp_path / "out"), "--source", str(tmp_path), "--state", str(tmp_path / "state.json")],
                              cwd=live_card.ROOT, capture_output=True, text=True, timeout=20)
    assert done.returncode == live_card.TRY_LATER and "runs already" in done.stdout and not list((tmp_path / "out").iterdir())


# A men's game: Adrian at Asbury on 2026-12-21, 58-67. Only the date of the feed is changed, to DAY.
MEN = json.loads((Path(__file__).parent / "fixtures" / "sidearm_full_men_asbury.json").read_text())
MEN_FEED = "https://sidearmstats.com/asbury/mbball/game.json"
MEN_GAME = dict(GAME, id="2026-02-28-adrian-at-asbury", home="Asbury", away="Adrian", home_rank=5, away_rank=402, pregame_wp=0.8, pregame_margin=10.84,
                feed={"type": "sidearm", "url": MEN_FEED}, link=None)
MEN_NUMBERS = {"marginSd": 12.88, "teams": 402, "folder": "mbball"}


def men_feed(plays, clock=None):
    """The feed after the first `plays` scoring plays of the game, or at the end of the game."""
    j = copy.deepcopy(MEN)
    j["Game"]["Date"] = "2/28/2026"
    if plays:
        play_now = [p for p in j["Plays"] if p["Score"]][plays - 1]
        j["Game"].update(IsComplete=False, Period=play_now["Period"], ClockSeconds=play_now["ClockSeconds"] if clock is None else clock)
        for side in ("HomeTeam", "VisitingTeam"):
            j["Game"][side]["Score"] = play_now["Score"][side]
    return j


def test_a_mens_game_has_halves_and_the_numbers_of_its_sport(tmp_path):
    scoring = [p for p in MEN["Plays"] if p["Score"]]
    first_half = sum(1 for p in scoring if p["Period"] == 1)
    night = [[0, men_feed(5)], [40, men_feed(first_half, clock=0)], [70, men_feed(first_half + 10)], [110, men_feed(None)]]
    ranked = dict(MEN_GAME, away_rank=20)
    r = play(tmp_path, {MEN_FEED: night}, [ranked], sport=MEN_NUMBERS)
    early, half, late, last = (at(r, m) for m in (20, 55, 100, 400))
    assert early["live"]["period"] == "1st half" and early["live"]["score"] == [scoring[4]["Score"][s] for s in ("HomeTeam", "VisitingTeam")]
    assert (half["live"]["period"], half["live"]["clock"]) == ("Halftime", None)
    assert late["live"]["period"] == "2nd half" and late["live"]["score"] == [scoring[first_half + 9]["Score"][s] for s in ("HomeTeam", "VisitingTeam")]
    assert (last["status"], last["final"]) == ("final", [67, 58])
    chart = line(r, 100, ranked)
    assert (chart["part"], chart["regulation"], chart["starts"], chart["end"]) == ("half", 2, [0, 1200], 2400)
    # Worked out by hand from the formula of the interest score, with 402 teams and a spread of 12.88.
    assert half["live"]["interest"]["rating"] == pytest.approx(57.444, abs=0.01)
    # The same lead decides less in a men's game: its margins have a wider spread. So the closer game is more interesting.
    (tmp_path / "women").mkdir()
    women = play(tmp_path / "women", {MEN_FEED: night}, [ranked])
    assert half["live"]["interest"]["rating"] > at(women, 55)["live"]["interest"]["rating"]


# Three finished games of ice hockey from 2026-12-12. Only the date of each feed is changed, to DAY.
ICE = json.loads((Path(__file__).parent / "fixtures" / "sidearm_hockey.json").read_text())
ICE_FEED = "https://sidearmstats.com/colby/mhockey/game.json"
ICE_GAME = dict(GAME, id="2026-02-28-tufts-at-colby", home="Colby", away="Tufts", home_rank=5, away_rank=20, pregame_wp=0.7, pregame_margin=1.2586,
                feed={"type": "sidearm", "url": ICE_FEED}, link=None)
ICE_NUMBERS = {"marginSd": 2.4, "teams": 92, "folder": "mhockey", "closeMargin": 1.53, "oneScore": 1}


def ice_feed(name, period=None, clock=0, score=None, done=False):
    """The feed of a game at its end, or in `period` with `clock` in the form of the feed."""
    j = copy.deepcopy(ICE[name])
    j["Game"]["Date"] = "2/28/2026"
    if period:
        j["Plays"] = [p for p in j["Plays"] if p["Period"] <= period]
        j["Game"].update(IsComplete=done, Period=period, ClockSeconds=clock, LastPlays=j["Plays"][-1:])
        j["Game"]["HomeTeam"]["Score"], j["Game"]["VisitingTeam"]["Score"] = score
    return j


def shown(result, minute):
    live = at(result, minute)["live"]
    return live["score"], live["period"], live["clock"]


def test_a_hockey_game_has_three_periods_and_an_overtime(tmp_path):
    night = [[0, ice_feed("overtime", 1, 600, [0, 1])], [35, ice_feed("overtime", 1, 0, [2, 1])], [60, ice_feed("overtime", 2, 0, [3, 2])],
             [75, ice_feed("overtime", 3, 359, [3, 3])], [125, ice_feed("overtime", 4, 280, [3, 3])], [135, ice_feed("overtime", 4, 268, [3, 4])]]
    r = play(tmp_path, {ICE_FEED: night}, [ICE_GAME], sport=ICE_NUMBERS)
    assert shown(r, 20) == ([0, 1], "1st period", "10:00")
    assert shown(r, 48) == ([2, 1], "End of 1st period", None)
    # The middle of the game is no halftime.
    assert shown(r, 74) == ([3, 2], "End of 2nd period", None)
    assert shown(r, 110) == ([3, 3], "3rd period", "5:59") and shown(r, 133) == ([3, 3], "Overtime", "4:40")
    # Nobody closed this feed. A goal in overtime ends the game, so the score is final 4 minutes after the first read of it.
    goal = next(m for m, f in r["files"] if f["games"][0].get("live", {}).get("score") == [3, 4])
    final = next(m for m, f in r["files"] if f["games"][0]["status"] == "final")
    assert goal + 4 <= final <= goal + 6.5 and at(r, 400)["final"] == [3, 4]
    chart = line(r, 400, ICE_GAME)
    assert (chart["part"], chart["regulation"], chart["starts"], chart["end"]) == ("period", 3, [0, 1200, 2400, 3600], 3900)
    # The first goal was 8:21 into the game. The feed counts the seconds of a play up, and the line goes from left to right.
    assert [p[0] for p in chart["points"]][:4] == [0, 501, 1127, 1183]


def test_a_hockey_score_has_the_interest_of_its_sport(tmp_path):
    r = play(tmp_path, {ICE_FEED: [[0, ice_feed("overtime", 3, 359, [3, 3])]]}, [ICE_GAME], sport=ICE_NUMBERS, start=60, until=80)
    # Worked out in Python from the formula of the interest score, with 92 teams and a spread of 2.4 goals.
    assert at(r, 80)["live"]["interest"]["rating"] == pytest.approx(93.556, abs=0.01)


def test_a_shootout_is_live_and_then_a_tied_final(tmp_path):
    game = dict(ICE_GAME, id="2026-02-28-middlebury-at-amherst", home="Amherst", away="Middlebury")
    night = [[100, ice_feed("shootout", 4, 20, [3, 3])], [120, ice_feed("shootout", 5, 1200, [3, 3])], [140, ice_feed("shootout")]]
    r = play(tmp_path, {ICE_FEED: night}, [game], sport=ICE_NUMBERS, start=95)
    assert shown(r, 115) == ([3, 3], "Overtime", "0:20") and shown(r, 135) == ([3, 3], "Shootout", None)
    assert (at(r, 400)["status"], at(r, 400)["final"], at(r, 400)["upset"]) == ("final", [3, 3], False)


def test_a_hockey_feed_from_presto_counts_its_clock_up(tmp_path):
    game = dict(ICE_GAME, id="2026-02-28-nazareth-at-new-england-college", home="New England College", away="Nazareth")
    r = play(tmp_path, {ICE_FEED: [[0, ice_feed("presto", 2, 500, [2, 4])]]}, [game], sport=ICE_NUMBERS, start=30, until=60)
    assert shown(r, 50) == ([2, 4], "2nd period", "11:40")


def test_a_shootout_in_a_feed_from_presto_stays_in_period_four(tmp_path):
    game = dict(ICE_GAME, id="2026-02-28-nazareth-at-new-england-college", home="New England College", away="Nazareth")
    j = ice_feed("presto")
    j["Game"]["IsComplete"] = False
    assert (j["Game"]["Period"], j["Plays"][-1]["Type"]) == (4, "Shootout")
    r = play(tmp_path, {ICE_FEED: [[0, j]]}, [game], sport=ICE_NUMBERS, start=120, until=150)
    assert shown(r, 145) == ([4, 4], "Shootout", None)


def test_a_playoff_overtime_has_20_minutes(tmp_path):
    # No feed of the season has one. The feed is the real overtime game with later clocks.
    def late(period, clock, plays):
        j = ice_feed("overtime", 3, clock, [3, 3])
        j["Plays"] += [{"Period": p, "ClockSeconds": up, "Type": kind, "Narrative": "", "Score": None} for p, up, kind in plays]
        j["Game"].update(Period=period, LastPlays=j["Plays"][-1:])
        return j

    first = [(4, 0, "Period"), (4, 90, "Shot")]
    both = [*first, (4, 700, "Shot"), (4, 1200, "Period"), (5, 0, "Period")]
    r = play(tmp_path, {ICE_FEED: [[0, late(4, 1100, first)], [145, late(5, 1200, both)]]}, [ICE_GAME], sport=ICE_NUMBERS, start=125, until=165)
    assert shown(r, 140) == ([3, 3], "Overtime", "18:20") and shown(r, 164) == ([3, 3], "2nd overtime", "20:00")
    chart = line(r, 164, ICE_GAME)
    assert (chart["starts"], chart["end"], chart["points"][-1][0]) == ([0, 1200, 2400, 3600, 4800], 6000, 4800)


def test_a_tied_hockey_game_at_the_end_of_a_period_is_no_final(tmp_path):
    # A feed that nobody closed after a shootout. The score stays live, because the winner is not in the feed.
    night = [[90, ice_feed("overtime", 3, 0, [3, 3])]]
    r = play(tmp_path, {ICE_FEED: night}, [ICE_GAME], sport=ICE_NUMBERS, start=90, until=150)
    assert shown(r, 150) == ([3, 3], "3rd period", "0:00") and {f["games"][0]["final"] for _, f in r["files"]} == {None}


LOW = dict(GAME, home_rank=390, away_rank=400, home_lev=0, away_lev=0, home_tourn=0, away_tourn=0)


@pytest.mark.parametrize("game, least, most", [(LOW, 5, 8), (dict(GAME, away_rank=9), 1, 3.5)], ids=["low", "high"])
def test_the_interest_of_a_game_sets_the_time_between_its_reads(tmp_path, game, least, most):
    r = play(tmp_path, {FEED: [[0, feed(9, 8, 1, 300)], [131, feed(66, 58, 4, 0, True)]]}, [game])
    reads = [m for m, _ in r["requests"] if 4 < m < 121]
    assert least <= max(b - a for a, b in zip(reads, reads[1:])) <= most and at(r, 160)["status"] == "final"


def test_a_game_with_no_time_has_a_score_minutes_after_it_starts(tmp_path):
    r = play(tmp_path, {FEED: [[4, feed(9, 8, 1, 300)]]}, [dict(LOW, tip=None)], until=30)
    assert "live" not in at(r, 3) and at(r, 10)["live"]["score"] == [9, 8]


def test_a_corrected_time_changes_the_next_read(tmp_path):
    # The slate has a tipoff 90 minutes late, and the right one 8 minutes before the game.
    right = [str(tmp_path / "site" / "slates" / f"{DAY}.json"), json.dumps({"date": DAY, "games": [LOW]})]
    r = play(tmp_path, {FEED: [[0, feed(9, 8, 1, 300)]]}, [dict(LOW, tip="2026-02-28T21:30:00Z")], until=30, events=[[-8, [right]]])
    assert at(r, 8)["live"]["score"] == [9, 8]


def test_with_too_many_games_each_one_waits_the_same_time(tmp_path):
    # 240 games at one time need more than the 40 reads a minute of the budget. The first 80 games are the most interesting.
    games = [dict(GAME, id=f"{DAY}-game{i}", home_rank=2, away_rank=9 if i < 80 else 20,
                  feed={"type": "sidearm", "url": f"https://sidearmstats.com/s{i}/wbball/game.json"}) for i in range(240)]
    r = play(tmp_path, {g["feed"]["url"]: [[0, feed(9, 8, 1, 300)]] for g in games}, games, until=30)
    for game in games:
        reads = [m for m, u in r["requests"] if u.startswith(game["feed"]["url"]) and m > 10]
        assert max(b - a for a, b in zip(reads, reads[1:])) <= 8, game["id"]


def test_a_mens_game_never_gets_the_score_of_the_womens_game(tmp_path):
    # The two teams of a school can play the same opponent on the same day. The men's feed gives no answer here.
    women = "https://sidearmstats.com/asbury/wbball/game.json"
    r = play(tmp_path, {women: [[0, men_feed(5)]]}, [dict(MEN_GAME, home_roster=[], away_roster=[])], until=60, sport=MEN_NUMBERS)
    assert r["requests"] and women not in {u.split("?")[0] for _, u in r["requests"]}
    assert at(r, 60)["status"] == "scheduled"


# ---------- another game's feed, and a final from the clock
SHARED = json.loads((Path(__file__).parent / "fixtures" / "shared_last_names.json").read_text())


def named_feed(number, home, away, period, clock, date):
    """The feed of one game of the real box scores in shared_last_names.json. The crew did not close it."""
    j, g = feed(home, away, period, clock), SHARED["games"][number]
    j["Game"]["Date"], j["Game"]["LastPlays"] = date, [{"Period": period, "ClockSeconds": clock}]
    for side, key, team in (("HomeTeam", "H", g["home"]), ("VisitingTeam", "V", g["away"])):
        j["Game"][side].update(Name=team, Id="")
        j["Stats"][side]["Players"] = []
        j["Stats"][side]["PlayerGroups"]["Players"]["Values"] = [{"Name": n, "Minutes": "20", "Points": "2"} for n in g["players"][key]]
    return j


def test_the_unclosed_feed_of_the_last_game_never_gives_a_score(tmp_path):
    # Gwynedd Mercy vs Arcadia. The feed still shows Arcadia's game with TCNJ, and three last names are on both teams' rosters.
    ours = SHARED["games"][2]
    game = dict(GAME, home=ours["home"], away=ours["away"], home_roster=SHARED["rosters"][ours["home"]], away_roster=SHARED["rosters"][ours["away"]])
    old, new = named_feed(3, 48, 70, 4, 0, "11/7/2026"), named_feed(2, 9, 8, 1, 300, "2/28/2026")
    r = play(tmp_path, {FEED: [[0, old], [70, new]]}, [game], until=90)
    scores = [f["games"][0].get("final") or (f["games"][0].get("live") or {}).get("score") for _, f in r["files"]]
    assert [s for s in scores if s] and {tuple(s) for s in scores if s} == {(9, 8)}


def test_an_old_feed_gives_no_score_when_a_roster_is_missing(tmp_path):
    # The feed shows the host's game of two days before at 0:00, and the crew did not close it. With one roster missing,
    # nothing in the feed says that it is another game. A game cannot end in its first 45 minutes.
    game = dict(GAME, home_roster=[], away_roster=[])
    r = play(tmp_path, {FEED: [[0, late(70, 48, 4, 0)], [20, late(30, 28, 2, 300)], [90, late(60, 61, 4, 0, done=True)]]}, [game])
    assert statuses(r) == [("scheduled", ()), ("live", (30, 28)), ("final", (60, 61))]


def late(home, away, period, clock, play_clock=None, done=False):
    j = feed(home, away, period, clock, done)
    j["Game"]["LastPlays"][0].update(Period=period, ClockSeconds=clock if play_clock is None else play_clock)
    return j


def statuses(result):
    """The status and the score of the game, one time for each change."""
    out = []
    for _, f in result["files"]:
        g = f["games"][0]
        now = (g["status"], tuple(g["final"] or (g.get("live") or {}).get("score") or ()))
        if out[-1:] != [now]:
            out.append(now)
    return out


def test_a_clock_at_zero_while_play_goes_on_is_not_the_end(tmp_path):
    # Goucher at St. Mary's (MD), 2026-12-19: 64-38 at 0:00, and the newest play was at 1:15. The game ended 66-40.
    r = play(tmp_path, {FEED: [[90, late(64, 38, 4, 0, play_clock=75)], [93, late(64, 38, 4, 0, play_clock=50)],
                              [96, late(64, 38, 4, 0, play_clock=20)], [99, late(66, 40, 4, 0, done=True)]]}, start=90)
    assert statuses(r) == [("scheduled", ()), ("live", (64, 38)), ("final", (66, 40))]


def test_a_shot_at_the_end_and_then_overtime_is_no_final(tmp_path):
    # The feed shows a leader at 0:00 for three minutes. Then the crew corrects the shot.
    r = play(tmp_path, {FEED: [[0, late(60, 58, 4, 30)], [90, late(60, 61, 4, 0)], [93, late(61, 61, 4, 0)], [95, late(61, 61, 5, 300)], [110, late(70, 66, 5, 0, done=True)]]})
    assert statuses(r) == [("scheduled", ()), ("live", (60, 58)), ("live", (60, 61)), ("live", (61, 61)), ("final", (70, 66))]


def test_a_final_from_the_clock_needs_the_same_score_four_minutes_later(tmp_path):
    r = play(tmp_path, {FEED: [[0, late(60, 58, 4, 30)], [90, late(60, 61, 4, 0)]]})
    first = next(m for m, u in r["requests"] if m >= 90)
    final = next(m for m, f in r["files"] if f["games"][0]["status"] == "final")
    assert first + 4 <= final <= first + 6.5 and at(r, 400)["final"] == [60, 61]
    # The program looks at the game for 15 minutes more, and then it ends.
    assert r["exit"] == 0 and first + 19 <= r["end"] <= first + 20


def test_an_unclosed_game_is_final_when_its_last_play_was_before_the_end(tmp_path):
    # In 1,561 of 1,827 box scores of 2026-27, the last play is above 0:00.
    r = play(tmp_path, {FEED: [[0, late(60, 58, 4, 30)], [90, late(60, 61, 4, 0, play_clock=3)]]})
    assert statuses(r)[-2:] == [("live", (60, 61)), ("final", (60, 61))]
    assert next(m for m, f in r["files"] if f["games"][0]["status"] == "final") <= 97


def test_a_clock_at_zero_before_the_last_quarter_starts_is_no_final(tmp_path):
    before = late(50, 40, 4, 0)
    before["Game"]["LastPlays"][0]["Period"] = 3
    r = play(tmp_path, {FEED: [[90, before], [97, late(52, 40, 4, 500)], [125, late(60, 58, 4, 0, done=True)]]}, start=90)
    assert statuses(r) == [("scheduled", ()), ("live", (50, 40)), ("live", (52, 40)), ("final", (60, 58))]


def test_is_complete_is_a_final_at_once(tmp_path):
    r = play(tmp_path, {FEED: [[0, late(60, 58, 4, 30)], [90, late(60, 61, 4, 0, done=True)]]})
    first = next(m for m, u in r["requests"] if m >= 90)
    assert next(m for m, f in r["files"] if f["games"][0]["status"] == "final") - first < 0.2 and r["end"] < first + 1


def test_a_game_that_goes_on_after_a_final_from_the_clock_is_live_again(tmp_path):
    night = [[0, late(60, 58, 4, 30)], [90, late(60, 61, 4, 0)], [100, late(61, 61, 5, 280)], [108, late(64, 63, 5, 100)], [119, late(70, 66, 5, 0, done=True)]]
    whole = play(tmp_path, {FEED: night})
    assert statuses(whole) == [("scheduled", ()), ("live", (60, 58)), ("live", (60, 61)), ("final", (60, 61)), ("live", (61, 61)), ("live", (64, 63)), ("final", (70, 66))]
    # The line goes on too.
    minute = next(m for m, f in whole["files"] if f["games"][0].get("live", {}).get("score") == [61, 61])
    assert (line(whole, minute)["score"], line(whole, minute)["complete"]) == ([61, 61], False)
    # The same after a stop and a start of the program before the overtime, and in it.
    for stop in (98, 104):
        again = tmp_path / str(stop)
        again.mkdir()
        play(again, {FEED: night}, until=stop)
        assert statuses(play(again, {FEED: night}, start=stop, ifDue=True))[-2:] == [("live", (64, 63)), ("final", (70, 66))]


def test_an_overtime_final_keeps_its_interest_when_the_feed_moves_on(tmp_path):
    # The feed names two other teams 2 hours after tipoff. An overtime final has more interest than one in regulation.
    r = play(tmp_path, {FEED: [[0, late(60, 60, 5, 30)], [130, late(60, 61, 5, 0)], [141, feed(4, 2, 1, 400, HomeTeam="Pratt", VisitingTeam="Hunter")]]})
    ends = [f["games"][0]["interest"] for _, f in r["files"] if f["games"][0]["status"] == "final"]
    assert ends and all(x == ends[0] for x in ends)


@pytest.mark.parametrize("after", ["fail", feed(4, 2, 1, 400, HomeTeam="Pratt", VisitingTeam="Hunter"), late(4, 2, 1, 400)])
def test_a_final_from_the_clock_stays_when_the_feed_ends_or_shows_the_next_game(tmp_path, after):
    r = play(tmp_path, {FEED: [[0, late(60, 58, 4, 30)], [90, late(60, 61, 4, 0)], [98, after]]})
    assert statuses(r) == [("scheduled", ()), ("live", (60, 58)), ("live", (60, 61)), ("final", (60, 61))]


def test_a_local_slate_gives_its_saved_scores_each_minute(tmp_path):
    # Cairn at Drexel, 2026-12-28: the feed in the slate showed another game, and the score came from Chrome.
    path, stats = tmp_path / "site" / "slates" / f"{DAY}.json", "https://stats.statbroadcast.com/broadcast/?id=680455"
    other = men_feed(5)
    for side, name in (("HomeTeam", "Juniata"), ("VisitingTeam", "Hunter")):
        other["Game"][side].update(Name=name, Id=name[:3].upper())
        for player in other["Game"][side].get("Players") or []:
            player.update(FirstName="Someone", LastName="Else")

    def saved(status, minute, **final):
        snap = {"home": 40, "away": 30, "status": status, "at": (TIP + timedelta(minutes=minute)).isoformat()}
        game = dict(MEN_GAME, feed=None, link=stats, snapshot=snap, **final)
        return [minute, [[str(path), json.dumps({"date": DAY, "games": [game]})]]]

    events = [saved("15:46 1st half", 10), saved("00:00 1st half", 45), saved("01:00 2nd half", 90), saved("00:10 2nd half", 110, final=[80, 71])]
    r = play(tmp_path, {MEN_FEED: [[0, other]]}, [MEN_GAME], sport=MEN_NUMBERS, events=events, until=130)
    early, half, late, last = (at(r, m) for m in (12, 47, 92, 112))
    assert (early["live"]["score"], early["live"]["period"], early["live"]["clock"]) == ([40, 30], "1st half", "15:46")
    assert (half["live"]["period"], half["live"]["clock"]) == ("Halftime", None)
    assert (late["live"]["period"], late["live"]["over"]) == ("2nd half", False)
    # The same lead decides more later in the game.
    assert late["live"]["interest"]["rating"] < early["live"]["interest"]["rating"]
    assert (last["status"], last["final"]) == ("final", [80, 71])
