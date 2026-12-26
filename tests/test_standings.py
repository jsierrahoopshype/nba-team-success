# (c) 2026 HoopsMatic. All rights reserved.
"""data/team_standings.csv: balanced seasons, records equal to the game logs, corrections in place."""
import csv
import json
import os
import shutil
import sys
from collections import defaultdict

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import fix_standings  # noqa: E402
from common import LAST_COMPLETE, STANDINGS_CODE_FIX  # noqa: E402

RECORDS = {("BOS", 1947): (22, 38), ("GSW", 1947): (35, 25), ("GSW", 1951): (40, 26),
           ("WSC", 1951): (10, 25), ("LAL", 1953): (48, 22), ("BAL", 1953): (16, 54)}
# The one 1953-54 Milwaukee Hawks vs Baltimore Bullets game missing from the box scores (a Hawks win).
KNOWN = {("ATL", 1954): ((21, 51), (20, 51)), ("BAL", 1954): ((16, 56), (16, 55))}


def sheet(path=fix_standings.CSV_PATH):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return {(STANDINGS_CODE_FIX.get(r["Team ABR"], r["Team ABR"]), int(r["SEASON"])): r
                for r in csv.DictReader(fh)}


def wl(r, prefix=""):
    a, b = (f"{prefix} W", f"{prefix} L") if prefix else ("Win", "Losses")
    return int(r[a]), int(r[b])


def share(r, col):
    v = r[col]
    return float(v) if "." in v else int(v) / 1000       # the sheet writes .367 as 367, .650 as 0.65


@pytest.fixture(scope="module")
def rows():
    return sheet()


@pytest.fixture(scope="module")
def games(rows):
    """(team, season) -> {"all" | "Home" | "Away" | "Conf" | "Div": [W, L]} from data/gamelog."""
    out = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for sy in range(1947, LAST_COMPLETE + 1):
        with open(os.path.join(ROOT, "data", "gamelog", f"{sy}.json"), encoding="utf-8") as fh:
            log = json.load(fh)["games"]
        for g in log:
            if g[0][2] != "2":
                continue
            h, a, home_won = g[2], g[3], g[6] > g[7]
            for me, opp, side, won in ((h, a, "Home", home_won), (a, h, "Away", not home_won)):
                keys = ["all", side]
                for col, k in (("Conference", "Conf"), ("Division", "Div")):
                    if rows[(me, sy)][col] == rows[(opp, sy)][col]:
                        keys.append(k)
                for k in keys:
                    out[(me, sy)][k][0 if won else 1] += 1
    return out


def test_wins_equal_losses_every_season(rows):
    tot = defaultdict(lambda: [0, 0])
    for (_, sy), r in rows.items():
        w, l = wl(r)
        tot[sy][0] += w
        tot[sy][1] += l
    assert len(tot) == LAST_COMPLETE - 1946
    assert {sy: t for sy, t in tot.items() if t[0] != t[1]} == {}


def test_records_match_the_game_logs(rows, games):
    diff = {k: (wl(r), tuple(games[k]["all"])) for k, r in rows.items() if wl(r) != tuple(games[k]["all"])}
    assert diff == KNOWN


def test_corrected_rows(rows, games):
    for k, rec in RECORDS.items():
        r = rows[k]
        assert wl(r) == rec, k
        assert abs(share(r, "W-L%") - rec[0] / sum(rec)) <= .000501, k
        for p in ("Home", "Away", "Conf", "Div"):
            w, l = wl(r, p)
            assert [w, l] == games[k][p], (k, p)
            assert abs(share(r, f"{p} W-L%") - w / (w + l)) <= .000501, (k, p)
        assert abs(float(r["RNK PTS"].replace(",", "")) % 1 - rec[0] / sum(rec)) <= .0051, k


def test_places_follow_the_records_in_the_corrected_seasons(rows):
    """League and conference places never put a worse record above a better one."""
    for sy in (1947, 1951, 1953):
        ts = [r for (_, s), r in rows.items() if s == sy]
        for col, group in (("Postition", None), ("Conf Pos", "Conference"), ("Div Pos", "Division")):
            for a in ts:
                for b in ts:
                    if group and a[group] != b[group]:
                        continue
                    wa, wb = wl(a), wl(b)
                    if wa[0] * sum(wb) > wb[0] * sum(wa):
                        assert int(a[col][:-2]) < int(b[col][:-2]), (sy, col, a["Team ABR"], b["Team ABR"])


def test_site_data_uses_the_sheet(rows):
    with open(os.path.join(ROOT, "data", "team_seasons.json"), encoding="utf-8") as fh:
        ts = json.load(fh)
    assert len(ts) == len(rows)
    for (f, sy), r in rows.items():
        t = ts[f"{f}-{sy}"]
        assert (t["w"], t["l"], t["rnk"]) == (*wl(r), int(r["RNK"])), (f, sy)


def test_a_fresh_paste_of_the_sheet_is_corrected(tmp_path):
    """The old wrong cells come back with a new copy of the sheet: apply() restores the same file."""
    p = str(tmp_path / "team_standings.csv")
    shutil.copy(fix_standings.CSV_PATH, p)
    assert fix_standings.apply(p) == []                  # the committed file already has every correction
    good = open(p, "rb").read()
    old = tmp_path / "old.json"
    old.write_text(json.dumps({"rows": {"BOS-1947": {"Win": "23", "Losses": "37"}, "TOH-1947": {"RNK": "9"}}}))
    assert len(fix_standings.apply(p, str(old))) == 3
    assert wl(sheet(p)[("BOS", 1947)]) == (23, 37)
    assert len(fix_standings.apply(p)) == 3
    assert open(p, "rb").read() == good
