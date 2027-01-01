"""A click on a header sorts the table by the column under that header, in a real browser."""
import pytest

import build_site as b

sync_api = pytest.importorskip("playwright.sync_api")


def player(name, pts, gmsc, adj, home):
    return {"name": name, "team": "Hope", "class": "SR", "reason": "", "gmsc": gmsc, "adj": adj, "date": "2026-11-06",
            "line": {"min": 30, "pts": pts, "reb": 5, "ast": 3, "stl": 1, "blk": 1, "fgm": 7, "fga": 12},
            "game": {"home": home, "away": "Smith"}}


def test_each_header_after_the_hidden_phone_cell_sorts_its_own_column():
    table = b.nc_table([player("Ada", 11, 30.0, 21.0, "Trine"), player("Bea", 25, 10.0, 22.0, "Alma"),
                        player("Cyd", 17, 20.0, 9.0, "Calvin")], "")
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(b.head() + table + b.footer())
        order = {}
        for header in ("Game score", "Adjusted game score", "Game"):
            page.get_by_role("columnheader", name=header, exact=True).click()
            order[header] = page.locator("tbody td.p").all_text_contents()
        browser.close()
    assert order == {"Game score": ["Bea", "Cyd", "Ada"], "Adjusted game score": ["Cyd", "Ada", "Bea"],
                     "Game": ["Bea", "Cyd", "Ada"]}
