<!-- ste-allow: HASH, WORK, ID -->

# 013: Show a crash of the fetch in GitHub Actions

Status: Done
Repository: tonight-d3wbb
Level: Short
Depends on: none
Checked against commit: 2b7acc26d14f451d368985239468bba741332450
Open doubts: none
Trial: none, Short spec

## Outcome

If `fetch_data.py` crashes, the run of `update.yml` fails, and GitHub reports it. The site is still built and pushed with the data that exists. A page that does not answer still gives a run that passes.

## Request

Rule 18 of the `/spec` skill: a failure must stop the script or notify the user. The session that writes specs found this line on 2026-12-27.

## Scope

- **Included:** `.github/workflows/update.yml`, with the step **Fetch data and build the page** and one new last step. The exit code of `main()` in `fetch_data.py`, one test, and one paragraph of `README.md`
- **Excluded:** `tools/dispatch_finals.sh` on the Mac. It pipes the output of `fetch_data.py` into `tail` and does not read the exit code

## Acceptance

| Scenario or behavior | Check | Result on `origin/main` now | Expected result |
|---|---|---|---|
| The program raises an error, for example `KeyError` | The shell check below | The log has `fetch reported errors; building with what it got`. The run passes | The build and the push to `main` finish. Then the last step fails |
| A page does not answer, for example Huntingdon with `HTTP Error 405` | The new test, and step 1 | The same line. The run passes | The run passes. The program ends with exit 3 |
| No error | The shell check below | The run passes | The run passes |

## Verified facts

- `main()` returns 1 if `errors` has an entry. Python also ends with 1 after a crash. So the workflow cannot see the difference now.
- 60 runs of `update.yml` from 2026-12-27 01:05 to 17:20 UTC passed. Five of them had the line. Their only error was `Huntingdon schedule: HTTP Error 405: Not Allowed`. None had a crash.
- No other program reads the exit code of `fetch_data.py`.

## Risks and limits

- **Not covered, and why:** the notification of GitHub. By default, GitHub sends an email for each failed run to the person who started it. The settings of the account can disable it. No check here reads them
- On a game night, a run starts about every 5 minutes. A crash then gives one failed run each time, until somebody fixes it
- **Judgment calls of Claude:** the site is still built after a crash, as now. A crash can come from one new field of one page, and the scores that are already saved must still reach the site

## Implementation notes

In `fetch_data.py`, add this constant above `main()`, and return it in place of 1:

```python
# Python ends a crash with 1. This code says that the data is written and some pages did not answer.
SOME_PAGES_FAILED = 3
```

In `update.yml`, add `id: build` to the step **Fetch data and build the page**, and replace the line with `fetch_data.py`:

```yaml
          fetch=0
          python fetch_data.py $mode || fetch=$?
          echo "fetch=$fetch" >> "$GITHUB_OUTPUT"
```

Add this step after **Commit and push when anything changed**:

```yaml
      # Exit 3 means that some pages did not answer. Every other code is a crash.
      - name: Fail after a crash of fetch_data.py
        if: steps.build.outputs.fetch != '0' && steps.build.outputs.fetch != '3'
        run: |
          echo "::error::fetch_data.py crashed with exit ${{ steps.build.outputs.fetch }}. The site was built from the earlier data."
          exit 1
```

In `README.md`, add this after the line that starts with `- GitHub Actions runs`:

```markdown
- If `fetch_data.py` crashes, the run still builds and pushes the site, and then fails. If only some pages do not answer, the program ends with exit 3 and the run passes. The log lists those pages.
```

Add `test_a_page_that_fails_is_not_a_crash` to `tests/test_fetch_data.py`. It replaces `finals_only` with a function that returns one entry in `errors`, sets `DATA` and `OUT` to the temporary folder, and calls `main()` with `--finals`. The result is 3. With an empty list, it is 0.

## Validation

| Check | Fault that it finds | Command, with the number of tests | Expected result | What it reads |
|---|---|---|---|---|
| The exit code | A page that fails looks like a crash | `uv run --with beautifulsoup4 --with pytest --with pillow python3 -m pytest -q tests/test_fetch_data.py -k is_not_a_crash`, 1 test | Passes. It fails on `origin/main` with 1 | `fetch_data.py`, `test_fetch_data.py` |
| The shell lines, with `bash -e` as on GitHub | The step stops at the crash, before the build | `for c in 0 1 3; do GITHUB_OUTPUT=/dev/stdout bash -ec "fetch=0; python3 -c 'exit($c)' || fetch=\$?; echo fetch=\$fetch >> \$GITHUB_OUTPUT; echo built"; done` | `fetch=0`, `fetch=1`, and `fetch=3`, each with `built` | `update.yml` |

## Steps

Do not start the step while `lsof -t logs/live_card_state.lock` prints a process.

| Action and target | Scott's approval | Precondition | Check after the action | Stop or rollback condition |
|---|---|---|---|---|
| Push the commit of tonight-d3wbb to `main` | Not needed: routine release | The checks of **Validation** pass | `git merge-base --is-ancestor HEAD origin/main` exits 0 | The run of `update.yml` fails |

- [x] 1. Push the code and run the workflow
  - Action: `WORK` is a worktree of the new branch `spec/013-show-a-crash-of-the-fetch` from `origin/main`. Make the change there and run the checks of **Validation**. Run `git push origin HEAD:main`. In the main checkout, run `git merge --ff-only origin/main`. Then run `gh workflow run update.yml -R scottpeterson/tonight-d3wbb -f mode=full`, and wait for the run with `gh run watch ID --exit-status`
  - Check: the run passes, and the step **Fail after a crash of fetch_data.py** is skipped

## Rollback

In a worktree of `main`, run `git revert --no-edit HASH` and `git push origin HEAD:main`. `HASH` is the commit of step 1. Then run the `gh workflow run` command of step 1.

## Results

`HASH` is `329da01d53057cf4d97becaad8f57144ec2dd75d`, on `main` on 2026-12-27 at 1:15 PM.

- The new test failed on the old code with exit 1 in place of 3. It passes on the new code, 2 tests.
- The shell lines printed `fetch=0`, `fetch=1`, and `fetch=3`, each with `built`.
- Run 52150850314 of `update.yml` passed at 1:17 PM in 2 min 8 s. Huntingdon answered `HTTP Error 405`, and the step **Fail after a crash of fetch_data.py** was skipped.
- The test also replaces `BASE`, because `main()` prints the path of `OUT` from there.
