"""Tests for the Hope comparison with its own seasons. They cover box score totals, the season split, and the
rates the page computes."""
import json
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest

import fetch_data as f
from build_site import LIVE_JS

FIXTURES = Path(__file__).parent / "fixtures"


def test_box_totals_reads_each_team_totals_row():
    # Thiel at Fredonia, 2025-11-07. The Totals rows include team rebounds and team turnovers.
    t = f.box_totals((FIXTURES / "sidearm_boxscore.html").read_text())
    assert t["date"] == "11/7/2025"
    assert t["V"] == {"name": "Thiel", "fgm": 16, "fga": 50, "fg3m": 2, "fg3a": 11, "ftm": 10, "fta": 24,
                      "orb": 10, "drb": 28, "to": 26, "stl": 12, "pts": 44}
    assert t["H"]["name"] == "Fredonia" and t["H"]["pts"] == 71 and t["H"]["fg3a"] == 20
    # Points agree with the shooting lines.
    for side in "VH":
        x = t[side]
        assert 2 * x["fgm"] + x["fg3m"] + x["ftm"] == x["pts"]


def totals(**kw):
    return {k: kw.get(k, 1) for k in f.TOTAL_KEYS}


def test_hope_section_counts_2026_27_games_before_the_night_only():
    games = [
        {"season": "2025-26", "date": "2026-01-10", "hope": totals(pts=70), "opp": totals(pts=60)},
        {"season": "2026-27", "date": "2026-11-24", "hope": totals(pts=80), "opp": totals(pts=50)},
        {"season": "2026-27", "date": "2026-12-05", "hope": totals(pts=90), "opp": totals(pts=40)},
    ]
    s = f.hope_section(date(2026, 12, 5), games)
    assert {k: v["n"] for k, v in s["base"].items()} == {"2025-26": 1, "2026-27": 1, "both": 2}
    assert s["base"]["both"]["hope"]["pts"] == 150 and s["base"]["2026-27"]["opp"]["pts"] == 50
    # The night's own box score is this game. It stays out of the season columns.
    assert s["game"] == {"hope": games[2]["hope"], "opp": games[2]["opp"]}
    assert f.hope_section(date(2026, 12, 6), games)["base"]["2026-27"]["n"] == 2


def hope_js():
    start = LIVE_JS.index("const HOPE='Hope'")
    return LIVE_JS[start:LIVE_JS.index("function renderHope")]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_hope_rates_match_the_formulas():
    h = {"fgm": 30, "fga": 60, "fg3m": 8, "fg3a": 20, "ftm": 10, "fta": 14, "orb": 12, "drb": 28, "to": 14, "stl": 9, "pts": 78}
    o = {"fgm": 24, "fga": 62, "fg3m": 6, "fg3a": 25, "ftm": 8, "fta": 10, "orb": 10, "drb": 24, "to": 18, "stl": 7, "pts": 62}
    js = hope_js() + f"\nconsole.log(JSON.stringify(hopeRates({json.dumps(h)},{json.dumps(o)})));"
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    rates = {r["label"]: r["v"] for r in json.loads(out.stdout)}
    poss = (60 - 12 + 14 + 0.475 * 14 + 62 - 10 + 18 + 0.475 * 10) / 2
    assert rates["eFG%"] == pytest.approx((30 + 4) / 60 * 100)
    assert rates["Turnovers per 100"] == pytest.approx(14 / poss * 100)
    assert rates["ORB%"] == pytest.approx(12 / (12 + 24) * 100)
    assert rates["Opp eFG%"] == pytest.approx((24 + 3) / 62 * 100)
    assert rates["Opp turnovers per 100"] == pytest.approx(18 / poss * 100)
    assert rates["DRB%"] == pytest.approx(28 / (28 + 10) * 100)
    assert rates["Opp 3P%"] == pytest.approx(6 / 25 * 100)
    assert rates["Opp 3PA share"] == pytest.approx(25 / 62 * 100)
    assert rates["Steals per 100"] == pytest.approx(9 / poss * 100)


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_hope_rates_are_empty_before_any_shot():
    zero = {k: 0 for k in f.TOTAL_KEYS}
    js = hope_js() + f"\nconsole.log(JSON.stringify(hopeRates({json.dumps(zero)},{json.dumps(zero)}).map(r=>r.v)));"
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == [None] * 9


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_vs_both_colors_only_from_one_point():
    js = hope_js()
    js += "\nconsole.log(JSON.stringify([5.2,1,0.5,-0.9,-1,-13.3,null].map(hopeTone)));"
    out = subprocess.run(["node", "-e", js], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout) == ["better", "better", "", "", "worse", "worse", ""]
