<!-- ste-allow: NNN, ET, JSON, URL, UTC, HASH, WORK, MAIN, MBB, WBB -->

# 019: Every score source for each sport

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: it changes a contract that another repository reads, and it opens pages in Chrome
Fixes a fault: yes
Depends on: nothing
Checked against commit: a4dc5d56d093624a86039e29ee4a9134ee9041eb
Trial: `trial/019-every-score-source-for-each-sport` at 66fd6f87e1d57f17b455f63d421422a74f7fe57d
Open doubts: none
Reviewed at: c4d245c4f71bcc67c27b123b374d9656b3e612da
Not reviewed again: the new tests of `tests/test_read_other_sport.py` fail on the reviewed commit and pass on the trial (10 of 27)

## Outcome

A program of another sport gets scores from the same pages as the women's games, with the same functions and rules. These pages are Presto box scores, StatBroadcast game pages, and StatBroadcast event pages. The program also gets the address behind a short link.

## Request

Scott, 2026-12-29: "we need to make sure the exact same men's live score fetching logic and functionality is in place as women's have".

## Scope

- **Included:** the sources above in `tools/read_other_sport.py`, the sport of an event page in the extension and the receiver, the reload time from the interest score, and one Presto limit for all sports
- **Included for both sports:** the calendar page of a school, whose rows have the form `12-29-26 ... MBB`, and a box score page on d3hoops.com
- **Excluded:** the program that calls the script for men's games. Spec 114 of `d3-bball-npi` changes it
- **Excluded:** the Sidearm list of all live games. On 2026-12-29 it had 1 women's game
- **Files and components:**

```text
 README.md                         |   4 +-
 fetch_data.py                     |  17 ++--
 tests/test_fetch_data.py          |   4 +-
 tests/test_read_other_sport.py    | 170 ++++++++++++++++++++++++++++++++++++++
 tools/chrome_reader/content.js    |  30 +++++--
 tools/chrome_reader/manifest.json |   4 +-
 tools/chrome_receiver.py          |  52 +++++++++---
 tools/open_game_tabs.py           |  14 ++--
 tools/read_other_sport.py         | 116 +++++++++++++++++++++-----
 9 files changed, 350 insertions(+), 61 deletions(-)
```

## Acceptance

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| A Presto page gives the score of a men's game | `test_a_presto_page_gives_the_score_of_a_mens_game` | `KeyError: 'id'` | Adrian at Bluffton: `15`, `21`, `13:10 1st half` |
| An event page leads to the men's game, and the women's game keeps its own page | `test_an_events_page_leads_a_mens_game_to_its_own_page` | No tab opens | The men's tab goes to broadcast 691457 |
| The extension finds the row of the sport on a tournament page and on a calendar page | `test_the_extension_finds_the_row_of_the_sport_of_the_tab` | It finds only a row with "Women's Basketball" | `mbb` finds the men's row, no sport finds the women's row |
| A short link gives its address, and a link with an error stops after 3 tries | `test_a_short_link_gives_its_address_and_stops_after_three_faults` | The output has no `link` | 1 request and 3 requests |
| Slow short links do not use the 60 seconds of the script | `test_slow_short_links_wait_for_the_next_run` | No short link is read | No new link starts after 15 s |
| A Presto page of another date gives nothing | `test_the_page_of_a_game_is_one_that_chrome_can_read` | `KeyError: 'id'` | No page for 2026-12-30 |
| The men's page keeps its sport when StatBroadcast drops the end of its URL | `test_an_events_page_leads_a_mens_game_to_its_own_page` | No tab opens | The read has the sport `mbb` |
| Presto writes overtime itself | `test_a_presto_page_writes_its_own_overtime_and_can_have_no_clock` | `KeyError: 'id'` | `02:10 OT` stays, and `Q2` is `2nd half` |
| The interest score of a men's game sets the reload time of its tab | `test_the_interest_score_of_a_mens_game_sets_the_reload_of_its_tab` | Each men's tab is `warm` | `hot` from 40, `cold` below 15 |
| All Presto tabs together send at most 6 requests a minute | `test_the_presto_tabs_of_all_sports_share_six_requests_a_minute` | Each tab has its own time | 23 warm tabs and 1 hot tab: 250 s and 125 s |

## Risks and limits

