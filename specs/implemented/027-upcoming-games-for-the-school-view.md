<!-- ste-allow: HASH, MAIN, WORK, JSON, KB, II, III -->

# 027: Upcoming games for the School view

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: the work adds a file that another repository reads
Fixes a fault: no
Depends on: nothing
Checked against commit: 4a54080c3c6a2b4620be82d81fa3ce02173da345
Open doubts: none
Trial: none, the saved data answers each question of the format
Reviewed at: no code, the text of this spec, and the changed lines again after the corrections

## Outcome

`docs/card/upcoming.json` has each remaining Women's Basketball game with the home team's chance to win. The School view of the phone app (171 in d3-statlab-app) reads it.

## Scope

- **Included:** the new file and its description in `README.md`
- **Excluded:** the other 15 sports and the upload to the API, which 131 in d3-bball-npi does. The website does not change
- **Files and components:** `fetch_data.py`, `build_site.py`, `README.md`, `tests/test_fetch_data.py`, `tests/test_card_files.py`

## Acceptance

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| The live file has the remaining games | The command of step 2 | `404` | `2026-27`, and two numbers above 0 |
| The page does not change | `cmp` of `docs/index.html` from the old code and from the new code, with the same `data/` | The file has the old code's output | The two files differ only in the time of the build, if at all |

## Risks and limits

- **Existing behavior at risk:** the other card files, and the page. The page reads only named keys of `data.json`, so a new key adds nothing to it
- **Not covered, and why:**
  - A day on which The D3 Stat Lab does not answer. The list of the last good run then stays, as `matchups` does
  - A game in progress stays in the list until its final, with the chance from before the game. The card files have no live state
  - A game against a Division I or II team is in the list only if a card or `extra_games.json` has it. The list omits two games against a Division I team until their day has a card: Howard Payne at Texas State on 2027-01-02, and SUNY New Paltz at Cornell on 2027-01-04. No such game is on the schedule pages after that
  - If the schedule pages move a game to a day outside the days with a card file, `place_games` drops it. The game is then absent until The D3 Stat Lab has the new date. No game has this state now (`notes` is empty)
- **Judgment calls:** none for Scott. Claude chose to omit the chance of a game that the ratings do not include (`modeled` is false). Two such games are in the next 7 days: 2027-01-03 St. Joseph's Long Island at Mt. St. Mary, and 2027-01-06 St. Mary's (MN) at Olivet. Their cards have `homeChance` 0.5, which is a placeholder

## Verified facts

| Fact | Source | How much was checked |
|---|---|---|
| 2,813 games are from 2027-01-01 on, and each one has `pregame_wp`. Their 411 team names are all names of `schools.json` | `gameLeverages.json` and `schools.json` of The D3 Stat Lab | 2,813 of 2,813 games |
| `data/later.json` has 206 games. Two have `modeled` false, none has a `division`, and none has an `off` | `origin/main:data/later.json` | 206 of 206 |
| `data/extra_games.json` has 1 game, and it is before 2027 | The file | 1 of 1 |
| `finals_only` keeps each key of the last `data.json` | `fetch_data.py`, `out = {**previous, ...}` | Read |
| The file is about 250 KB, and 30 KB after gzip. `data/data.json` grows from 312 KB to about 620 KB | The same format with 2,813 games | One file |

## Data contract

`docs/card/upcoming.json` has the format of `{sport}/card/upcoming.json` in spec 131 of d3-bball-npi:

```json
{"season":"2026-27","days":{"2027-01-02":[
  {"away":"Hope","home":"Calvin","homeChance":0.19,"tip":"2027-01-02T20:00:00Z","card":"2027-01-02-hope-at-calvin"}]}}
```

- `season` is the `season` of `index.json`.
- `awayDivision` and `homeDivision` are 1 or 2. The key is absent for a Division III team.
- `homeChance` is from 0 to 1 with 3 decimals. The key is absent for a game with a Division I or II team, and for a game with `modeled` false.
- `neutral` is `true`, or the key is absent.
- `tip` is the time in UTC, or the key is absent.
- `card` is the `id` of the game in `docs/card/DATE.json`. The key is absent for a day with no card file.

No value is `null`. The days are in order. The games of a day are in the order of `tip` (a game with none is last), then `home`, then `away`.

## Implementation notes

