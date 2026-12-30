<!-- ste-allow: NNN, ET, JSON, URL, UTC, HASH, WORK, MAIN -->

# 020: Read each game from its tipoff

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: it changes how often the live program and the page ask the feeds, on every night
Fixes a fault: yes
Depends on: nothing
Checked against commit: 70926dc80e581b76f20d2f33ed5bbd599458c723
Open doubts: none
Trial: `trial/020-first-read-at-tipoff` at 39f9cab65132f52bbd9c4d5f5e28d31ec286c171
Reviewed at: 25dbaf5ac41f02db28d490dc373b68d7ccda093a
Not reviewed again: the four new tests of `tests/test_live_card.py` fail on the reviewed commit and pass on the trial

## Outcome

The first read of a game is at its tipoff, for women's and men's games. The interest score sets each later read.

## Scope

- **Included:** the first read, and the wait while the feed does not show the game yet
- **Included:** the search of the host's other feeds. It starts at tipoff now, so it repeats at each check. It stays inside the limit of 40 requests a minute
- **Included:** two guards against the host's earlier game, because the first read is now when that game can still be on the feed
- **Excluded:** the reads after the first score. They already follow the interest score
- **Files and components:** the output of `git diff --stat BASE..TRIAL`:

```text
PLAN.md                  |  2 +-
 README.md                |  4 ++--
 build_site.py            | 26 ++++++++++++++++----------
 tests/test_live_card.py  | 43 ++++++++++++++++++++++++++++++++++++++++---
 tests/test_live_model.py |  8 ++++++--
 5 files changed, 65 insertions(+), 18 deletions(-)
```

## Acceptance

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| A feed shows the game at tipoff | `test_a_game_from_before_tipoff_to_an_overtime_final`, minute 1 | `scheduled` | `live`, score `[0, 0]` |
| A game with interest 100 and no feed yet, 10 minutes after tipoff | `test_checks_stop_when_a_feed_never_shows_the_game` | The next read is at minute 15 | Minute 11 |
| The same game with interest 0 | The same test | Minute 15 | Minute 15 |
| Before tipoff | `test_next_check_waits_for_tipoff_then_caps_at_the_expected_end`, 60 minutes before tipoff | Minute 5 | Minute 0 |
| The game is on the host's second court, whose feed starts 1 minute after tipoff | `test_a_feed_of_the_other_court_that_starts_after_tipoff_shows_at_the_next_check` | Live at minute 5 | Live, `[9, 8]`, at minute 3 |
| 60 games with one tipoff and late feeds | `test_the_search_of_other_feeds_stays_in_the_limit_of_forty_requests` | 103 requests in one minute, on a night of 56 men's games | 40 at most |
| A feed left open at 0:03 of a game two days before, 70-48 | `test_a_feed_left_open_after_an_earlier_day_gives_no_score_at_tipoff` | No wrong score, because the first read is later | No wrong score |
| Chrome shows 2-0 while the feed still shows the host's earlier game | `test_an_earlier_game_on_the_feed_does_not_end_a_game_that_chrome_shows` | No `Final pending`, because the first read is later | No `Final pending`, then `[9, 8]` from the feed |

## Risks and limits

- **Existing behavior at risk:** the page and the live program use the same functions, for both sports. On four simulated nights, no minute has more than 40 requests. The old code had up to 103. The time between two reads of a live game stays the same
- **Not covered, and why:** a feed with a wrong date whose game starts more than 10 minutes early shows its score later. No saved game shows how often that occurs
- **Judgment calls:** none open. Scott's rule of 2026-12-19: no delay after tipoff. Scott's rule of 2026-12-26: the interest score decides how often a game is read. Claude chose the two guards and the 10 minutes. They refuse only a score or an end that is not possible

## Implementation notes

**`build_site.py`**

- `firstCheck()`: `if(now<tip)return tip;` replaces the line with `tip+5*60000`.
- `nextCheck()`: `if(tip&&now<tip&&!st.live)return tip;` replaces the line with `tip+5*60000`.
- `nextCheck()`, for a game that no feed showed before `GIVE_UP_MS`: the wait is `Math.min(waitMs(g,st),EARLY_RETRY_MS)`. It was `EARLY_RETRY_MS`. The limit of 45 minutes stays.
- `check()`: until `GIVE_UP_MS`, each check of a game that no feed showed also reads the other feeds. After that, every 10 minutes as before. Each such read needs room in the budget of the minute.
- `readFeed()`: a feed with another date gives no score if its game clock is more than 10 minutes ahead of the time since tipoff.
- `feedMovedOn()`: a game cannot end before `canBeFinal()`, 45 minutes after tipoff.
- The comment above that line says "whatever the interest". It now says "by its interest score, 5 minutes at most".
- The text of the page in the list item that starts "If a feed does not show its game yet": `the page checks it by its interest score, at least every 5 minutes, for 45 minutes after tipoff.` This replaces `the page checks it every 5 minutes for 45 minutes after tipoff, whatever the game's interest.`
- The next sentence of the page says that the page stops. It does not. The new text: `If it still does not show the game, the page checks it every 10 minutes until 4 hours after tipoff, and the game shows "no live stats".`