- **Existing behavior at risk:** the women's tabs use `open_game_tabs.py`, `chrome_receiver.py`, and the extension. Without `sport`, their keys and URLs do not change. A women's Presto tab reloads less often only while all open tabs together need more than 6 requests a minute
- **Not covered, and why:** only Scott can load version 1.4, so no test opens a real event page with it. The test uses the text of two real pages of 2026-12-29
- **Not covered, and why:** a calendar page shows 10 rows. A game after the tenth row of the month is not found
- **Not covered, and why:** the direct requests of `fetch_data.py` to Presto, and the first load of each tab, are not in the shared count
- **Not covered, and why:** I found no men's overtime page of Presto. The test uses the form `02:10 OT`
- **Same as the women's games:** an event page with no row for the game closes after about 1 minute and opens again after 4 minutes. At a neutral site, a Presto page with no player lines decides which team is home
- **Until Scott loads version 1.4:** version 1.3 looks for a women's row, so the script opens no event page for a men's game. Version 1.4 names its version in each message. The script reads that name. All other sources work
- **Judgment calls:**
  1. The shared limit. If the open Presto tabs of both sports together need more than 6 requests a minute, each reload time gets longer by the same factor. Scott, 2026-12-29: "yes definitely". Without it, Presto blocks all tabs for about 10 minutes. The largest known day is 2027-01-16, with 46 Presto games. If all of them are open and warm, each tab reloads after 7 minutes 40 seconds. With today's times it is 3 minutes. A game with more interest still reloads more often than one with less

## Implementation notes

The code is on the trial branch. These rules are not visible in it:

- The same two schools can play a women's and a men's game on one day. The record of an event page has the sport at its end, for example `...?gid=msap#Belhaven|MUW|mbb`.
- The sides of a Presto box have no code. For that reason, `feed_is_game()` and `oriented()` of the women's games decide which team is home and whether the page shows the game.
- `d3hoops.com/seasons/.../boxscores/` is a Presto box score that `open_game_tabs.py` already opened. No script read it. The tab stayed open.
- The file `logs/chrome_reads.json` has the new field `reader`: the version of the extension that sent the last message. It is `null` for version 1.3.

## Data contract

The script prints one JSON object. Each key is the `id` of a game in the slate. A game with nothing new has no key.

| Field | Source | Type and unit | Can be empty | Real example |
|---|---|---|---|---|
| `final` | The page | `[home, away]` points | Yes | `[84, 66]` |
| `snapshot` | The page | `home`, `away` points, `status` text, `at` UTC time | Yes | `{"home": 15, "away": 21, "status": "13:10 1st half", "at": "2026-12-29T19:10:52+00:00"}` |
| `link` (new) | The `Location` of the short link | The address behind the `link` of the slate. Only if it differs | Yes | `https://stevensducks.com/sidearmstats/mbball/summary` |

The script reads the interest score from `live/DATE.json` in the folder next to the folder of the slate.

## Verified facts

| Fact | Source | How much was checked |
|---|---|---|
| The installed extension and receiver read men's Presto pages | `logs/chrome_reads.json`, 2026-12-29 2:10 PM ET: Waynesburg 66, Wittenberg 84 (`Final`), and Adrian 21, Bluffton 15 (`13:10 Q1`). The trial gives both scores with the home team first | 2 pages |
| 12 of the 72 men's games of 2026-12-29 have a page for this script. Before, 2 had one | The trial, on the slate of 2026-12-29 | Each game |
| A calendar page has rows such as `12-29-26`, `Belhaven 25, MUW 10 (PRD 1 10:45)`, `MBB`. The button goes to `stats.statbroadcast.com/broadcast/?id=696450` | Chrome, 2026-12-29, `schedule.php?live=1&gid=msap` | 1 school |
| A tournament page has rows such as `Dec 29 Emmanuel (MA) vs. Skidmore`, `Men's Basketball` | Chrome, 2026-12-29, `central.php?tid=886` | 1 tournament |
| Presto answers with a challenge after about 6 requests a minute from one address | `README.md`, 2026-11-08 | Not measured again |
| 47 of the men's schools have a Presto site. On 2027-01-16 they are home in 24 men's and 22 women's games | `games.txt` of both sports | Each Saturday of January and February 2027 |

## Validation

