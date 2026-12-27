# (c) 2026 HoopsMatic. All rights reserved.
"""Records from the Stat Streaks box score export, on-court numbers from Ramiro's files, each on its own
clock (scripts/boxscore_export.py + scripts/update_current.py). No network: a tiny made-up season."""
import copy
import json
import os
import re
import sys
from collections import defaultdict

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import boxscore_export as BX  # noqa: E402
import daily_story as DS  # noqa: E402
import fun_facts as F  # noqa: E402
import source_stamps as SS  # noqa: E402
import update_current as U  # noqa: E402

SY = 2027
KEYS = U.COURT_KEYS
TEAMS = {"BOS": range(101, 107), "NYK": range(201, 207)}          # six players each; the first five start
# (gid, date, home, away, home score, away score); player 101 misses game 3
GAMES = [("0022600001", "2026-10-20", "BOS", "NYK", 110, 100), ("0022600002", "2026-10-22", "NYK", "BOS", 90, 95),
         ("0022600003", "2026-12-23", "BOS", "NYK", 99, 101), ("0022600004", "2026-12-25", "NYK", "BOS", 100, 120)]
NAMES = {p: f"Test Player{chr(65 + i)}{t}" for t, ps in TEAMS.items() for i, p in enumerate(ps)}


def plays(pid, gid):
    return not (pid == 101 and gid == "0022600003")


def export(games):
    """The three files of an export with these games, as {url: bytes}."""
    box = [{"gameId": g[0], "date": g[1], "sy": SY, "team": t, "personId": p, "name": NAMES[p], "min": 20, "pts": 8}
           for g in games for t in g[2:4] for p in TEAMS[t] if plays(p, g[0])]
    rows = [dict(zip(("gameId", "date", "home", "away", "homeScore", "awayScore"), g), sy=SY) for g in games]
    man = {"seasons": {str(SY): {"games": len(games), "player_lines": len(box), "through": max(g[1] for g in games)}}}
    lines = lambda x: ("\n".join(json.dumps(r) for r in x) + "\n").encode()  # noqa: E731
    g_url, b_url = BX.files(SY)
    return {BX.BASE + "manifest.json": json.dumps(man).encode(), g_url: lines(rows), b_url: lines(box)}


def lineups(gids):
    """Stand-in for build_history.ramiro_season: 48 possessions a team, each player on for 40."""
    def f(sy, kind, games):
        r = {"on": {}, "team": {}, "starters": defaultdict(set), "clutch_games": set(gids), "clutch_on": set(), "pteam": {}}
        for gid in gids:
            for t in TEAMS:
                r["team"][(gid, t)] = [50, 48, 45, 48]
                r["starters"][(gid, t)] = set(list(TEAMS[t])[:5])
                for p in TEAMS[t]:
                    if plays(p, gid):
                        r["on"][(p, gid)] = [40, 40, 35, 40]
                        r["pteam"][(p, gid)] = t
                        r["clutch_on"].add((p, gid))
        return r
    return f


@pytest.fixture
def run(tmp_path, monkeypatch):
    """run(files, gids with lineups, **sources) -> current.json after one update."""
    (tmp_path / "player_ids.json").write_text("{}")
    monkeypatch.setattr(U, "DATA", str(tmp_path))
    monkeypatch.setattr(U, "HS_DIR", str(tmp_path / "hs"))
    monkeypatch.setattr(U, "get", lambda *a, **k: None)
    monkeypatch.setattr(U, "lineup_names", lambda sy: {})

    def go(files, gids, archive=None, pbp=None, downloads=True, stamp="v1"):
        monkeypatch.setattr(BX, "fetch", lambda url, timeout=0: files.get(url))
        monkeypatch.setattr(U, "fetch", lambda *a, **k: "file" if downloads else None)
        monkeypatch.setattr(U.bh, "ramiro_season", lineups(gids))
        monkeypatch.setattr(U, "games_from_boxscores", lambda sy: archive)
        monkeypatch.setattr(U, "games_from_ramiro", lambda sy: pbp)
        monkeypatch.setattr(SS, "live_stamps", lambda sy=SY: {t: {"etag": stamp, "last_modified": ""} for t in SS.FILES})
        go.changed = U.build(SY)
        return json.loads((tmp_path / "current.json").read_text())
    go.dir = tmp_path
    return go


ALL = [g[0] for g in GAMES]


def court(doc):
    return {p: [{k: x[k] for k in KEYS} for x in sts] for p, sts in doc["players"].items()}


def game(g):
    return {"gid": g[0], "sy": SY, "t": "2", "date": g[1], "h": g[2], "a": g[3], "hs": g[4], "as": g[5]}


