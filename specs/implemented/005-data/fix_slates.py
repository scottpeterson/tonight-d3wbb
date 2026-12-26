"""Remove the values of a Division III school from the Division I or II host with the same name, in two saved games.

Usage: python3 fix_slates.py PATH_TO_THE_WORKTREE. A second run changes nothing.
"""

import json
import sys
from pathlib import Path

GAMES = {"2026-10-31": "2026-10-31-lagrange-at-union", "2026-11-05": "2026-11-05-fredoniast-at-cornell"}
EMPTY = {"home_rank": None, "home_tourn": 0.0, "home_def": None, "newcomers_home": []}

for day, game_id in GAMES.items():
    path = Path(sys.argv[1]) / "data" / "slates" / f"{day}.json"
    slate = json.loads(path.read_text())
    (game,) = [g for g in slate["games"] if g["id"] == game_id]
    if game["division"] not in (1, 2) or game["home"] == game["d3"]:
        raise SystemExit(f"{game_id}: the host is a Division III team")
    changed = [key for key, value in EMPTY.items() if game[key] != value]
    game.update(EMPTY)
    path.write_text(json.dumps(slate, separators=(",", ":")))
    print(game_id, "changed:", changed)
