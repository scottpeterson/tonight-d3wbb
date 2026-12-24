<!-- ste-allow: NNN, ET, JSON, NPI, ID, KB, AQ, AL, URL, CORS, UTC, TBA, OT, MB, I, II, III, PATH, HASH, README, leverage -->

# 001: Small public files for the game cards

Status: Done
Repository: tonight-d3wbb (public)
Depends on: nothing
Checked against commit: a79ccb2f

## Summary

- **Outcome:** The build also writes small files with only the facts that a game card shows. A program that is not this page can then draw the same cards. It does not read the player data or calculate a score again. `index.html` stays the same.
- **Judgment calls:**
  - The files are in a new folder, `docs/card/`. One slate can be 1.67 MB, so a slate is too large for this use. The slates stay as they are. The largest card file is 102 KB, and 18 KB after compression. Claude's choice
  - The build calculates the interest score, the upset flag, and the leverage total with the page's own JavaScript. Thus each rule stays in one place. Claude's choice
  - The interest score and the leverage total are not rounded. In the 2,023 games, one decimal place gives 94 interest scores that differ from the page. Two decimal places give 26 leverage totals that differ. Claude's choice
  - `ranks` and `interest` are objects with the key `rating`. A later spec can add a key for a different rank without a change to the first key. Claude's choice
  - The files have no score of a game in progress. Such a game has its values from before tipoff. `docs/live/` has the live scores of only the games without a `feed`. For the other games, no small published file has a live score. A later spec can add one. Claude's choice
  - For a Division I or II team, the rank and the record are empty. The page also hides them. Two slates have the rank of a Division III team with the same name. Claude's choice
  - Each slate gets a card file. `index.json` lists only the nights that the page lists. Thus 14 of the 61 card files are not in the list. Claude's choice
  - The commit has only code. The next run of `update.yml` writes `docs/card/`. If the commit had these files, a later `git revert` would stop with a conflict. Claude's choice
  - If a rebase or a revert stops with a conflict, the implementing session does not resolve it. It sets the status to `Blocked`. Claude's choice
  - If no run of `update.yml` succeeds in 10 minutes, the session starts one more run. If that also gives no success, it sets the status to `Blocked` without a rollback. Claude's choice
  - If a run is still active after 10 minutes, the rollback continues. It checks `origin/main` after each push, and repeats if `docs/card/` came back. Claude's choice
- **Actions:** One code commit on the branch `spec/001-card-files`, and one push of it to `main` as a fast-forward. One full run of `update.yml` after the push, and a second one only if no run succeeds in 10 minutes. One commit and one push of this file when its status is `Done`. Then one `git pull --ff-only` in the main checkout. If the live check fails, or `build_site.py` fails in a run, the block **Rollback** pushes to `main`. It pushes a commit that reverts the code and a commit that deletes `docs/card/`, in up to 5 attempts
- **Out of scope:** a change to the page, its ranks, or its interest score. Ranks from the D3hoops.com poll and the NPI, which are for spec 002 of this repository. Live scores and win probability charts

## Current code

| What changes | File and lines that you read | What the code does now, and how you proved it | Commits since the evidence |
|---|---|---|---|
| The files that the build writes | `build_site.py`, `copy_slates()` (line 2187), `write_live()` (line 2172), and `main()` (line 2209) | The build writes `slates/`, `live/`, `plays/`, and `index.html`. A build from this commit wrote no `docs/card/` | none |
| The interest score at build time | `build_site.py`, `INTEREST_PARTS` (line 2131), `js_part()` (line 2135), and `interests()` (line 2156) | `interests()` runs the page's JavaScript in Node. It ignores `final`, so it gives a finished game its score before tipoff. Its only caller, `write_live()`, sends no finished games. If Node takes more than 60 seconds, the build stops with an exception | none |
| The list of nights and the team facts | `build_site.py`, the `boot` object in `sections()` (line 589) | The nights, counts, conferences, field tags, NPI chances, and results are only inside `index.html` | none |

## Validation

Run the tests with this command. It needs `uv` and Node:

```bash
uv run --no-project --with beautifulsoup4==4.12.3 --with pytest --with pillow python -m pytest tests -q
```

The tests of the table are in `tests/test_card_files.py`. **Test file** has the complete file.

### The change does what we intended

| Outcome | Check (exact command or observation) | Result before the change | Expected result after | Wrong implementation this catches |
|---|---|---|---|---|
| Each slate has a card file with the same games | `test_each_slate_has_a_card_file_with_its_games_in_order` | Fails | Passes | A lost game, a different order, or a slate without a file |
| The list of nights and teams is the one of the page | `test_the_index_lists_the_nights_and_teams_of_the_page` | Fails | Passes | A count from the schedule for a night that has a file, or days that are not in order |
| The scores and the flags are the ones of the page | `test_the_scores_and_flags_are_the_ones_on_the_page`. It draws eight games with `card()` in Node. It compares the interest score, the leverage, the upset tag, and the stats label with the file | Fails | Passes | An interest score that ignores `final`, a second formula, a rounded number, or a flag from the chance before the game |
| The files omit player data and live scores | `test_a_game_has_only_the_facts_of_its_card` | Fails | Passes | A copy of the full slate, or the rank of the wrong team. A `label` or `neutral` that never changes. A wrong `homeChance`, or a wrong `tip` for a game with no tipoff time |
| A final from the first 45 minutes does not count | `test_a_final_from_the_first_45_minutes_does_not_count` | Fails | Passes | The `final` of the slate without `canBeFinal()` |
| A team has a logo only if the file exists | `test_a_team_without_a_logo_file_has_no_logo` | Fails | Passes | A file name for each team, or a file name that differs for a team name with punctuation |
| A Division I or II team has no rank or record | `test_a_division_i_or_ii_team_has_no_rank_or_record_and_its_game_has_no_model` | Fails | Passes | The rank of the Division III team with the same name, or division 3 for each away team |
| The files have no unnecessary spaces | `test_the_files_have_no_spaces_and_end_with_a_line_break` | Fails | Passes | Files with indents |
| The build writes the files | `test_the_build_writes_the_card_files` | Fails | Passes | A function that `main()` does not call |
| The site serves the files, with the values from Node | The block **Live check** of step 4 | It prints `HTTP Error 404` | `live check passed` | A folder that the deployment skips, or a build without Node |

