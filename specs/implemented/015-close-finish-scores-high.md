<!-- ste-allow: SD, API -->

# 015: Give a close finish a high interest score

Status: Done
Repository: tonight-d3wbb
Level: Short
Depends on: nothing
Checked against commit: a12b34897047b5a6b9cea718560bc1d9750993b8
Open doubts: none
Trial: none, Short spec

## Outcome

A game that one shot can tie late in the fourth quarter has a high interest score when a good team plays. The website, the phone app, and the time between two checks use the same score.

## Scope

- **Included:** the late boost in `interest()`, the description of it on the page, and the tests with the old numbers. Men's games use the same function, so they change too
- **Excluded:** the score of a finished game, and the score before tipoff
- **Files and components:** `build_site.py`, `PLAN.md`, `tests/test_live_model.py`, `tests/test_live_card.py`, `tests/test_card_files.py`

## Acceptance

The first three rows are Ripon (22, a 17-point favorite) and UW-Platteville (200). The other rows are the Bethany Lutheran game of the test `test_interest_lifts_a_close_finish_between_good_teams_only`, and the same game with teams ranked 300 and 280. The check is `interest()` with the score and the time left.

| Scenario or behavior | Check | Result on `origin/main` now | Expected result |
|---|---|---|---|
| 63-59 with 1:29 left | `interest()` | 34.0 | 74.3 |
| 63-60 with 0:30 left | `interest()` | 33.3 | 81.9 |
| 63-53 with 1:00 left | `interest()` | 0.4 | 1.7 |
| Bethany Lutheran, 61-67 with 1:00 left | `interest()` | 5.4 | 41.6 |
| Bethany Lutheran, 57-67 with 1:00 left | `interest()` | 0.6 | 2.0 |
| Teams ranked 300 and 280, 63-60 with 0:30 left | `interest()` | 3.7 | 6.5 |

## Risks and limits

- **Existing behavior at risk:** the order of the games on the page and in the app, and the time between two checks. The saved plays of 2026-11-21, 2026-12-05, and 2026-12-12 have 413 games. At 1:00 left, 64 of their scores rise by 5 or more. 32 games score above 50, and 13 do now. The page still makes at most 40 checks a minute. The lowest scores wait first
- **Not covered, and why:** the order of a full day on the page. No rule of the order changes, and only the scores do
- **Judgment calls:** Scott approved a lead of 3 points or less as one shot away on 2026-12-28, with the values for Ripon. A lead of 6 points with 1:00 left then gets about half of the boost. It had almost none before. This follows from the approved rule

## Implementation notes

1. `interest()` in `build_site.py`: in the line that starts with `const reach=`, replace `Math.pow(lead/(SD*Math.sqrt(left)),2)` with `Math.pow(Math.max(0,Math.abs(lead)-ONE_SHOT)/(SD*Math.sqrt(left)),2)`. Write the number `3` for `ONE_SHOT`. A new constant would need an entry in the part lists of `live_card.py` and of the tests.
2. Add this to the comment above it: `A lead of 3 or less is one shot, so it is always within reach. Only the points above 3 count. On 2026-12-28, Ripon led UW-Platteville 63-60 with 30 seconds left, and the game scored 33 (Scott).`
3. The text of the page, in the paragraph that starts with `Late in a game, a score within reach`. Replace the last two sentences with: `A lead of 3 points or less counts in full. A 6-point lead with one minute left counts about half. A 10-point lead with one minute left counts for almost nothing.`
4. `PLAN.md`, after the paragraph on closeness under **Interest score**: `Late in a game, the score moves toward 100 by \`(100 - interest) * P^2 * reach * min(1, 2Q) * S\`. \`reach = exp(-(max(0, |lead| - 3) / (SD * sqrt(1 - P)))^2 / 4)\`, so a lead of 3 or less counts in full.`
5. The tests with an old number:
   - `test_live_model.py`, the line with `[55, 67], 187`: `late(bl, [55, 67], 187) < 12 and late(bl, [57, 67], 60) < 10`. Add the six rows of **Acceptance**, each within 0.1
   - `test_live_card.py`, `test_a_mens_game_has_halves_and_the_numbers_of_its_sport`: 56.837 becomes 57.881. In its comment, delete the sentence with 56.90
   - `test_live_card.py`, `test_a_local_slate_gives_its_saved_scores_each_minute`: the third saved status `05:00 2nd half` becomes `01:00 2nd half`
   - `test_card_files.py`, `test_the_live_file_keeps_its_interest_scores`: `[61.3, 94]` becomes `[61.3, 95.5]`

For the Ripon rows, change these fields of `GAME` in the test: `home_rank=22, away_rank=200, pregame_wp=0.939, pregame_margin=17, home_lev=1.19, away_lev=0, home_tourn=0.999, away_tourn=0`.

## Validation

The author ran the three test files with the new formula. Only the four tests under **Implementation notes** failed.

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| Scores of the formula | A wrong formula, or a low game that rises | `uv run --with pytest --with pillow --with-requirements requirements.txt python3 -m pytest -q tests/test_live_model.py`, 85 tests, 30 seconds | All pass | `build_site.py` |
| The app's file | The app's file has a different score from the page | The same command with `tests/test_card_files.py tests/test_live_card.py -k "interest or card"`, 75 tests, 90 seconds | All pass | `build_site.py`, `live_card.js` |

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | `curl -s https://www.tonightind3wbb.com/ | grep -c "A lead of 3 points or less counts in full"` prints 1 | A score of the page is not a number |
| Restart the women's and the men's live programs on this Mac, so that the app gets the new score | Needed at the time of the restart, if a game is on. With no game on, no restart is necessary: each program starts with the new code | `MAIN` has the new commit | `logs/live_card.log` has a new line that starts with `wrote` | |

- [x] 1. Push the code with the commands of step 1 in the `/spec` template. `MAIN` is the main checkout
  - Check: `git merge-base --is-ancestor HEAD origin/main` exits 0
- [x] 2. Wait until the site has the new page. A run on GitHub builds it every few minutes during games. If no run starts in 20 minutes, run `gh workflow run update.yml -f mode=finals`
  - Check: the `curl` command of the table prints 1

## Rollback

`git revert --no-edit HASH`, the two checks of **Validation**, and the push of step 1.

## Results

- `HASH`: `57b03a9d62f1e8aa8b3c0bdd781b87fdcf407284`
- The six rows failed on the old formula. After the change, 85 and 75 tests passed
- No file of **Scope** changed between the commit in **Checked against commit** and the push
- Step 2, 2026-12-28 at 3:13:57 PM ET: the `curl` command printed 1
- Scott approved the restart of the two live programs. They stopped at 20:11:40 UTC and wrote again at 20:11:42. `logs/live_card.log` and the log of the men's program each have a line `fault 1: exit code 241` for this stop
- After the restart, the men's file had no final for Benedictine at St. Vincent and Cairn at Drexel until 20:12:42 UTC. Those finals come from the schools' pages, and the program adds them one minute after its start
