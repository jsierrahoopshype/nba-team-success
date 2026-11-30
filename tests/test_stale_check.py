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

A = {"etag": '"0x1"', "last_modified": "Wed, 25 Nov 2026 12:49:47 GMT", "size": 10}
B = {"etag": '"0x2"', "last_modified": "Sat, 28 Nov 2026 13:10:00 GMT", "size": 11}
STORED = {"pbp": A, "lineup_stats": A, "possessions": A}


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
    state, _, _ = SC.report("2026-11-25", utc("2026-11-27T20:59:00Z"), ev, None, None)
    assert state == "OK"


def test_after_deadline_is_late_for_nov_27():
    now = utc("2026-11-28T21:00:00Z")
    ev = SC.evaluate("2026-11-25", now, rows())
    assert ev["late"] == ["2026-11-27"]
    assert "2026-11-26" not in [d for d, _, _ in ev["missing"]]
    state, title, body = SC.report("2026-11-25", now, ev, "ramiro", None)
    assert state == "LATE"
    assert title == "Team Success data is late: games from Nov. 27 not on the site"
    assert "Nov. 26" not in body and SC.PAGE in body
    # one minute earlier: not late yet
    assert SC.evaluate("2026-11-25", utc("2026-11-28T20:59:00Z"), rows())["late"] == []


def test_through_nov_28_is_ok():
    ev = SC.evaluate("2026-11-28", utc("2026-11-29T20:00:00Z"), rows())
    assert ev["late"] == []
    assert SC.report("2026-11-28", utc("2026-11-29T20:00:00Z"), ev, None, None)[0] == "OK"


def test_whose_side():
    assert SC.whose_side(STORED, dict(STORED)) == "ramiro"
    assert SC.whose_side(STORED, {**STORED, "pbp": B}) == "pipeline"
    assert SC.whose_side(STORED, {"pbp": None, "lineup_stats": None, "possessions": None}) == "unknown"
    ev = SC.evaluate("2026-11-25", utc("2026-11-29T03:00:00Z"), rows())
    _, _, a = SC.report("2026-11-25", utc("2026-11-29T03:00:00Z"), ev, "ramiro", None)
    _, _, b = SC.report("2026-11-25", utc("2026-11-29T03:00:00Z"), ev, "pipeline", None)
    _, _, c = SC.report("2026-11-25", utc("2026-11-29T03:00:00Z"), ev, "unknown", None)
    assert "Ramiro's data is late" in a and "Nothing to fix on our side" in a
    assert "Our pipeline missed his update" in b and all(u in b for u in SC.RUNS)
    assert "could not be read" in c
    assert SC.last_changed({**STORED, "pbp": B}) == dt.datetime(2026, 11, 28, 13, 10, tzinfo=dt.timezone.utc)


def test_run_end_to_end_with_injected_data():
    live = {"pbp": B, "lineup_stats": A, "possessions": A}
    state, title, body = SC.run(utc("2026-11-29T03:00:00Z"), "2026-11-25", rows=rows(), live=live)
    assert state == "LATE" and "Nov. 27" in title
    assert "Nov. 28: not due yet" in body
    state, _, body = SC.run(utc("2026-11-29T03:00:00Z"), "2026-11-25", rows=[], live=live)
    assert state == "ERROR"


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
    # workflow inputs reach the shell only through env: (never pasted into a run: script)
    for line in wf.splitlines():
        if "${{ inputs." in line:
            assert re.match(r"^\s+[A-Z_]+: \$\{\{ inputs\.[a-z_]+ \}\}$", line), line
    assert "--input \"$RUNNER_TEMP/issue.json\"" in wf                   # issue body sent as JSON
