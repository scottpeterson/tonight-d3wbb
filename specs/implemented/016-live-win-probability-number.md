<!-- ste-allow: MAIN, WORK, HASH, UTC, NYU -->

# 016: Live win probability in the card file

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: the phone app reads the file that this program writes
Depends on: nothing
Checked against commit: 644944df9a1e180891c167478aba8e0f3abe9441
Open doubts: none
Reviewed at: 644944df9a1e180891c167478aba8e0f3abe9441
Trial: none, the page already has the number, and the change copies it into the file

## Outcome

The live card file has the current win probability of each game in progress. The phone app can then show the same number as the website.

## Scope

- **Included:** one new field, `homeChance`, in the object `live` of each game. The women's and the men's files come from the same program, so both get it
- **Excluded:** the points of the chart during a game. Spec 017 adds them
- **Excluded:** the website. It shows the number now
- **Files and components:** `live_card.js`, `README.md`, `tests/test_live_card.py`

## Acceptance

The test game is Brandeis at NYU of `tests/test_live_card.py`. NYU is a 14-point favorite, and its chance before the game is 0.9.

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| NYU leads 44-41 with 6:40 left in the 3rd quarter | `live.homeChance` at minute 75 of `NIGHT` | The field does not exist | 0.8933, within 0.0001 |
| Halftime, NYU leads 40-30 | `live.homeChance` at minute 45 of `NIGHT` | The field does not exist | 0.9856, within 0.0001 |
| A game that the ratings do not include (`modeled` is `false`) | The same night with `"modeled": False` in the game | The field does not exist | `null` |
| A saved score whose status has no clock that the program can read | A snapshot 30-28 with the status `Halftime` | The field does not exist | `null`. The number from before the game is wrong next to a score |
| A saved score with a clock, then one without a clock, then one with a clock | Snapshots 20-28 `04:55 Q2` at minute 30, 30-28 `Halftime` at minute 50, and 44-41 `06:40 Q3` at minute 75, from a local slate | The field does not exist | 0.5331 at minute 32, `null` at minute 52, and 0.8933 at minute 77. The chance of an older score never shows next to a new score |

## Risks and limits

- **Existing behavior at risk:** the other fields of `live`, and the time `updated`. The chance depends on the score and the clock only, so it never changes `updated` alone
- **The upload of `d3-bball-npi`:** `merge_card()` in `tools/api_sync.py` copies the whole game, with the new field
- **An installed app:** it ignores a field that it does not know (`ignoreUnknownKeys = true` in `GatewayAnswer.kt`)
- **Not covered, and why:** the formula. The field is the number of the page, and `tests/test_live_model.py` tests `winProb()`
- **A chance of exactly 0 or 1 in a live game:** the formula of the page gives it to a team that leads in overtime, or at 0:00 of the 4th quarter. The app must show `>99%` for a chance of 0.995 or more. It has that rule in `NumberText.kt`
- **A restart at a period break:** the saved score can have the status `Halftime` or `End Q1`. The chance is then `null` until the next read of the feed
- **Judgment calls:** Claude decided two differences from the page. The file has `null` for a saved score with no readable clock, where the page shows an older chance. It also has `null` for a game that the ratings do not include, where the page can show a chance. 2 of the 2,093 games in `docs/slates` are of that kind

## Data contract

| Field | Source file, column, and writer | Type and unit | Can be empty | Conversion | Real example |
|---|---|---|---|---|---|
| `live.homeChance` | `st.wp` of the page's functions, written by `live_card.js` | A number from 0 to 1, not rounded | `null` for a game that the ratings do not include, and for a score with no readable clock | None | `0.8932592256317078` |

The field `homeChance` of the game, outside `live`, keeps the chance from before the game.

## Implementation notes

- `live_card.js`, `liveOf()`: before `v`, add `const homeChance=modeled(g)&&(!st.snap||periodText(st.snap.status).clock!==null)?st.wp:null;`. Add `homeChance` to `v` and to the returned object. `st.snap` is the saved score that the card shows, and a read of the feed sets it to `null`. Do not test `st.progress`: it keeps the clock of an older score.
- `README.md`, the table **Field of `live`**: add this row after `interest`: "`homeChance`", "The home team's win probability at this moment, from 0 to 1. `null` for a game that the ratings do not include, and for a saved score with no readable clock".
- `tests/test_live_card.py`: `test_a_game_from_before_tipoff_to_an_overtime_final` lists the fields of `live`. Add `homeChance` to that set. Add one test for the first three rows of **Acceptance**, with the numbers as literals. In `test_a_presto_game_gets_the_saved_score_and_no_request`, check that a status with no clock gives `null`. For the last row, copy the `events` of `test_a_local_slate_gives_its_saved_scores_each_minute`.