def test_export_ahead_of_ramiro(run):
    before = run(export(GAMES[:3]), ALL[:3])
    assert before["through"] == before["courtThrough"] == "2026-12-23" and before["courtMissing"] == []
    after = run(export(GAMES), ALL[:3])
    assert run.changed and after["games"] == 4 and after["through"] == "2026-12-25"
    assert after["teams"] == {"BOS": [3, 1], "NYK": [1, 3]}
    p = after["players"]["101"][0]
    assert (p["g"], p["w"], p["l"], p["ow"], p["ol"]) == (3, 3, 0, 0, 1)
    # on-court numbers, starts and bench do not move, and the 30 days end on the on-court date
    assert court(after) == court(before)
    assert after["courtThrough"] == "2026-12-23" and after["courtMissing"] == [ALL[3]]
    assert after["cutoff30"] == before["cutoff30"] == "2026-11-24"
    assert sum(after["players"]["106"][0]["bn"]) == 3 and sum(after["players"]["102"][0]["st"]) == 3


def test_ramiro_catches_up(run):
    late = run(export(GAMES), ALL[:3])
    done = run(export(GAMES), ALL, stamp="v2")
    assert run.changed and done["courtThrough"] == done["through"] == "2026-12-25" and done["courtMissing"] == []
    assert done["players"]["102"][0]["st"] == [3, 1] and done["players"]["106"][0]["bn"] == [3, 1]
    assert done["players"]["101"][0]["on"] == [120, 120, 105, 120]
    assert (done["teams"], done["log"]) == (late["teams"], late["log"])
    run(export(GAMES), ALL, stamp="v2")
    assert not run.changed                                    # nothing new: nothing to commit


def test_half_a_night_of_lineups_is_not_the_on_court_date(run):
    games = GAMES[:3] + [("0022600005", "2026-12-25", "BOS", "NYK", 101, 99), GAMES[3]]
    doc = run(export(games), ALL)                             # his file has one of the two Dec. 25 games
    assert doc["courtThrough"] == "2026-12-23" and doc["courtMissing"] == ["0022600004", "0022600005"]
    assert sum(doc["players"]["102"][0]["st"]) == 3


@pytest.mark.parametrize("break_it", ["gone", "cut", "shorter", "earlier", "tie", "team", "json", "no-manifest", "future"])
def test_bad_export_never_goes_backwards(run, break_it, capsys):
    good = run(export(GAMES[:3]), ALL[:3])
    files, bad = export(GAMES), copy.deepcopy(GAMES)
    g_url, b_url = BX.files(SY)
    if break_it == "gone":
        files = {}
    elif break_it == "cut":
        files[b_url] = b"\n".join(files[b_url].splitlines()[:20])
    elif break_it == "json":
        files[g_url] = files[g_url][:-9]
    elif break_it == "no-manifest":
        files[BX.BASE + "manifest.json"] = b"<html>"
    elif break_it == "shorter":
        files = export(GAMES[:2])
    else:
        bad[3] = {"earlier": ("0022600099", "2026-10-21", "NYK", "BOS", 100, 120),
                  "tie": (ALL[3], "2026-12-25", "NYK", "BOS", 100, 100),
                  "team": (ALL[3], "2026-12-25", "NYK", "BOS", 100, 120),
                  "future": (ALL[3], "2027-06-29", "NYK", "BOS", 100, 120)}[break_it]
        files = export(bad[:2] + bad[3:] if break_it == "earlier" else bad)
        if break_it == "team":
            files[g_url] = files[g_url].replace(b'"away": "BOS", "homeScore": 100', b'"away": "XXX", "homeScore": 100')
    doc = run(files, ALL[:3])
    assert "Stat Streaks export not used" in capsys.readouterr().out
    same = [k for k in good if k != "sources"]
    assert {k: doc[k] for k in same} == {k: good[k] for k in same}
    assert doc["sources"]["export"] == good["sources"]["export"]


def test_fallback_order(run):
    good = run(export(GAMES[:3]), ALL[:3])
    new = {ALL[3]: game(GAMES[3])}
    app = {(p, ALL[3]): t for t, ps in TEAMS.items() for p in ps}
    # the archive first, then Ramiro's play-by-play (his lineups say who played); the old games stay
    a = run({}, ALL[:3], archive=(new, app, {}), pbp=new)
    assert a["games"] == 4 and a["source"].startswith("nba-boxscores") and a["log"]["games"][:3] == good["log"]["games"]
    assert a["courtThrough"] == "2026-12-23" and a["sources"]["export"] == good["sources"]["export"]
    (run.dir / "current.json").write_text(json.dumps(good))
    b = run({}, ALL, pbp=new)
    assert b["games"] == 4 and b["source"].startswith("Ramiro play-by-play") and b["teams"] == a["teams"]
    # play-by-play without lineups: nobody listed, so the game waits instead of counting as missed by all
    (run.dir / "current.json").write_text(json.dumps(good))
    assert run({}, ALL[:3], pbp=new)["games"] == 3


