<!-- ste-allow: NNN, ET, JSON, URL, UTC, HASH, WORK, MAIN, MUW, TCNJ -->

# 021: Report lost data and late games

Status: Done
Repository: tonight-d3wbb
Level: Short
Fixes a fault: yes
Depends on: nothing
Checked against commit: be32cc79c5ebec70bff02a3d28e203e1dc6aeb70
Open doubts: none
Trial: none, Short spec

## Outcome

A live game keeps each value of its scheduled card. When a game has no score 20 minutes after tipoff, or its live file lost a value, Scott gets a notification on this Mac. This applies to the women's and the men's games.

## Request

Scott, 2026-12-29, about men's games with no live stats link: "we have to figure out a way to prevent these sorts of regressions, because that's a really bad miss."

## Scope

- **Included:** `cardOf()` and `refreshSlate()` keep the link, and a scheduled game keeps its `statsLabel`
- **Included:** `tools/check_live.py`, a new script that `tools/dispatch_finals.sh` runs at each start. The starts are 5 minutes apart, or more while a run still reads Presto pages
- **Excluded:** a score that stops during a game. A game of low interest can have no new score for 11 minutes, and halftime takes 15
- **Files and components:** `build_site.py`, `live_card.js`, `tools/check_live.py`, `tools/dispatch_finals.sh`, `tests/test_live_card.py`, `tests/test_check_live.py`, `README.md`

## Acceptance

The results for now are from a first form of the script, on the live files of 2026-12-29 at 2:32 PM ET.

