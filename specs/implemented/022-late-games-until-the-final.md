<!-- ste-allow: NNN, ET, JSON, UTC, HASH, WORK, MAIN, README -->

# 022: Read a game that starts late until its final

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: the work changes two repositories. 115 in d3-bball-npi has the men's part
Fixes a fault: yes
Depends on: nothing
Checked against commit: 529fd7508ef901406dabf602ef821264f49630d5
Open doubts: none
Reviewed at: 529fd7508ef901406dabf602ef821264f49630d5
Not reviewed again: the change of `liveOf()` and `finish()` came after the review. `test_a_saved_score_stays_until_the_night_ends` proves it
Trial: none, a scratch copy of the code answered the one question, and **Verified facts** has the results

## Outcome

A game that has a score gets new scores until its final, however late it started. This applies to the women's and the men's games. A score never goes away before the final. A game that never shows a score still stops 4 hours after its listed tipoff. If the score of a live game does not change for 45 minutes, Scott gets a notification on this Mac.

## Request

Scott, 2026-12-29: "a game that is in progress keeps getting scores until its final, however late it started, for women's and men's games. A game that never starts must still stop using requests. Also decide whether tools/check_live.py in tonight-d3wbb must report this."

## Scope

- **Included:** the end of the reads of a game in the page, in the live program, in the Chrome tabs, and in the finals pass
- **Included:** the card file keeps the last score of a game when no newer one comes
- **Included:** `tools/check_live.py` reports a live score that stopped
- **Excluded:** a game that shows its first score more than 4 hours after its listed tipoff. Without a score, no program can tell it from a game that never starts. Its final comes from the box score page or the schedule page, as now
- **Excluded:** the men's fill program, which 115 in d3-bball-npi changes
- **Files and components:** `build_site.py`, `live_card.js`, `live_card.py`, `tools/open_game_tabs.py`, `tools/dispatch_finals.sh`, `tools/check_live.py`, `README.md`, `tests/test_live_model.py`, `tests/test_live_card.py`, `tests/test_open_game_tabs.py`, `tests/test_fetch_data.py`, `tests/test_check_live.py`, `tests/test_read_other_sport.py`

## Acceptance