def test_ramiro_unreadable_or_shorter(run):
    good = run(export(GAMES[:3]), ALL[:3])
    for kw in ({"downloads": False}, {}):
        doc = run(export(GAMES), ALL[:3] if kw else ALL[:1], stamp="v2", **kw)
        assert doc["games"] == 4 and court(doc) == court(good) and doc["courtThrough"] == "2026-12-23"
        assert doc["courtMissing"] == [ALL[3]]
        # a failed download is tried again; a file that was read is not
        assert doc["sources"]["pbp"]["etag"] == ("v1" if kw else "v2")


def test_slugs_never_change(run):
    first = run(export(GAMES[:3]), ALL[:3])
    files = export(GAMES)
    g_url, b_url = BX.files(SY)
    files[b_url] = files[b_url].replace(b"Test PlayerABOS", b"T\\u00e9st Player-A Jr.")
    again = run(files, ALL[:3])
    assert again["newIds"] == first["newIds"] and len(first["newIds"]) == 12


def test_version_check():
    cur = {"games": 465, "through": "2026-12-26", "sources": {"export": {"etag": "a"}, "exportRefused": {"etag": "bad"}}}
    live = lambda e, g, d: {"etag": e, "games": g, "through": d}  # noqa: E731
    assert BX.state(cur, live("a", 465, "2026-12-26")) == "unchanged"
    assert BX.state(cur, live("b", 473, "2026-12-27")) == "changed"
    assert BX.state(cur, live("c", 465, "2026-12-26")) == "changed"          # a corrected score
    assert BX.state(cur, live("old", 460, "2026-12-25")) == "unchanged"      # an old copy, never a reason
    assert BX.state(cur, live("bad", 473, "2026-12-27")) == "unchanged"      # already refused
    assert BX.state(cur, None) == "unknown"
    assert SS.combined("unknown", "changed") == "changed" and SS.combined("unchanged", "unknown") == "unchanged"


def test_day_list_is_not_rewritten_when_lineups_arrive(tmp_path, monkeypatch):
    cur = json.load(open(os.path.join(ROOT, "data", "current.json"), encoding="utf-8"))
    thr = cur["through"]
    st = json.dumps({"stories": [{"date": "2099-01-02", "cutoff": thr, "items": [], "players": []}]})
    fx = json.dumps({"date": "2099-01-02", "cutoff": thr, "against": f"2099-01-02|{thr}", "facts": [], "history": {}})
    (tmp_path / "stories.json").write_text(st)
    (tmp_path / "facts.json").write_text(fx)
    (tmp_path / "current.json").write_text(json.dumps({**cur, "courtThrough": thr, "courtMissing": []}))
    monkeypatch.setattr(DS, "DATA", str(tmp_path))
    monkeypatch.setattr(F, "DATA", str(tmp_path))
    assert DS.build("2099-01-02") is False and F.build("2099-01-02") is False      # the same day
    assert DS.build("2099-01-03") is False                                         # the next day: no repeat
    assert (tmp_path / "stories.json").read_text() == st and (tmp_path / "facts.json").read_text() == fx


# ---- the committed data and pages --------------------------------------------------------------------
def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_committed_data_adds_up():
    cur = json.loads(read("data/current.json"))
    log = {g[0]: g for g in cur["log"]["games"]}
    assert len(log) == cur["games"] and max(g[1] for g in log.values()) == cur["through"] >= cur["courtThrough"]
    rec = defaultdict(lambda: [0, 0])
    for _, _, h, a, hs, as_ in log.values():
        rec[h][hs < as_] += 1
        rec[a][as_ < hs] += 1
    assert dict(rec) == cur["teams"]
    missing = set(cur["courtMissing"])
    assert missing <= set(log) and all(log[g][1] <= cur["courtThrough"] for g in set(log) - missing)
    for pid, sts in cur["players"].items():
        for x in sts:
            have = sum(1 for gid, v in cur["log"]["app"].items() if gid not in missing
                       and int(pid) in v[0 if log[gid][2] == x["f"] else 1] and x["f"] in log[gid][2:4])
            assert sum(x["st"]) + sum(x["bn"]) == have <= x["g"], pid


@pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, "index.html")), reason="site not built")
def test_pages_show_the_true_date():
    from build_site import nice_date, short_day
    cur = json.loads(read("data/current.json"))
    rec, crt = nice_date(cur["through"]), nice_date(cur["courtThrough"])
    late = rec != crt
    home, board, player = read("index.html"), read("lists/on-off-movers.html"), read("player/rudy-gobert.html")
    assert f"Games through {rec}." in home and f"Games through {rec}," in player
    assert f"–{short_day(cur['courtThrough'])})" in home                         # the 30 days end on it
    lineup = re.search(r'<h2 id="cap-lineup">.*?</p>', player, re.S).group(0)
    assert f"through {crt}. On court is" in lineup
    for page in (home, board, player):
        assert (("n-court numbers" in page) and f"through {crt}" in page) if late else "n-court numbers" not in page
    assert "official" not in read("how-we-count.html").split("<h2>Sources</h2>")[1].split("</section>")[0].lower()
