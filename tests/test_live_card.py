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
const minute=()=>(clock-Real.parse(S.tip))/60000,requests=[],files=[];
const FS=require('fs'),rename=FS.renameSync;
FS.renameSync=(a,b)=>{if(b.endsWith(S.day+'.json'))files.push([minute(),JSON.parse(FS.readFileSync(a,'utf8'))]);rename(a,b);};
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
process.on('exit',()=>FS.writeFileSync(S.result,JSON.stringify({requests,files,end:minute()})));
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


def play(tmp_path, feeds, games=(GAME,), live=None, start=-10, until=400, events=(), change=None, **more):
    """One run of the script. `start` and `until` are in minutes after tipoff. An event is a minute and the files that
    change then, or `lock`: nobody can write to the output folder. `change` replaces text of the script."""
    site, out = tmp_path / "site", tmp_path / "out"
    for folder in ("slates", "card", "live"):
        (site / folder).mkdir(parents=True, exist_ok=True)
    out.mkdir(exist_ok=True)
    (site / "slates" / f"{DAY}.json").write_text(json.dumps({"date": DAY, "games": list(games)}))
    cards = [{"id": g["id"], "home": {"ranks": {"rating": g["home_rank"], "poll": 1, "npi": 3}}, "away": {"ranks": {"rating": g["away_rank"], "poll": None, "npi": 80}},
              "final": g["final"], "off": g.get("off"), "upset": False, "winnerChance": None, "stats": g["link"], "statsLabel": None} for g in games]
    (site / "card" / f"{DAY}.json").write_text(json.dumps({"date": DAY, "built": "x", "games": cards}))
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
    before, first, half, extra, last = (at(r, m) for m in (3, 12, 45, 114, 400))
    assert before["status"] == "scheduled"
    assert {k: first["live"][k] for k in ("score", "period", "clock")} == {"score": [9, 8], "period": "1st quarter", "clock": "5:00"}
    assert TIP + timedelta(minutes=5) < datetime.fromisoformat(first["live"]["updated"]) <= TIP + timedelta(minutes=12)
    assert (half["live"]["score"], half["live"]["period"], half["live"]["clock"]) == ([40, 30], "Halftime", None)
    assert (extra["live"]["score"], extra["live"]["period"], extra["live"]["clock"]) == ([64, 66], "Overtime", "2:30")
    assert {f["games"][0]["live"]["over"] for _, f in r["files"] if "live" in f["games"][0]} == {False}
    # Brandeis had a 10% chance, so its win is an upset.
    assert last["status"] == "final" and last["final"] == [66, 71] and last["upset"] is True and last["winnerChance"] == pytest.approx(0.1)
    for game in (f["games"][0] for _, f in r["files"]):
        assert (game["status"] == "live") == ("live" in game) and (game["status"] == "final") == (game["final"] is not None)
        assert "live" not in game or set(game["live"]) == {"score", "period", "clock", "over", "updated", "interest"}
    # The script ends at the final, long before the night does.
    assert r["exit"] == 0 and r["end"] < 130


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


@pytest.mark.parametrize("status, period, clock", [("04:55 Q3", "3rd quarter", "4:55"), ("00:00 Q2", "Halftime", None)])
def test_a_presto_game_gets_the_saved_score_and_no_request(tmp_path, status, period, clock):
    presto = dict(GAME, feed=None, link="https://nyu.example/sports/wbkb/2025-26/boxscores/20260228_x1y2.xml")
    # docs/live/ has no game with a feed, so this game has no score until the slate has its final.
    direct = dict(GAME, id="2026-02-28-hunter-at-juniata", feed={"type": "presto", "url": "https://data.prestolivestats.com/x.xml"})
    snap = {"home": 30, "away": 28, "status": status, "at": "2026-02-28T21:10:00+00:00"}
    r = play(tmp_path, {}, [presto, direct], {"date": DAY, "games": {GAME["id"]: {"snapshot": snap}}, "finals": []}, start=71, until=90)
    live = at(r, 90)["live"]
    assert (live["score"], live["period"], live["clock"], live["updated"]) == ([30, 28], period, clock, "2026-02-28T21:10:00.000Z")
    assert r["requests"] == [] and at(r, 90, 1)["status"] == "scheduled"


