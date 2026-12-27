# (c) 2026 HoopsMatic. All rights reserved.
"""The late-data warning (scripts/stale_check.py + .github/workflows/stale-check.yml): deadlines, nights
with no games, whose side is late, and the workflow's guards. No network: a fixture schedule."""
import csv
import datetime as dt
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import stale_check as SC  # noqa: E402

CUR = {"through": "2026-11-25", "sources": {"export": {"etag": "a", "games": 9, "through": "2026-11-25"}}}
SAME = {"etag": "a", "games": 9, "through": "2026-11-25", "size": 1}         # the export has nothing newer
NEWER = {"etag": "b", "games": 12, "through": "2026-11-27", "size": 2}       # the export has Nov. 27


def rows():
    # Nov 25 and Nov 27 have games, Nov 26 only preseason / Cup final ids (never counted), Nov 28-29 games
    with open(os.path.join(ROOT, "tests", "fixtures", "stale_schedule.csv"), encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def utc(s):
    return SC.parse_utc(s)


def test_before_deadline_is_ok_and_empty_night_never_counts():
    ev = SC.evaluate("2026-11-25", utc("2026-11-27T20:59:00Z"), rows())
    assert ev["late"] == []
    assert [d for d, _, _ in ev["missing"]] == ["2026-11-27"]        # Nov 26 had no regular-season games
    state, _, _ = SC.report("2026-11-25", utc("2026-11-27T20:59:00Z"), ev, None)
    assert state == "OK"


def test_after_deadline_is_late_for_nov_27():
    now = utc("2026-11-28T21:00:00Z")
    ev = SC.evaluate("2026-11-25", now, rows())
    assert ev["late"] == ["2026-11-27"]
    assert "2026-11-26" not in [d for d, _, _ in ev["missing"]]
    state, title, body = SC.report("2026-11-25", now, ev, "export")
    assert state == "LATE"
    assert title == "Team Success data is late: games from Nov. 27 not on the site"
    assert "Nov. 26" not in body and SC.PAGE in body
    # one minute earlier: not late yet
    assert SC.evaluate("2026-11-25", utc("2026-11-28T20:59:00Z"), rows())["late"] == []


def test_through_nov_28_is_ok():
    ev = SC.evaluate("2026-11-28", utc("2026-11-29T20:00:00Z"), rows())
    assert ev["late"] == []
    assert SC.report("2026-11-28", utc("2026-11-29T20:00:00Z"), ev, None)[0] == "OK"


def test_whose_side():
    assert SC.whose_side(CUR, SAME, "2026-11-27") == "export"
    assert SC.whose_side(CUR, NEWER, "2026-11-27") == "pipeline"
    refused = {"sources": {"exportRefused": {**NEWER, "why": "tie"}}}
    assert SC.whose_side(refused, NEWER, "2026-11-27") == "refused"
    assert SC.whose_side(CUR, {}, "2026-11-27") == "unknown"
    now = utc("2026-11-29T03:00:00Z")
    ev = SC.evaluate("2026-11-25", now, rows())
    text = {k: SC.report("2026-11-25", now, ev, k, why="tie")[2] for k in SC.SIDE_TEXT}
    assert "box score export is late" in text["export"]
    assert "Our own update is late" in text["pipeline"] and all(u in text["pipeline"] for u in SC.RUNS)
    assert "refused it" in text["refused"] and "tied or empty score" in text["refused"]
    assert "could not be read" in text["unknown"]
    assert not any("Ramiro" in t for t in text.values())            # late records are never blamed on his files


def test_run_end_to_end_with_injected_data():
    now = utc("2026-11-29T03:00:00Z")
    state, title, body = SC.run(now, rows=rows(), live=NEWER, cur=CUR)
    assert state == "LATE" and "Nov. 27" in title and "Our own update is late" in body
    assert "Nov. 28: not due yet" in body
    assert "export is late" in SC.run(now, rows=rows(), live=SAME, cur=CUR)[2]
    state, _, body = SC.run(now, rows=[], live=NEWER, cur=CUR)
    assert state == "ERROR"


def test_on_court_numbers_late():
    """Records are in, Ramiro's lineups are not: quiet for 3 days, then its own alert."""
    cur = {"through": "2026-11-27", "courtThrough": "2026-11-25", "courtMissing": ["g3"],
           "log": {"games": [["g1", "2026-11-25"], ["g3", "2026-11-27"]]}}
    only = [r for r in rows() if r["game_date_et"] <= "2026-11-27"]
    for when, want in (("2026-11-28T22:00:00Z", "OK"),                # 1 day after the games
                       ("2026-11-30T20:59:00Z", "OK"), ("2026-11-30T21:00:00Z", "COURT")):    # 3 days
        state, title, body = SC.run(utc(when), rows=only, live=SAME, cur=cur)
        assert state == want, when
        assert "Ramiro" in body
    assert "on-court numbers are late" in title and "Nov. 27" in title and "Records are fine" in body
    assert SC.run(utc("2026-12-20T00:00:00Z"), rows=only, live=SAME, cur={**cur, "courtMissing": []})[0] == "OK"
    # late records win: one alert, for the records
    state, title, _ = SC.run(utc("2026-12-02T00:00:00Z"), rows=rows(), live=SAME, cur=cur)
    assert state == "LATE" and "not on the site" in title


def test_csv_text_never_reaches_the_body():
    bad = rows() + [{"game_id": "0022600999", "game_date_et": "2026-11-27<script>", "tipoff_utc": "x",
                     "status": "final"}]
    ev = SC.evaluate("2026-11-25", utc("2026-11-29T03:00:00Z"), bad)
    assert all(SC.DATE_RE.match(d) for d, _, _ in ev["missing"])


def test_workflow_guards():
    with open(os.path.join(ROOT, ".github", "workflows", "stale-check.yml"), encoding="utf-8") as fh:
        wf = fh.read()
    assert '"41 */2 * * *"' in wf
    assert re.search(r"permissions:\n  contents: read\n  issues: write\n  actions: read\n", wf)
    assert "${{ secrets" not in wf and "cdn.nba.com" not in wf
    # on-court issues are a separate incident: they carry their own label and never hide late records
    assert '"stale-data"]+(["on-court"] if d["state"]=="COURT" else [])' in wf and '"@"+os.environ' in wf
    assert 'select(any(.labels[]; .name == "on-court") | not)' in wf
    assert 'to_close="$open $open_court"' in wf and 'to_close="$open"; open="$open_court"' in wf
    # workflow inputs reach the shell only through env: (never pasted into a run: script)
    for line in wf.splitlines():
        if "${{ inputs." in line:
            assert re.match(r"^\s+[A-Z_]+: \$\{\{ inputs\.[a-z_]+ \}\}$", line), line
    assert "--input \"$RUNNER_TEMP/issue.json\"" in wf                   # issue body sent as JSON
