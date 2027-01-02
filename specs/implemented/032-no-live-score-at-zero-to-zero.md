<!-- ste-allow: HASH, MAIN, WORK, WPI, TX, PRD, PYTEST, CRN, DRX, ET -->

# 032: No live score until a team scores

Status: Done
Repository: tonight-d3wbb
Level: Short
Fixes a fault: yes
Caused by: no spec
Depends on: nothing
Checked against commit: ba21f075a481afdf518d217ae76cc87da8e59040
Open doubts: none
Trial: none, Short spec

## Outcome

A game that gets its score from StatBroadcast or Presto pages stays a game that has not started until a team scores. Today, the phone app and tonightind3wbb.com can show it as live at 0 to 0 before tipoff.

## Scope

- **Included:** the StatBroadcast and Presto pages of women's and men's basketball
- **Excluded:** the live feeds that the site or the phone app reads directly, such as the feeds of Sidearm
- **Files and components:** `fetch_data.py`, `tools/read_other_sport.py`, `tests/test_fetch_data.py`, `tests/test_read_other_sport.py`

## Cause

Before tipoff, both systems can show a clock in the 1st period at 0 to 0. The clock can count down, or it can stop at any value:

- Before WPI at Trinity (TX) on 2027-01-01, StatBroadcast showed `16:41` from 8:01 PM to 8:06 PM ET.
- Before the men's game of Texas Lutheran at Centenary that day, Presto showed `14:31` from 7:00 PM to 7:09 PM ET. It then showed `00:00`. The phone app shows `00:00` in the 1st half as **Halftime**.

Spec 030 ignores the clock only for StatBroadcast, and only at `00:00` or above 20 minutes.

`logs/reader.log` has the games since 2026-12-11 with a 0 to 0 read and a later score. These are their times at 0 to 0. The start of the clock is an estimate from reads that are about 1 minute apart:

| System | Games | Before the clock started: median, longest | From the start of the clock to the first points: median, longest |
|---|---|---|---|
| StatBroadcast | 21 | 4 minutes, 18 minutes | 1 minute, 7 minutes |
| Presto | 20 | 4 minutes, 14 minutes | 1 minute, 6 minutes |

## Acceptance

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| A women's game at 0 to 0, `09:25 Q1` | `snapshot()` | A snapshot of 0 to 0 | `None` |
| A men's game at 0 to 0, `16:41 (PRD 1)` | `score_of()` | A snapshot of 0 to 0, `16:41 1st half` | `None` |
| The first points, 1 to 0 and 0 to 2 | `snapshot()` | A snapshot with that score | The same |

## Risks and limits

- **Existing behavior at risk:** the live score of each StatBroadcast and Presto game. `snapshot()` has two calls, both in `record_finals()`, and both accept `None`. `main()` of `tools/read_other_sport.py` already accepts `None` from `score_of()`
- **The delay:** a game shows as live only from its first points. The table of **Cause** has the times
- **Tabs:** `tools/open_game_tabs.py` uses the time of the last read of the page, so a game at 0 to 0 gets no second tab
- **Not covered, and why:** a crew that corrects a score back to 0 to 0. The earlier score stays until the next points. No test reads this rare case
- **Ice hockey:** no hockey game uses these pages now. A score of 0 to 0 is normal there, so a spec that adds hockey pages must limit this rule to basketball
- **Judgment calls:** Scott approved the rule for StatBroadcast on 2027-01-01, and for Presto the same day

## Implementation notes

Two functions make the live scores from these pages. The rule is in those two, so the four functions that parse pages stay as they are, except for one deletion.

- **`snapshot()` in `fetch_data.py`:** add this directly after `home, away = oriented(game, box)`. Add to the docstring: `None at 0-0.`

  ```python
  # Before tipoff, a page shows a clock in the 1st period at 0-0. It can count down, or stop at any value: 16:41
  # before WPI at Trinity (TX), 2027-01-01. So a game has no live score until a team scores.
  if not home and not away:
      return None
  ```

- **`score_of()` in `tools/read_other_sport.py`:** add this directly after `home, away = score`:

  ```python
  if not home and not away:  # a clock before tipoff, as in snapshot() of fetch_data.py
      return None
  ```

