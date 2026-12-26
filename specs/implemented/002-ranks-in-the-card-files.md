<!-- ste-allow: MAIN, WORK, HASH, BACK, CI, JSON, README, II, III, NPI -->

# 002: Ranks and quarters in the card files

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: another program reads the new fields, so a wrong field name or number shows there and not on the page
Depends on: 029 in d3-bball-npi
Checked against commit: e18c425bd2073f44c08520a224cb91647ef58fb3
Trial: `trial/002-ranks-in-the-card-files` at 19b3ab6981007d3798c229185474473705611926

## Outcome

Each card file has, for each team, its number in three rankings: the Team Rating, the D3hoops.com poll, and the NPI. Each game has an interest score for each ranking. A finished game also has the points of each quarter.

## Scope

- **Included:** the files in `docs/card/`, and one new key in `data/data.json`
- **Excluded:** the page. It keeps its ranks and its interest score
- **Files and components:**

```text
README.md                |  7 +++---
 build_site.py            | 42 +++++++++++++++++++++++++++++------
 fetch_data.py            | 22 +++++++++++++++++++
 tests/test_card_files.py | 57 ++++++++++++++++++++++++++++++++++++++++--------
 tests/test_fetch_data.py | 11 ++++++++++
 5 files changed, 120 insertions(+), 19 deletions(-)
```

## Acceptance

| Scenario or behavior | Check | Result on `origin/main` now | Expected result |
|---|---|---|---|
| The numbers of the poll | `test_the_poll_numbers_continue_with_the_team_rating` in `tests/test_fetch_data.py` | No such function | The teams with votes come first. All other teams come after them by the Team Rating. Each number occurs one time |
| The interest score of each ranking | `test_each_ranking_has_its_interest_score` in `tests/test_card_files.py` | Only `rating` | The score of `poll` is the page's own score of the same game with the poll ranks. The same is true for `npi` |
| A Division II team with the name of a Division III team | `test_a_division_i_or_ii_team_has_no_rank_or_record_and_its_game_has_no_model` | No such number | It has no number |
| The files before the first load of the ranks | `test_the_files_have_no_other_ranks_before_the_first_fetch` | No such field | `poll` and `npi` are `null`. The build does not stop |
| The points of each quarter | `test_the_points_of_each_quarter` | No such field | Each part has its points, with overtime. If the last play does not have the final score, `parts` is `null` |
| The other fields | The block **Compare** of step 1 | | All other fields of all games are equal |

## Risks and limits

- **Existing behavior at risk:** `rating` in `ranks` and in `interest`, which the page also shows. The trial compared all 2,023 games. Without the new fields, each game is equal
- **Not covered, and why:** 81 of 1,990 finished games have no `parts`. The site has no plays for 80 of them. The plays of Southwestern at Centre on December 20, 2026 end at another score than the final
- **Not covered, and why:** no test runs `collect()`. If `teamRanks.json` does not load, the code writes an error and keeps the ranks of the last run
- **Not covered, and why:** two games are against a team outside Division III that has the name of a Division III team. One is LaGrange at Union on October 31, 2026. Their `interest.rating` uses the rank of the Division III team. `main` has this fault now. `rating` stays as it is here
- **Judgment calls:**

| Question | Answer | Source |
|---|---|---|
| Which poll week an earlier day shows | The newest week, for each day. The index then names one week for all files | Claude |
| Teams with no votes | They come after the teams with votes, by the Team Rating | Scott, 2026-12-24: "default all teams that got no votes to Team Rating after the ones that got votes" |
| What the rank changes in the interest score | Only the team quality. The chance to win, `upset`, and `leverage` stay | Contract for 010 in `specs/implemented/002-scores-screen.md` of `d3-statlab-app` |
| The form of `parts` | The same as in 075 of `d3-bball-npi`, so that one reader works for all sports | Claude |

## Data contract

New fields of a game in `docs/card/DATE.json`:

