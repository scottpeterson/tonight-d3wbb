<!-- ste-allow: MAIN, WORK, HASH, JSON, UTC, API, PATH, MB, KB, ESPN -->

# 007: Write live scores to the card files

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: it changes a contract that another repository reads, and it starts a program that runs during games
Depends on: nothing
Checked against commit: 8eed56a1dbaaa2643c5a19d80a314817bf4347e7
Open doubts: none
Trial: `trial/007-live-card` at d4863ae7af41f3fbe02d5912dedf0b59976b3ede

## Outcome

During games, a card file on the Mac has the state of each game. A game in progress also has its score, period, and clock, with the values of the website. **Not covered** lists the games with no live score. A tool that publishes card files can then show live scores in the phone app.

## Request

Scott, 2026-12-26: "The app should function just the way the website functions where new data is always being pushed to it, right?"

Scott, 2026-12-26: "It should be given a data payload that indicates that the game is either not started in progress or um complete."

## Scope

- **Included:**
  - A program that reads the live feeds
  - `status` in the site's card files
  - The start of the program by the 5-minute job
  - A notification after repeated faults
- **Excluded:**
  - The upload to the API and the choice between the two card files. Spec 001 of `d3-bball-npi` has them, game by game. If the saved card has a final, it wins. If not, the live card counts, for 1 hour with no new read. A score with `over` stays until the saved card has the final
  - A change of the phone app. It ignores the new fields until its own spec reads them
  - Live scores of other sports
  - The quarter scores and the chart plays of a new final. The next site build adds them, as it does now
- **Files and components:**

```text
 .gitignore                    |   1 +
 README.md                     |  17 +++
 build_site.py                 |  10 +-
 live_card.js                  | 155 +++++++++++++++++++++++++
 live_card.py                  |  78 +++++++++++++
 tests/test_card_files.py      |   3 +-
 tests/test_live_card.py       | 262 ++++++++++++++++++++++++++++++++++++++++++
 tests/test_start_live_card.py |  78 +++++++++++++
 tools/dispatch_finals.sh      |   5 +
 tools/start_live_card.sh      |  54 +++++++++
 10 files changed, 658 insertions(+), 5 deletions(-)
```

## Acceptance

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| The site's card files have a state | `python3 -c "import json; print(json.load(open('docs/card/2026-12-22.json'))['games'][0].get('status'))"` after a site build | `None` | `final` |
| A game before, during, at halftime, in overtime, and final | `test_a_game_from_before_tipoff_to_an_overtime_final` | The program does not exist | `scheduled`, then `live` with `1st quarter` and `5:00`, `Halftime` and `null`, `Overtime` and `2:30`, then `final` with 66 and 71 |
| A postponed or canceled game | `test_a_postponed_game_is_scheduled` | The program does not exist | `status` is `scheduled`, `off` is `Postponed`, and there is no `live` |
| A game that ended with no confirmed final | `test_a_feed_of_another_game_gives_no_score_and_then_final_pending` | The program does not exist | `status` is `live`, `over` is true, and `period` is `Final pending` |
| A game with no `feed` and a Presto link | `test_a_presto_game_gets_the_saved_score_and_no_request` | The program does not exist | The score of `docs/live/`, and 0 requests |
| A game with a Presto `feed` | The same test | The program does not exist | `scheduled`, and 0 requests |
| A game that the slate gets during the night | `test_a_game_that_joins_the_slate_during_the_night_is_live` | The program does not exist | `live` with 30 and 20 |
| The 5-minute job starts the program | `test_dispatch_starts_it_in_the_season` | The job does not start it | 1 start in December, and 0 in July |
| The present phone app reads the file | Read `WebsiteScoresRepository.kt` in `d3-statlab-app` | It has `ignoreUnknownKeys = true` | No change is necessary |

## Risks and limits

- **Existing behavior at risk:**
  - `docs/card/`, which the phone app reads. Each game gets one more field
  - `tools/dispatch_finals.sh`, which starts the site's update runs. The new line runs first, and the start script returns before the program ends
  - The hosts of the feeds. The program adds the requests of one more open page
