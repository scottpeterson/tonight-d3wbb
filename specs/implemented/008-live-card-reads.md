<!-- ste-allow: ET, API, JSON -->

# 008: Read each live game every 2 minutes

Status: Done

**Not in use:** Scott rejected the 2 minutes of this spec on 2026-12-26. The interest score of a game sets the time between its reads, by `waitMs()` in `build_site.py`. Do not propose a fixed number of minutes.

Repository: tonight-d3wbb
Level: Full
Level because: the phone app reads the file that this program writes. The code already exists
Depends on: nothing
Checked against commit: 5ca624a40cac5c0b23df8a04c20ed2e6017c7293
Open doubts: none
Trial: `trial/008-live-card-reads` at 5d3985b278ad9e07f8a63fef2451a34ae7213bf5
Reviewed at: b61a52970e8ecd5294234a114975658ca456cc67
Not reviewed again: `test_a_game_with_no_time_has_a_score_minutes_after_it_starts` and `test_a_corrected_time_changes_the_next_read` fail on the reviewed code and pass now. Claude read the diff

## Outcome

`live_card.py` reads each game in progress every 2 minutes at the latest, until its final. The phone app then has a new score for a game of low interest too. The program can also read the feeds of another sport.

## Scope

- **Included:** the time between two reads in `live_card.py`, and the order of the reads when too many games are on. The change also covers a game with no tipoff time or a corrected one. The option `--sport` is new.
- **Excluded:** the web page. It keeps its rule for the time and the order of its reads.
- **Files and components:** `build_site.py`, `live_card.py`, `live_card.js`, `README.md`, `tests/test_live_card.py`, `tests/fixtures/sidearm_full_men_asbury.json`

## Acceptance

The fault: the program has the page's rule, which waits longer for a game of low interest. The phone app drops a live score that is an hour old, and shows the game as not started.

| Scenario or behavior | Check | Result on `origin/main` now | Expected result |
|---|---|---|---|
| Tied at halftime, team 390 and team 400 of the ratings | `nextCheck()` of `live_card.js` | 56 minutes to the next read | 2 minutes |
| A lead of 30 points at halftime, team 100 and team 300 | The same function | The next read is 2 hours after tipoff, about an hour later | 2 minutes |
| The 144 games with a feed on 2026-12-05, in simulated time | The longest time between two reads of each game | Median 55 minutes, longest 110 minutes. 54 games wait an hour or more | Median 3.1 minutes, longest 3.2 minutes |
| A final that comes 11 minutes after the expected end | `test_a_game_of_low_interest_is_read_each_two_minutes_until_its_final` | The test fails | The final is in the file after 3 minutes |
| A game with no tipoff time, teams 390 and 400, with a feed from minute 4 | `test_a_game_with_no_time_has_a_score_minutes_after_it_starts` | The first read after the start is at minute 50 | The score is in the file at minute 10 |
| A tipoff time 90 minutes late, corrected 8 minutes before the game | `test_a_corrected_time_changes_the_next_read` | The first read is at minute 95 | The score is in the file at minute 8 |
| A men's game with no answer from the men's feed | `test_a_mens_game_never_gets_the_score_of_the_womens_game` | `--sport` does not exist | No request to `wbball` |

## Risks and limits

- **Existing behavior at risk:** the page and its interest score. `build_site.py` has the same numbers in one new statement, and the order of the reads in a function of its own. Nothing else in the page changes.
- **Checks per minute:** the limit of 40 checks stays. At 2 minutes, 40 checks serve 80 games. With more games on, each game waits about the same time.
- **Requests per minute:** a check of a game that the program never saw can send several requests. It also looks at the other feeds of the two schools. With 29 feeds that gave no answer, the busiest minute had 84 requests. That is the same number as before this change.

| Day | Games with a feed | Most games on at one time | Checks per minute | Longest time between two reads |
|---|---|---|---|---|
| 2026-12-05, women, the busiest day so far | 144 | 102 | 40 | 3.2 minutes |
| 2027-02-13, women, the busiest day of the season: 180 games | 180 at most | About 128, from the tipoff times of 2026-12-05 | 40 | 4.2 minutes, in simulated time |
| 2027-01-23, men, the busiest day of the season: 170 games | 154, from 90.6% with a known feed | About 109, from the same tipoff times | 40 | Less than 4.2 minutes |

- **Two sports at one time:** each program has its own limit of 40, so the total is 80 checks a minute at most. The number of requests can be higher. Almost all of them go to one host, `sidearmstats.com`. Two open pages of the website can send as many.
- **Not covered, and why:** the answer of the host to 80 checks a minute from one address. No test sends that many. The program tries a failed read again. The log has the number of reads.
- **Games with no tipoff time:** a slate had one such game with a feed at most, on each day until 2026-12-27. The table is a simulation of 2026-12-05 with a wait of 5 minutes before the first score.

| Games with no time | Longest time between two reads, all games | First read after the start, at the latest |
|---|---|---|
| 0 | 3.2 minutes | |
| 1 | 3.2 minutes | 0.1 minutes |
| 20 | 3.6 minutes | 2.4 minutes |
| 40, and 20 of them have a feed with no answer | 3.8 minutes | 3.0 minutes |

- **Exceptions to the 2 minutes:**
  - A feed that shows another game is read again after 10 minutes.
  - The program stops reading a game 4 hours after its listed tipoff. The website's file has a later final.
  - A game with no tipoff time gets no more reads after its feed moves on to another game. The website's file then has the final.