- **`statbroadcast_box()` in `fetch_data.py`:** delete `sb_countdown()` and the two lines that call it. The new rule includes its cases
- **`tests/test_fetch_data.py`:** delete `test_the_countdown_to_tipoff_is_no_score` and its cases. Add this test after `PRIMETIME`:

  ```python
  @pytest.mark.parametrize("away, home, live", [(0, 0, False), (1, 0, True), (0, 2, True)])
  def test_a_game_has_no_live_score_until_a_team_scores(away, home, live):
      stat = f.statbroadcast_box(f"OGLE {away}, TRIN {home} - 09:25 (PRD 1)", "Oglethorpe vs. Trinity Univ.")
      presto = f.presto_live_box(PRIMETIME.format(v=away, h=home))
      for game, box in ((SB_GAME, stat), ({"home": "Curry", "away": "Fitchburg St.", "neutral": False}, presto)):
          snap = f.snapshot(game, box)
          assert (snap and (snap["away"], snap["home"])) == ((away, home) if live else None)
  ```

- **`tests/test_read_other_sport.py`:** add this test after `test_a_read_that_is_early_or_old_gives_nothing`:

  ```python
  def test_a_mens_game_has_no_live_score_until_a_team_scores():
      # A stopped clock before WPI at Trinity (TX), 2027-01-01
      assert score("CRN 0, DRX 0 - 16:41 (PRD 1)", minute=2) is None
      assert score("CRN 0, DRX 0 - 00:00 (PRD 1)", minute=9) is None
      assert score("CRN 0, DRX 3 - 18:45 (PRD 1)", minute=12)["snapshot"]["home"] == 3
  ```

## Validation

Run each command in `WORK`. `PYTEST` is `uv run --with pytest --with beautifulsoup4 --with pillow --with lxml python -m pytest -q`.

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| Shift left: the two new tests | A score of 0 to 0 that becomes live, or a first point that does not. On `origin/main`, the case at 0 to 0 and the men's test fail, and the other 2 cases pass. The second place is the men's test, which reads other code | `PYTEST tests/test_fetch_data.py tests/test_read_other_sport.py -k until_a_team_scores` (4 tests) | 4 pass | `snapshot()`, `score_of()` |
| The reads of pages with a score | A lost score, or a call of the deleted function | `PYTEST tests/test_fetch_data.py tests/test_read_other_sport.py tests/test_chrome_receiver.py tests/test_open_game_tabs.py` (13 seconds) | All pass | `fetch_data.py`, `tools/read_other_sport.py` |

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | Step 1 | A StatBroadcast or Presto game with points has no live score |

`MAIN` is `~/projects/tonight-d3wbb`. `WORK` is the worktree of the `spec/` branch. `HASH` is the pushed commit.

- [x] 1. Push the code
  - Action:
    1. In `MAIN`, run `git fetch origin`, then `git rev-list --left-right --count main...origin/main`. The first number must be 0. If it is not, set the status to `Blocked`.
    2. In `WORK`, run `git push origin HEAD:main`. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main`, and push again. After 5 rejected pushes, set the status to `Blocked`.
    3. Write the output of `git rev-parse HEAD` in `WORK` under **Results**. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`. The men's scores and the reader on the Mac use the code in `MAIN`.
  - Check: in `MAIN`, `git merge-base --is-ancestor HASH HEAD` exits 0, and `grep -c sb_countdown fetch_data.py` prints 0

## Rollback

In `WORK`, run `git fetch origin`, `git checkout --detach origin/main`, `git revert --no-edit HASH`, and `git push origin HEAD:main`. Then do part 3 of step 1 in `MAIN`.

## Results

- Pushed as `8132fad658c14402bc4895cccc6f7a5513ac85d5` on 2027-01-02. Run 53270636032 (pages build and deployment) passed
- On the old code, the case at 0 to 0 and the men's test failed, and the other 2 cases passed. After the change, the 252 tests of the second row of **Validation** passed in 12.60 s. They include the 4 new ones
- In `MAIN`, `git merge-base --is-ancestor` exited 0, and `grep -c sb_countdown fetch_data.py` printed 0
- No game was live during the release, so nobody has seen the rule on a live page yet

## Lessons

None.