### Nothing else changed

| Existing behavior at risk | Check | Expected result |
|---|---|---|
| The rules of the repository | The test command above | 0 failures. Before the change: 278 passed and 1 skipped. After: 292 passed and 1 skipped |
| The interest scores in `docs/live/` | `test_the_live_file_keeps_its_interest_scores`. It has the literal scores of the code before the change | It passes before the change and after it |
| The page and its other files | The script below this table | `other differences: []`. The number of card files is the number of slates plus 2 |
| The time of a build | The two `real` times of the same script | No more than 5 seconds longer. In the trial, a build took 1.3 seconds before the change and 2.3 seconds after it |

The skipped test is `tests/test_card_layout.py`, which needs Playwright. With Playwright, its 320 px case fails on a79ccb2f before any change. The score "101" overlaps the star button. The page stays the same, so do not correct that failure here.

This script builds the site two times from the same data, outside the repository. It ignores the field `at` in `docs/live/`, which is the time of the build. Run it with `bash` in the worktree:

```bash
W=$(mktemp -d)
mkdir "$W/before" "$W/after"
git archive "$(git merge-base origin/main HEAD)" | tar x -C "$W/before"
cp -R "$W/before/." "$W/after" && cp build_site.py "$W/after/"
for v in before after; do (cd "$W/$v" && time uv run --no-project --with beautifulsoup4==4.12.3 python build_site.py); done
python3 - "$W" <<'PY'
import json
import sys
from pathlib import Path

before, after = (Path(sys.argv[1]) / v / "docs" for v in ("before", "after"))
names = {p.relative_to(root).as_posix() for root in (before, after) for p in root.rglob("*") if p.is_file()}


def content(root, name):
    path = root / name
    if not path.exists():
        return None
    if name.startswith("live/"):
        return {k: v for k, v in json.loads(path.read_text()).items() if k != "at"}
    return path.read_bytes()


print("slates:", len(list((after / "slates").glob("*.json"))))
print("card files:", sum(n.startswith("card/") for n in names))
print("other differences:", sorted(n for n in names if not n.startswith("card/") and content(before, n) != content(after, n)))
PY
rm -rf "$W"
test ! -e "$W" && echo "temporary folder deleted"
```

### Checks to keep

The tests above and the tests of **Failures and reruns**, in `tests/test_card_files.py`. It has 12 test functions, which give 14 results. In the trial, each of 35 planted bugs made at least one of these tests fail.

## Files

| Path | Create, change, or delete | What changes |
|---|---|---|
| `build_site.py` | Change | `run_page_js()`, `CARD_PARTS`, `NO_CARD_VALUES`, `card_values()`, `card_side()`, and `write_card_files()` are new. `interests()` calls `run_page_js()`. `main()` calls `write_card_files()` |
| `tests/test_card_files.py` | Create | The tests above |
| `README.md` | Change | One row in **Files**, and the section **Card files** before **Tests** |
| `docs/card/` | Create | `update.yml` writes and commits it. It is not in the code commit |
| `specs/implemented/001-card-files.md` | Create | This file, in the second commit |

No other file changes.

## Verified facts

| Fact | Source | How much was checked |
|---|---|---|
| The page's JavaScript gives an interest score for each game. The card files agree with the page's cards | The trial on 2026-12-24. It drew each game with `card()` and compared the interest score, leverage, upset tag, and stats label | 2,023 of 2,023 games in 61 slates. 5 slates have no games. 1,990 games are finished, 57 have a Division I or II team, 7 are postponed or canceled, and 282 are upsets |
| No value is outside its range in **Data** | The same trial | 2,023 of 2,023 games |
| The card files of all days are 1.30 MB together | The same trial | 61 of 61 files |
| `index.json` is 31 KB, and 5 KB after compression. `results.json` is 55 KB, and 12 KB after compression | The same trial | 104 days, 411 teams, and 1,957 results |
| The number of games in a slate can be different from the count in `index.html` | The same trial | 8 of the 47 listed days that have a slate. The slate keeps a game that the schedule data does not have. On 2026-10-27, these are two games against Division I teams. On 11-07, 11-21, 11-24, 11-28, and 12-04, it is one postponed or canceled game each. On 11-06 it is Regis at Fitchburg St., and on 11-14 it is Whitworth at Caltech. Those two games have no final, and the schedule data does not list them on that date |
| A program on a different site can read the files. The server lets it keep a copy for 10 minutes | `curl -sI` of one slate: `access-control-allow-origin: *` and `cache-control: max-age=600` | 1 file, on 2026-12-24 |
| No slate records overtime | The keys of each game | 2,023 of 2,023 games. The page shows `(OT)` only when the browser read the live feed |
| `docs/live/` has only games without a `feed` | `write_live()`, which skips a game with a `final`, an `off`, or a `feed`. The build writes it only for the slates of today and yesterday | 1,819 of 2,023 games have a `feed` |
| A run of `update.yml` takes 15 to 83 seconds | `gh run list`, from the creation of a run to its last update | 60 runs on 2026-12-23 and 2026-12-24, all successful |
| A deployment takes 44 to 64 seconds | The same command, for `pages-build-deployment` | 6 deployments on 2026-12-24 |
| Each slate has `date`, `built`, and `games` | The same trial | 61 of 61 slates |

## Contracts

### Data

`docs/card/index.json`:

