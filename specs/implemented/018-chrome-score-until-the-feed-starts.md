<!-- ste-allow: MAIN, WORK, HASH, UTC, ET, UW -->

# 018: Show the Chrome score until a feed starts

Status: Done
Repository: tonight-d3wbb
Level: Short
Fixes a fault: yes
Depends on: nothing
Checked against commit: 50201071d39e4c4ee59570b30a85bc27e9dbb1c6
Open doubts: none
Trial: none, Short spec

## Outcome

A game whose StatBroadcast page is open in Chrome has a score on its card from the first minutes, also when a school's Sidearm feed starts late.

## Scope

- **Included:** the score that Chrome reads shows until the feed of the game has a score. The feed then replaces it
- **Included:** the build reads a game from its tipoff. Until now it waits 10 minutes
- **Excluded:** which feed a game gets. WashU's feed started late. After that it worked. On 2026-12-29, two commits that removed such a feed were wrong, and Claude reverted them
- **Excluded:** a game with a feed that has not started and no StatBroadcast page, such as Illinois Wesleyan vs Covenant on 2026-12-29. No source has its score
- **Files and components:** `fetch_data.py`, `build_site.py`, `README.md`, `tests/test_fetch_data.py`, `tests/test_build_site.py`, `tests/test_live_card.py`

## Acceptance

The game is WashU vs Redlands on 2026-12-29, with its tipoff at 18:00 UTC. Its card links `https://www.statbroadcast.com/events/central.php?tid=886`. Its feed is `https://sidearmstats.com/washingtonustlouis/wbball/game.json`, which had not started at 18:06 UTC. Chrome had a score from 18:01 UTC, and the app had none until 18:16 UTC or later.

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| The build runs 7 minutes after tipoff. The feed has not started. Chrome read Redlands 9, WashU 8, `05:39 Q1`, at `2026-12-29T18:06:28+00:00` | `record_finals()` with these values | No `snapshot` | `{"home": 9, "away": 8, "status": "05:39 Q1", "at": "2026-12-29T18:06:28+00:00"}` |
| The live file of a game with a feed and a StatBroadcast link | `write_live()` | The game is not in `games` | The game is in `games`, with its `snapshot` and `tier` |
| The live file of a game with a feed and a Presto link | `write_live()` | Not in `games` | Not in `games` |
| The live card reads that live file, and the feed has `HasStarted` false | `live_card.py` in its test | `scheduled` | `live`, with the score 9 to 8 |
| The feed then has a score of 12 to 10 | `live_card.py` in its test | `live`, 12 to 10 | The same |

## Risks and limits

- **Existing behavior at risk:** games with a feed and no StatBroadcast link, games with no feed, and finals. A final still needs 45 minutes after tipoff, in `final_can_exist()`
- **Readers of `docs/live/`:** the page, `live_card.py`, `tools/chrome_receiver.py` (Presto tabs only), and `tools/dispatch_finals.sh`. The last one pushes the reads every 2 minutes while a hot game is in the file. A close StatBroadcast game with a feed now starts that job, as a game with no feed does
- **A live card program that runs now keeps its old code.** Do not stop it. It reads `docs/live/` while any game with no feed is on, so it shows the new scores in almost all cases. It ends after the last game of the night, and the next start has the new code
- **More requests:** one read of each feed for each build in the first 10 minutes of a game
- **Delay that stays:** the score from Chrome goes through GitHub, which takes 2 to 6 minutes
- **Not covered, and why:** if a feed stops in the middle of a game, the card keeps the last score of the feed. That is the behavior now
- **Checked with these edits:** no existing test of `tests/test_fetch_data.py`, `tests/test_build_site.py`, `tests/test_live_card.py`, or `tests/test_card_files.py` fails
- **Judgment calls:** none. Scott's rule is that each game updates from its own tipoff, and that no game waits after it. The score of a game with no feed follows the same path now

## Implementation notes

