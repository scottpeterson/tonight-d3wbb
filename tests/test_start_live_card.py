"""tools/start_live_card.sh, with a stand-in for live_card.py, and its call in tools/dispatch_finals.sh."""
import os
import subprocess
import time
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
pytestmark = pytest.mark.skipif(os.uname().sysname != "Darwin", reason="the two scripts run on the Mac")


def program(path, text):
    path.write_text("#!/bin/bash\n" + text + "\n")
    path.chmod(0o755)
    return str(path)


def start(tmp_path, stand_in, *arguments):
    env = dict(os.environ, LIVE_CARD_PROGRAM=program(tmp_path / "stand_in", stand_in), LIVE_CARD_LOGS=str(tmp_path / "logs"),
               LIVE_CARD_NOTIFY=program(tmp_path / "notify", f'echo "$1" >> "{tmp_path}/notes"'))
    subprocess.run([TOOLS / "start_live_card.sh", *arguments], env=env, check=True, timeout=20)


def lines(path):
    return path.read_text().splitlines() if path.exists() else []


def test_the_program_runs_on_in_its_own_process_group(tmp_path):
    # launchd stops the process group of a job when the job ends, so the program must have another group.
    began = time.monotonic()
    start(tmp_path, f'ps -o pgid= -p $$ > "{tmp_path}/group"; sleep 3; echo done >> "{tmp_path}/end"')
    assert time.monotonic() - began < 2.5
    for _ in range(80):
        if lines(tmp_path / "end"):
            break
        time.sleep(0.1)
    assert lines(tmp_path / "end") == ["done"] and int(lines(tmp_path / "group")[0]) != os.getpgrp()


def test_the_second_fault_and_then_each_twelfth_give_a_notification(tmp_path):
    counts = []
    for _ in range(13):
        start(tmp_path, "exit 3", "--wait")
        counts.append(len(lines(tmp_path / "notes")))
    assert counts == [0, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 2]


def test_the_notification_names_the_log_that_has_the_fault(tmp_path):
    start(tmp_path, "exit 3", "--wait")
    start(tmp_path, "echo the fault; exit 3", "--wait")
    log = Path(lines(tmp_path / "notes")[0].split("See ")[1].rstrip("."))
    assert log == tmp_path / "logs" / "live_card.log" and "the fault" in lines(log)


def test_a_copy_that_runs_keeps_the_count_and_a_good_run_deletes_it(tmp_path):
    count = tmp_path / "logs" / "live_card.faults"
    start(tmp_path, "exit 3", "--wait")
    start(tmp_path, "exit 75", "--wait")
    assert lines(count) == ["1"]
    start(tmp_path, "exit 0", "--wait")
    assert not count.exists()


def test_a_large_log_keeps_its_last_part(tmp_path):
    log = tmp_path / "logs" / "live_card.log"
    log.parent.mkdir()
    log.write_text("old\n" * 300_000 + "newest\n")
    start(tmp_path, "echo next", "--wait")
    assert log.stat().st_size == 500_005 and lines(log)[-2:] == ["newest", "next"]


@pytest.mark.parametrize("month, arguments, calls", [("12", [], 1), ("07", [], 0), ("12", ["--reads"], 0)])
def test_dispatch_starts_it_in_the_season(tmp_path, month, arguments, calls):
    # A copy of the script with no GitHub, no runner clone, and no request: 14:00 UTC, and games_pending() says no.
    text = (TOOLS / "dispatch_finals.sh").read_text().replace("/usr/bin/python3", "/usr/bin/false").replace("/opt/homebrew/bin/gh", "/usr/bin/false")
    text = text.replace("/Users/scottpeterson/projects/tonight-d3wbb-runner", str(tmp_path / "no-clone"))
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "dispatch_finals.sh").write_text(text)
    program(tmp_path / "tools" / "start_live_card.sh", f'echo call >> "{tmp_path}/calls"')
    (tmp_path / "bin").mkdir()
    program(tmp_path / "bin" / "date", f'case "$*" in *%m) echo {month};; *%H) echo 14;; *) /bin/date "$@";; esac')
    subprocess.run(["/bin/bash", tmp_path / "tools" / "dispatch_finals.sh", *arguments],
                   env={"PATH": f"{tmp_path}/bin:/usr/bin:/bin"}, check=True, timeout=20)
    assert len(lines(tmp_path / "calls")) == calls