| Field | Source file and column | Type and unit | Can be empty | Conversion | Real example |
|---|---|---|---|---|---|
| `season` | `SEASON_START_YEAR`, which `build_site.py` imports from `fetch_data.py` | Text | No | Start year, hyphen, two digits of the next year | `2026-27` |
| `days[].date` | `dates` of `data/data.json` | Date | No | None. The order is by date | `2026-12-21` |
| `days[].games` | The card file of that day. Without a file, `dates` of `data/data.json` | Number | No | The number of games in the file, with the postponed games | `16` |
| `days[].file` | `data/slates/` | True or false | No | True if the card file exists | `true` |
| `teams.NAME.conference` | `conferences` of `data/data.json` | Text | No | None | `MIAA` |
| `teams.NAME.field` | `field.tags` of `data/data.json` | Text | Yes, for 324 of 411 teams | None | `AQ`, `AL-04`, or `Bubble` |
| `teams.NAME.above54` | `quality` of `data/data.json` | Number from 0 to 1 | Yes | None | `1.0` |

`teams` has only Division III teams. A Division I or II team can have the same name as one of them. Thus a reader uses `teams` only for a team whose `division` is 3.

`docs/card/DATE.json` has `date`, `built`, and `games`. `date` and `built` are copies of the same fields of the slate. Thus a second build writes the same file. Each game has all of these fields. An empty value is `null`.

| Field | Source file and column | Type and unit | Can be empty | Conversion | Real example |
|---|---|---|---|---|---|
| `id` | Slate `id` | Text | No | None | `2026-12-21-depauw-at-bethel` |
| `tip` | Slate `tip` | Time in UTC | Yes, for a time that is not known (5 games) | None | `2026-12-21T17:00:00Z` |
| `neutral` | Slate `neutral` | True or false | No | None | `true` |
| `away.name`, `home.name` | Slate `away`, `home` | Text | No | None | `DePauw` |
| `away.division`, `home.division` | Slate `division` and `d3` | 1, 2, or 3 | No | 3 for the team in `d3`, and for both teams of a game without `division` | `3` |
| `away.logo`, `home.logo` | `docs/logos/` | File name | Yes, for a team without a file, or if Node fails | `logoSlug()` and `.webp` | `depauw.webp` |
| `away.ranks.rating`, `home.ranks.rating` | Slate `away_rank`, `home_rank` | Number | Yes, for a Division I or II team | `null` for a team whose `division` is not 3 | `71` |
| `away.record`, `home.record` | Slate `away_wl`, `home_wl` | Two numbers: wins and losses | Yes | `null` for a team whose `division` is not 3 | `[4, 5]` |
| `final` | `score` of `initState()` when its `final` is true. If Node fails, slate `final` | Two numbers: home and away | Yes | A final from the first 45 minutes after tipoff does not count, as on the page | `[43, 57]` |
| `off` | Slate `off` | Text | Yes | None | `Postponed` |
| `label` | Slate `label` | Text | Yes | None | `Exhibition` |
| `homeChance` | Slate `pregame_wp` | Number from 0 to 1 | Yes, for a game with `division` | None | `0.463` |
| `winnerChance` | `winnerChance()` | Number from 0 to 1 | Yes, for a game that is not finished, a tie, or a game without a model | None. `JSON.stringify()` writes `Infinity` as `null` | `0.5369999999999999` |
| `interest.rating` | `interest` of `initState()` | Number from 0 to 100 | Yes, if Node fails | None. It is 0 for a postponed or canceled game. To match the page, round to the nearest whole number, with a half rounded up | `28.440769029234453` |
| `leverage` | `leverage()` | Number | Yes, for a game with `division`, or if Node fails | None. To match the page, round to one decimal place, with a half rounded up, and omit a leverage of 0 | `15.92` |
| `upset` | `isUpset()` with the state of `initState()` | True or false | No | False before the game ends, or if Node fails | `false` |
| `ripple` | Slate `ripple` | List of team names | No, but the list can have no names | `[]` if the slate has no `ripple` | `["Bethel"]` |
| `heightGap` | Slate `height_gap` | Team and inches | Yes | None | `{"team": "Calvin", "inches": 2.3}` |
| `watch` | Slate `video` | URL | Yes | None. The page shows it only before the final | `https://sunshinestateconference.tv/rollins/` |
| `stats` | Slate `link` | URL | Yes | None | A StatBroadcast address |
| `statsLabel` | `statsLabel()` with the state of `initState()` | Text | Yes, and always for a finished game | None. It does not know about a live score | `stats on StatBroadcast` |

`docs/card/results.json` is the output of `season_results()`. Each entry is one finished game between Division III teams, with the winner before the loser: `["Hamilton", "Rochester"]`. It uses the `final` of the slate without `canBeFinal()`. `BOOT.results` of the page has the same list. Thus in the first 45 minutes after tipoff, `results.json` can have a game that has no `final` in the file of the day.

Order, ties, and rows to omit: the games have the order of the slate. The reader of the file sorts them. No game is omitted. A slate without games gets a file with an empty list.

Format: `json.dumps()` with the separators `,` and `:`, and one line break at the end, as in `docs/slates/`.

### Functions

In `build_site.py`, add this import directly before `from player_names import match_player, name_line`:

```python
from fetch_data import SEASON_START_YEAR
```

Replace the whole function `interests()` with these two functions. The output of `interests()` does not change:

```python
def run_page_js(parts, body, games):
    """Run `body`, the body of a JavaScript function of one game `g`, for each game in Node, with the named parts of
    LIVE_JS. None for every game when Node is missing, fails, or takes more than 60 seconds."""
    if not games or not shutil.which("node"):
        return [None] * len(games)
    js = "\n".join(js_part(n) for n in parts) + """
const games=JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(games.map(g=>{""" + body + "})));"
    try:
        out = subprocess.run(["node", "-e", js], input=json.dumps(games), capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        print("interest: node took more than 60 seconds")
        return [None] * len(games)
    if out.returncode:
        print(f"interest: node failed: {out.stderr.strip()[:300]}")
        return [None] * len(games)
    return json.loads(out.stdout)


def interests(games):
    """Each game's interest, as the page works it out from the slate: the pregame score before a read, the score of
    the last read after. None for every game when Node is missing."""
    return run_page_js(INTEREST_PARTS, """const st={wp:g.pregame_wp,progress:0,final:false,score:null};
  if(g.snapshot)snapState(g,st,g.snapshot);return Math.round(interest(g,st)*10)/10;""", games)
```

