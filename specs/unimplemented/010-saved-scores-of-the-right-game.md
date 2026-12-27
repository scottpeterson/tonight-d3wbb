<!-- ste-allow: API, JSON -->

# 010: Saved finals only from the right game

Status: Draft
Repository: tonight-d3wbb
Level: Full
Level because: the change decides which scores the site saves as finals
Depends on: 009

**Draft because:** Claude checks first if another check in `fetch_data.py` already rejects these feeds, and measures the rule of 009 on this function.

## Outcome

A saved final never comes from the feed of another game.

## Fault on `origin/main` now

`feed_is_game()` in `fetch_data.py` accepts a feed if one last name of each team is in the box score. Spec 009 corrects the same rule in `build_site.py`.