**`README.md`:** in the item "Crews start feeds late", the last sentence is: "A card whose feed does not show its game yet checks by its interest score, at least every 5 minutes, for 45 minutes after tipoff." The limit is now in requests: "The limit is 40 requests a minute, as on the page. Until a feed shows a game, each check also looks at the other feeds of the two schools, if the limit has room."

**`PLAN.md`:** "Before tipoff: the first check is at tipoff."

**Tests:** `before` is now the file at minute -1, and `start` is the file at minute 1. Three expected values of the old 5 minutes changed.

## Validation

The search `git grep -l -e firstCheck -e nextCheck -e waitMs -e live_card -- tests` gives `tests/test_live_card.py`, `tests/test_live_model.py`, `tests/test_start_live_card.py`, and `tests/test_fetch_data.py`. The last two do not read the time of a check.

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| The live program and the functions of the page | A late first read, too many reads, a game that is never read again | `uv run --quiet --with beautifulsoup4 --with pytest --with pillow python3 -m pytest tests/test_live_card.py tests/test_live_model.py -q` (148 tests, 43 seconds in four parts at the same time) | `148 passed` | `build_site.py`, `live_card.js` |
| Shift left: the assertion on minute 1 | A delay after tipoff in the live program. The second place is `nextCheck()` 60 minutes before tipoff | The two tests of **Acceptance** on the old code | Both fail there: `scheduled`, and minute 5 | `build_site.py` |

If spec 021 is live first, its 2 new tests add to the count.

## Trial plan

- **Question that the trial answers:** do the page and the live program still ask each game within the limits when the first read is at tipoff?
- **Base commit and data:** 70926dc80e581b76f20d2f33ed5bbd599458c723, with the test nights of `tests/test_live_card.py`
- **Checks that decide it:** the two test files of **Validation**
- **Decision that changes with the answer:** if many reads at one tipoff pass 40 requests a minute, the search of the other feeds needs a limit
- **Answer:** the first form had 156 requests in one minute. With the limit, no simulated minute has more than 40. The median time from the start of a feed to `live` is 0.8 to 2.1 minutes. It was 3.2 to 3.7. The output is in `020-data/nights.txt`

## Review plan

- **Questions for the reviewer:** can a feed that still shows an earlier game at tipoff give a wrong score or a wrong final? Can a night with many games at one tipoff ask more than 40 times a minute? Does a text or a test still have the old rule?
- **What the reviewer gets:** this spec, `020-data/tests.txt`, and the trial branch
- **A second review is necessary if:** a fix changes when a game is read

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | The next run of `update.yml` passes | The run fails because of this change |

`WORK` is the worktree of the `spec/` branch, a new folder in the scratchpad. `MAIN` is `~/projects/tonight-d3wbb`.

- [x] 1. Push the code
  - Action:
    1. In `MAIN`, run `git fetch origin`, then `git rev-list --left-right --count main...origin/main`. The first number must be 0. If it is not, set the status to `Blocked`.
    2. In `MAIN`, run `git branch -m trial/020-first-read-at-tipoff spec/020-first-read-at-tipoff` and `git worktree add WORK spec/020-first-read-at-tipoff`. In `WORK`, run `git rebase --onto origin/main 70926dc80e581b76f20d2f33ed5bbd599458c723`, then `git reset --soft origin/main`, and commit. Run the first check of **Validation**.
    3. In `WORK`, run `git push origin HEAD:main`. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main`, and push again. After 5 rejected pushes, set the status to `Blocked`.
    4. Write the output of `git rev-parse HEAD` in `WORK` under **Results**.
    5. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`.
  - Check: `gh run list --workflow update.yml --limit 3` shows a run that started after the push. It ends with `success`. `tools/dispatch_finals.sh` starts one each 5 minutes while games are on
- [x] 2. Use the new code
  - Action: none. The build of the site uses it in the next run. A live program that runs keeps its old code until its night ends. Do not stop it
  - Check: in `MAIN`, after the next start of the program, find a game whose feed shows a score at tipoff. Its `updated` time in the live file is less than 5 minutes after its tipoff. If no night starts in the session, add the line `Final check:` with the next tipoff

## Rollback

In `WORK`, run `git fetch origin`, `git reset --keep origin/main`, `git revert --no-edit HASH`, the first check of **Validation**, and `git push origin HEAD:main`. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`. `HASH` is the commit of step 1.

## Results

- 2026-12-30, 1:04 PM ET, final check: passed. Three games with a 1:00 PM tipoff were live in `live-card/card/2026-12-30.json`: Hartford at Brooklyn (6-4, updated 1:01:42 PM), DeSales at Rowan (0-0, 1:02:17 PM), and UW-Eau Claire at Southern Virginia (0-0, 1:00:02 PM).

- Commit `3fb373db41cc4adec10bf10b4bc811855ad8688b`, on top of 021. Build 52662935954 ended with `success`, and the page has the new text.
- Tests: 150 of 151 passed on the first run. The other one was the new test of 021, which read a scheduled game at minute 3. It now reads minute -1, as the tests of this spec do, and it passed.
- The check of step 2 waits for the first games of 2026-12-30, because a live program that runs keeps its old code.

## Lessons

None.