Add this code directly before `main()`:

```python
# The functions of LIVE_JS that give a card its state, on top of the ones for the interest score.
CARD_PARTS = INTEREST_PARTS + ["KEY", "FINAL_EARLIEST_MS", "UPSET_MAX_DOG", "tipMs", "todayET", "canBeFinal", "remembered", "liveSeen", "halfSeen", "newerSnap", "initState",
                               "dogChance", "isUpset", "leverage", "winnerChance", "statsLabel", "logoSlug"]
NO_CARD_VALUES = {"interest": None, "leverage": None, "upset": False, "winnerChance": None, "statsLabel": None, "away": None, "home": None}


def card_values(games):
    """What the page's own functions give for each game: finished, or before tipoff. A score read during a game is
    left out: a card file has no live scores. JSON.stringify writes the Infinity of winnerChance() as null."""
    values = run_page_js(CARD_PARTS, """g.snapshot=null;const st=initState(g);
  return {final:st.final?st.score:null,interest:st.interest,leverage:g.division?null:leverage(g),upset:isUpset(g,st),
    winnerChance:winnerChance(g,st),statsLabel:statsLabel(g,st),away:logoSlug(g.away),home:logoSlug(g.home)};""", games)
    return [v or dict(NO_CARD_VALUES, final=g.get("final")) for g, v in zip(games, values)]


def card_side(g, side, slug, logos):
    """One team of a card. A Division I or II team has no season rank or record, even when a Division III team has its name."""
    d3 = not g.get("division") or g[side] == g["d3"]
    return {"name": g[side], "division": 3 if d3 else g["division"], "logo": f"{slug}.webp" if slug in logos else None,
            "ranks": {"rating": g.get(f"{side}_rank") if d3 else None}, "record": g.get(f"{side}_wl") if d3 else None}


def write_card_files():
    """docs/card/: the facts of each game card, without the player data of the slates. One file for each slate, plus
    index.json (the nights and the teams) and results.json (season_results()). README.md describes the fields."""
    dest = OUT.parent / "card"
    dest.mkdir(parents=True, exist_ok=True)
    slates = [json.loads(path.read_text()) for path in sorted(SLATES.glob("*.json"))]
    logos = {p.stem for p in (OUT.parent / "logos").glob("*.webp")}
    values = iter(card_values([g for s in slates for g in s["games"]]))

    def write(name, content):
        (dest / f"{name}.json").write_text(json.dumps(content, separators=(",", ":")) + "\n")

    counts = {}
    for slate in slates:
        games = []
        for g in slate["games"]:
            v = next(values)
            games.append({
                "id": g["id"], "tip": g.get("tip"), "neutral": bool(g.get("neutral")),
                "away": card_side(g, "away", v["away"], logos), "home": card_side(g, "home", v["home"], logos),
                "final": v["final"], "off": g.get("off"), "label": g.get("label"),
                "homeChance": None if g.get("division") else g["pregame_wp"], "winnerChance": v["winnerChance"],
                "interest": {"rating": v["interest"]}, "leverage": v["leverage"], "upset": v["upset"],
                "ripple": g.get("ripple") or [], "heightGap": g.get("height_gap"),
                "watch": g.get("video"), "stats": g.get("link"), "statsLabel": v["statsLabel"]})
        write(slate["date"], {"date": slate["date"], "built": slate["built"], "games": games})
        counts[slate["date"]] = len(games)
    for path in dest.glob("????-??-??.json"):
        if path.stem not in counts:
            path.unlink()
    dates, tags, quality = DATA.get("dates", {}), DATA.get("field", {}).get("tags", {}), DATA.get("quality", {})
    write("index", {"season": f"{SEASON_START_YEAR}-{(SEASON_START_YEAR + 1) % 100:02d}",
                    "days": [{"date": d, "games": counts.get(d, dates[d]), "file": d in counts} for d in sorted(dates)],
                    "teams": {t: {"conference": c, "field": tags.get(t), "above54": quality.get(t)}
                              for t, c in DATA.get("conferences", {}).items()}})
    write("results", season_results())
```

In `main()`, add the line `write_card_files()` directly after `copy_slates()`.

### Test file

The complete `tests/test_card_files.py`:

