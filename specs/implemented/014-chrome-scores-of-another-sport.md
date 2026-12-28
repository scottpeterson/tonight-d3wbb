<!-- ste-allow: JSON, URL, HASH, WORK, MAIN, ET -->

# 014: Chrome scores for a men's game

Status: Done
Repository: tonight-d3wbb
Level: Full
Level because: it opens pages in the user's Chrome, and another repository reads its output
Depends on: nothing
Checked against commit: 3a9acbaec000025e769c773c866642a82f0555c7
Open doubts: none
Trial: `trial/014-chrome-scores-of-another-sport` at 92906f92869d2fe7822acf0964fa144c6b8a0618
Reviewed at: 92906f92869d2fe7822acf0964fa144c6b8a0618

## Outcome

A program of another sport can get the scores of the StatBroadcast pages that Chrome on this Mac reads. The live program takes a new score from its slate each minute.

## Request

On 2026-12-28, the phone app had no score for a men's game whose live statistics were only on StatBroadcast (Cairn at Drexel). Spec 101 of the men's data repository uses this work.

## Scope

- **Included:** a new script `tools/read_other_sport.py`, the sport of a read in `tools/chrome_receiver.py`, the scores of halves in the page's functions, and a slate on this Mac that `live_card.py` reads again each minute
- **Excluded:** StatBroadcast events pages, which list many games. The Chrome extension looks there only for a women's row. A change of the extension needs a click in `chrome://extensions`
- **Files and components:**

```text
 README.md                      |   4 +-
 build_site.py                  |   7 +--
 fetch_data.py                  |   3 +-
 live_card.js                   |  13 +++++
 tests/test_live_card.py        |  25 +++++++++
 tests/test_read_other_sport.py |  95 ++++++++++++++++++++++++++++++++++
 tools/chrome_receiver.py       |   5 ++
 tools/open_game_tabs.py        |  25 +++++----
 tools/read_other_sport.py      | 112 +++++++++++++++++++++++++++++++++++++++++
 9 files changed, 274 insertions(+), 15 deletions(-)
```

## Acceptance

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| A page of a men's game gives its score, with halves | The test of the periods in `tests/test_read_other_sport.py` | The script does not exist. `statbroadcast_box()` gives `15:46 Q2` | `15:46 2nd half` |
| A page that shows 0:00 with a leader is not final | `test_only_the_word_final_ends_a_mens_game` | The script does not exist | Final only for the word `FINAL` |
| A page of two other teams gives no score | `test_a_page_of_two_other_teams_gives_nothing` | The script does not exist | No key for the game |
| A new score in a slate on this Mac reaches the app's file | `test_a_local_slate_gives_its_saved_scores_each_minute` | The program reads the slate each 10 minutes. On 2026-12-28 the app showed a score of 18:10:31 UTC at 18:19 | 1 minute |
| A feed that shows the host's other game does not hide the saved score | The same test | The app shows `Final pending` | The score is live |
| A women's game with the same two teams never gets the men's score | `test_a_womens_game_never_takes_the_read_of_another_sport` | It takes any read with the two names | It ignores a read that has a sport |

## Risks and limits

- **Existing behavior at risk:** the women's page and its live file use `snapState()`, `atHalf()`, `statbroadcast_read()`, and `open_game_tabs.py`. The women's statuses `Q1` to `Q4` and `OT` keep their results. The existing tests read them
- **Not covered, and why:** a men's page that a person opens before the script opens it has no sport until the script opens its own tab. With the same two teams in a women's game that day, the women's card could then take the score. The women's program had this fault before
- **Not covered, and why:** no test opens a real page. The command is the same as for the women's games
- **Not covered, and why:** a men's page whose link belongs to a women's game would hide that women's score for up to 4 days. On 2026-12-28 no link was shared
- **Not covered, and why:** a wrong link to a game with one of the two teams gives a wrong score. No link of 2026-12-28 was wrong. The full names of teams outside Division III can differ, so the script needs only one matching name
- **Not covered, and why:** a men's page at 0:00 of a second overtime, with a leader and no word `FINAL`, closes and opens again each 4 minutes. It ends with `FINAL`, a final from the caller, or 4 hours after tipoff
- **Judgment calls:** none. The script opens pages by the rules that the women's games already have: from tipoff until 4 hours later, in the background, and again after 4 minutes if no tab answers

## Implementation notes

The code is on the trial branch. These rules are not visible in it:

- StatBroadcast can drop the end of a page's URL. So the receiver keeps the sport that an earlier read of the page had.
- The receiver loads its code one time, when it starts. `restart_stale_reader` in `tools/dispatch_finals.sh` starts it again after a change, but only while women's games are on. So step 2 starts it.
- At a neutral site, StatBroadcast can have the home team on the other side. The script compares the names and codes. If both ways fit equally well, it gives no score.
- A page with full names must have a team of the game. A page with codes only, such as `CRN` and `DRX`, passes without this check.
- `--games` names the games that the caller needs. The script opens and prints only those. It never opens a page whose last read is final.

## Data contract

The script prints one JSON object. Each key is the `id` of a game in the slate.

