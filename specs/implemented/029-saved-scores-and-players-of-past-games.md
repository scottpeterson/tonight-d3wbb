<!-- ste-allow: SUNY, MAIN, WORK, HASH, UTC, NJ -->

# 029: Saved scores and players of past games

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: the work changes saved data of past nights
Fixes a fault: yes
Caused by: no spec
Depends on: nothing
Checked against commit: 19eb5ac6e3ab86f11ce8c4faeaa4d1eda0805e71
Trial: `trial/029-saved-scores-and-players-of-past-games` at 16a17681ceb2293845db71ed8f77ef85ae026d54
Open doubts: none
Reviewed at: 079650c87927f5f92681d782e0ce5c19dab45c8f
Not reviewed again: `test_the_box_score_decides_between_the_saved_final_and_the_stat_lab` fails without the call of `fit_plays()` and passes with it. Only this test changed

## Outcome

17 wrong finals of past games on tonightind3wbb.com become correct. For 5 of them, the team filter counts the wrong winner today. Three games that list wrong players list the correct ones. A later run no longer writes a wrong score over a final that the box score confirms.

## Scope

- **Included:** the saved files of 2026-27 in `data/slates` and `data/plays`, and the pages made from them
- **Excluded:** past games whose saved player lines are not complete. Examples are games from November 3 to 6 with only 15 lines, CCNY at Kean (2026-11-24), and Whitworth at St. Mary's (IN) (2026-12-30)
- **Files and components:** `fetch_data.py`, `tools/reread_box.py` (new), `tests/test_past_games.py` (new), `data/slates`, and `data/plays`

## Cause

**Reversed scores.** `build_slate()` takes the final of the Stat Lab before the saved one. On November 7, the scoreboard had the correct final and matching player lines for Cedar Crest. Massey then reversed the score, the Stat Lab copied it, and the run of 01:04 UTC wrote it over the correct one. Massey corrected it later. By then, no run read the game again. 7 of the 17 finals became wrong in this way.

**Small differences.** The other 10 box scores were read before the school completed them. A game with a saved box score is not read again.

**Players.** The saved lines of Immaculata at Smith and of Penn St. Berks at Penn St. Abington are from other games. `feed_is_game()` refuses such a feed since spec 010, but the saved lines stayed. The saved lines of Eureka have names that are not on its roster.

## Acceptance

The `final` of a game in `data/slates/DATE.json` is [home, away].

| Scenario | Check | Result on `origin/main` now | Expected result |
|---|---|---|---|
| Elizabethtown at Cedar Crest, 2026-11-07 | The `final` of the game in the slate | `[68, 49]` | `[49, 68]` |
| Marywood at Centenary (NJ), 2026-11-07 | The same | `[70, 49]` | `[49, 70]` |
| Minnesota Morris at Hamline, 2026-11-07 | The same | `[72, 81]` | `[81, 72]` |
| Worcester St. at Nichols, 2026-11-07 | The same | `[42, 49]` | `[49, 42]` |
| St. Elizabeth at Pitt-Greensburg, 2026-11-07 | The same | `[61, 35]` | `[35, 61]` |
| Dominican at Beloit, 2026-11-18 | The same | `[59, 52]` | `[75, 62]` |
| Two finals that are already correct: Penn St. Berks at Penn St. Abington, and SUNY Potsdam at Plattsburgh St., 2026-12-05 | The same | `[89, 58]` and `[64, 46]` | The same |
| Players of Immaculata at Smith, 2026-11-07 | The `top_lines` of the game | 12 lines for Immaculata, with Atiya Watson | 9 lines for Immaculata, with Lianna Adames 17 |
| Players of Penn St. Berks at Penn St. Abington | The same | Laila Jones has 23 points for Penn St. Abington | Tarianda Washington 17, Layla Reid 17 |
| Players of North Park at Eureka, 2026-11-06 | The same | 15 lines, with Sierra Garcia-Reisch | 22 lines, with Isabella Jensen 20 |

## Verified facts

| Fact | Source | How much was checked |
|---|---|---|
| 19 saved finals differ from the Stat Lab. In 17, the Stat Lab is correct. In the other 2, the scoreboard is correct, and spec 133 of `d3-bball-npi` corrects the Stat Lab | `gameLeverages.json` and the slates, 2027-01-01 | All saved slates, which have 2,161 finals |
| The Stat Lab is not always correct after 3 days. A replay of past days found 3 correct finals that it contradicted then, for example North Central (IL) at Lycoming | The review of this spec | Each saved day |
| `correct_finals()` corrects 10 of the 17 and prints a warning for the other 9 differences | The trial, with the live file of the Stat Lab | 19 of 19 |
| `tools/reread_box.py` then corrects the last 7 finals and the 3 games with wrong players. After that, `correct_finals()` changes nothing and prints 2 warnings | The trial, with the 13 lines of `029-data/games.txt` | 13 of 13 |
| `correct_finals()` takes 32 seconds on the first run and 4 seconds after that | The trial | 2 runs |

