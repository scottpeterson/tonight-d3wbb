#!/usr/bin/env python3
"""Write `data/team_names.csv`, `data/rosters.csv`, and `data/team_heights.csv`. The script fetch_data.py uses them to tell whether a
live stats feed shows the game on the card. The page shows the class year from rosters.csv beside a box
line. Also write data/other_d3_names.csv with the names of Division III women's teams that play this
season but do not count. Provisional members such as Johnson & Wales Charlotte are on it. A schedule
row that names one is then not read as a counting team with a similar name.

Reads ~/projects/d3-bball-npi/myapp/data. `D3 Schools Name Mapping.csv` gives every way a source writes
a school's name, and 2027/players.csv gives this season's rosters.

A host's crew can run one feed for every game of its tournament. So a feed that names neither team and has
none of their players belongs to another game.

The file data/team_heights.csv gives each team's average player height in inches, weighted by minutes played.
The height tag on a game card uses it.

Rerun after a roster update or a name change. Also rerun each week for new minutes.
"""
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

NPI = Path.home() / "projects" / "d3-bball-npi" / "myapp" / "data"
OUT = Path(__file__).resolve().parent.parent / "data"
SEASON = "2027"
HEIGHT = re.compile(r"^\s*(\d)\s*'\s*(\d{1,2})")
NAME_COLUMNS = ("Display", "Massey", "d3hoops", "stats.NCAA.org", "NCAA Championship Manual", "Former Display")


def clean(name):
    """'#Pratt Institute (active 2022-23)' -> 'Pratt Institute'."""
    name = re.sub(r"\s*\(active[^)]*\)", "", (name or "").lstrip("#")).strip()
    return "" if name == "-" else name


def main():
    with open(NPI / f"{SEASON}/teams_mapping.txt", newline="", encoding="utf-8") as f:
        teams = {row[2].strip() for row in csv.reader(f) if len(row) >= 3}
    names, others = {}, {}
    with open(NPI / "D3 Schools Name Mapping.csv", newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            seen = []
            for col in NAME_COLUMNS:
                n = clean(row.get(col))
                if n and n not in seen:
                    seen.append(n)
            if row["Display"] in teams:
                names[row["Display"]] = seen
            elif row["Display"] and row["Conference"].strip("- ") and row["Gender"] != "Men":
                # Keep a school with a conference and a women's team. Closed schools have "-" for
                # conference.
                others[row["Display"]] = seen
    for path, table in ((OUT / "team_names.csv", names), (OUT / "other_d3_names.csv", others)):
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["team", "names"])
            for team in sorted(table):
                w.writerow([team, "|".join(table[team])])
    rosters, inches, minutes = [], defaultdict(float), defaultdict(float)
    with open(NPI / f"{SEASON}/players.csv", newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            team = row["Team"].strip()
            if team in teams and row["Player"].strip():
                rosters.append((team, row["Player"].strip(), row.get("Class", "").strip()))
                height, played = HEIGHT.match(row.get("Height") or ""), float(row.get("MIN") or 0)
                if height and played > 0:
                    inches[team] += played * (int(height[1]) * 12 + int(height[2]))
                    minutes[team] += played
    with open(OUT / "rosters.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["team", "player", "class"])
        w.writerows(sorted(rosters))
    # Each team's color for the win probability chart, from the `bg` value in team_colors.json.
    colors = json.loads((NPI / "team_colors.json").read_text(encoding="utf-8"))
    with open(OUT / "team_colors.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["team", "color"])
        for team in sorted(teams):
            if (colors.get(team) or {}).get("bg"):
                w.writerow([team, colors[team]["bg"]])
    with open(OUT / "team_heights.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["team", "inches"])
        w.writerows((team, f"{inches[team] / minutes[team]:.2f}") for team in sorted(minutes))
    print(f"{len(names)} teams with names, {len(others)} other D3 teams, {len(rosters)} players, "
          f"{len(minutes)} team heights -> {OUT}")


if __name__ == "__main__":
    main()