- **Not covered, and why:**
  - No run has read a real feed during a game. 2026-12-26 had no games. Step 3 checks it
  - If the Mac sleeps or is off, there is no live file. The site's card file then has the values from before tipoff
  - The Mac can stop during a game and start again more than 4 hours after its tipoff. The program then has no game to read, so the live file keeps the old score. The API drops that score 1 hour after the last read, by spec 001 of `d3-bball-npi`. The site's card file has the final later
  - A game with a Presto `feed` has no live score, 11 of 2,023 games. `write_live()` omits each game with a `feed`, so `docs/live/` has no score of it. The game is `scheduled` until the slate has the final. The browser reads that feed itself
  - A game with no tipoff time does not start the program by itself. The slates have 5 such games of 2,023. If the program runs for another game, it reads that game too
  - A StatBroadcast game has a live score only if a job of the Mac saved one in `docs/live/`
  - The program uses the page functions of the checkout. If the website changes and nobody updates the checkout, the values can differ
  - The page's budget of 40 reads a minute does not include its search for the other courts of a host. One replay had no usable feed for 159 of 161 games. The page and the program then both made about 120 requests in one minute
- **Judgment calls:** Claude, the main conversation, chose each answer on 2026-12-26
  - A postponed game: `scheduled` with `off`, as the page lists it under **Not started**. A fourth state would need an app update
  - A game with no confirmed final: `live` with `over`, so that a mark for live games can omit it
  - `updated`: the read that first gave the present values. The time of each read would write the file again after each read

## Implementation notes

- **`build_site.py`:** `CARD_STATUS_JS` has one function, `cardStatus(final, live)`. `card_values()` and `live_card.js` both call it. If Node fails, `card_values()` uses the slate's `final`
- **`live_card.py`:** joins the functions of `LIVE_JS` with `js_part()` and starts Node. A lock file stops a second copy with exit code 75. Node keeps the lock, so it stays if only Python stops
- **`live_card.js`:** takes the place of the browser. It gives the page's functions `fetch`, `localStorage`, and `render`. The poll times, the halftime rule, and the final rules are those of the page
  - Each request has a limit of 10 seconds, and a game has one read at a time
  - A `ReferenceError` is a fault of the code and stops the program with exit code 1. A `TypeError` goes to the log one time for each game. The program then continues. One school's feed in an unknown form gives a `TypeError`, and it must not stop the scores of the other games
  - The page adds no game to an open board. After each read of the slate, the program adds the games that it does not know
  - `localStorage` is `logs/live_card_state.json`, so a restart keeps the finals that a feed showed
  - `periodText()` changes the page's text `6:40 Q3` to `3rd quarter` and `6:40`. A text in another form becomes the period
- **`tools/start_live_card.sh`:** starts the program in a new session. When a launchd job ends, launchd stops the other processes of its group
- **`tools/dispatch_finals.sh`:** one line before the choice of the mode, for the 5-minute job in November to March. The 2-minute job does not start the program

## Verified facts

| Fact | Source | How much was checked |
|---|---|---|
| A feed is Sidearm or Presto. ESPN feeds exist in the page and in no slate | `docs/slates/` | All 2,023 games: 1,808 Sidearm, 11 Presto, 204 with no feed |
| A postponed or canceled game has no score | `docs/slates/` | All 7 games with `off` |
| The program makes no more requests than one open page | A replay of 2026-12-05 in simulated time, with simulated feeds | 161 games: 1,690 requests, and 1,800 for the page. Both had 40 at most in one minute. The page also read 2 Presto addresses |
| The work of one cycle of 5 seconds is short | The same replay, without the network | Median 1.2 ms, maximum 222 ms |
| `node` and `uv` are found with launchd's `PATH` | `tools/start_live_card.sh --wait` with `env -i` and `PATH=/usr/bin:/bin:/usr/sbin:/sbin`: exit code 0 | One run on a day with no games. It ended before a file was written |
| The app ignores unknown fields | `data/src/commonMain/kotlin/com/thed3statlab/app/data/WebsiteScoresRepository.kt`, line 45, at `3b896db` | The one reader of the card files |

## Data contract

`live-card/card/DATE.json` has the fields of `docs/card/DATE.json`. `README.md` describes them. These fields are new. The writer of the live fields is `live_card.js`.