- **Judgment calls:**
  - A wait of 5 minutes for a game with no time. It is the wait of the page for a game that has a time and no score yet. With 2 minutes, the longest time for all games was 4.0 minutes in the last row, and with 10 minutes 3.4 minutes. Claude decided.
  - A limit of 2 minutes. At that limit, 40 checks a minute serve 80 games. Claude decided.
  - The game that is due the longest comes first. Claude decided. With the order of the page, 28 of the 144 games waited more than 5 minutes, and one waited 57 minutes.

## Implementation notes

The code is in the local branch `trial/008-live-card-reads` at 5d3985b278ad9e07f8a63fef2451a34ae7213bf5. It is one commit on `origin/main`.

The code of spec 007 is on `main`, from its steps 1 and 2. Its step 3 waits for the games of 2026-12-28. Spec 008 must be on `main` before those games. So it does not wait for 007.

- `live_card.js` replaces `nextCheck()` and `dueOrder()` of the page, as it already replaces `check()`. `dueOrder()` is the sort of `tick()`, moved to a function.
- `refreshSlate()` of `live_card.js` sets the next read again when the tipoff time of a game changes.
- The statement `const SD=11,RANK_SPAN=409,OWN_FOLDER='wbball';` has the numbers of women's basketball. `SD` is the spread of the margin, and `RANK_SPAN` is the last rank minus 1. `OWN_FOLDER` is the feed folder.
- `--sport '{"marginSd": 12.88, "teams": 402, "folder": "mbball"}'` replaces that statement for a run. Without the option, the program reads women's basketball. A game id does not have the sport. So another sport needs its own `--source`, `--out`, and `--state`, and the help of the option says so.
- `probeFeeds()` tries the school's main folder last. It used `wbball` for each sport. A men's game could then get the score of a women's game of the same two schools on that day. It now uses `OWN_FOLDER`.

## Validation

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| The tests of the program, the page model, and the card files | A long wait, a game with no reads, a wrong period, a wrong number of teams, or a changed number of the page | `uv run --with pytest --with beautifulsoup4 --with pillow pytest tests/test_live_card.py tests/test_live_model.py tests/test_card_files.py tests/test_build_site.py -q`, 145 tests, about 90 seconds. They play whole nights in simulated time | 145 passed | `build_site.py`, `live_card.py`, `live_card.js`, `tests/test_live_card.py`, `tests/fixtures/sidearm_full_men_asbury.json` |
| The old rule in the README | The README still says that the program reads a feed as often as an open page. That text is on `origin/main` one time | `grep -c "no more often than one open page" README.md` | 0 | `README.md` |

## Trial plan

- **Question that the trial answers:** whether a limit of 2 minutes is enough when 102 games are on at one time
- **Base commit and data:** 5ca624a and the 144 games with a feed on 2026-12-05
- **Checks that decide it:** the longest time between two reads of each game, in simulated time
- **Decision that changes with the answer:** the order of the reads
- **Answer:** no. With the order of the page, one game waited 57 minutes. The game that is due the longest is now read first

## Review plan

- **Questions for the reviewer:**
  - Can a game in progress still wait an hour, or never get its final?
  - Did the web page change its reads or its interest score?
  - Can a men's game get the score of a women's game?
- **What the reviewer gets:** this spec and the trial branch
- **A second review is necessary if:** a fix changes the order or the time of the reads

## Steps

Finish them before 2026-12-28 at 1:00 PM ET, when the next women's games start. Do not start them while `lsof -t logs/live_card_state.lock` prints a process: that program keeps the old code until its night ends.

- [x] 1. Push the code
  - Action: run `git worktree add WORK trial/008-live-card-reads`, with `WORK` as a new folder in the scratchpad. In `WORK`, run `git fetch origin` and `git rebase origin/main`. Run the first check of **Validation**, then `git push origin HEAD:main`. In the main checkout, run `git merge --ff-only origin/main`. `tools/dispatch_finals.sh` starts the program from there.
  - Check: `grep -c MAX_WAIT_MS live_card.js` in the main checkout prints 2 or more
- [x] 2. Look at the first night
  - Action: 30 minutes after the first tipoff of 2026-12-28, read `live-card/card/2026-12-28.json` and `logs/live_card.log`.
  - Check: each game with a feed that shows it has the score of its statistics page. The log has no fault

## Rollback

`git revert --no-edit HASH`, the first check of **Validation**, and `git push origin HEAD:main`. If the men's job of d3-bball-npi spec 083 runs, first stop it: `launchctl bootout gui/$(id -u)/com.scottpeterson.d3-live-mbb`, then `lsof -t ~/projects/d3-bball-npi/live-card/mbb/state.lock | xargs kill`. It needs the option `--sport`. In the main checkout, run `git merge --ff-only origin/main`, then `lsof -t logs/live_card_state.lock | xargs kill`. That command stops the program and its Node process. The next run of `tools/dispatch_finals.sh` starts the old code.

## Results

- `HASH`: `c8606eb1db508f2f1f0a0b9d51dda05d4f1b27dc`. The patch is equal to the trial
- 145 tests passed. The old rule is not in `README.md`
- Step 2, 2026-12-28: three games had the score of their feeds. At 18:41:47 UTC, Amherst 27, LaGrange 12 on `www.tonightind3wbb.com` was the score of the school's feed. At 19:03:13 UTC, Ripon 36, UW-Platteville 33 (7:00, 3rd quarter) in the live card file was the score of the feed at 19:03:15. At 19:05:03 UTC, DePauw 7, Mount St. Joseph 2 was the score of the feed at 19:05:04, with a clock of 6:08. `logs/live_card.log` has 0 lines with `fault` and 0 with `TypeError`