```python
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

# Rochester at Hamilton, 2026-12-04: a win at a 33.2% chance. The interest score is 54.48. The card shows 54, and a
# score rounded to 54.5 shows as 55.
FINISHED = {"id": "2026-12-04-rochester-at-hamilton", "date": "2026-12-04", "tip": "2026-12-05T00:00:00Z", "neutral": False,
            "home": "Hamilton", "away": "Rochester", "home_rank": 82, "away_rank": 20, "home_lev": 4.99, "away_lev": 18.7,
            "home_tourn": 0.029, "away_tourn": 0.809, "pregame_wp": 0.332, "pregame_margin": -4.8, "final": [73, 65],
            "home_wl": [3, 2], "away_wl": [8, 0], "feed": None, "link": "https://example.com/box", "video": "https://example.com/watch",
            "ripple": ["Rochester"], "height_gap": {"team": "Hamilton", "inches": 2.1}, "label": None, "off": None,
            "home_roster": ["Jane Doe"], "top_lines": [{"team": "Hamilton", "name": "Jane Doe", "class": "SR", "gmsc": 20.0}],
            "sat": [], "newcomer_games": []}
# The two leverage values have the absolute sum 18.549999999999997, which the card shows as 18.5. The sum rounded to 18.55 shows as 18.6.
FUTURE = dict(FINISHED, id="2099-01-02-calvin-at-hope", date="2099-01-02", tip="2099-01-02T00:00:00Z", home="Hope", away="Calvin",
              home_rank=7, away_rank=71, home_lev=18.31, away_lev=-0.24, pregame_wp=0.8, pregame_margin=9.0, final=None,
              home_wl=None, away_wl=[0, 3], link="https://www.statbroadcast.com/events/x", ripple=[], height_gap=None)
OFF = dict(FUTURE, id="2099-01-02-trine-at-alma", home="Alma", away="Trine", off="Postponed")
# UW-Whitewater at WashU, 2026-11-07: a win by the away team, so results.json has two entries in different orders.
AWAY_WIN = dict(FINISHED, id="2026-11-07-uwwhitewater-at-washu", tip="2026-11-07T22:00:00Z", home="WashU", away="UW-Whitewater",
                home_rank=4, away_rank=27, home_lev=0, away_lev=0, home_tourn=0.995, away_tourn=0.732, pregame_wp=0.859,
                pregame_margin=11.9, final=[56, 58], home_wl=[1, 0], away_wl=[1, 0], ripple=[], height_gap=None)
# Division II Union had the rank of the Division III team with the same name in the slate of 2026-10-31. The record here is
# for the test: a slate can also give the other team a record.
OTHER_HOME = dict(FINISHED, id="2026-10-31-lagrange-at-union", home="Union", away="LaGrange", division=2, d3="LaGrange",
                  neutral=True, label="Exhibition", home_rank=150, away_rank=237, final=[70, 60], pregame_wp=0.5,
                  pregame_margin=0.0, home_wl=[2, 1], away_wl=[1, 2])
OTHER_AWAY = dict(OTHER_HOME, id="2026-11-01-union-at-lagrange", home="LaGrange", away="Union", division=1, home_rank=237, away_rank=150)
IN_PROGRESS = dict(FUTURE, id="2099-01-02-olivet-at-adrian", home="Adrian", away="Olivet",
                   snapshot={"home": 50, "away": 49, "status": "02:00 Q4", "at": "2099-01-02T01:30:00+00:00"})
# A game with no tipoff time and no stats link, and a home team with punctuation in its name.
NO_TIME = dict(FUTURE, id="2099-01-02-husson-at-stjosephsme", tip=None, home="St. Joseph's (ME)", away="Husson", link=None)
GAMES = [FINISHED, AWAY_WIN, FUTURE, OFF, OTHER_HOME, OTHER_AWAY, IN_PROGRESS, NO_TIME]
GAME_KEYS = {"id", "tip", "neutral", "away", "home", "final", "off", "label", "homeChance", "winnerChance", "interest", "leverage",
             "upset", "ripple", "heightGap", "watch", "stats", "statsLabel"}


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
    monkeypatch.setattr(b, "OUT", tmp_path / "docs" / "index.html")
    monkeypatch.setattr(b, "DATA", {"dates": {"2027-01-05": 9, "2026-12-04": 4, "2027-01-02": 1},
                                    "conferences": {"Hope": "MIAA", "Hamilton": "NESCAC"},
                                    "field": {"tags": {"Hope": "AQ"}}, "quality": {"Hope": 1.0}})
    return tmp_path / "docs" / "card"


def read(path):
    return json.loads(path.read_text())


def card_games(site):
    """The games of the first slate's card file, by the fixture's order."""
    return read(site / "2026-12-04.json")["games"]


def page_cards(games):
    """card() of the page for each game, as the browser draws it before it reads a live score."""
    js = "\n".join(source(n) for n in dict.fromkeys(CONSTS + FUNCS + ["leverage", "card", "line", "logo", "fieldTag", "wlTag", "rootFor", "fmtTime", "ago"])) + """
const BOOT={},LOGOS=new Set(),stars=new Set(),focusTeam='';
const games=JSON.parse(require('fs').readFileSync(0,'utf8'));
console.log(JSON.stringify(games.map(g=>{g.st=initState(g);return card(g);})));"""
    out = subprocess.run(["node", "-e", js], input=json.dumps(games), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_each_slate_has_a_card_file_with_its_games_in_order(site):
    b.write_card_files()
    assert sorted(p.name for p in site.iterdir()) == ["2026-10-26.json", "2026-12-04.json", "index.json", "results.json"]
    day = read(site / "2026-12-04.json")
    assert (day["date"], day["built"]) == ("2026-12-04", "2026-12-05T02:17:04+00:00")
    assert [g["id"] for g in day["games"]] == [g["id"] for g in GAMES]
    assert read(site / "2026-10-26.json")["games"] == []


def test_the_index_lists_the_nights_and_teams_of_the_page(site):
    b.write_card_files()
    assert read(site / "index.json") == {
        "season": "2026-27",
        # The count comes from the card file. A night with no file has the count of the schedule.
        "days": [{"date": "2026-12-04", "games": 8, "file": True}, {"date": "2027-01-02", "games": 1, "file": False},
                 {"date": "2027-01-05", "games": 9, "file": False}],
        "teams": {"Hope": {"conference": "MIAA", "field": "AQ", "above54": 1.0},
                  "Hamilton": {"conference": "NESCAC", "field": None, "above54": None}}}
    assert read(site / "results.json") == [["Hamilton", "Rochester"], ["UW-Whitewater", "WashU"]]


@needs_node
def test_the_scores_and_flags_are_the_ones_on_the_page(site):
    b.write_card_files()
    games = card_games(site)
    # A score read during a game stays out of the card file, so the page's card has none either.
    cards = page_cards([dict(g, snapshot=None) for g in GAMES])
    for g, card in zip(games, cards):
        assert int(g["interest"]["rating"] + 0.5) == int(re.search(r'class="int">(\d+)<', card)[1]), g["id"]
        assert g["upset"] == ('class="tag upset"' in card), g["id"]
        lev = re.search(r"Lev ([\d.]+)<", card)
        assert (f'{g["leverage"]:.1f}' if g["leverage"] else None) == (lev and lev[1]), g["id"]
        assert (g["statsLabel"] or "") == "".join(re.findall(r'class="tag quiet">(stats on [^<]+|no live stats)<', card)), g["id"]
    assert [g["upset"] for g in games] == [True, True, False, False, False, False, False, False]
    assert [g["winnerChance"] for g in games] == [0.332, pytest.approx(0.141), None, None, None, None, None, None]
    assert [g["statsLabel"] for g in games] == [None, None, "stats on StatBroadcast", None, None, None, "stats on StatBroadcast", "no live stats"]


def test_a_game_has_only_the_facts_of_its_card(site):
    b.write_card_files()
    games = card_games(site)
    for g in games:
        assert set(g) == GAME_KEYS and set(g["interest"]) == {"rating"}
        for side in ("away", "home"):
            assert set(g[side]) == {"name", "division", "logo", "ranks", "record"} and set(g[side]["ranks"]) == {"rating"}
    assert [g["final"] for g in games] == [[73, 65], [56, 58], None, None, [70, 60], [70, 60], None, None]  # 50-49 is a live score
    first = games[0]
    assert [g["tip"] for g in games] == ["2026-12-05T00:00:00Z", "2026-11-07T22:00:00Z", "2099-01-02T00:00:00Z", "2099-01-02T00:00:00Z",
                                         "2026-12-05T00:00:00Z", "2026-12-05T00:00:00Z", "2099-01-02T00:00:00Z", None]
    assert [g["homeChance"] for g in games] == [0.332, 0.859, 0.8, 0.8, None, None, 0.8, 0.8]
    assert (first["ripple"], first["heightGap"]) == (["Rochester"], {"team": "Hamilton", "inches": 2.1})
    assert (first["watch"], first["stats"], games[3]["off"]) == ("https://example.com/watch", "https://example.com/box", "Postponed")
    assert [g["neutral"] for g in games] == [False, False, False, False, True, True, False, False]
    assert [g["label"] for g in games] == [None, None, None, None, "Exhibition", "Exhibition", None, None]
    assert (first["away"]["name"], first["away"]["division"], first["away"]["ranks"], first["away"]["record"]) == ("Rochester", 3, {"rating": 20}, [8, 0])


@needs_node
def test_a_final_from_the_first_45_minutes_does_not_count(site):
    # canBeFinal() on the page: such a score is from the earlier game of the same feed.
    tip = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    early = dict(FINISHED, tip=tip)
    (b.SLATES / "2026-12-04.json").write_text(json.dumps({"date": "2026-12-04", "built": tip, "games": [early]}))
    b.write_card_files()
    g = card_games(site)[0]
    assert (g["final"], g["upset"], g["winnerChance"]) == (None, False, None)


@needs_node
def test_a_team_without_a_logo_file_has_no_logo(site):
    b.write_card_files()
    games = card_games(site)
    assert (games[0]["home"]["logo"], games[0]["away"]["logo"]) == ("hamilton.webp", None)
    assert (games[-1]["home"]["name"], games[-1]["home"]["logo"]) == ("St. Joseph's (ME)", "st-joseph-s-me.webp")


def test_a_division_i_or_ii_team_has_no_rank_or_record_and_its_game_has_no_model(site):
    b.write_card_files()
    at_union, at_lagrange = card_games(site)[4:6]
    lagrange = {"name": "LaGrange", "division": 3, "ranks": {"rating": 237}}
    assert at_union["home"] == {"name": "Union", "division": 2, "logo": None, "ranks": {"rating": None}, "record": None}
    assert at_union["away"] == {**lagrange, "logo": None, "record": [1, 2]}
    assert at_lagrange["away"] == {"name": "Union", "division": 1, "logo": None, "ranks": {"rating": None}, "record": None}
    assert at_lagrange["home"] == {**lagrange, "logo": None, "record": [2, 1]}
    for g in (at_union, at_lagrange):
        assert (g["homeChance"], g["winnerChance"], g["leverage"]) == (None, None, None)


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
    assert (first["interest"], first["upset"], first["leverage"], first["winnerChance"]) == ({"rating": None}, False, None, None)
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
    assert b.interests([dict(FUTURE, snapshot=None), IN_PROGRESS]) == [61.3, 94]
```