| Field | Source file, column, and writer | Type and unit | Can be empty | Conversion | Real example |
|---|---|---|---|---|---|
| `status` | `cardStatus()`, for the site's files and the live file | `scheduled`, `live`, or `final` | No | None | `final` |
| `final` | The site's card file, or the feed under the page's rules | Two numbers, home first | `null` unless `status` is `final` | None | `[61, 65]` |
| `live` | The feed, or `docs/live/` | Object | The field exists only if `status` is `live` | None | See the next lines |
| `live.score` | The feed | Two numbers, home first | No | The page puts the sides in the order of the schedule | `[44, 36]` |
| `live.period` | `statusText()` of the page | Text to show | No | `periodText()` | `3rd quarter` |
| `live.clock` | `statusText()` of the page | Text to show | `null` between periods and for a sport with no clock | `periodText()` | `6:40` |
| `live.over` | The page's `Final pending` state | True or false | No | None | `false` |
| `live.updated` | The read that first gave these values | UTC time | No | None | `2026-12-05T19:55:25.000Z` |
| `live.interest` | `interest()` of the page | Object with `rating`, `poll`, and `npi`, 0 to 100 | `null` for a sport with no interest score | None | `{"rating":22.8,"poll":23.7,"npi":21.4}` |

The order of the games is that of the site's card file.

## Failure and recovery

| Condition | What the software does | How it is tested |
|---|---|---|
| One feed fails or does not answer | The read ends after 10 seconds. The other games continue | `test_a_feed_that_fails_does_not_stop_the_others` |
| It runs twice | The second copy stops with exit code 75 | `test_a_second_copy_stops_at_once` |
| The program ends with a fault | launchd counts 5 minutes from the end of the last run. The next start is 5 to about 14 minutes later. The second fault and then each twelfth fault give a notification | `test_the_second_fault_and_then_each_twelfth_give_a_notification` |
| The site does not answer at the start | Exit code 75 with a line in the log. The next cycle tries again, with no notification | Not tested. The branch is one line |
| The program stops in the middle of a write | The program renames only a finished file. A reader sees the earlier file | `test_a_game_from_before_tipoff_to_an_overtime_final` reads only renamed files |
| The feed shows the next game after a restart | The final from `logs/live_card_state.json` stays | `test_a_restart_keeps_a_final_that_the_feed_no_longer_shows` |
| A feed has an unknown form, or the code has a fault | A `TypeError` goes to the log. The other games continue. A `ReferenceError` ends the program with exit code 1 | `test_a_fault_of_the_code_stops_the_script_and_a_strange_feed_does_not` |
| The last file cannot be written | A line in the log and exit code 1. The next start writes the file, if a game is still due | `test_the_script_ends_with_a_fault_if_the_last_file_cannot_be_written` |
| The log grows | A start cuts a log of more than 1 MB to 500 KB | `test_a_large_log_keeps_its_last_part` |

## Trial plan

- **Question that the trial answers:** can one program use the page's scheduler and give the page's values? Can it do so with no more requests than one open page?
- **Base commit and data:** `origin/main` at 8eed56a1dbaaa2643c5a19d80a314817bf4347e7, the slates in `docs/slates/`, and `tests/fixtures/sidearm_full_nyu.json`
- **Checks that decide it:** the tests of **Validation**, and the replay of 2026-12-05
- **Decision that changes with the answer:** a program on the Mac, or a second reader with its own rules
- **Answer:** yes. The program made 1,690 requests and the page 1,800. The tests found each of 25 planted faults. Two of them needed a better test first. The review then found 9 more points, under **Results of the review**

## Review plan

- **Questions for the reviewer:**
  1. Can the new line in `tools/dispatch_finals.sh` stop or delay an update run of the site?
  2. Can a game have the wrong state for a long time, for example `live` after the program stopped? At the end, the program writes `over` for each unfinished game. After a crash, the file keeps its last values until the next start
  3. Does a public file have a private detail?
- **What the reviewer gets:** this spec, the trial branch, and the test output under **Validation**
- **A second review is necessary if:** a fix changes the polling, the contract, or the start from the 5-minute job

### Results of the review

One reviewer read the spec and the trial on 2026-12-26. The corrections are in the trial commit and in this file. The three new tests fail on the trial commit before the review, `9131fc18`.