- **`fetch_data.py`:** a new function beside `matchups_by_day` makes the rows from the games and today, so that a test needs no network. `collect()` adds `out["upcoming"]` directly after `out["matchups"]`. It has the games from today on, by date, from the same list `games`. Each row has `away`, `home`, `homeChance`, `neutral`, and the two divisions, as in the contract, with no `tip` and no `card`. `today` is defined some lines later, so move that line up. In the branch of a failed fetch, add `out["upcoming"] = previous.get("upcoming", {})`
- **`build_site.py`:** `write_card_files()` writes `upcoming`. The first day is the day of `DATA["fetched_at"]` in New York, so a test needs no clock. For a day with a card file, the rows come from its cards with the status `scheduled` and no `off`. The chance of a game with `modeled` false is omitted. `modeled` is in the slate `g` and not in the card, so make the row in the loop that makes the cards. For each other day, the rows come from `DATA.get("upcoming", {})`. A day with no rows is omitted
- **Order of the two files:** the site publishes all files in one push, so a row never names a card that is missing
- **`README.md`:** in **Card files**, write `five kinds of files` in place of `four kinds of files`. After the paragraph about `matchups.json`, add: "`upcoming.json` has the remaining games of the season, by date, with the home team's chance to win. `card` is the ID of the game's card, and only a game of a day with a card file has it. The School view of the phone app reads the file. `d3-bball-npi` writes the same file for the other sports." Then add the rules of **Data contract** for an absent key

## Validation

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| New test in `tests/test_card_files.py` | A finished, postponed, or past game in the list. A missing game in progress (`IN_PROGRESS` of the fixture), which stays until its final. A chance of 0.5 for a game with no rating. A chance for a game with a Division II team | One test with the fixture `site`, its `fetched_at`, one later day in `upcoming`, and the whole file as a literal | Passes | `write_card_files` |
| New tests in `tests/test_fetch_data.py` | A game of yesterday in the list, or an empty list after a failed fetch | One test of the rows, and one of the branch of a failed fetch | Pass | `collect` |
| All tests | A literal list of the card files in `test_each_slate_has_a_card_file_with_its_games_in_order`, which gets `upcoming.json` | `uv run --with-requirements requirements.txt --with pytest --with beautifulsoup4 --with pillow python -m pytest tests -q` | Pass | The repository. `README.md` asks for all tests after a change of the page script |
| The real data | A missing game | `uv run --with-requirements requirements.txt python fetch_data.py` and the same command with `build_site.py`, in a copy of `WORK` in the scratchpad, about 3 minutes. Then compare the number of rows of each day after the last card file with the number of games in `gameLeverages.json` for that day | Equal for each day | The new file |

Run `fetch_data.py` only in the copy, because it changes the data files. Commit only the five files of **Scope**.

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | The started run passes | The run fails because of this change |

`MAIN` is `~/projects/tonight-d3wbb`. `WORK` is the worktree of the `spec/` branch. `HASH` is the pushed commit.

- [x] 1. Push the code
  - Action:
    1. In `MAIN`, run `git fetch origin`, then `git rev-list --left-right --count main...origin/main`. The first number must be 0. If it is not, set the status to `Blocked`.
    2. In `WORK`, run `git push origin HEAD:main`. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main`, and push again. After 5 rejected pushes, set the status to `Blocked`.
    3. Write the output of `git rev-parse HEAD` in `WORK` under **Results**. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`.
    4. Run `gh workflow run update.yml -f mode=full` in `MAIN`. A run with `mode=finals` does not fetch the schedule, so the new list would stay empty.
  - Check: `gh workflow run` prints the address of the run that it started, and the number at its end is `ID`. `gh run watch ID --exit-status` exits 0. Do not choose a run from `gh run list`, because game-night runs have the same name
- [x] 2. Check the live file
  - Action: `curl -s https://www.tonightind3wbb.com/card/upcoming.json | python3 -c "import json,sys; d=json.load(sys.stdin); g=[r for x in d['days'].values() for r in x]; print(d['season'], len(g), sum('card' not in r for r in g))"`
  - Check: it prints `2026-27`, the number of games, and the number of games with no card. The last number is above 0. Repeat each 5 minutes for 15 minutes before a rollback

## Rollback

In `WORK`, run `git fetch origin`, `git reset --keep origin/main`, `git revert --no-edit HASH`, the check **All tests**, and `git push origin HEAD:main`. Then start the workflow as in step 1. The old file can stay, because no released app reads it.

## Review plan

- **Questions for the reviewer:** the questions of **The review** in `full.md`. Also: can a finished or past game stay in the list after a run with `mode=finals`?
- **What the reviewer gets:** this spec and spec 131 in d3-bball-npi, which has the same contract
- **A second review is necessary if:** a fix changes a rule of the file or a release step

## Results

- Pushed as `1ff192a6169b7156a9038230bfe68ea9b4c18c72`, in one push with 028. The full update, run 53192968984, ended with `success` after 2 min 56 s. It served both specs
- The live command printed `2026-27 2815 2513`
- All tests: 500 passed, 1 skipped
- The real data: 2815 games. On each of the 46 days after the last card file, the number of rows is equal to `gameLeverages.json`. 3 rows have no chance
- `docs/index.html` from the old code and from the new code is byte-identical (331876 bytes)
- The reviewer found no fault of the code. Two notes stay open:
  - No test covers the line of `collect()` that adds `upcoming`. The run on real data and the live check read it
  - A moved game can be on two dates until The D3 Stat Lab has its new date. **Risks and limits** names the related case of a dropped game

## Lessons

None.
