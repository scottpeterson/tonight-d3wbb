# 003: Chart values in the card files

Status: Draft
Repository: tonight-d3wbb
Depends on: none
Checked against commit: none yet
Trial: none yet

**Draft because:** Claude must build a trial and send the spec to a reviewer.

## Summary

- **Outcome:** each game in `card/DATE.json` has the three values that a win probability chart needs. They are the pregame margin, the color of each team, and a value that says if `plays/DATE.json` has the game.
- **Request:** Scott, 2026-12-24, asked for a spec for the win probability chart in the app.
- **Out of scope:** the page of this website does not change.

## Known facts

- `write_card_files()` in `build_site.py` writes `homeChance` and no margin. `winProb()` needs `pregame_margin`.
- `data/team_colors.csv` has the colors. The card files do not.
- `docs/plays/DATE.json` is public. It has only the finished games whose box score page listed the plays. On 2026-12-22 that is 4 games.