| Field | Source | Type and unit | Can be empty | Real example |
|---|---|---|---|---|
| `final` | The title of the page | `[home, away]` points | No. The game has no key, or a `snapshot` | `[82, 75]` |
| `snapshot` | The title of the page | `home`, `away` points, `status` text, `at` UTC time of the read | No. The game has no key, or a `final` | `{"home": 85, "away": 27, "status": "13:03 2nd half", "at": "2026-12-28T18:21:30+00:00"}` |

A game takes part if its `link` is `https://stats.statbroadcast.com/broadcast/?id=NUMBER` and it has a `tip`.

## Validation

The search `git grep -l -e snapState -e atHalf -e statbroadcast_read -e open_game_tabs -e refreshSlate -- tests` gives the files below. The other test files do not read the change.

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| New script and its two helpers | Wrong period, wrong side, early final, a score in the women's card | `uv run --quiet --with beautifulsoup4 --with pytest python3 -m pytest tests/test_read_other_sport.py tests/test_open_game_tabs.py tests/test_chrome_receiver.py -q` (29 tests) | `29 passed` | `tools/` |
| Women's reads and the page's functions | A women's score or halftime that changes | `uv run --quiet --with beautifulsoup4 --with pytest --with pillow python3 -m pytest tests/test_live_card.py tests/test_live_model.py tests/test_fetch_data.py -q` (328 tests) | `328 passed` | `build_site.py`, `fetch_data.py`, `live_card.js` |

The first trial commit had one full run: 407 tests passed and 2 failed. The fixes and `--with pillow` correct both, and the two checks above passed on the last commit.

## Steps

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push to `main` of this repository | Not needed: routine release | The checks of **Validation** pass | The next run of `update.yml` passes | The run fails because of this change |
| Restart the receiver on this Mac | Not needed: `dispatch_finals.sh` does the same after each change | Step 1 is done | The receiver answers | It does not answer after 1 minute |

`WORK` is a new worktree in the scratchpad. `MAIN` is `~/projects/tonight-d3wbb`.

- [x] 1. Push the code
  - Action: run `git branch -m trial/014-chrome-scores-of-another-sport spec/014-chrome-scores-of-another-sport` and `git worktree add WORK spec/014-chrome-scores-of-another-sport`. In `WORK`, run `git rebase --onto origin/main 3a9acbaec000025e769c773c866642a82f0555c7`. Run the two checks of **Validation**.
  - Action: in `MAIN`, run `git fetch origin`, then `git rev-list --left-right --count main...origin/main`. The first number must be 0. If it is not, set the status to `Blocked`. In `WORK`, run `git push origin HEAD:main`. The update job pushes often. If GitHub rejects the push, run `git fetch origin` and `git rebase origin/main` in `WORK` and push again, 5 times at most. Then set the status to `Blocked`. Write the full hash under **Results**. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`.
  - Check: `gh run list --workflow update.yml --limit 3` shows a run that started after the push. It ends with `success`
- [x] 2. Restart the receiver
  - Action: run `launchctl kickstart -k gui/$(id -u)/com.scottpeterson.tonight-d3wbb-reader`
  - Check: `launchctl print gui/$(id -u)/com.scottpeterson.tonight-d3wbb-reader | grep pid` prints another number than before the action. After 1 minute at most, `curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:8787/read` prints `403`, because the receiver refuses a post that is not from the extension

The programs that read the feeds take the new code at their next start. No program must stop for it.

## Rollback

In `MAIN`, run `git fetch origin`, `git merge --ff-only origin/main`, `git revert --no-edit HASH`, and `git push origin main`. If GitHub rejects the push, run `git pull --rebase` and push again. Then do step 2. `HASH` is the commit of step 1. If spec 101 of `d3-bball-npi` is live, revert it first, because it runs the new script.

## Trial plan

- **Question that the trial answers:** does a read of a men's page give the right score, and does it reach the app's file while a feed shows another game?
- **Base commit and data:** `3a9acbaec000025e769c773c866642a82f0555c7`, and the read of Cairn at Drexel on 2026-12-28
- **Checks that decide it:** the new tests, and a run of the live program beside the real one
- **Decision that changes with the answer:** whether the slate can bring the scores, or the program needs a second source
- **Answer:** the slate is enough. At 18:21 UTC the script gave `85-27`, `13:03 2nd half`, from a read of 18:21:30

## Review plan

- **Questions for the reviewer:** can a women's score change, can a men's score be on the wrong side or final too early, and can the script open a page again and again?
- **What the reviewer gets:** this spec and the trial branch
- **A second review is necessary if:** a fix changes a rule of a score or of the tabs

## Results

- `HASH`: `2a5f174d2edaa70c1966ad883d65b115c674cf00`. The commit before it is `e3108ab1`. A revert needs both commits
- `git range-diff` showed no change to the trial. 29 and 328 tests passed on the rebased branch
- Step 1: the first run of `update.yml` after the push, 52364282505, ended with `success`
- Step 2: the process of the receiver changed from 53668 to 49251, and a post that is not from the extension got `403`
