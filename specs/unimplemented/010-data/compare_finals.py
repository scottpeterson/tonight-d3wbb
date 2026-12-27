"""Exit 1 if a saved final of commit A is missing or different in commit B: compare_finals.py A B"""

import json
import subprocess
import sys


def git(*args):
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, check=True
    ).stdout


def finals(commit):
    names = git("ls-tree", "--name-only", commit, "data/slates/").split()
    slates = [json.loads(git("show", f"{commit}:{name}")) for name in names]
    return {g["id"]: g["final"] for s in slates for g in s["games"] if g.get("final")}


before, after = finals(sys.argv[1]), finals(sys.argv[2])
changed = {i: (f, after.get(i)) for i, f in before.items() if after.get(i) != f}
print(
    f"{len(before)} finals before, {len(after)} after, {len(changed)} changed",
    changed or "",
)
sys.exit(1 if changed or not before else 0)