## Validation

`git grep -n -e '"interest"}' -e "liveOf" -- tests` finds one line, the set of fields above.

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| The tests of the live card | The chance of the wrong team, a chance from before the game, or a lost field | `uv run --with pytest --with beautifulsoup4 --with pillow pytest tests/test_live_card.py -q`, 50 tests now | All pass, with 52 or more tests | `live_card.js`, `tests/test_live_card.py` |

## Review plan

- **Questions for the reviewer:** can `live.homeChance` differ from the number on the page's card, other than in the case under **Judgment calls**? Does another reader of the file break?
- **What the reviewer gets:** this spec and `origin/main`
- **A second review is necessary if:** a fix changes the rule for `null`

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The check of **Validation** passes | Step 1 | |
| Stop the women's and the men's live programs on this Mac. The jobs that run every 5 minutes start them again with the new code | Needed directly before the stop. With no answer, do not stop them. Each program ends by itself after the last game of the night, and the next start has the new code | `MAIN` has the new commit | Step 2 | A program does not run again in the time of step 2 |

`WORK` is the worktree of the `spec/` branch, a new folder in the scratchpad. `MAIN` is the main checkout. The programs run the code of `MAIN`.

- [x] 1. Push the code
  - Action: in `WORK`, run `git fetch origin`, `git rebase origin/main`, and `git push origin HEAD:main`. GitHub Actions pushes to this repository every few minutes, so repeat the three commands after a rejected push. After 3 rejected pushes, set the status to `Blocked`. Write the output of `git rev-parse HEAD` under **Results**. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`.
  - Check: `grep -c homeChance live_card.js` in `MAIN` prints 1 or more
- [x] 2. Start the new code
  - Action: a running program keeps its old code, also between two games. In `MAIN`, run `lsof -t logs/live_card_state.lock ../d3-bball-npi/live-card/mbb/state.lock`. It prints the process IDs of both programs, two for each. If it prints nothing, no program runs, and this step is done. Otherwise, ask Scott for approval. Tell them that a notification "The live scores for the app stopped 2 times" can come for each program, because the start script counts the stop as a fault. Also tell them that a final of the men's card can be missing for about one minute, as in the restart for spec 015. After the approval, run the `lsof` command again, and then run `kill` with exactly the IDs that it prints. If you stop only the Python process, the old Node process goes on and blocks the new program.
  - Check: the same `lsof` command prints new IDs. If a game is on, or tips off in 20 minutes or less, that takes 10 minutes at most. Otherwise, a program starts in the 20 minutes before the next tipoff of its sport. Write the time of the stop under **Results**
- [x] 3. Read the first live game after the programs start with the new code
  - Action: run `python3 -c "import json,glob;[print(f[-15:],g['id'],g['live']['score'],g['live']['period'],g['live'].get('homeChance','MISSING')) for f in (sorted(glob.glob('live-card/card/*.json'))[-1],sorted(glob.glob('../d3-bball-npi/live-card/mbb/live/*.json'))[-1]) for g in json.load(open(f))['games'] if g['status']=='live']"` in `MAIN`.
  - Check: no line has `MISSING`, and a team with a large lead late in a game has a chance near 0 or 1. If no game is on, add the line `Final check:` with the time of the next game

## Rollback

`git revert --no-edit HASH`, the check of **Validation**, and the push of step 1. The app then shows no chance on a live card, as now.

## Results

- Step 3, 2026-12-28 7:43 PM ET: 9 games were live, and each one had `homeChance`. UW-Eau Claire trailed 53-65 with 3:13 left, and its chance was 0.0002. The two games against Division I teams had `null`.

- Scott approved one stop of the two live programs. They stopped on 2026-12-28 at 7:02 PM ET, and started again with the new code at 7:07 PM (men) and 7:09 PM ET (women), with new process IDs.
- Read on 2026-12-28 at 7:09 PM ET: no line has `MISSING`. Pfeiffer at High Point has `None`. Dallas trailed Luther by 7 at halftime with a chance of 0.07.

- Published: `52fac963`, 2026-12-28.
- 57 tests passed. `grep -c homeChance live_card.js` in `MAIN` prints 1 or more.