`page_cards()` gets each game with `snapshot` as `None`. With the snapshot, the page's card shows the live score, but the card file has the values from before tipoff.

### README text

Add this row directly after the `docs/` row of **Files**:

```markdown
| `docs/card/` | Small files for another program that draws the game cards. The fields are under [Card files](#card-files) |
```

Add this section directly before **Tests**:

```markdown
## Card files

`write_card_files()` in `build_site.py` writes three kinds of files to `docs/card/`, with only the facts that a game card shows. An empty value is `null`.

`YYYY-MM-DD.json` has the `date` of the slate, the time `built` of the slate, and its `games`. Each game has these fields:

| Field | Content |
|-------|---------|
| `id`, `tip`, `neutral` | The game's ID, its tipoff in UTC, and true for a neutral site |
| `away`, `home` | The team's `name`, `division` (1, 2, or 3), and `logo` (a file in `docs/logos/`). `ranks.rating` is its season rank. `record` has its wins and losses. A Division I or II team has no rank or record |
| `final` | The home score and the away score |
| `off`, `label` | Postponed or canceled, and a label such as Exhibition |
| `homeChance`, `winnerChance` | The chance to win before tipoff, from 0 to 1, of the home team and of the winner |
| `interest.rating` | The interest score, from 0 to 100 |
| `leverage`, `upset` | Game Leverage, and true for an upset |
| `ripple`, `heightGap` | The ripple teams, and the taller `team` with the gap in `inches` |
| `watch`, `stats`, `statsLabel` | The video link, the stats link, and the note that the page cannot read the stats |

`index.json` has the `season`, the `days`, and the `teams`. A day has a `date` and a number of `games`. Its `file` is true for a day with a card file. `teams` has only Division III teams. `conference` is the team's conference, and `field` is its place in the projected field. `above54` is its chance to end with an NPI above 54.

`results.json` lists the winner and the loser of each finished game between Division III teams. It uses the `final` of the slate. In the first 45 minutes after tipoff, the page ignores a final, and a card file omits it. Thus the two files can differ during that time.

The page's own functions calculate the interest score, the leverage, and the upset flag in Node. Thus a change to `LIVE_JS` also changes these files. A number that is rounded two times can differ from the one on the card. For that reason, the numbers in these files are not rounded.

A game in progress has the values from before tipoff, and no live score. `docs/live/` has the live scores of only the games without a `feed` in the slate. For a game with a `feed`, the browser reads the score from the feed, and no small published file has it.
```