- `fetch_data.py`, `record_finals()`: in the list `due`, delete `- timedelta(minutes=10)`. In `read_game()`, delete `not g.get("feed") and` from the condition with `STATBROADCAST`. `read_final()` runs before it, so a finished feed still has priority
- `fetch_data.py`: the docstring of `record_finals()` says that a game the browser cannot follow gets a snapshot. Add the StatBroadcast game whose feed has not started
- `build_site.py`, `write_live()`: a game with a `feed` is in the file only if its `link` has `statbroadcast.com`. A game with no `feed` keeps its rule
- `build_site.py`, `liveWait()` of `LIVE_JS`: a game with a `feed` counts only if it is not `st.live` and its `link` has `statbroadcast.com`. `refreshLive()` does not change: it gives a snapshot only to a game that is not `st.live`, and `check()` deletes the snapshot at the first score of the feed
- `README.md`: two paragraphs say that `docs/live/` has only games with no `feed`. Search for `docs/live/`. Add the StatBroadcast games whose feed has not started

## Validation

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| Shift left: a new test in `tests/test_fetch_data.py`, with row 1 of **Acceptance**. The feed and the 7 minutes each make the old code fail | The build ignores the read | The command below with `tests/test_fetch_data.py`, 194 tests with the new one | All pass. On the old code, the new test finds no `snapshot`. It also fails with only one of the two edits | `fetch_data.py` |
| Add rows 2 and 3 to `test_the_live_file_gives_chrome_read_games_an_interest_tier` | The file has no such game, or it has a Presto game with a feed | The command with `tests/test_build_site.py` | All pass | `write_live()` |
| A new test in `tests/test_live_card.py`, with rows 4 and 5 | The program never polls the live file, or the old snapshot stays after the feed starts | The command with `tests/test_live_card.py` | All pass | `liveWait()`, `refreshLive()`, `check()` |

The command is `uv run -q --no-project --with pytest --with beautifulsoup4 --with-requirements requirements.txt pytest -q FILE`. Run the three files at the same time. A search for `record_finals`, `write_live`, `liveWait`, and `refreshLive` in `tests` finds four files. `tests/conftest.py` and `tests/test_card_files.py` name them only in comments.

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | The next build on GitHub ends with `success` | The build crashes, or a game with a feed has no score that it had before |

`WORK` is the worktree of the `spec/` branch, a new folder in the scratchpad. `MAIN` is the main checkout.

- [x] 1. Push the code
  - Action:
    1. In `MAIN`, run `git fetch origin`, then `git rev-list --left-right --count main...origin/main`. The first number must be 0. If it is not, set the status to `Blocked`.
    2. In `WORK`, run `git fetch origin`, `git rebase origin/main`, and `git push origin HEAD:main`. The jobs push every few minutes, so repeat a rejected push. After 3 rejected pushes, set the status to `Blocked`.
    3. Write the output of `git rev-parse HEAD` under **Results**.
    4. In `MAIN`, run `git merge --ff-only origin/main`.
  - Check: in `WORK`, `git fetch origin` and `git merge-base --is-ancestor HEAD origin/main` exit 0
- [x] 2. Build the site
  - Action: `gh workflow run update.yml -R scottpeterson/tonight-d3wbb -f mode=full`
  - Check: the run ends with `success`. It took 1 minute 52 seconds to 2 minutes 13 seconds on 2026-12-29

## Rollback

In `WORK`, run `git revert --no-edit HASH` and the command of **Validation** on the three files. Then do steps 1 and 2 again.

## Results

- Commit `86da2e6dd7b393137f81b6946ebe4a8522db477c`. Build 52586938270 ended with `success` in 1 minute 49 seconds.
- Tests: 194 in `tests/test_fetch_data.py`, 13 in `tests/test_build_site.py`, 59 in `tests/test_live_card.py`, all passed. On the old code, one test of each file failed. The test of the build also failed with each of the two edits alone.
- Live on 2026-12-29 at 18:37 UTC: the page has the new code. `live/2026-12-29.json` has WashU vs Redlands with 44 to 35 at `00:00 Q2`, read at 18:35:28 UTC. No game with a feed and no StatBroadcast link is in the file.
- `git merge --ff-only` refused at first, because an untracked copy of this spec was in the main checkout. The copy was identical to the file on GitHub.

## Lessons

None.