`NIGHT` is 09:00 UTC on the day after the date of the game. That is 4 AM Eastern, and 5 AM in summer time.

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| A feed shows a game from minute 200 until its end at minute 310 | New test `test_a_game_that_starts_late_gets_its_final` in `tests/test_live_card.py` | The program ends at minute 240. The game is `Final pending`, 18-15 | The game is `final` with `[66, 71]`. The program ends before minute 312 |
| A feed never shows the game | New test `test_a_game_that_never_starts_stops_after_4_hours` | The program ends at minute 240 | The same, and no request after minute 240 |
| A feed stops at minute 30, after a first score | `test_the_script_ends_when_no_game_can_be_live`, changed | The program ends at minute 240 | The program ends at minute 780, which is `NIGHT`, with `Final pending` |
| A men's game with no feed and one saved score, `39-36` at halftime, from minute 179. No newer score comes | New test `test_a_saved_score_stays_until_the_night_ends` in `tests/test_live_card.py` | At minute 300, the card has the status `scheduled` and no score | At minutes 181, 300, and 600, the status is `live` with `[39, 36]`, `Halftime`, and `updated` of minute 179. At minute 780, the period is `Final pending` and `over` is true |
| A StatBroadcast game with a saved score, 241 minutes after tipoff | `to_open()` with a new test | No tab opens | One tab opens. At minute 719 also one, and at minute 721 none |
| The same game with no saved score, at minute 241 | The same test | No tab opens | No tab opens |
| A men's game with no saved score in the slate, at minute 241 and at minute 721 | The same test, with `sport="mbb"` | No tab opens | One tab opens at minute 241, and none at minute 721 |
| Ramapo at Worcester St. (men's), 2026-12-29, with the score of 7:57 PM ET at 9:50 PM ET | `check_live.py` | No report | `stopped: Ramapo at Worcester St. (men's): no new score for 45 minutes` |

## Risks and limits

- **Existing behavior at risk:** the live program runs longer if a game has a score and never gets a final. In the replay, a feed that stopped at minute 30 got 224 requests from minute 240 to minute 780. The limit of 40 requests a minute stays. In the 2,158 games of the saved slates of November and December 2026, no game has a saved score and no final
- **Existing behavior at risk:** `nextCheck()` is also in the page, so an open page looks at an ended game each 10 minutes until `NIGHT`
- **Not covered, and why:** `games_pending()` knows a score only from the slate. A game with a feed has no saved score there. The live program reads that game, so only its box score can come later
- **Not covered, and why:** `tools/chrome_reader/background.js` closes a tab 4 hours after it opened. It does not change, because `to_open()` opens a StatBroadcast page again after 3 minutes with no read, and a Presto page after 10 minutes. The extension thus needs no reload
- **Not covered, and why:** a women's game whose host feed already shows another game, while Chrome still gives scores. The card then shows the new scores with `Final pending`. That fault exists now and does not come from the time limit. No saved game has it
- **Judgment calls:** Claude chose two values. `NIGHT` is the end of the night that `live_card.js` and `check_live.py` use already. The limit of 45 minutes comes from the count in **Verified facts**

## Implementation notes

**`build_site.py`**

- New function next to `nextCheck()`: `lastLook(g,st)`. It gives the time in milliseconds after which no read of a game counts. For a game with a tipoff and with neither `st.seen` nor `st.snap`, that is `tipMs(g)+LAST_LOOK_MS`. `nextCheck()` and `refreshSlate()` look again only if the next look is before this time. For each other game it is `NIGHT`: `Date.parse(g.date+'T09:00:00Z')+86400000`.
- In `nextCheck()`, the line for `st.noStats||st.ended` uses `lastLook(g,st)`. A game with no tipoff still gives `null` there. Change the comment above it to the new rule.
- In the help text for **Final pending**, replace `every 10 minutes for four hours after tipoff in case` with `every 10 minutes until the next morning in case`. The other help text, on a feed that never shows its game, stays.

**`live_card.js` and `live_card.py`**

- `canBeLive()` gives `now<lastLook(g,g.st)` for a game that is neither final nor off. Change the comment above it.
- `liveOf()` tests `st.snap` in place of `snapLive(st,now)`. `finish()` tests `st.snap` in place of `snapLive(st)`. A saved score then stays in the card file after 2 hours, as on the page, which shows it with its age. `snapLive()` and `SNAP_LIVE_MS` do not change, because the page uses them for its groups and its live icon.
- `live_card.py` copies functions of the page by name. Add `"lastLook"` to its list, next to `"nextCheck"`. Add it to `FUNCS` in `tests/test_live_model.py` too. Without it, the program stops with `ReferenceError: lastLook is not defined`.

**`tools/open_game_tabs.py`**

- New function `last_look(g, tip, sport)`. It gives `NIGHT` from `g["date"]` if the game has a `snapshot` or if `sport` is set. Otherwise it gives `tip + WINDOW`. `to_open()` uses it in place of `tip + WINDOW`.
- With a `sport`, the caller chose the games. `for_chrome()` of d3-bball-npi has the rule of 4 hours for a men's game with no score, and it also knows a score that came from a feed. The slate does not have that score.
- The waits between two tabs do not change.
- Correct the first condition in the docstring of the file.

**`tools/dispatch_finals.sh`**

- `games_pending()` uses the same rule: until `NIGHT` with a `snapshot`, and 4 hours without one. Correct the two comments that name 4 hours.

**`tools/check_live.py`**

- New kind `stopped` in `problems()`: `status` is `live`, `live.over` is false, and `live.updated` is 45 minutes old or more. Text: `Ramapo at Worcester St. (men's): no new score for 45 minutes`. The kind is in `NOTIFIED`. The rule that skips a game with a final in either file stays first.
- `live.updated` ends in `Z`, for example `2026-12-30T03:00:54.905Z`. The script runs with `/usr/bin/python3`, version 3.9. There, `fromisoformat()` refuses the `Z`, so replace it with `+00:00`. `dispatch_finals.sh` ignores a fault of this script, so nobody would see it.
- A read with the same score, period, clock, and chances does not change `live.updated`.
- Correct the docstring.

**`README.md`**

- Correct the row of `tools/check_live.py`.
- These sentences name 4 hours for each game. Correct them for a game with a score: the end of `live_card.py` (`The program stops when no game of the night can be live`), the finals pass, the Chrome tabs, and an ended game (`An ended game keeps checking`).
- The sentence on a tournament host's feed that shows the earlier game stays.

## Validation

The search `git grep -l -e LAST_LOOK_MS -e canBeLive -e nextCheck -e to_open -e games_pending -e check_live -- tests` gives 4 files. Three are in **Scope**. The fourth is `tests/test_start_live_card.py`. It replaces `games_pending()`, so it reads no changed line. The search does not find `tests/test_live_card.py`, which runs the whole program, and `tests/test_fetch_data.py`, which runs `dispatch_finals.sh`.

The prefix of each command is `uv run --quiet --with beautifulsoup4 --with pytest --with pillow python3 -m pytest -q`. Run the rows at the same time.

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| The live program | A late game that loses its final, a score that goes away after 2 hours, a game with no score that is read all night, a function that is missing in the list | `tests/test_live_card.py` (66 tests, and 3 new ones), 2 min 40 s. No faster check runs the whole program | `69 passed` | `live_card.js`, `live_card.py`, `build_site.py` |
| The page | An ended game that is never read again, or a game with no score that is read all night | `tests/test_live_model.py -k "checks_stop or next_game"` (3 tests). In `test_a_hosts_feed_on_its_next_game_ends_ours`, the game with `seen:true` at minute 240 gives minute 250. At `NIGHT`, it gives `null` | `3 passed` | `build_site.py` |
| The tabs and the finals pass | A tab that does not open for a late game, or opens after `NIGHT` | `tests/test_open_game_tabs.py tests/test_read_other_sport.py` and `tests/test_fetch_data.py -k a_pass_starts`, with one new row for a tipoff 5 hours ago with a `snapshot` and one without. In both rows, `date` is today's date in UTC, so the result does not depend on the hour. `game()` in `tests/test_open_game_tabs.py` needs a `date` | All pass | `tools/open_game_tabs.py`, `tools/dispatch_finals.sh` |
| Shift left: `check_live.py` reports the next score that stops, from any cause. Before the change, it reports nothing for the game of 2026-12-29 | A stopped score with no report, or a report for halftime, for a final, or for `Final pending` | `tests/test_check_live.py`, with new rows at 44 and 45 minutes, for a women's and a men's game, and for `over: true`. `test_the_script_runs_with_the_python_of_the_mac` gets a live game with `updated` of 1 hour ago that ends in `Z`, and it expects the text of `stopped` | All pass | `tools/check_live.py` |

## Verified facts

| Fact | Source | How much was checked |
|---|---|---|
| The new rule gives the results of the first four rows of **Acceptance** | A scratch copy of `origin/main` with the rule in `build_site.py`, `live_card.js`, `live_card.py`, and `open_game_tabs.py` | 3 replays and 12 calls of `to_open()` |
| At 9:59 PM ET on 2026-12-29, the score of Ramapo at Worcester St. was 2 hours old. The live file then lost it, and the app showed the game as not started. `check_live.py` reported it as `statsLabel is missing` | `logs/live_mbb/live_card.log` of d3-bball-npi (3 live games, then 2), and `logs/check_live.log` | The one game |
| The change of `liveOf()` and `finish()` gives the result of the row on the saved score | A scratch copy, with and without the change | 2 replays each |
| Only one test of `tests/test_live_card.py` fails with the rule: `test_the_script_ends_when_no_game_can_be_live` | The same copy | 66 of 66 tests |
| The feed of Ramapo gave no score because it showed an older game, Stockton on 2026-12-12. The score came only from the StatBroadcast page in Chrome | `https://sidearmstats.com/ramapo/mbball/game.json`, 2026-12-29 9:45 PM ET | The one feed |
| After its first score, no game had the same score, period, and clock for more than 21 minutes and then a change | All 1,462 versions of `docs/live/` of 2026-12-19, 2026-12-20, 2026-12-28, and 2026-12-29 | 387 changes. The 15 that took longer were first scores |
| Each saved game has a `date` | `data/slates/2026-11-*.json` and `2026-12-*.json` | 2,158 of 2,158 games |

## Review plan

One reviewer reads this spec and 115 in d3-bball-npi. Its questions: does another limit still stop a late game, and can a game with no score or with a final be read all night?

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | The next run of `update.yml` passes | The run fails because of this change |

`WORK` is the worktree of the `spec/` branch, a new folder in the scratchpad. `MAIN` is `~/projects/tonight-d3wbb`.

- [x] 1. Push the code
  - Action:
    1. In `MAIN`, run `git fetch origin`, then `git rev-list --left-right --count main...origin/main`. The first number must be 0. If it is not, set the status to `Blocked`.
    2. In `WORK`, run `git push origin HEAD:main`. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main`, and push again. After 5 rejected pushes, set the status to `Blocked`.
    3. Write the output of `git rev-parse HEAD` in `WORK` under **Results**.
    4. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`.
  - Check: `gh run list --workflow update.yml --limit 3` shows a run that started after the push. It ends with `success`
- [x] 2. Use the new code
  - Action: the scripts in `tools/` use the new code directly. A live program that runs keeps its old code until its night ends. The next start has the new code. Do not stop it
  - Check: in `MAIN`, run `python3 tools/open_game_tabs.py ~/projects/tonight-d3wbb-runner` with the prefix `uv run --quiet --with beautifulsoup4`. It ends with exit code 0. After the next start of `tools/dispatch_finals.sh`, `logs/check_live.json` has the date of the night

## Rollback

In `WORK`, run `git fetch origin`, `git reset --keep origin/main`, `git revert --no-edit HASH`, the first check of **Validation**, and `git push origin HEAD:main`. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`. `HASH` is the commit of step 1.

## Results

- 2026-12-29, 11:23 PM ET: pushed to `main`, `d8c1c080324595c7909dc8c209ffd61363001e57`
- `tests/test_live_card.py`: 70 passed. That is 66 old tests, the 3 new ones of **Acceptance**, and 1 for the finding of the reviewer. `tests/test_live_model.py`: 85 passed. The other rows of **Validation** passed before that finding, and the fix changed no line that they read
- `check_live.py` with the men's files of 11:09 PM ET gave no `stopped`, because the game at Worcester St. was then past its live state. The new rows of `tests/test_check_live.py` prove the report
- The reviewer found that `refreshSlate()` started a game that never shows a score again each time, if another game kept the program on. The new test `test_a_game_that_never_starts_stops_while_another_game_goes_on` failed on the first version, with reads until minute 779. The last read is now before minute 240
- **Scope** now has `tests/test_read_other_sport.py`. Its game had an old date, and `last_look()` needs the date of today
- The run 52678625607 of `update.yml` passed. `open_game_tabs.py` ended with exit code 0. `dispatch_finals.sh` wrote `logs/check_live.json` at 11:25 PM ET with the date 2026-12-29
- Not changed, from the review: a score of 0-0 counts as a score, so a game that is called off at 0-0 with no notice is read until `NIGHT`. `send_live_activities.py` ends a Live Activity 6 hours after the listed start. The help text for **Final pending** also applies to a game that never showed a score, and it is not exact there

## Lessons

None.