### Compatibility

The addresses of `slates/`, `live/`, `plays/`, `logos/`, and `index.html` do not change.

`build_site.py` now imports `fetch_data.py`, which needs `beautifulsoup4`. `requirements.txt` already lists it, and `update.yml` installs it before the build.

## Preparation

- [x] Scott confirms that a program can read files from this address. Scott confirmed it on 2026-12-24

## Steps

The main checkout is `~/projects/tonight-d3wbb`. Its local `main` can be hundreds of commits behind `origin/main`, so the work never starts from it. Run each block with `bash`. A block with a wait can take more than 10 minutes, so run it in the background.

- [x] 1. Create the worktree
  - Change: run the block **Worktree** below. From then on, edit only the copy of this file in the worktree. The original stays in the main checkout until step 5. If the status becomes `Blocked`, copy the file over the original
  - Check: `git diff` in the block prints no file name. If it prints one, compare the facts of this file with the new code, as the `/spec` skill says. The test command gives the result from before the change
- [x] 2. Write the tests
  - Files: `tests/test_card_files.py`
  - Change: the text of **Test file**
  - Check: 13 results are failures, and `test_the_live_file_keeps_its_interest_scores` passes. `write_card_files()` does not exist yet
- [x] 3. Write the files in the build
  - Files: `build_site.py`, `README.md`
  - Change: the code and the text of **Contracts**
  - Check: the test command passes. The script of **Validation** prints `other differences: []`. `git status --short` shows the three code files and `specs/`
- [x] 4. Commit, push, and start a full run
  - Change: run the block **Code commit**, and then the block **Push and run**
  - Check: the second block prints the ID of a successful run. Then the block **Live check** prints `live check passed`
- [x] 5. Record the results
  - Change: write **Results** and **Lessons**, and set the status to `Done`. Then run the block **Record**
  - Check: `git ls-tree` in the block prints `specs/implemented/001-card-files.md`, and does not print `specs/unimplemented/001-card-files.md`. In the main checkout, the file is in `specs/implemented/` only

**Worktree**

```bash
set -e
cd ~/projects/tonight-d3wbb
git fetch origin
git worktree add --no-track -b spec/001-card-files ~/projects/tonight-d3wbb-spec-001 origin/main
mkdir -p ~/projects/tonight-d3wbb-spec-001/specs/unimplemented
cp specs/unimplemented/001-card-files.md ~/projects/tonight-d3wbb-spec-001/specs/unimplemented/
git diff --name-only a79ccb2f origin/main -- ':!data' ':!docs'
```

**Code commit**

Replace `SESSION_URL` with the address that the attribution rule of the session gives. If the session has no such rule, delete that line.

```bash
set -e
cd ~/projects/tonight-d3wbb-spec-001
git add build_site.py README.md tests/test_card_files.py
git commit -F - <<'MSG'
Write small files for the game cards

The build writes docs/card/ with only the facts that a game card shows.
The page's own functions calculate the scores and the flags.

Spec: 001-card-files
Claude-Session: SESSION_URL
MSG
git fetch origin
git diff --name-only "$(git merge-base HEAD origin/main)" origin/main -- ':!data' ':!docs'
git rebase origin/main
```

- If `git diff` prints no file name, only data changed. Continue.
- If it prints a file name, the rebase brought a code change. Compare the facts of this file with it. Then run the test command and the script of **Validation** again. If both pass, continue. If one fails, set the status to `Blocked`.
- If the rebase stops with a conflict, run `git rebase --abort`. Do not resolve the conflict. Set the status to `Blocked`, and write the names of the files under **Blocked on**.

**Push and run**

```bash
cd ~/projects/tonight-d3wbb-spec-001
git push origin HEAD:main || exit 1
PUSHED=$(date -u +%Y-%m-%dT%H:%M:%SZ)
gh workflow run update.yml -f mode=full
END=$(($(date +%s) + 600))
RUN=""
while [ -z "$RUN" ] && [ "$(date +%s)" -lt "$END" ]; do
  sleep 15
  RUN=$(gh run list --workflow update.yml -L 30 --json databaseId,conclusion,createdAt \
    --jq "[.[] | select(.createdAt >= \"$PUSHED\" and .conclusion == \"success\")] | last | .databaseId // empty")
done
echo "successful run: ${RUN:-none}"
gh run list --workflow update.yml -L 5
```

Accept any successful run that started after the push. Each run builds from the newest `main`. A finals run also builds the site. GitHub can cancel the full run while it waits, when a newer run replaces it. The limit of 10 minutes is seven times the longest of the 60 measured runs.

- If the push is refused because `main` moved, run the last three commands of **Code commit** again. Follow the same rules, and then run this block again.
- If the block prints a run ID, do **Live check**.
- If it prints `none` and a listed run has the conclusion `failure`, read `gh run view ID --log-failed`. If the error is in `build_site.py`, do **Rollback** and set the status to `Blocked`.
- For each other `none`, run this block one more time. If a run or the Mac pushed in the meantime, the push is refused. Then follow the rule for a refused push above. A refused push does not count as a second `none`. If the block prints `none` again, set the status to `Blocked`. Do not do **Rollback** in this case. The site still has its earlier files.

**Live check**

It tries 15 times, with one minute between two tries. In a build without Node, the interest score and the logo are empty, so this check fails for it.

```bash
python3 - <<'PY'
import json
import sys
import time
import urllib.request


def read(name):
    url = f"https://www.tonightind3wbb.com/card/{name}.json?t={int(time.time())}"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "curl/8"}), timeout=20) as page:
        return json.load(page)


def check():
    index = read("index")
    assert index["season"] == "2026-27" and index["days"] and index["teams"], "index.json"
    game = {g["id"]: g for g in read("2026-12-21")["games"]}["2026-12-21-depauw-at-bethel"]
    assert abs(game["interest"]["rating"] - 28.44) < 0.01, game["interest"]
    assert game["away"]["logo"] == "depauw.webp", game["away"]


for attempt in range(15):
    try:
        check()
        print("live check passed")
        break
    except Exception as error:
        print(repr(error), flush=True)
        time.sleep(60)
else:
    sys.exit("live check failed")
PY
```

