# 011: Win probability chart names its sport

Status: Done
Repository: tonight-d3wbb
Level: Short
Depends on: none
Checked against commit: 9bb21f771f23a720ab775dab7f1664ca2166b22a
Open doubts: none
Trial: none, Short spec

## Outcome

The win probability chart of the website has the line `Women's Basketball win probability` above the score. The line is in the dialog, in the copied picture, and in the downloaded picture.

## Request

Scott, 2026-12-26: "Since we have copy functionality on all of the win probability graphs, we should probably make sure to say what the sport and gender is, right?"

## Scope

- **Included:** `wpPaint()` in `build_site.py`, which draws the chart of the dialog and of the shared picture
- **Excluded:** the chart of the app, which spec 068 of `d3-statlab-app` changes

## Acceptance

| Scenario or behavior | Check | Result on `origin/main` now | Expected result |
|---|---|---|---|
| A reader opens the chart of a finished game | The dialog in Chrome at 390 pixels, in light and in dark | The chart starts with the score | The first line of the chart is `Women's Basketball win probability` |
| A reader downloads or copies the chart | The downloaded picture, 1200 pixels wide | The picture has no sport | The first line of the picture is `Women's Basketball win probability` |

## Implementation notes

Apply `011-data/011.patch` with `git apply`. The chart is 22 pixels taller, so the plot keeps its size. **Copy** and **Download** both draw with `wpBlob()`, which calls `wpPaint()`.

## Risks and limits

- **No automated check:** no test draws the chart. Claude read the pictures. A search for `wpPaint` and `wpBlob` in `tests/` finds no file.

## Validation

| Check | Fault that it finds | Command, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| The page builds and its script runs | A mistake in the changed script that stops the page | `uv run --with beautifulsoup4 --with pytest --with pillow python3 -m pytest -q tests/test_build_site.py tests/test_live_model.py`, 96 tests, 30 seconds | All pass | `build_site.py` |

## Pictures read

- `011-data/chart.png`: the dialog in light, the dialog in dark, and the downloaded picture of Whitman vs Emmanuel, 47-57. Each has the new line above the score. No text covers another text

## Steps

Do not start them while `lsof -t logs/live_card_state.lock` prints a process.

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push the commit of tonight-d3wbb to `main` | Not needed: routine release | The check of **Validation** passes | `git merge-base --is-ancestor HEAD origin/main` exits 0 | The run of `update.yml` fails |

- [x] 1. Push the code and build the page
  - Action: in a worktree of `spec/011-chart-names-its-sport`, apply the patch and run the check of **Validation**. A local build also changes files in `docs/`. Commit `build_site.py` only. Run `git push origin HEAD:main`. In the main checkout, run `git merge --ff-only origin/main`. Then run `gh workflow run update.yml -R scottpeterson/tonight-d3wbb -f mode=finals` and wait for the run
  - Check: the run passes. After `git fetch`, `git show origin/main:docs/index.html | grep -c "Women's Basketball win probability"` prints 1

## Rollback

In a worktree of `main`, run `git revert --no-edit HASH` and `git push origin HEAD:main`. `HASH` is the commit of step 1. If the revert has a conflict in `docs/`, keep the version of `main`. Then run the `gh workflow run` command of step 1.

## Results

`HASH` is `b4f5b20fdd67c7104a51dd081d8c7704066ac593`.

- The patch had no conflict, and only `build_site.py` changed. The 96 tests passed in 31 seconds.
- Run 52049888308 of `update.yml` passed. `docs/index.html` of `origin/main` has the new line one time.
- The public page had the new line at 10:21 PM on 2026-12-26.

## Lessons

None.