| Field | Type | Can be empty | Real example |
|---|---|---|---|
| `away.ranks.poll`, `away.ranks.npi`, and the same for `home` | A whole number from 1 | `null` for a Division I or II team, and before the first load of the ranks | `3`. Two teams can have the same NPI number. In the poll, each number occurs one time |
| `interest.poll`, `interest.npi` | A number from 0 to 100, not rounded | `null` if no team of the game has a number, or if Node does not run in the build | `61.27` |
| `parts` | `part` is `quarter`, or `half` for a game of two periods. `regulation` is the number of parts without overtime. `scores` has one entry for each part, with the points of the home team and then of the away team | `null` | `{"part":"quarter","regulation":4,"scores":[[18,12],[9,15],[20,11],[14,17]]}` |

New field `poll` of `docs/card/index.json`:

```json
{"name":"D3hoops.com","edition":"Week 4","url":"https://www.d3hoops.com/top25/women/2026-27/week4","ranked":25,"voted":44}
```

`ranked` is the number of teams with a rank in the poll. `voted` is the number of teams with votes. `poll` is `null` before the first load.

`team_rankings()` in `fetch_data.py` writes `rankings` to `data/data.json`. `ranks_of()` and `card_parts()` in `build_site.py` read it and the plays.

## Trial plan

- **Question that the trial answers:** if the plays of the site give the points of each quarter. Also, if the page's own function can score another ranking
- **Base commit and data:** `e18c425bd2073f44c08520a224cb91647ef58fb3`, with its 62 slates
- **Checks that decide it:** the sum of the parts is the final score of each game
- **Decision that changes with the answer:** this repository or another source for the quarters
- **Answer:** yes. All 1,909 games with plays that end at the final score have parts, and each sum is right. The files grow from 1,460,232 to 1,805,838 bytes in total. The build takes 1 second

## Review plan

- **Questions for the reviewer:** find a game whose new ranks, interest scores, or quarters are wrong. Find a change to a field that existed before
- **What the reviewer gets:** this spec and the trial branch
- **A second review is necessary if:** a fix changes a field of the contract

## Validation

| Check | Fault that it finds | Command, with the number of tests | Expected result |
|---|---|---|---|
| The card files | A wrong field, or a changed old field. It covers `build_site.py`, `fetch_data.py`, `test_card_files.py`, and `test_fetch_data.py` | `uv run --no-project --with beautifulsoup4==4.12.3 --with pytest --with pillow python -m pytest tests/test_card_files.py tests/test_fetch_data.py -q` | 198 tests pass |
| The page | A changed score on the page. `build_site.py` has the functions of the page too | The same command with `tests/test_build_site.py tests/test_live_model.py` | 85 tests pass |

`README.md` has the description of the fields.

## Steps

`MAIN` is `~/projects/tonight-d3wbb`. `WORK` is a new folder in the scratchpad.

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of `tonight-d3wbb` | Not needed: routine release | The checks of **Validation** pass | The live check passes | The live check fails |
| One run of `update.yml` | Not needed: it is free and sends no email | The push | The run ends with success | The error is in the changed code |

- [x] 1. Move the trial to the current `main`
  - Action: rename the branch of **Trial** to `spec/002-ranks-in-the-card-files`. In `MAIN`, run `git fetch origin` and `git worktree add WORK spec/002-ranks-in-the-card-files`. In `WORK`, run `git rebase origin/main`. For a conflict, run `git rebase --abort` and set the status to `Blocked`. Then run the block **Compare** in `WORK`
  - Check: **Compare** prints `0 other differences`. The checks of **Validation** pass
- [x] 2. Push, and build the site
  - Action: in `WORK`, run `git fetch origin && git rebase origin/main && git push origin HEAD:main`. If GitHub rejects the push, run the line again. After 3 rejected pushes, set the status to `Blocked`. Write `HASH`, the output of `git rev-parse HEAD`, under **Results**. Then run `gh workflow run update.yml -f mode=full`
  - Check: a run that started after the push ends with success. `gh run list --workflow update.yml -L 5` lists it. A run takes about 1 minute. Then the block **Live check** prints `live check passed`. It tries for 15 minutes

**Compare**