The search `git grep -l -e follow_key -e open_tabs -e to_open -e reload_ms -e tab_tier -e RELOAD_MS -e unshorten -- tests` gives 4 files, and all of them are below. The output of the trial is `019-data/tests.txt`.

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| The men's pages and the shared parts | Wrong side, wrong row, wrong page, too many requests | `uv run --quiet --with beautifulsoup4 --with pytest --with pillow python3 -m pytest tests/test_read_other_sport.py tests/test_open_game_tabs.py tests/test_chrome_receiver.py -q` (43 tests) | `43 passed` | `tools/chrome_receiver.py`, `tools/chrome_reader/content.js`, `tools/chrome_reader/manifest.json`, `tools/open_game_tabs.py`, `tools/read_other_sport.py` |
| The women's reads | A women's score or tier that changes | `uv run --quiet --with beautifulsoup4 --with pytest --with pillow python3 -m pytest tests/test_fetch_data.py -q` (194 tests) | `194 passed` | `fetch_data.py`, `tools/` |
| Shift left: spec 021 reports each game after tipoff with no score | A source that no program reads. On 2026-12-29, Waynesburg at Wittenberg had no score for 2 hours. The second place is Alfred at Penn St. Brandywine | A check of spec 021 | It names both games | The live files |

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | The next run of `update.yml` passes | The run fails because of this change |
| Restart the receiver on this Mac | Not needed: `dispatch_finals.sh` does the same after each change | Step 1 is done | The receiver answers | It does not answer after 1 minute |

`WORK` is a new worktree in the scratchpad. `MAIN` is `~/projects/tonight-d3wbb`.

- [x] 1. Push the code
  - Action: run `git branch -m trial/019-every-score-source-for-each-sport spec/019-every-score-source-for-each-sport` and `git worktree add WORK spec/019-every-score-source-for-each-sport`. In `WORK`, run `git fetch`, `git reset --soft a4dc5d56d093624a86039e29ee4a9134ee9041eb`, make one commit, and run `git rebase origin/main`. Run the two commands of **Validation**.
  - Action: in `MAIN`, run `git fetch origin`, then `git rev-list --left-right --count main...origin/main`. The first number must be 0. If it is not, set the status to `Blocked`. In `WORK`, run `git push origin HEAD:main`. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main` in `WORK` and push again, 5 times at most. Then set the status to `Blocked`. Write the full hash under **Results**. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`.
  - Check: `gh run list --workflow update.yml --limit 3` shows a run that started after the push. It ends with `success`. The runs start on a schedule: each 20 minutes from 6 PM ET, on weekends from noon, and at 6 AM, noon, and 4 PM
- [x] 2. Restart the receiver
  - Action: run `launchctl kickstart -k gui/$(id -u)/com.scottpeterson.tonight-d3wbb-reader`
  - Check: after 1 minute at most, `curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:8787/read` prints `403`
- [x] 3. Tell Scott to load version 1.4 of the extension
  - Action: write to Scott: "Open `chrome://extensions` and click the reload button of Tonight in D3 WBB reader." The spec is `Done` without this click
  - Check: the message is sent

## Rollback

In `MAIN`, run `git fetch origin`, `git merge --ff-only origin/main`, `git revert --no-edit HASH`, and `git push origin main`. If GitHub rejects the push, run `git pull --rebase` and push again. Then do step 2. `HASH` is the commit of step 1. If spec 114 of `d3-bball-npi` is live, revert it first.

## Trial plan

- **Question that the trial answers:** do the women's functions read men's pages, and which kinds of event pages does the extension understand?
- **Base commit and data:** `a4dc5d56d093624a86039e29ee4a9134ee9041eb`, and the pages of 2026-12-29
- **Checks that decide it:** the new tests, and the script's functions on the slate and the reads of 2026-12-29
- **Decision that changes with the answer:** whether the men's games can use the women's functions with no copy
- **Answer:** yes. The calendar page needed a new rule for both sports

## Review plan

- **Questions for the reviewer:** can a women's score or tab change, can a men's score be on the wrong side or from another game, can a tab open again and again, and can the shared limit stop a tab from reloading?
- **What the reviewer gets:** this spec, `019-data/tests.txt`, and the trial branch
- **A second review is necessary if:** a fix changes a rule of a score, a tab, or the limit

## Results

- Commit `f27e16b6aa8b6790409563c38191c74260ba9a87`. The files are identical to the trial. No file of **Scope** changed on `origin/main` after the base commit.
- Tests: 43 and 194 passed.
- Build 52662935954 has the commit and ended with `success`. I started it with `gh workflow run`, because the schedule had no run between 9:20 and 9:27 PM ET.
- The receiver restarted and answered `403` in 4 seconds.
- Version 1.4 of the extension waits for Scott's click, as the spec says. Until then, Rhodes at Union (men's) had no score, because its page is an event page.

## Lessons

None.
