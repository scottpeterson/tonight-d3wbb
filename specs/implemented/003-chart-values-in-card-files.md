<!-- ste-allow: MAIN, WORK, HASH, CI, JSON, README, RUN, II, III, BACK -->

# 003: Chart values in the card files

Status: Done
Repository: tonight-d3wbb
Depends on: nothing
Checked against commit: 62e13b2f4d9cf260b94de7f6742c3acc9ce13d5b
Trial: `trial/003-chart-values-in-card-files` at f6e0742fa5f11a0a99efe8a00446e0c7021268cb

## Summary

- **Outcome:** each game in `docs/card/DATE.json` has a new field `chart`. It has the pregame margin, the color of each team, and a value that says if `docs/plays/DATE.json` has the scoring plays of the game. A program that is not the page can then draw the win probability chart.
- **Request:** Scott, 2026-12-24: "Did we not implement win probability graphs per game? We need a spec for that." Spec 012 of `d3-statlab-app` draws the chart and reads these values.
- **Judgment calls:** Claude made these.
  - The values are in one object, `chart`, so a reader finds them together.
  - `margin` is empty for a game that the page does not model (`modeled()`). That is a game with a Division I or II team, or a game whose slate has `modeled` false. The slate gives such a game the margin 0.0 as a placeholder.
  - The color is empty for a team that is not in Division III. A Division III team can have the same name, as for rank and record in `card_side()`.
  - `plays` is true only for a game with one play or more in `data/plays/DATE.json`. `copy_slates()` publishes the same games in `docs/plays/`.
  - The commit has only code. The next run of `update.yml` writes `docs/card/`, as in spec 001.
- **Actions:** two commits and two pushes to `main` of `tonight-d3wbb`, and one run of `update.yml`. A retry starts one more run. A rollback adds one commit, one push, and one run. It pays for nothing and sends no email.
- **Out of scope:** the page and its chart. The plays files.

## Current code

| What changes | File and lines that you read | What the code does now, and how you proved it | Commits since the evidence |
|---|---|---|---|
| The fields of a game | `write_card_files()` in `build_site.py`. The trial adds `card_chart()` beside it | It writes `homeChance` and no margin, color, or plays value. `https://www.tonightind3wbb.com/card/2026-12-22.json` has no `chart` on 2026-12-24 | None |
| The margin | `winProb()` in `build_site.py` | It needs `pregame_margin` of the slate. `homeChance` has three decimal places, so a margin from it differs from the slate's margin | None |
| The colors | `team_colors()` in `build_site.py` | It reads `data/team_colors.csv`. The card files have no colors | None |

## Validation

| Name | Folder |
|---|---|
| `WORK` | `/private/tmp/spec-003-chart-values`, the worktree of the `spec/` branch |
| `MAIN` | `~/projects/tonight-d3wbb` |

The test command, in `WORK`, takes 38 seconds for all tests:

```bash
uv run --no-project --with beautifulsoup4==4.12.3 --with pytest --with pillow python -m pytest tests -q
```

### The change does what we intended

| Outcome | Check (exact command or observation) | Result before the change | Expected result after | Fault in this change that it finds | What it reads |
|---|---|---|---|---|---|
| A game has the four chart values | `test_a_game_has_the_values_of_its_win_probability_chart` in `tests/test_card_files.py` | With the new test file and the old code, 5 tests fail | The test command prints `293 passed, 1 skipped` | The author planted 8 faults. The test failed for each one. Two gave a margin to a game with a Division II team, and to a game with `modeled` false. Two gave no margin for a real 0.0, and the chance in place of the margin. Two were `plays` always true, and `plays` true for an entry with no plays. Two were the two colors exchanged, and a color for a Division II team | `write_card_files()` and `card_chart()` |
| The site has the values | The block **Live check** of step 3 | It prints `no chart yet` | `live check passed` | A run of `update.yml` that did not build the files, and a wrong empty value | The public files of 2026-12-22, 2026-11-07, and 2026-10-31 |

### Nothing else changed