| Scenario or behavior | Check (exact command or observation) | Result on `origin/main` now | Expected result |
|---|---|---|---|
| The slate has no link, and the scheduled card has one | New test `test_a_live_game_keeps_each_value_of_its_card` | `stats` is `null` in the live file | `stats` is the link of the card at minutes 3, 12, and 400 |
| The slate gets a link after the first score | New test `test_a_link_that_comes_during_a_game_is_on_the_card` | `stats` stays `null` | `stats` is the new link in the next minute |
| Luther at Austin (men's), scheduled, with a Presto page | `check_live.py` | `statsLabel` is lost, for 5 scheduled men's games | `stats on Presto` |
| A game with a link has no score 20 minutes after tipoff | `check_live.py` | Nobody gets a message. The first form lists 5: Ithaca at Immaculata (women's), and Adrian at Bluffton, Belhaven at MUW, Alfred at Penn St. Brandywine, Emerson at UMass Lowell (men's) | One notification for the 5 games |
| A game with no link has no score | `check_live.py` | The first form lists 2: SUNY Geneseo at TCNJ (women's), UW-Superior at Minnesota Duluth (men's) | A line in the log, and no notification |

## Risks and limits

- **Existing behavior at risk:** `refreshSlate()` is also in the page. A game in progress there keeps its link, and gets one only if it had none. `dispatch_finals.sh` continues if the new script fails
- **Not covered, and why:** the website's scheduled card can also have no link. Then no value is lost. The late game is the signal
- **Judgment calls:** none open. Claude chose 20 minutes. The first read of a feed is 5 minutes after tipoff. The next reads are 5 minutes apart. Four reads then found no score. Claude also chose no notification for a game with no link. No program can read such a game

## Implementation notes

**`live_card.js`, `cardOf()`**

- `stats` is `g.link||c.stats||null`.
- `statsLabel` stays as it is for a live or final game. For a scheduled game it is `statsLabel(g,st)||c.statsLabel`. The function knows only the women's Presto addresses, and it gives nothing for a game with a feed.

**`build_site.py`, `refreshSlate()`**

- Copy `feed` and `alt_feeds` only while `!g.st.seen`, as now. Copy `link` also when `g.link` is empty.

**`tools/check_live.py`**

- `problems(sport, live, card, now)` is a generator of `(kind, text)`. Python 3.9 runs the script (`/usr/bin/python3`), with the standard library only. Replace `Z` with `+00:00` before `fromisoformat()`.
- `lost`: a field that has a value in the scheduled card and none in the live file. Read each game that is not `final` in the live file and has no `final` in the scheduled card. A final can reach the card some minutes before the live file. Empty is `null`, `""`, `[]`, or `{}`. Skip `statsLabel` of a `live` game. The score replaces it. Text: `Luther at Austin (men's): statsLabel is missing`.
- `late`: `status` is `scheduled`, `off` is empty, the scheduled card has no `final`, `tip` is 20 minutes to 4 hours ago, and `stats` has a value. Text: `Adrian at Bluffton (men's): no score`. With no `stats`, the kind is `late, no link`, with the same text.
- The files, for the date of `tonight()` in `live_card.py`. The import needs `beautifulsoup4`, so write that date rule again in the script with the standard library (4 AM Eastern):

| Sport | Live file | Scheduled card |
|---|---|---|
| `women's` | `live-card/card/DATE.json` | `~/projects/tonight-d3wbb-runner/docs/card/DATE.json` |
| `men's` | `~/projects/d3-bball-npi/live-card/mbb/live/DATE.json` | `~/projects/d3-bball-npi/live-card/mbb/card/DATE.json` |

- If one of the two files does not exist, the script skips the sport.
- `logs/check_live.json` keeps the texts of the night, as `{"date": DATE, "texts": [...]}`. A text is reported one time each night. Each new text is a line in `logs/check_live.log` with the UTC time and the kind.
- New texts of the kinds `lost` and `late` give one notification for each run, through `/usr/bin/osascript` as in `tools/start_live_card.sh`. A name can have a quotation mark. So pass the text as an argument of `osascript`, never inside the script text. Title: `Live scores`. Text: the first 3 texts, one on each line, and then `and N more. See LOG.` if there are more.
- `LIVE_CHECK_NOTIFY` is a program that gets the text in a test, as `LIVE_CARD_NOTIFY` does.

**`tools/dispatch_finals.sh`**

- Directly after the line that starts `start_live_card.sh`, with the same two conditions: `/usr/bin/python3 "$(dirname "$0")/check_live.py" || true`. The script itself writes its log.

**`README.md`:** one row for `tools/check_live.py` in the table of files, with the two rules and the name of the log.

## Validation

The search `git grep -l -e refreshSlate -e cardOf -e live_card -e dispatch_finals -- tests` gives `tests/test_live_card.py`, `tests/test_live_model.py`, `tests/test_start_live_card.py`, and `tests/test_fetch_data.py`. The last three read no changed line: `test_live_model.py` calls neither function with a game that has no link.

| Check | Fault that it finds | Command or observation, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| The live program | A lost link or label, and a feed that changes during a game | `uv run --quiet --with beautifulsoup4 --with pytest --with pillow python3 -m pytest tests/test_live_card.py -q` (59 tests, and 2 new ones) | `61 passed` | `live_card.js`, `build_site.py` |
| The new script, with literal cards | A late game that is not reported, a report for a postponed, a final, or a future game, a report for a game whose card already has its final, a second report of the same game, a notification for a game with no link | The same command for `tests/test_check_live.py` (new) | All pass | `tools/check_live.py` |
| Shift left: `check_live.py` itself finds the next lost value. On the men's live file of 2026-12-29 2:12 PM ET, 65 of 67 links were gone | A value that the live program drops for one sport. The second place is `statsLabel`, which is lost for 5 scheduled men's games now | The first form of the script on the files of 2026-12-29 | It names `Luther at Austin (men's): statsLabel` | The live files of both sports |

In `tests/test_live_card.py`, `play()` writes each card with `"stats": g["link"]`. The first new test needs a card with a link, and a slate game with `"link": None`. Give `play()` a parameter `cards` that replaces fields of each card.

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
  - Check: `gh run list --workflow update.yml --limit 3` shows a run that started after the push. It ends with `success`. `tools/dispatch_finals.sh` starts one each 5 minutes while games are on
- [x] 2. Use the new code
  - Action: `dispatch_finals.sh` uses the new script directly. A live program that runs keeps its old code until its night ends, and the next start has the new code. Do not stop it
  - Check: 5 minutes after step 1, run `tail logs/check_live.log` in `MAIN`. If a game is late, its line is there. If no game is late, `logs/check_live.json` has the date of the night

## Rollback

In `WORK`, run `git fetch origin`, `git reset --keep origin/main`, `git revert --no-edit HASH`, the first check of **Validation**, and `git push origin HEAD:main`. In `MAIN`, run `git fetch origin` and `git merge --ff-only origin/main`. `HASH` is the commit of step 1.

## Results

- Commit `e010301167e2cee9ddbd02527049d8725ff60600`. Build 52662935954 ended with `success`.
- Tests: 97 passed in `tests/test_live_card.py` (62), `tests/test_check_live.py` (27), and `tests/test_start_live_card.py` (8). The two tests of **Acceptance** failed on the old code.
- Correction: the label rule for a scheduled game does not apply to a game with a Presto feed. The live program removes that feed, so `statsLabel()` gives `no live stats` for a game that the page can read. The card's label stays, as before. A third test, `test_a_game_with_a_presto_feed_keeps_the_label_of_its_card`, fails without this exception.
- Live: at 02:29:05 UTC, `logs/check_live.log` got the line `late: Rhodes at Union (men's): no score`. That game had an event page and needs 019 with version 1.4 of the extension. On the files of both sports, no value was lost.

## Lessons

None.
