# (c) 2026 HoopsMatic. All rights reserved.
"""The four browse pages: seasons, stories, compare, players A to Z. They open with names, faces and
numbers, never a bare list of links."""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def seasons():
    rows = json.loads(read("data/team_seasons.json")).values()
    return [t for t in rows if t["s"] <= 2026]


def test_seasons_every_champion_and_every_title_dot():
    t = read("seasons/index.html")
    champs = [x for x in seasons() if x["po"] == "Champion"]
    rows = re.findall(r'<a class="srl" href="(\d{4}-\d\d)\.html">', t)
    assert len(rows) == len(set(rows)) == len(champs) and rows == sorted(rows, reverse=True)
    chart = t[t.index('class="tc"'):t.index("</section>", t.index('class="tc"'))]
    assert len(re.findall(r'<a href="\d{4}-\d\d\.html" style="left:', chart)) == len(champs)
    assert sum(int(n) for n in re.findall(r"<b>(\d+)<span", chart)) == len(champs)
    assert len(re.findall(r'<i style="left:', chart)) == sum(1 for x in seasons() if x["po"] == "Finalist" and x["f"] in {c["f"] for c in champs})
    row = next(x for x in re.findall(r"<li>.*?</li>", t) if ">2015-16<" in x and "srl" in x)
    assert "Cleveland" in row and "LeBron James" in row and "Finals MVP" in row and "beat Golden State 4\u20133" in row
    for href in re.findall(r'href="(\d{4}-\d\d)\.html', t):
        assert os.path.exists(os.path.join(ROOT, "seasons", href + ".html")), href


def test_stories_show_the_news_of_every_night():
    t = read("stories/index.html")
    st = json.loads(read("data/stories.json"))["stories"]
    for x in st:
        assert f'href="{x["date"]}.html"' in t, x["date"]
    nights = t[t.index('class="nights'):]
    assert nights.count("<h3>") == len(st) - 1
    assert "Last night in Team Success \u00b7" not in nights          # the news, never the same title over and over


def test_compare_opens_with_a_result():
    t = read("compare/index.html")
    a, b = re.search(r'data-a="([^"]+)" data-b="([^"]+)"', t).groups()
    assert a != b and t.count('class="tally"') == 1
    pages = json.loads(read("assets/compare-pairs.json"))
    links = re.findall(r'<ul class="mus">(.*?)</ul>', t, re.S)
    assert len(links) == 2 and all(x.count("<li>") == 6 for x in links)
    for href in re.findall(r'<li><a href="([^"]+)"', "".join(links)):
        assert href.startswith("./?a=") or href[len("../compare/"):-len(".html")] in pages, href
    assert 'class="finder top"' not in t and 'class="finder bottom"' not in t


def test_compare_opens_with_the_season_table():
    """The pair it opens with has its season table in the page, the same one as on the pair's own page."""
    t = read("compare/index.html")
    a, b = re.search(r'data-a="([^"]+)" data-b="([^"]+)"', t).groups()
    sec = t[t.index('<section><h2 id="cap-cmp">'):t.index('<p class="more">')]
    assert t.index('class="tally"') < t.index('id="cap-cmp"') < t.index('class="mubox"')
    assert sec.count("<tr><td") == sec.count('<div class="cc-h">') > 0
    lo, hi = sorted((a, b))
    if (a, b) == (lo, hi) and f"{lo}--{hi}" in json.loads(read("assets/compare-pairs.json")):
        assert sec.strip() in read(f"compare/{lo}--{hi}.html")
    assert "season by season</a>" not in t                          # nothing left to open


def test_players_rows_have_numbers_and_keep_everybody():
    total = 0
    for c in "abcdefghijklmnopqrstuvwxyz":
        t = read(f"players/{c}.html")
        rows = re.findall(r'<li data-n="(\d+)" data-w="(\d+)" data-g="(\d+)"', t)
        wins = [int(r[1]) for r in rows]
        assert wins == sorted(wins, reverse=True) and {int(r[0]) for r in rows} == set(range(len(rows))), c
        total += len(rows)
    assert total == len(json.loads(read("assets/players.json")))


def test_browse_script_builds_nothing_from_strings():
    js = read("assets/browse.js")
    assert "innerHTML" not in js and "insertAdjacentHTML" not in js
    assert "innerHTML" not in read("assets/compare.js")