| | Finding | Result |
|---|---|---|
| 1 | The rule of the uploader differed from spec 001 of `d3-bball-npi` | The text has the rule of spec 001 |
| 2 | A game with a Presto `feed` never gets a live score | Stated under **Not covered**. The test uses a game with no `feed` |
| 3 | Step 3 compared the site's finals with themselves | It uses the finals that the program read from feeds |
| 4 | A game that joins the slate during the night was never live | Corrected, with a test |
| 5 | A fault of the code in a feed read was not visible | A `ReferenceError` ends the program. A `TypeError` goes to the log and does not end it. Node also gives a `TypeError` for a failed connection. The program changes that one to a plain error |
| 6 | Step 3 did not check the fault count | It checks `logs/live_card.faults` and the log |
| 7 | A failed last write left the program running | It ends with exit code 1, with a test |
| 8 | The time to the next start was wrong | 5 to about 14 minutes |
| 9 | A Mac that starts long after a game was not described | Stated under **Not covered** |

## Validation

The first two checks passed on the trial commit on 2026-12-26: 29 and 7 tests. The third passed with 25 tests before the review. No line that it reads changed after that. If the rebase changes a file in the last column, run that check again. `P` is `uv run --with pytest --with beautifulsoup4 python3`, a Python with the two packages of the tests.

The search `git grep -l -e build_site -e dispatch_finals -- tests` prints 6 files. `test_build_site.py`, `test_card_layout.py`, `test_hope.py`, and `test_live_model.py` read functions of the page that this change does not touch.

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| Live values | A wrong state, score, period, or final. A read of Presto. A program that never ends | `P -m pytest tests/test_live_card.py -q`, 29 tests, 36 s | `29 passed` | `live_card.py`, `live_card.js`, `build_site.py` |
| Start | launchd stops the program with the job. A fault with no notification. A start out of season | `P -m pytest tests/test_start_live_card.py -q`, 7 tests, 8 s | `7 passed` | `tools/start_live_card.sh`, `tools/dispatch_finals.sh` |
| The site's files | A missing or wrong `status` | `P -m pytest tests/test_card_files.py -q`, 25 tests, 10 s | `25 passed` | `build_site.py` |
| Real games | A real feed that the fixtures do not show | Step 3 | As in step 3 | All of the above, with the real feeds |

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | Steps 1 and 2 | A check of step 2 fails for 30 minutes |
| Start of the program by the launchd job that exists | Not needed: the job itself does not change | Step 1 | Steps 2 and 3 | Step 3 finds a wrong score |

`WORK` is the worktree of the `spec/` branch, a new folder in the scratchpad. `MAIN` is the main checkout. launchd runs the script of `MAIN`.

- [x] 1. Push the code
  - Action:
    1. Run `git branch -m trial/007-live-card spec/007-live-card`, `git worktree add WORK spec/007-live-card`, and, in `WORK`, `git rebase --onto origin/main 8eed56a1dbaaa2643c5a19d80a314817bf4347e7`. If a worktree of the trial already has the branch, use that worktree as `WORK`.
    2. In `MAIN`, run `git fetch origin`, then `git rev-list --left-right --count main...origin/main`. The first number must be 0. If it is not, `main` has a local commit that is not on GitHub. Set the status to `Blocked`.
    3. In `WORK`, run `git push origin HEAD:main`.
    4. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main` in `WORK`, then push again. The Mac's jobs push every few minutes. After 3 rejected pushes, set the status to `Blocked`.
    5. Write the output of `git rev-parse HEAD` in `WORK` under **Results**.
    6. In `MAIN`, run `git merge --ff-only origin/main`. If git refuses the merge, write the name of the file under **Results**, and set the status to `Blocked`. A later session continues with this action and does not push again.
  - Check: in `WORK`, `git fetch origin` and `git merge-base --is-ancestor HEAD origin/main` exit 0
- [x] 2. Check the site's card files and the job
  - Action: run `date -u +%FT%TZ`, then `gh workflow run update.yml -f mode=finals`. Run `gh run list --workflow update.yml --limit 5 --json databaseId,createdAt,status`. Take the oldest run whose `createdAt` is after the printed time, and run `gh run watch NUMBER --exit-status`. An earlier run can have the old code. If GitHub cancels the run for a newer one, take the newer one
  - Check:
    1. `curl -s "https://www.tonightind3wbb.com/card/2026-12-22.json?t=$(date +%s)" | python3 -c "import json,sys; print({g['status'] for g in json.load(sys.stdin)['games']})"` prints `{'final'}`. The server can send an old copy for 10 minutes, so repeat a failed check each 5 minutes
    2. In `MAIN`, `tail -3 logs/dispatch.err` has no line about `start_live_card.sh`, and `find logs -name live_card.log` prints the file after the next run of the job
- [x] 3. Check the first real games, on 2026-12-28. The first tipoff is 18:00 UTC, 1:00 PM Eastern. The night has 14 games
  - Action: 30 minutes after the first tipoff, read `MAIN/live-card/card/2026-12-28.json` and open `https://www.tonightind3wbb.com` in a browser. When `logs/live_card.log` has `done:` for 2026-12-28, run the command below in `MAIN`
  - Check:
    1. Take 3 games with a score on the page, or all of them if there are fewer. The score is the same. The period and the clock are the same, or differ by one read. The two read the feed at different times
    2. `find logs -name live_card.faults` prints nothing, `grep -c fault logs/live_card.log` prints 0, and `grep -c TypeError logs/live_card.log` prints 0. For a `TypeError`, compare the feed of that game with the page
    3. The command compares each final that the program read from a feed with the site's card file. It prints `0 different`. The number of finals is above 0. The live file takes the final of the site when there is one, so it is no evidence

