# (c) 2026 HoopsMatic. All rights reserved.
"""Titles from awards.json (scripts/titles.py) and playoff credit only for the team he finished the
season with (analysis.playoff_result, boards.py, assets/boards.js). Dec 2026."""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import analysis as A  # noqa: E402
import boards as B  # noqa: E402
import common  # noqa: E402
import titles as T  # noqa: E402

D = A.Data()
BY_NAME = {v["name"]: k for k, v in D.ids.items()}
BOARD = json.load(open(os.path.join(ROOT, "assets", "board.json"), encoding="utf-8"))
ROWS = {r[0]: r for r in BOARD["p"]}


def sm(name):
    return A.summary(D, BY_NAME[name])


def board(name):
    return B.player_metrics(ROWS[BY_NAME[name]], BOARD["t"], {"to": common.LAST_COMPLETE})


@pytest.mark.parametrize("name,n", [
    ("Adrian Dantley", 0), ("Elgin Baylor", 0), ("Jonas Valanciunas", 0), ("Anderson Varejao", 0),
    ("Dave Cowens", 2), ("James Wiseman", 1), ("LeBron James", 4), ("Robert Horry", 7),
    ("Sam Hauser", 1),          # played the 2024 playoffs for Boston; the Awards sheet misses him
    ("Phil Jackson", 2),        # 1969-70 on the title team without playing
])
def test_titles(name, n):
    assert sm(name)["titles"] == n
    assert board(name)["titles"] == n


def test_title_seasons():
    assert sm("Dave Cowens")["titleYears"] == [1974, 1976]
    assert sm("James Wiseman")["titleYears"] == [2022]
    assert sm("LeBron James")["titleYears"] == [2012, 2013, 2016, 2020]


def test_no_unmatched_title_rows():
    doc = json.load(open(os.path.join(ROOT, "data", "titles.json"), encoding="utf-8"))
    assert doc["unmatched"] == []


def test_sun_yue_display_name():
    assert D.ids["201180"]["name"] == "Sun Yue"
    assert D.ids["201180"]["slug"] == "sun-sun"          # the page address stays
    assert 2009 in D.titles["201180"]


def test_left_before_the_title_run_gets_no_playoff_credit():
    # Baylor retired in Nov 1971, Varejao was waived in Feb 2017: no trip, no title run that season
    for name, sy in (("Elgin Baylor", 1972), ("Anderson Varejao", 2017)):
        main, end, lst = D.season_main(BY_NAME[name])[sy]
        assert A.playoff_result(D, end, lst) is None


def test_title_without_games_is_deepest_run():
    w = sm("James Wiseman")
    assert w["deepest"][0]["po"] == "Champion"
    assert board("James Wiseman")["deep"] == 5


def test_finished_with_a_playoff_only_team():
    # Kleber: traded to the Lakers in Feb 2025, played only playoff games for them
    main, end, lst = D.season_main(BY_NAME["Maxi Kleber"])[2025]
    pr = A.playoff_result(D, end, lst)
    assert pr and pr[0]["f"] == "LAL"


def test_traded_away_from_champion_no_credit():
    # Dantley: Detroit 1988-89 until Feb, finished with Dallas (missed playoffs)
    main, end, lst = D.season_main(BY_NAME["Adrian Dantley"])[1989]
    assert end["f"] == "DAL"
    pr = A.playoff_result(D, end, lst)
    assert pr is None or pr[0]["po"] != "Champion"


def test_board_matches_summary_trips_titles():
    for name in ("Elgin Baylor", "Anderson Varejao", "Maxi Kleber", "Shaquille Harrison", "LeBron James",
                 "Robert Horry", "Dave Cowens", "Adrian Dantley"):
        s, b = sm(name), board(name)
        assert (s["trips"], s["titles"]) == (b["trips"], b["titles"]), name


def test_ambiguous_name_goes_to_the_champion():
    ids = {"1": {"name": "Bobby Jones", "rsName": "Bobby Jones"}, "2": {"name": "Bobby Jones", "rsName": "Bobby Jones"}}
    players = {"1": {"seasons": [{"s": 1983, "f": "PHI", "g": 70}]}, "2": {"seasons": [{"s": 1983, "f": "CHI", "g": 50}]}}
    teams = {"PHI-1983": {"s": 1983, "f": "PHI", "po": "Champion"}}
    t, un, played = T.build([{"PLAYER / COACH": "Bobby Jones", "AWARD": "NBA Champion", "YEAR": "1983"}],
                            ids, players, teams, {})
    assert t == {"1": [1983]} and un == [] and played == []


def test_rebuild_guard(tmp_path, monkeypatch):
    g = tmp_path / "guard.json"
    g.write_text(json.dumps({"pending": ["daily_story", "fun_facts"], "boards": ["titles"], "types": ["streak"]}))
    monkeypatch.setattr(common, "REBUILD_GUARD", str(g))
    assert common.rebuild_skip("daily_story") == ({"titles"}, {"streak"})
    common.rebuild_done("daily_story")
    assert common.rebuild_skip("daily_story") == (set(), set())
    assert common.rebuild_skip("fun_facts") == ({"titles"}, {"streak"})
