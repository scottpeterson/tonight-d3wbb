<!-- ste-allow: MAIN, WORK, PRD, JHU, HSU, WPI, TX -->

# 030: A countdown to tipoff is no halftime

Status: Done
Repository: tonight-d3wbb
Level: Short
Fixes a fault: yes
Caused by: no spec
Depends on: nothing
Checked against commit: 2c7c05c88bfeba6f62489ef0d90315a820b8522d
Open doubts: none
Trial: none, Short spec

This spec records an urgent fix that went live on 2027-01-01, before the spec existed.

## Outcome

A game that StatBroadcast shows with a countdown to tipoff stays a game that has not started. Before the fix, the phone app showed **Halftime** at 0 to 0.

## Scope

- **Included:** the StatBroadcast pages of women's and men's basketball
- **Excluded:** the feeds of other systems
- **Files and components:** `fetch_data.py`, `tests/test_fetch_data.py`

## Cause

Before tipoff, StatBroadcast shows its countdown as the clock of the 1st period. The reader saved it as a live score. For Hardin-Simmons at Johns Hopkins on January 1, it saved 0 to 0 with `24:10` at 3:04 PM ET and with `00:00` at 3:09 PM ET. The app shows `00:00` in the 1st half as **Halftime**.

## Acceptance

| Scenario | Check | Result on `origin/main` before the fix | Expected result |
|---|---|---|---|
| The countdown at its end | `statbroadcast_box("JHU 0, HSU 0 - 00:00 (PRD 1)", "")` | A live score | `None` |
| The countdown above 20 minutes | The same with `24:10` | A live score | `None` |
| A game that started | `statbroadcast_box("JHU 6, HSU 6 - 16:34 (PRD 1)", "")` | The status `16:34 Q1` | The same |

## Risks and limits

- **Existing behavior at risk:** the live score of a StatBroadcast game
- **Not covered, and why:** a countdown from 20:00 to 0:01 in the 1st period at 0 to 0. It looks the same as the start of a men's game, so the app shows a live 0 to 0 until tipoff
- **Judgment calls:** `none`

## Implementation notes

`sb_countdown()` is true in the 1st period at 0 to 0 when the clock is `00:00` or above 20 minutes. `statbroadcast_box()` then returns `None`, as for a page with no score.

## Validation

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| Shift left: `test_the_countdown_to_tipoff_is_no_score` | A countdown that becomes a live score. On the old code, 2 of its 6 cases fail. The second place is a women's game, because 3 of the 5 earlier games with this fault are women's games | `uv run --with pytest --with beautifulsoup4 --with pillow --with lxml python -m pytest -q tests/test_fetch_data.py -k countdown`, 6 tests | 6 pass | `fetch_data.py` |

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push the fix to `main` of this repository | Scott said yes on 2027-01-01 | The tests pass | Step 1 | A wrong live score of a StatBroadcast game |

- [x] 1. Push the fix, and confirm that the reader on the Mac starts again with it
- [x] 2. Watch WPI at Trinity (TX), tipoff at 8:00 PM ET
  - Action: read the saved live score of the game from 7:20 PM to 8:25 PM ET
  - Check: no score with `00:00` or a clock above 20:00 in the 1st half at 0 to 0, and a live score after tipoff

## Rollback

`git revert --no-edit 884870a31`, the tests of `tests/test_fetch_data.py`, and `git push origin HEAD:main`. The reader on the Mac starts again with the old code in 5 minutes.

## Results

- Commit 884870a31, pushed on 2027-01-01 at 3:18 PM ET
- 237 tests passed in `tests/test_fetch_data.py`, `tests/test_read_other_sport.py`, and `tests/test_chrome_receiver.py`
- The reader started again at 3:20:26 PM ET. At 3:26 PM ET, it saved Johns Hopkins 21, Hardin-Simmons 11, `11:41 1st half`
- In the live code, the three rows of **Acceptance** have their expected result
- Final check, WPI at Trinity (TX), 2027-01-01, 7:20 PM to 8:25 PM ET. No saved score had `00:00` or a clock above 20:00. The first score after the start was 3 to 0 at `18:45 1st half`, saved by 8:13 PM ET
- In the same game, StatBroadcast showed a clock of `16:41` that did not move before the start. From 8:02 PM to 8:10 PM ET, the app showed a live 0 to 0. **Risks and limits** names this case, and this fix does not change it

## Lessons