```bash
curl -s "https://www.tonightind3wbb.com/card/2026-12-28.json?t=$(date +%s)" | python3 -c "
import json, sys
site = {g['id']: g['final'] for g in json.load(sys.stdin)['games'] if g['final']}
state = json.load(open('logs/live_card_state.json'))
read = json.loads(next(v for k, v in state.items() if k.endswith('-finals')))
live = {i: x['score'] for i, x in read.items() if i.startswith('2026-12-28')}
both = [i for i in live if i in site]
print(len(both), 'finals of', len(live), 'from feeds,', sum(live[i] != site[i] for i in both), 'different')"
```

## Rollback

1. In a worktree of `origin/main`, run `git revert --no-edit HASH`, with the hash under **Results**. Run `P -m pytest tests/test_card_files.py -q`, which has the same 25 tests. Then push with `git push origin HEAD:main`, and run `git merge --ff-only origin/main` in `MAIN`.
2. Stop the program that runs. In `MAIN`, run `lsof -t logs/live_card_state.lock | xargs kill`, then `lsof -t logs/live_card_state.lock`, which must print nothing. Both Python and Node have the lock file open, so the first command stops both.
3. Delete `live-card/card/` in `MAIN`, so that no tool reads an old live file. The next site build writes the card files without `status`.

## Cleanup

| What the work starts or creates | How to stop or delete it | How to confirm it is gone |
|---|---|---|
| The worktree `WORK` and the branch `spec/007-live-card` | `git worktree remove WORK`, then `git branch -d spec/007-live-card` | `git worktree list` |

## Results

- `HASH`: `e96b44881e0d78a68bf86aa4f2e55f3399fe67bd`
- `git range-diff` showed no change to the trial. 29, 7, and 25 tests passed
- Step 2: the update run 52015995767 passed. The live card file of 2026-12-22 has only `final`, and the 5-minute job wrote `logs/live_card.log`
- Step 3, check 1, 2026-12-28: three games had the score of their feeds. At 18:41:47 UTC, Amherst 27, LaGrange 12 on `www.tonightind3wbb.com` was the score of the school's feed. At 19:03:13 UTC, Ripon 36, UW-Platteville 33 (7:00, 3rd quarter) in the live card file was the score of the feed at 19:03:15. At 19:05:03 UTC, DePauw 7, Mount St. Joseph 2 was the score of the feed at 19:05:04, with a clock of 6:08
- Step 3, check 3, 2026-12-28 9:07 PM ET, after the line `done:`: `5 finals of 5 from feeds, 0 different`
- Step 3, check 2: no `live_card.faults` and 0 lines with `TypeError`. `grep -c fault logs/live_card.log` prints 3, and the spec expects 0. The three lines are stops by a signal, at 2:45, 3:11, and 7:02 PM ET, each after a commit to this repository at 2:42, 3:10, and 6:11 PM. The records of 015 and 017 name the stops at 3:11 and 7:02. No record names the stop at 2:45
- Step 3, check 2, 2026-12-28: Scott accepted the three lines as a pass. Each one is a stop by a signal, and none is a crash of the program

## Lessons

- [x] The check allowed no `fault` line for the whole night. The program also writes that line when somebody stops it to load new code, so the check failed with no fault of the program. Goes to: the `/spec` skill, gap 28 of `write.md`
