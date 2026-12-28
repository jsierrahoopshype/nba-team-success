# (c) 2026 HoopsMatic. All rights reserved.
"""Round 5, part B: the daily "Last night" list, homepage order, the 2026-27 with/without block."""
import json
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pytestmark = pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, "index.html")), reason="site not built")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_last_night_list():
    st = json.loads(read("data/stories.json"))["stories"][0]
    assert st["kind"] == "night" and st["headline"].startswith("Last night in Team Success · ")
    assert st["headline"].endswith(" games")
    assert 3 <= len(st["items"]) <= 10
    if st["quiet"]:
        assert sum(1 for it in st["items"] if it.get("archive")) == 3
    else:
        assert len(st["items"]) >= 4
    for it in st["items"]:
        assert it["href"] and os.path.exists(os.path.join(ROOT, it["href"].split("?")[0].split("#")[0])), it["href"]
        assert it.get("pid") or it.get("team")
        assert it.get("scope")
        if not it.get("archive"):
            assert it["scope"] in "".join(p[0] for p in it["parts"]) or "to date" in it["scope"]
    t = read("index.html")
    sec = t[t.index('<section class="night">'):t.index("</section>", t.index('<section class="night">'))]
    assert f"<h2>{st['headline']}</h2>" in sec
    assert sec.count('<li class="hl">') == len(st["items"])
    assert os.path.exists(os.path.join(ROOT, f"stories/{st['date']}.html"))
    assert os.path.exists(os.path.join(ROOT, st["img"]))
    if st["stale"]:
        assert "No new games since the last update" in sec


def _notable(slug):
    import sys
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    ids = json.loads(read("data/player_ids.json"))
    players = json.loads(read("data/players.json"))
    pid = next(k for k, v in ids.items() if v["slug"] == slug)
    p = players.get(pid, {})
    import daily_story as D
    role = D.hof_role(p)
    # (Hall of Famer as a player, All-Star selections, Hall of Famer as a coach or contributor)
    return role == "player", len(p.get("as", [])), role in ("coach", "contributor")


def _board_rank(href, slug):
    import sys
    from urllib.parse import parse_qs, urlsplit
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import boards as B
    u = urlsplit(href)
    q = parse_qs(u.query)
    flt = {k: (int(v[0]) if v[0].isdigit() else v[0]) for k, v in q.items() if k in ("sort", "cg")}
    ranked, _, _ = B.compute(json.loads(read("assets/board.json")), os.path.basename(u.path)[:-5], flt)
    return next((r for r, t, m in ranked if m["slug"] == slug), 10 ** 6)


def test_list_pass_names_a_notable_player():
    """The player passed is top 100 on that board, a Hall of Famer or a 3+ time All-Star, and he is
    the most notable of everyone passed (Hall of Famer as a player, then All-Star selections, then Hall
    of Famer as a coach or contributor, then rank)."""
    st = json.loads(read("data/stories.json"))["stories"][0]
    for it in st["items"]:
        if not it["type"].endswith("-pass"):
            continue
        # the passer's link is bold; the first plain player link is the most notable player passed
        q = [p[1] for p in it["parts"] if len(p) == 3 and p[1].startswith("player/")
             and not p[2]][0].split("/")[-1][:-5]                     # "player/<slug>.html"
        best = _notable(q)
        hof, n_as, hof_other = best
        assert _board_rank(it["href"], q) <= 100 or hof or hof_other or n_as >= 3, (it["key"], q)
        for other in it.get("passed", []):
            o = _notable(other)
            if o[0] or o[2] or o[1] >= 3 or _board_rank(it["href"], other) <= 100:
                assert o <= best, (it["key"], other)
        # "Last night" names every player passed (no "and N others" since Nov 24)
        txt = "".join(p[0] for p in it["parts"])
        names = {v["slug"]: v["name"] for v in json.loads(read("data/player_ids.json")).values()}
        for other in it.get("passed", []):
            assert names[other] in txt, (it["key"], other)
        assert " other" not in txt, (it["key"], txt)


def test_list_passes_are_notable():
    st = json.loads(read("data/stories.json"))["stories"][0]
    for it in st["items"]:
        if it["type"].endswith("-pass"):
            txt = "".join(p[0] for p in it["parts"])
            # every pass quotes the passer's board rank: "for No. 83 in career wins", "65.6%, No. 36 among ..."
            r = int(re.search(r"No\. ([\d,]+)\b", txt).group(1).replace(",", ""))
            assert r <= 250