def test_forty_requests_a_minute_at_most(tmp_path):
    # 60 games at one time. The page has a budget of 40 reads a minute (BUDGET_PER_MIN).
    games = [dict(GAME, id=f"{DAY}-game{i}", feed={"type": "sidearm", "url": f"https://sidearmstats.com/s{i}/wbball/game.json"}) for i in range(60)]
    r = play(tmp_path, {g["feed"]["url"]: [[0, feed(9, 8, 1, 300)]] for g in games}, games, until=30)
    minutes = [m for m, _ in r["requests"]]
    assert max(sum(1 for m in minutes if start <= m < start + 1) for start in minutes) <= 40
    assert all("live" in g for g in r["files"][-1][1]["games"])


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
    # A feed that stops during the game: the last look is 4 hours after tipoff, and an old score is not live.
    r = play(tmp_path, {FEED: [[0, feed(9, 8, 1, 300)], [30, "fail"]]})
    assert r["exit"] == 0 and 240 <= r["end"] <= 241
    assert at(r, 400)["live"]["period"] == "Final pending"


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
    # Worked out by hand from the formula of the interest score, with 402 teams and a spread of 12.88. With 410 teams it is 56.90.
    assert half["live"]["interest"]["rating"] == pytest.approx(56.837, abs=0.01)
    # The same lead decides less in a men's game: its margins have a wider spread. So the closer game is more interesting.
    (tmp_path / "women").mkdir()
    women = play(tmp_path / "women", {MEN_FEED: night}, [ranked])
    assert half["live"]["interest"]["rating"] > at(women, 55)["live"]["interest"]["rating"]


LOW = dict(GAME, home_rank=390, away_rank=400, home_lev=0, away_lev=0, home_tourn=0, away_tourn=0)


def test_a_game_of_low_interest_is_read_each_two_minutes_until_its_final(tmp_path):
    # Ranks 390 and 400: the page's rule waits more than an hour. The final comes after the expected end of 2 hours, where
    # the page reads every 15 minutes.
    r = play(tmp_path, {FEED: [[0, feed(9, 8, 1, 300)], [131, feed(66, 58, 4, 0, True)]]}, [LOW])
    reads = [m for m, _ in r["requests"] if m > 6]
    assert max(b - a for a, b in zip(reads, reads[1:])) <= 2.2 and at(r, 134)["status"] == "final"


def test_a_game_with_no_time_has_a_score_minutes_after_it_starts(tmp_path):
    r = play(tmp_path, {FEED: [[4, feed(9, 8, 1, 300)]]}, [dict(LOW, tip=None)], until=30)
    assert "live" not in at(r, 3) and at(r, 10)["live"]["score"] == [9, 8]


def test_a_corrected_time_changes_the_next_read(tmp_path):
    # The slate has a tipoff 90 minutes late, and the right one 8 minutes before the game.
    right = [str(tmp_path / "site" / "slates" / f"{DAY}.json"), json.dumps({"date": DAY, "games": [LOW]})]
    r = play(tmp_path, {FEED: [[0, feed(9, 8, 1, 300)]]}, [dict(LOW, tip="2026-02-28T21:30:00Z")], until=30, events=[[-8, [right]]])
    assert at(r, 8)["live"]["score"] == [9, 8]


def test_with_too_many_games_each_one_waits_the_same_time(tmp_path):
    # 100 games at one time need 50 reads a minute, and the budget is 40. The first 40 games are the most interesting.
    games = [dict(GAME, id=f"{DAY}-game{i}", home_rank=2 if i < 40 else 390, away_rank=9 if i < 40 else 400,
                  feed={"type": "sidearm", "url": f"https://sidearmstats.com/s{i}/wbball/game.json"}) for i in range(100)]
    r = play(tmp_path, {g["feed"]["url"]: [[0, feed(9, 8, 1, 300)]] for g in games}, games, until=30)
    for game in games:
        reads = [m for m, u in r["requests"] if u.startswith(game["feed"]["url"]) and m > 10]
        assert max(b - a for a, b in zip(reads, reads[1:])) <= 4, game["id"]


def test_a_mens_game_never_gets_the_score_of_the_womens_game(tmp_path):
    # The two teams of a school can play the same opponent on the same day. The men's feed gives no answer here.
    women = "https://sidearmstats.com/asbury/wbball/game.json"
    r = play(tmp_path, {women: [[0, men_feed(5)]]}, [dict(MEN_GAME, home_roster=[], away_roster=[])], until=60, sport=MEN_NUMBERS)
    assert r["requests"] and women not in {u.split("?")[0] for _, u in r["requests"]}
    assert at(r, 60)["status"] == "scheduled"