## Risks and limits

- **Existing behavior at risk:** a correct final that a wrong source replaces. The Stat Lab's final is written only if the player lines or the box score page confirm it
- **Not covered, and why:**
  - A warning in the log of the workflow. No person reads it each day. The final stays as it is until the two sources agree
  - A wrong final of a game whose saved lines do not add up to it. `build_slate()` can still replace such a final on the day of the game. `correct_finals()` compares it again on the next day
  - The call of `correct_finals()` in `collect()`. No test reads it. Step 1 checks the log of the first run
  - A final saved before the school completed its box score. The code can keep it until the first full run of the next day. In a test with 17 such games of this season, 14 then got the final that the site has now. The other 3 stayed 1 or 2 points away from the Stat Lab, with the same winner and a warning in each run. The site is correct for these games today, and this change does not touch them
  - Four games of Rutgers-Newark (2026-11-24, 12-02, 12-05, and 12-09). Half or more of the players are not on the saved roster, so the code cannot confirm a new final. The four finals agree with the Stat Lab today
  - More than 10 games that never agree. They use all page reads of a run. This season has 2 in 8 weeks
  - The call of `fit_plays()` in `tools/reread_box.py`. Step 3 checks its result for Beloit
  - A forfeit. The player lines confirm the played score, so the forfeit score is not written
- **Judgment calls:** Claude chose the box score as the source that decides

## Implementation notes

The code is on the trial branch. Each line of `029-data/games.txt` has the ID of a game and the address of its box score page. The branch `trial/029-data` at 41c4baa3efc51f28e65b4b00a79a0f23bf7b80dc has the files that the trial made. Do not merge it, because the workflow writes the same files.

`fit_plays()` makes the saved plays end at the final. Without it, the chart of a corrected game shows the other winner. The plays of Fitchburg St. at Curry end at 69 to 64, also on the school's page, so that game gets no chart.

## Validation

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| Shift left: a final that the box score confirms stays, and a past final that differs is compared with the box score | A wrong score of another source that replaces a correct final. On the old code, `test_a_final_that_its_box_score_adds_up_to_is_not_replaced` fails. The second place is Hilbert at Alfred | `uv run --with pytest --with beautifulsoup4 --with pillow --with lxml python -m pytest -q tests/test_past_games.py`, 10 tests | 10 pass | `fetch_data.py`, `tools/reread_box.py` |
| The other functions of the daily run | A changed line that breaks the run | The same command with `tests/test_fetch_data.py`, 196 tests | All pass | `fetch_data.py` |

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push the code to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | Step 1 | A rejected push, 3 times |
| Start the workflow `update.yml`, which publishes the site, 2 times | Not needed: the daily jobs do it | The push before it | Steps 1 and 3 | The run fails |
| Push the 13 corrected games to `main` of this repository, at most 5 times | Not needed: the workflow writes the same files | Step 1 passes | Step 2 | The fifth try fails |

`WORK` is the worktree of the `spec/` branch, a new folder in the scratchpad. `MAIN` is `~/projects/tonight-d3wbb`.