| Existing behavior that this change can break | Check, by command | Expected result | What it reads |
|---|---|---|---|
| The other fields of the card files | `test_a_game_has_only_the_facts_of_its_card` and the 13 other results of `tests/test_card_files.py` | They pass | The fields of the eight games of the fixture |
| The app of spec 002 of `d3-statlab-app` | `WebsiteScoresRepository.kt` has `Json { ignoreUnknownKeys = true }` | The app ignores the new field | The app's reader |
| The page and its other files | The block **Worktree** of step 1 builds the site and lists each changed file outside `docs/card/` and `docs/live/` | `no other file changed`. In the trial, 56 card files and the two files of `docs/live/` that have the time of the build changed | `git status --short` after a build |

The skipped test is `tests/test_card_layout.py`, which needs Playwright.

### After the merge

| What | Check | Expected result |
|---|---|---|
| The build on GitHub | The block **Run** of step 3 | It prints the ID of a successful run |
| The public files of three days | The block **Live check** of step 3 | `live check passed` |

## Files

```text
 README.md                |  1 +
 build_site.py            | 16 +++++++++++++++-
 tests/test_card_files.py | 28 ++++++++++++++++++++++++++--
 3 files changed, 42 insertions(+), 3 deletions(-)
```

| Path | Create, change, or delete | What changes |
|---|---|---|
| `docs/card/` | Change | `update.yml` writes and commits it. It is not in the code commit |
| `specs/implemented/003-chart-values-in-card-files.md` | Create | The results, in the second commit |

## Verified facts

| Fact | Source | How much was checked |
|---|---|---|
| A build with the trial code gives each game a `chart` | The trial on 2026-12-24 | 2,023 of 2,023 games. 1,910 have plays, 1,964 have a margin, and 1,966 have both colors. Each game with plays has a margin |
| The number of games with `plays` is the number of games in `docs/plays/` | The same trial | 1,910 and 1,910 |
| Lake Forest at Emerson has the values of the page | `docs/card/2026-12-22.json` of the trial | `{"margin": 6.1, "plays": true, "awayColor": "#E31937", "homeColor": "#410099"}` |
| The site serves the plays files | `curl` of `https://www.tonightind3wbb.com/plays/2026-12-22.json` on 2026-12-24 | Status 200 |
| The card file of 2026-12-05 grows from 102,338 to 115,358 bytes | The same trial | 1 file, the largest |
| A run of `update.yml` takes 43 to 57 seconds | `gh run list --workflow update.yml -L 3` | 3 runs on 2026-12-24, all successful |

## Contracts

### Data

Each game of `docs/card/DATE.json` gets `chart`. An empty value is `null`.

| Field | Source file and column | Type and unit | Can be empty | Conversion | Real example |
|---|---|---|---|---|---|
| `chart.margin` | Slate `pregame_margin` | Points for the home team. A negative number favors the away team | Yes, for a game with `division` or with `modeled` false | None | `6.1` |
| `chart.plays` | `data/plays/DATE.json` | True or false | No | True if the entry of the game's `id` has one play or more | `true` |
| `chart.awayColor`, `chart.homeColor` | `data/team_colors.csv`, column `color` | Text, `#RRGGBB` | Yes, for a team that is not in `data/team_colors.csv`, and for a Division I or II team | None | `#410099` |

`docs/plays/DATE.json` does not change. It has one entry for each game `id`: `regulation` (4 for quarters, 2 for a game of two periods) and `plays`. A play is the period, the seconds left in the period, the home score, and the away score.

### Code

The complete change is the commit f6e0742fa5f11a0a99efe8a00446e0c7021268cb on the trial branch. The implementation uses that commit and writes no code.

## Preparation

None.

## Steps

Run each block with `bash`. Edit only the copy of the spec in `WORK`. **Run** and **Live check** can each take more than 10 minutes. Run them in the background.

- [x] 1. Create the worktree from the trial branch
  - Action: run the block **Worktree**
  - If the rebase stops with a conflict, run `git rebase --abort` and set the status to `Blocked`.
  - Check: the block prints `no other file changed`. `git diff --name-only 62e13b2f4d9cf260b94de7f6742c3acc9ce13d5b origin/main -- ':!data' ':!docs' ':!specs'` prints no file name. If it prints one, read that change. If it changes `write_card_files()`, `card_chart()`, `team_colors()`, or `tests/test_card_files.py`, set the status to `Blocked`. Then the test command prints `293 passed, 1 skipped`, or a higher number of passed tests with no failure
