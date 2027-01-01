"""Scores and player lines of past games: correct_finals() and tools/reread_box.py."""

import importlib.util
import json
from datetime import date
from pathlib import Path

import pytest

import fetch_data as f

spec = importlib.util.spec_from_file_location("reread_box", Path(__file__).parents[1] / "tools/reread_box.py")
reread_box = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reread_box)


def save(folder, day, *games):
    (folder / f"{day}.json").write_text(json.dumps({"date": day, "games": games}))


def finals(folder, day):
    return [g["final"] for g in json.loads((folder / f"{day}.json").read_text())["games"]]


def lines(home, away, home_points, away_points):
    return [{"team": home, "name": "Ana Diaz", "line": {"pts": home_points}},
            {"team": away, "name": "Bea Ruiz", "line": {"pts": away_points}}]


def stored(home, away, final, points, **more):
    return {"id": f"{away}-at-{home}", "date": "2026-11-07", "home": home, "away": away, "final": final, "box_read": True,
            "home_roster": ["Ana Diaz"], "away_roster": ["Bea Ruiz"], "top_lines": lines(home, away, *points), **more}


@pytest.fixture
def folders(monkeypatch, tmp_path):
    for name in ("SLATES", "PLAYS"):
        (tmp_path / name).mkdir()
        monkeypatch.setattr(f, name, tmp_path / name)
    return tmp_path / "SLATES"


def test_the_box_score_decides_between_the_saved_final_and_the_stat_lab(monkeypatch, folders, capsys):
    pages = {"beloit": (75, 62), "alfred": (58, 36)}
    monkeypatch.setattr(f, "read_box_page", lambda g, url: {
        "home": pages[url][0], "away": pages[url][1], "newcomers": [], "sat": [],
        "top": lines(g["home"], g["away"], *pages[url])})
    monkeypatch.setattr(f, "get", lambda url: "")
    monkeypatch.setattr(f, "page_plays", lambda text, url: None)
    save(folders, "2026-11-07",
         stored("Cedar Crest", "Elizabethtown", [68, 49], (49, 68)),  # the lines have the Stat Lab's score
         stored("Beloit", "Dominican", [59, 52], (59, 52), boxscore="beloit"),  # the page has it now
         stored("Alfred", "Hilbert", [58, 36], (58, 36), boxscore="alfred"),  # the Stat Lab is wrong
         stored("Hope", "Union", [80, 60], (80, 60), division=2),
         stored("Penn St. Abington", "Penn St. Berks", [89, 58], (84, 60), home_roster=["Tarianda Washington"]))
    plays = f.PLAYS / "2026-11-07.json"
    plays.write_text(json.dumps({"Elizabethtown-at-Cedar Crest": {"regulation": 4, "plays": [[4, 5, 68, 49]]}}))
    save(folders, "2027-01-01", stored("Curry", "Gordon", [70, 60], (71, 60)))
    f.correct_finals([
        # The Stat Lab can list the teams the other way around.
        {"date": "2026-11-07", "home": "Elizabethtown", "away": "Cedar Crest", "final": [68, 49]},
        {"date": "2026-11-07", "home": "Beloit", "away": "Dominican", "final": [75, 62]},
        {"date": "2026-11-07", "home": "Alfred", "away": "Hilbert", "final": [54, 61]},
        {"date": "2026-11-07", "home": "Hope", "away": "Union", "final": [1, 2]},
        {"date": "2026-11-07", "home": "Penn St. Abington", "away": "Penn St. Berks", "final": [84, 60]},
        {"date": "2027-01-01", "home": "Curry", "away": "Gordon", "final": [71, 60]},
    ], date(2027, 1, 1))
    assert finals(folders, "2026-11-07") == [[49, 68], [75, 62], [58, 36], [80, 60], [89, 58]]  # the last one has the lines of another game
    assert finals(folders, "2027-01-01") == [[70, 60]]  # today's games are still read by the finals pass
    assert json.loads(plays.read_text())["Elizabethtown-at-Cedar Crest"]["plays"] == [[4, 5, 49, 68]]
    beloit = json.loads((folders / "2026-11-07.json").read_text())["games"][1]
    assert f.lines_score(beloit) == [75, 62]
    assert "::warning::Hilbert-at-Alfred: the saved final is [58, 36], and the Stat Lab has [54, 61]" in capsys.readouterr().out


@pytest.mark.parametrize("plays, after", [
    ([[1, 500, 2, 0], [4, 5, 68, 49]], {"regulation": 4, "plays": [[1, 500, 0, 2], [4, 5, 49, 68]]}),  # reversed
    ([[1, 500, 2, 0], [4, 5, 49, 66]], {"tries": f.PLAY_TRIES}),  # not complete
    ([[1, 500, 0, 2], [4, 5, 49, 68]], {"regulation": 4, "plays": [[1, 500, 0, 2], [4, 5, 49, 68]]}),
])
def test_the_plays_end_at_the_corrected_final(folders, plays, after):
    game = stored("Cedar Crest", "Elizabethtown", [49, 68], (49, 68))
    path = f.PLAYS / "2026-11-07.json"
    path.write_text(json.dumps({game["id"]: {"regulation": 4, "plays": plays}, "other": {"tries": 1}}))
    f.fit_plays(game)
    assert json.loads(path.read_text()) == {game["id"]: after, "other": {"tries": 1}}


@pytest.mark.parametrize("points, final", [((49, 68), [49, 68]), ((40, 60), [68, 49])])
def test_a_final_that_its_box_score_adds_up_to_is_not_replaced(points, final):
    game = {"date": "2026-11-07", "home": "Cedar Crest", "away": "Elizabethtown", "neutral": False, "final": [68, 49]}
    old = stored("Cedar Crest", "Elizabethtown", [49, 68], points, id="2026-11-07-elizabethtown-at-cedarcrest")
    built = f.build_slate(date(2026, 11, 7), [game], {}, {}, {}, {}, {"games": [old]})
    assert built["games"][0]["final"] == final


def page(home_name="Uta Nakamura", home_points=56):
    return {"home": 56, "away": 53, "newcomers": [], "sat": [],
            "top": [{"team": "Smith", "name": home_name, "line": {"pts": home_points}},
                    {"team": "Immaculata", "name": "Lianna Adames", "line": {"pts": 53}}]}


def smith():
    return {"id": "2026-11-07-immaculata-at-smith", "home": "Smith", "away": "Immaculata", "final": [72, 65],
            "home_roster": ["Uta Nakamura"], "away_roster": ["Lianna Adames"], "top_lines": [{"name": "Atiya Watson"}]}


def test_a_box_score_read_again_replaces_the_lines(monkeypatch):
    monkeypatch.setattr(f, "read_box_page", lambda game, url: page())
    game = smith()
    assert reread_box.reread(game, "https://example.com/box") == (56, 53)
    assert [x["name"] for x in game["top_lines"]] == ["Uta Nakamura", "Lianna Adames"]


@pytest.mark.parametrize("result", [None, page(home_points=54), page(home_name="Virginia Johnson")])
def test_a_page_of_another_game_changes_nothing(monkeypatch, result):
    monkeypatch.setattr(f, "read_box_page", lambda game, url: result)
    game = smith()
    with pytest.raises(SystemExit):
        reread_box.reread(game, "https://example.com/box")
    assert game == smith()