- [x] 1. Push the code and start a run
  - Action:
    1. Rename the trial branch to `spec/029-saved-scores-and-players-of-past-games`, and run `git worktree add WORK` with that branch. In `WORK`, run `git fetch origin` and `git rebase --onto origin/main 19eb5ac6e3ab86f11ce8c4faeaa4d1eda0805e71`. Then make one commit with `git reset --soft origin/main` and `git commit`.
    2. In `MAIN`, run `git fetch origin`, then `git rev-list --left-right --count main...origin/main`. The first number must be 0. If it is not, set the status to `Blocked`.
    3. In `WORK`, run `git push origin HEAD:main`. If GitHub rejects it, run `git fetch origin` and `git rebase origin/main`, then push again. After 3 rejected pushes, set the status to `Blocked`.
    4. Write the output of `git rev-parse HEAD` in `WORK` under **Results**. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`. If git refuses, set the status to `Blocked`.
    5. Run `gh workflow run update.yml -R scottpeterson/tonight-d3wbb`. Its default mode is `full`. Find the run with `gh run list -R scottpeterson/tonight-d3wbb --workflow update.yml -L 3`, and wait for its end with `ci_watch.py`.
  - Check: the log of that run, or of an earlier complete run after the push, has the line `2026-11-07-elizabethtown-at-cedarcrest: final [68, 49] is now [49, 68]`
- [x] 2. Correct the 13 games
  - Action: the workflow commits the same files, and its version wins a conflict. So never rebase this commit. Do this, at most 5 times, until the check passes:
    1. Wait until `gh run list -R scottpeterson/tonight-d3wbb --workflow update.yml -L 5` shows no run that is queued or in progress.
    2. In `WORK`, run `git fetch origin` and `git reset --keep origin/main`. This drops the data commit of an earlier try.
    3. Run this for each line of `MAIN/specs/unimplemented/029-data/games.txt`, one after the other: `uv run -q --with beautifulsoup4 python tools/reread_box.py GAME_ID URL --apply`. Each command must exit 0. If one does not, leave that game out and write its message under **Results**.
    4. Run `git status --short`. It must list only files of `data/slates` and `data/plays`. Commit them, and run `git push origin HEAD:main`. If GitHub rejects it, start again at part 1.
    5. Wait for the end of each run that started before the push. Then run `git fetch origin`.
  - Check: `git show origin/main:data/slates/2026-11-07.json` has Lianna Adames in the game of Smith. `git show origin/main:data/slates/2026-11-18.json` has the final `[75, 62]` for Beloit
- [x] 3. Publish and check the site
  - Action: start and watch a run as in part 5 of step 1
  - Check: the files `2026-11-06.json`, `2026-11-07.json`, `2026-11-18.json`, and `2026-12-05.json` under `https://www.tonightind3wbb.com/slates/` have the values of **Acceptance**. `https://www.tonightind3wbb.com/card/2026-11-07.json` has the final 49 to 68 for Cedar Crest, and `parts` whose points add up to it. `https://www.tonightind3wbb.com/card/2026-11-18.json` has the same for Beloit, with 75 to 62. The server can send an old copy for 10 minutes

## Rollback

In `WORK`, run `git fetch origin`, `git reset --keep origin/main`, and `git revert --no-edit HASH` with the hash of step 1. Run the checks of **Validation** for `tests/test_fetch_data.py`, then `git push origin HEAD:main`. Do not revert the commit of step 2. Its data is correct, and the daily runs rewrite the same files, so a revert has conflicts.

## Trial plan

- **Question that the trial answers:** which saved finals differ from the Stat Lab, and which source is correct?
- **Base commit and data:** 19eb5ac6e3ab86f11ce8c4faeaa4d1eda0805e71, with all slates of 2026-27
- **Checks that decide it:** the list of changed finals, and the points of the players on the box score pages
- **Decision that changes with the answer:** which source an automatic correction can use
- **Answer:** 19 finals differ. The Stat Lab is correct in 17. Neither source is always correct, so the box score decides

## Review plan

- **Questions for the reviewer:** Can `correct_finals()` or `build_slate()` replace a correct score? Can `tools/reread_box.py` write the players of another game? Do the pages of past nights and the card files get the new values from the workflow?
- **What the reviewer gets:** this spec and the trial branch
- **A second review is necessary if:** a fix changes behavior, a check, or a release step

## Results

- Code pushed as `c8f5d4a365a9a3da22dc1f82e3fc27614c37b67e` and the 13 games as `548e7f052531fa85126ca62c7786a493742d5817` on 2027-01-01. The code of the trial did not change in the rebase
- On that base, `tests/test_past_games.py` passed with 10 tests and `tests/test_fetch_data.py` with 204. The 8 new ones are from 028
- Run 53203544758 printed `2026-11-07-elizabethtown-at-cedarcrest: final [68, 49] is now [49, 68]` and 9 more corrections
- `tools/reread_box.py` corrected the 13 games of `029-data/games.txt` in the first try. All commands exited 0. The slates on `main` have each value of **Acceptance**
- `ci_watch.py` restarted run 53203544758 after 3 minutes. It took 20 seconds as the usual time, from the runs with `mode=finals`. The first try had already saved its corrections
- Run 53204753087 published the 13 games. At 4:53 PM ET the live slates and the two card files had each value of **Acceptance**. The parts of Cedar Crest add up to 49 and 68, and those of Beloit to 75 and 62
- Two warnings remain in that run: the two games of 2026-12-05, which spec 133 of `d3-bball-npi` corrects in the Stat Lab

## Lessons

- [x] `ci_watch.py` restarted a healthy run, because `update.yml` has two modes, and the median of its last 10 runs was the time of the short mode. Goes to: `ci_watch.py`, which now has `--usual MINUTES`, and `checks.md`. Failed on: ten runs of 20 seconds, where the limit was 140 seconds for a run of 3 minutes