- [x] 2. Push the code
  - Action: run the block **Push**. It prints `HASH` one time. Write that value under **Results**. Later rebases do not change it
  - If GitHub refuses the push because `main` moved, run the block again. After 3 refused pushes, set the status to `Blocked`.
- [x] 3. Build the site and check the public files
  - Action: run the block **Run**
  - Check: the block prints the ID of a successful run. Then the block **Live check** prints `live check passed`
  - If the block prints `none` and a listed run has the conclusion `failure`, read `gh run view ID --log-failed`. If the error is in `build_site.py`, do the Rollback and set the status to `Blocked`. For each other `none`, run **Run** one more time. If it prints `none` again, set the status to `Blocked` without a rollback.
  - If **Live check** prints `live check failed`, the result is the same: Rollback, then `Blocked`.
- [x] 4. Record the results
  - Action: in the copy of the spec in `WORK`, write **Results** and **Lessons**, check the boxes, and set the status to `Done`. Then run the block **Record**
  - If GitHub refuses the push, run the block again from the line `git fetch origin`.
  - Check: the last three lines of the output are `Status: Done`, `not in unimplemented`, and `main checkout updated`. If the last line is missing, write the output of `git -C ~/projects/tonight-d3wbb status --short` in the final report, and do not change the main checkout. Then do the Cleanup

**Worktree**

```bash
cd ~/projects/tonight-d3wbb || exit 1
WORK=/private/tmp/spec-003-chart-values
git fetch origin
git branch -m trial/003-chart-values-in-card-files spec/003-chart-values-in-card-files
git worktree add "$WORK" spec/003-chart-values-in-card-files || exit 1
cd "$WORK" && git rebase origin/main || exit 1
uv run --no-project --with beautifulsoup4==4.12.3 python build_site.py > /dev/null || exit 1
git status --short | grep -v -e ' docs/card/' -e ' docs/live/' || echo "no other file changed"
git restore docs
```

`WORK` is `/private/tmp/spec-003-chart-values` in each later block.

**Push**

```bash
cd /private/tmp/spec-003-chart-values || exit 1
git fetch origin && git rebase origin/main || exit 1
git push origin HEAD:main || exit 1
echo "HASH $(git rev-parse HEAD)"
```

**Run**

```bash
cd /private/tmp/spec-003-chart-values || exit 1
STARTED=$(date -u +%Y-%m-%dT%H:%M:%SZ)
gh workflow run update.yml -f mode=full
END=$(($(date +%s) + 600))
RUN=""
while [ -z "$RUN" ] && [ "$(date +%s)" -lt "$END" ]; do
  sleep 15
  RUN=$(gh run list --workflow update.yml -L 30 --json databaseId,conclusion,createdAt \
    --jq "[.[] | select(.createdAt >= \"$STARTED\" and .conclusion == \"success\")] | last | .databaseId // empty")
done
echo "successful run: ${RUN:-none}"
gh run list --workflow update.yml -L 5
```

Accept any successful run that started after the push. Each run builds from the newest `main`.

**Live check**

It tries 15 times, with one minute between two tries. It reads three days, so that it also finds a wrong empty value.

```bash
python3 - <<'PY'
import json
import time
import urllib.request

SITE = "https://www.tonightind3wbb.com/card/"
WANT = {
    ("2026-12-22", "2026-12-22-lakeforest-at-emerson"): {"margin": 6.1, "plays": True, "awayColor": "#E31937", "homeColor": "#410099"},
    ("2026-11-07", "2026-11-07-pennstbehrend-at-ohionorthern"): {"margin": None, "plays": False, "awayColor": "#1e407c", "homeColor": "#ff6314"},
    ("2026-10-31", "2026-10-31-lagrange-at-union"): {"margin": None, "plays": False, "awayColor": "#FF6900", "homeColor": None},
}


def differences():
    found = []
    for (day, game_id), want in WANT.items():
        request = urllib.request.Request(f"{SITE}{day}.json?t={time.time()}", headers={"User-Agent": "spec-check"})
        games = json.load(urllib.request.urlopen(request, timeout=30))["games"]
        chart = next(g for g in games if g["id"] == game_id).get("chart")
        if chart != want or not all("chart" in g for g in games):
            found.append(f"{game_id}: {'no chart yet' if chart is None else chart}")
    return found


for attempt in range(15):
    try:
        found = differences()
    except (OSError, ValueError, KeyError, StopIteration) as error:
        found = [f"request failed: {error}"]
    if not found:
        print("live check passed")
        break
    print("; ".join(found))
    time.sleep(60)
else:
    raise SystemExit("live check failed")
PY
```

