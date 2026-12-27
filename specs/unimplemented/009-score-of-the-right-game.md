<!-- ste-allow: API, JSON -->

# 009: Live scores only from the right game

Status: Draft
Repository: tonight-d3wbb
Level: Full
Level because: real data is necessary to choose the rule that accepts a feed, and the web page and the phone app use it
Depends on: 008
Checked against commit: 5e8cf75a9ad51ad84d3bf82ef68a0c3259f2ef02

**Draft because:** Claude measures the rule on the box scores of this season, and writes the change on top of the trial of 008. A reviewer then reads both.

## Outcome

A game never shows the score of another game, and it becomes final only when it is over.

## Faults on `origin/main` now

1. `feedIsGame()` in `build_site.py` accepts a feed if one last name of each team is in the box score. Two common last names in another game are enough. In a simulation, a card then showed the score of the other game, live and as a final.
2. `readFeed()` reads a game as complete at 0:00 of the last period with no tie. `sidearm_over()` in `fetch_data.py` also needs the newest play at 0:00, since St. Mary's (MD) vs Goucher on 2026-12-19. The page and `live_card.py` do not have that rule.
3. A shot at the end can be corrected, or a tie can follow it. The feed then shows 0:00 with a leader for a moment before overtime. `live_card.py` keeps that score as a final.
4. `tools/start_live_card.sh` always names `logs/live_card.log` in its notification, also for a program with another log folder.

## Scope

- **Included:** `feedIsGame()`, the rule for a final in `readFeed()`, the final in `live_card.py`, and the text of the notification
- **Excluded:** `fetch_data.py`, which has its own check