```bash
cat > ../compare002.py <<'PY'
import glob, json, subprocess
import build_site, fetch_data
if not build_site.DATA.get("rankings"):
    build_site.DATA["rankings"] = fetch_data.team_rankings(fetch_data.statlab("teamRanks.json"), fetch_data.statlab("gameLeverages.json")["games"])
build_site.write_card_files()
games = other = parts = 0
for path in sorted(glob.glob("docs/card/2*.json")):
    old = json.loads(subprocess.check_output(["git", "show", f"HEAD:{path}"]))["games"]
    new = json.load(open(path))["games"]
    other += len(old) != len(new)
    for before, game in zip(old, new):
        games += 1
        found = game.pop("parts")
        if found:
            parts += 1
            assert [sum(side) for side in zip(*found["scores"])] == game["final"], game["id"]
        for ranking in ("poll", "npi"):
            game["interest"].pop(ranking)
            game["home"]["ranks"].pop(ranking)
            game["away"]["ranks"].pop(ranking)
        other += before != game
print(games, "games,", parts, "with parts,", other, "other differences")
PY
PYTHONPATH=. uv run --no-project --with beautifulsoup4==4.12.3 python ../compare002.py
git restore docs
```

**Live check**

```bash
python3 - <<'PY'
import json, time, urllib.request
SITE = "https://www.tonightind3wbb.com/card/"
RANKS = "https://thed3statlab.com/data/teamRanks"
def read(name):
    request = urllib.request.Request(f"{name}.json?t={time.time()}", headers={"User-Agent": "spec-check"})
    return json.load(urllib.request.urlopen(request, timeout=30))
for attempt in range(15):
    try:
        source, poll, games = read(RANKS), read(SITE + "index").get("poll"), read(SITE + "2026-12-22")["games"]
        teams = [g[s] for g in games for s in ("home", "away") if g[s]["division"] == 3]
        votes = {t["team"]: t["order"] for t in source["poll"]["teams"]}
        npi = {t["team"]: t["rank"] for t in source["npi"]["teams"]}
        ranks_ok = all(
            t["ranks"]["npi"] == npi[t["name"]]
            and (t["ranks"]["poll"] == votes[t["name"]] if t["name"] in votes else t["ranks"]["poll"] > len(votes))
            for t in teams
        )
        parts = [g for g in games if g["parts"]]
        sums_ok = all([sum(side) for side in zip(*g["parts"]["scores"])] == g["final"] for g in parts)
        if poll and poll["edition"] == source["poll"]["edition"] and teams and parts and ranks_ok and sums_ok:
            print("live check passed")
            break
        print("not yet")
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("request failed:", error)
    time.sleep(60)
else:
    raise SystemExit("live check failed")
PY
```

## Rollback

1. In `MAIN`, run `git fetch origin` and `git worktree add -b rollback-002 BACK origin/main`. `BACK` is a new folder in the scratchpad.
2. In `BACK`, run `git revert --no-edit HASH`. For a conflict, run `git revert --abort` and set the status to `Blocked`. Then run `git push origin HEAD:main`.
3. Run `gh workflow run update.yml -f mode=full`. After the run, the live files have no `parts`.
4. In `MAIN`, run `git worktree remove BACK`, `git fetch origin`, and `git branch -d rollback-002`.

## Cleanup

| What the work starts or creates | How to stop or delete it | How to confirm it is gone |
|---|---|---|
| `WORK` and its branch | `git -C MAIN worktree remove WORK`, then `git -C MAIN fetch origin`, then `git -C MAIN branch -d spec/002-ranks-in-the-card-files` | `git -C MAIN worktree list` |
| `compare002.py` beside `WORK` | Delete it by its path | `ls` finds nothing |

## Blocked on

## Results

- `HASH`: `a60bec87b725179afdf7d2b560bfb74897156486`. The rebase had no conflict. The code is the same as in the trial
- **Compare** printed `2023 games, 1909 with parts, 0 other differences`
- 198 and 85 tests passed
- The run 51901627006 of `update.yml` ended with success. **Live check** printed `live check passed`