If it prints `live check failed`, do **Rollback** and set the status to `Blocked`.

**Record**

```bash
set -e
cd ~/projects/tonight-d3wbb-spec-001
mkdir -p specs/implemented
mv specs/unimplemented/001-card-files.md specs/implemented/
git add specs/implemented/001-card-files.md
git commit -F - <<'MSG'
Record the results of spec 001

Spec: 001-card-files
Claude-Session: SESSION_URL
MSG
git fetch origin
git rebase origin/main
git push origin HEAD:main
git fetch origin
git ls-tree -r --name-only origin/main specs/
git cat-file -e origin/main:specs/implemented/001-card-files.md
rm ~/projects/tonight-d3wbb/specs/unimplemented/001-card-files.md
git -C ~/projects/tonight-d3wbb pull --ff-only origin main
```

The block deletes the original only after `origin/main` has the file. The pull then brings the new copy, so the main checkout never has both. If the push is refused because `main` moved, run the block again from the first `git fetch origin`. If the pull fails, do not force it. Report the error.

## Failures and reruns

| Condition | What the software does | How it is tested |
|---|---|---|
| Node is missing, returns an error, or takes more than 60 seconds | It prints the reason, except when Node is missing. It writes the files with `interest` as `{"rating": null}`, and `upset` as false. `leverage`, `winnerChance`, `statsLabel`, and the logos are `null`. `final` comes from the slate. The build continues | `test_the_build_writes_the_files_when_node_fails`, with the cases `missing`, `error`, and `slow` |
| It runs twice | The second run writes the same files, except when the data changed | `test_a_second_build_writes_the_same_files_and_deletes_a_day_without_a_slate` compares two runs |
| A slate disappears | The build deletes the card file of that day. It keeps `index.json` and `results.json` | The same test, with an extra file in `docs/card/` |

## Cleanup

| What the work starts or creates | How to stop or delete it | How to confirm it is gone |
|---|---|---|
| The worktree and the branch | After step 5, run `git -C ~/projects/tonight-d3wbb worktree remove ~/projects/tonight-d3wbb-spec-001`, and then `git -C ~/projects/tonight-d3wbb branch -d spec/001-card-files` | `git -C ~/projects/tonight-d3wbb worktree list` and `git -C ~/projects/tonight-d3wbb branch --list 'spec/*'` do not show them |
| The temporary folder of the comparison | The script deletes it | The script prints `temporary folder deleted` |
| The worktree of a rollback | The last line of the rollback block deletes it. After a conflict, the two commands in **Rollback** delete it | `git -C ~/projects/tonight-d3wbb worktree list` does not show it |

## Rollback

In the line `HASH=CODE_COMMIT`, replace `CODE_COMMIT` with the code commit of step 4. The block keeps the commit of this file. Replace `SESSION_URL` as in **Code commit**. Run the block with `bash`, in the background:

```bash
set -e
HASH=CODE_COMMIT
UNDO=~/projects/tonight-d3wbb-undo-001
idle() {
  local end=$(($(date +%s) + 600))
  while [ "$(gh run list --workflow update.yml -L 20 --json status --jq '[.[] | select(.status != "completed")] | length')" != 0 ]; do
    [ "$(date +%s)" -lt "$end" ] || { echo "a run is still active after 10 minutes"; return 0; }
    sleep 15
  done
}
cd ~/projects/tonight-d3wbb
git fetch origin
git worktree add --detach "$UNDO" origin/main
cd "$UNDO"
for attempt in 1 2 3 4 5; do
  idle
  git fetch origin
  git checkout -q --detach origin/main
  if grep -q write_card_files build_site.py; then git revert --no-edit "$HASH"; fi
  git rm -rq --ignore-unmatch docs/card
  git diff --cached --quiet || git commit -F - <<'MSG'
Delete the card files

Spec: 001-card-files
Claude-Session: SESSION_URL
MSG
  git push origin HEAD:main || continue
  idle
  git fetch origin
  if [ -z "$(git ls-tree origin/main docs/card)" ]; then echo "rollback done"; break; fi
done
git ls-tree origin/main docs/card
cd ~/projects/tonight-d3wbb
git worktree remove "$UNDO"
```

The rollback is complete when the block prints `rollback done`. A run that started before the push can write `docs/card/` again. For that reason, the block waits for each run, checks `origin/main`, and repeats. Each attempt starts again from `origin/main`, so a refused push causes no conflict.

If `git revert` stops with a conflict, do not resolve it. Write the names of the files under **Blocked on**, and set the status to `Blocked`. Then run these commands, without `--force`:

```bash
git -C ~/projects/tonight-d3wbb-undo-001 revert --abort
git -C ~/projects/tonight-d3wbb worktree remove ~/projects/tonight-d3wbb-undo-001
```

If the rollback block does not print `rollback done`, report that.

In the trial, this block ran in a sample repository with a replacement for `gh`. Three cases passed: a run that wrote `docs/card/` again after the first push, a refused first push, and no `docs/card/` on `main`. Each time, the code files had their earlier content and this file stayed. In a fourth case, the revert stopped with a conflict, and the two commands above deleted the worktree.

## Results

- Commit `d00fdaf1`, pushed to `main` on 2026-12-24. No code file changed after the commit in **Checked against commit**
- Tests: 278 passed and 1 skipped before the change, 292 passed and 1 skipped after it. Before the change, 13 of the new results were failures, and `test_the_live_file_keeps_its_interest_scores` passed
- The two builds: 61 slates, 63 card files, and `other differences: []`. A build took 3.0 seconds before the change and 4.8 seconds after it
- Run 51615746182 of `update.yml` was successful. **Live check** printed `live check passed`. Before the change, `card/index.json` gave the error 404

## Lessons

- The test command takes 72 seconds, almost all of it in one half of the test files. The implementation ran the two halves at the same time