**Record**

```bash
cd /private/tmp/spec-003-chart-values || exit 1
git mv specs/unimplemented/003-chart-values-in-card-files.md specs/implemented/
git add specs && git commit -q -m "Record the results of spec 003" || exit 1
git fetch origin && git rebase origin/main || exit 1
git push origin HEAD:main || exit 1
git fetch origin
git show origin/main:specs/implemented/003-chart-values-in-card-files.md | grep -m1 "^Status:"
git ls-tree -r --name-only origin/main specs/unimplemented | grep 003-chart || echo "not in unimplemented"
cd ~/projects/tonight-d3wbb && git pull -q --ff-only origin main && echo "main checkout updated"
```

Add the attribution line of the session to the commit message, if the session has one.

## Failures and reruns

| Condition | What the software does | How it is tested |
|---|---|---|
| A day has no plays file | The games of that day have `plays` false | 57 games of the trial |
| A game has an entry with no plays | `plays` is false | The second game of the new test, and 29 games of the trial |
| A team has no color | The color is `null` | The second game of the new test |
| The build runs twice | The second run writes the same files | `date` and `built` come from the slate, as in spec 001 |
| An older app reads the new file | It ignores `chart` | `ignoreUnknownKeys` in `WebsiteScoresRepository.kt` of `d3-statlab-app` |

## Cleanup

| What the work starts or creates | How to stop or delete it | How to confirm it is gone |
|---|---|---|
| The worktree `/private/tmp/spec-003-chart-values` and its branch | In `~/projects/tonight-d3wbb`, run `git worktree remove /private/tmp/spec-003-chart-values`, then `git fetch origin`, then `git branch -d spec/003-chart-values-in-card-files` | `git worktree list` and `git branch --list 'spec/003*'` |

## Rollback

`HASH` is the value of step 2. Run this block with `bash`:

```bash
cd ~/projects/tonight-d3wbb || exit 1
BACK=/private/tmp/spec-003-rollback
git fetch origin
git worktree add --detach "$BACK" origin/main || exit 1
cd "$BACK" || exit 1
git revert --no-edit HASH || { git revert --abort; echo "revert conflict"; exit 1; }
git push origin HEAD:main || echo "push refused"
```

1. If the block prints `revert conflict`, set the status to `Blocked` and write the conflict under **Blocked on**.
2. If it prints `push refused`, run `git fetch origin` and `git rebase origin/main` in `/private/tmp/spec-003-rollback`, and push again. For a conflict, run `git rebase --abort` and set the status to `Blocked`.
3. Run `gh workflow run update.yml -f mode=full`. Wait 3 minutes. Then `curl -s "https://www.tonightind3wbb.com/card/2026-12-22.json?t=$(date +%s)" | grep -c '"chart"'` prints `0`. If it prints `1`, wait 3 minutes and run it one more time.
4. In `~/projects/tonight-d3wbb`, run `git worktree remove /private/tmp/spec-003-rollback`.

## Blocked on

## Results

- `HASH` is `13363118222e6c29efc8cec0baaae06a64f7d2b7`, pushed on 2026-12-24. The rebase had no conflict, and `git range-diff` shows no change
- The test command printed `293 passed, 1 skipped`. The local build printed `no other file changed`
- The successful run of `update.yml` is 51684024283. Run 51683988129 started before the push by mistake, so there was one more run than planned
- The live check printed `live check passed` on its first try

## Lessons