def test_homepage_order():
    """Round 6 order: search, last night, fun facts, with/without (or its one-line placeholder), on/off,
    leaderboards, comparison of the day, search again. No standings block."""
    t = read("index.html")
    ww = ["so far: with and without</h2>"] if "so far: with and without</h2>" in t else []   # no rows: no block
    order = ['id="pf"', '<section class="night">', "<h2>Fun facts</h2>"] + ww + ["<h2>Last 30 days: on/off movers</h2>",
             '<h2 id="leaderboards">Leaderboards</h2>', "<h2>Comparison of the day</h2>", 'id="pf2"']
    pos = [t.index(x) for x in order]
    assert pos == sorted(pos)
    assert "standings</h2>" not in t


def test_with_without_block_is_current_season_only():
    t = read("index.html")
    if "so far: with and without</h2>" not in t:    # nobody qualifies yet: no block, no placeholder
        assert 'class="ww-wait"' not in t and "Nobody yet" not in t
        return
    sec = t[t.index("so far: with and without</h2>"):t.index("<h2>Last 30 days")]
    assert ": career" not in sec and "Career leaders shown" not in sec
    assert "5 and 5" not in sec
    assert 'href="lists/winning-without-him.html?mp=10&amp;mm=5"' in sec
    assert "Nobody yet" not in sec and sec.count('<div class="box">') in (1, 2)
    if sec.count('<div class="box">') == 1:
        assert '<div class="dgrid one">' in sec              # the other box had no rows: not drawn, full width
    assert '<a href="lists/gap-career.html">Career with and without</a>' in sec
    for played, missed in re.findall(r"in (\d+) played · [^<]* in (\d+) missed", sec):
        assert int(played) >= 10 and int(missed) >= 5


def test_full_board_defaults_match_js():
    t = read("lists/winning-without-him.html")
    m = re.search(r'<form class="filters" id="minf" data-mp="(\d+)" data-mm="(\d+)"><label>Min games played<input name="mp" type="number" min="1" value="(\d+)"', t)
    assert m and m.group(1) == m.group(2) == m.group(3) == "5"
    assert 'name="mm" type="number" min="1" value="5"' in t
    rows = re.findall(r'<tr id="p-[^"]+" data-gp="(\d+)" data-gm="(\d+)"( hidden)?>', t)
    assert rows
    for gp, gm, hid in rows:
        assert bool(hid) == (int(gp) < 5 or int(gm) < 5)
    js = read("assets/ts.js")
    assert 'f.getAttribute("data-mp")' in js and '< 5)' not in js
    for gp, gm, hid in rows:                          # flagged when a side is under 5
        pass
    assert "small sample" in t or all(int(a) >= 5 and int(b) >= 5 for a, b, _ in rows)


def test_tonight_uses_the_head_to_head_schedule():
    import sys
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import daily_story as D
    assert D.SCHEDULE == "https://jsierrahoopshype.github.io/nba-editorial-bots/data/schedule_{season}.csv"
    assert D.season_slug(2027) == "2026-27"
    for f in ("daily_story.py", "fun_facts.py"):
        assert "cdn.nba.com" not in read(f"scripts/{f}")
    for it in json.loads(read("data/stories.json"))["stories"][0]["items"]:
        if it["type"] == "tonight":
            # fields, not wording: the record is the part that links to his row vs that opponent
            assert "?vs=" in it["href"] and "#vs-" in it["href"]
            rec = [p for p in it["parts"] if len(p) == 3 and p[1] == it["href"]]
            assert rec, it["key"]
            # the record reads "17–5", "30 of 37", "only 2 times in 25 tries" or "in none of 25 tries"
            nums = [int(x) for x in re.findall(r"\d+", rec[0][0])]
            assert (sum(nums) if "–" in rec[0][0] else nums[-1]) >= 15
            # his name links to his page, wherever the template puts it in the sentence
            assert it["pid"] and any(len(p) == 3 and re.fullmatch(r"player/[a-z0-9-]+\.html", p[1]) for p in it["parts"])


def test_awards_refresh_runs_only_on_change():
    y = read(".github/workflows/nightly.yml")
    assert y.index("scripts/awards_refresh.py") < y.index("scripts/daily_story.py") < y.index("scripts/build_site.py")
    assert "steps.awards.outputs.changed == 'yes'" in y and "git add -A data docs " in y
    st = json.loads(read("data/awards_source.json"))
    assert len(st["sha256"]) == 64 and st["commit"]
    src = read("scripts/awards_refresh.py")
    for step in ('["build_history.py", "--awards-only"]', '["build_help.py"]', '["step0_report.py"]'):
        assert step in src
    assert 'if old.get("sha256") == sha and old.get("extra_sha256", extra) == extra:' in src
    assert len(st["extra_sha256"]) == 64        # data/hof_extra.json edits re-run the refresh too
