# (c) 2026 HoopsMatic. All rights reserved.
# Team Success late-data warning: is the site missing game nights it should have? Fingerprint: hm-ts-7f3a91c2-stale
"""Compare data/current.json's "through" date with nba-editorial-bots' public schedule CSV (the file
daily_story.py reads) and say whether the site is late, and whose side is late.

python scripts/stale_check.py                                  # live check
python scripts/stale_check.py --through 2026-11-25 --now 2026-11-29T03:00:00Z   # test overrides
python scripts/stale_check.py --json-out out.json              # also write {state, title, body} for the workflow

A game night D counts once its first game has tipped off and it is after "through". Only regular-season
game ids (002, NBA Cup group games included) count: they are the games the box score export holds.
Nights with no games (Thanksgiving) never count. The site is LATE when some missing night D is past its
deadline, 21:00 UTC on D+1 (22:00 Madrid the day after; the export is rebuilt around 09:27 UTC).

Whose side is late (boxscore_export.py's own version check):
  export   the published export does not have the missing night either
  refused  it has the night, but our checks refused that version (current.json's "exportRefused")
  pipeline it has the night and nothing is wrong with it: our workflows missed the update
  unknown  the export could not be read

On-court numbers (Ramiro's files) are checked apart, from current.json's "courtMissing" games. Late ones never
count as late records. On their own they are reported (COURT) only once a night is still missing 3 days
after its games: 21:00 UTC on D+3.

Prints one line, OK / LATE / COURT / ERROR, then plain-English details. Exits 0 for all of them (the
workflow reads the first line). Every text that reaches the issue body is built from validated dates and parsed
timestamps only, never copied from the CSV or the HTTP headers.
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boxscore_export as BX  # noqa: E402
import daily_story as DS  # noqa: E402  (SCHEDULE URL, season_slug, nice_md: the same season/date logic)
from common import DATA, load_json  # noqa: E402

DEADLINE_HOUR_UTC = 21                    # 21:00 UTC the day after the games
COURT_DAYS = 3                            # on-court numbers alone: 21:00 UTC, 3 days after the games
REGULAR = "002"                           # game_id prefix of regular-season games
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SKIP_STATUS = {"postponed", "cancelled", "canceled"}
REPO = "https://github.com/jsierrahoopshype/nba-team-success"
PAGE = "https://hoopsmatic.com/team-success/"
RUNS = (f"{REPO}/actions/workflows/nightly.yml", f"{REPO}/actions/workflows/watch-and-update.yml")

try:
    from zoneinfo import ZoneInfo
    MADRID = ZoneInfo("Europe/Madrid")
except Exception:  # no tz database: fall back to UTC labels
    MADRID = None


# ---------- schedule ----------

def read_schedule(timeout=60):
    """The schedule CSV rows (list of dicts). Raises on network / format errors."""
    req = urllib.request.Request(DS.SCHEDULE.format(season=DS.season_slug()),
                                 headers={"User-Agent": "hoopsmatic-team-success-stale-check"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        rows = list(csv.DictReader(io.StringIO(r.read().decode("utf-8"))))
    if not rows or "game_id" not in rows[0] or "game_date_et" not in rows[0]:
        raise ValueError("schedule has no rows")
    return rows


def parse_utc(s):
    """'2026-11-27T00:30:00Z' -> aware datetime, or None."""
    try:
        d = dt.datetime.fromisoformat((s or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def game_nights(rows):
    """{ET date 'YYYY-MM-DD': first tipoff (aware datetime or None)} for regular-season games."""
    out = {}
    for g in rows:
        day = (g.get("game_date_et") or "").strip()
        if not DATE_RE.match(day) or not (g.get("game_id") or "").startswith(REGULAR):
            continue
        if (g.get("status") or "").strip().lower() in SKIP_STATUS:
            continue
        tip = parse_utc(g.get("tipoff_utc"))
        prev = out.get(day, "none")
        if prev == "none":
            out[day] = tip
        elif tip and (prev is None or tip < prev):
            out[day] = tip
    return out


def deadline(day, days=1):
    """21:00 UTC on the day after the game night (or `days` days after it)."""
    d = dt.date.fromisoformat(day) + dt.timedelta(days=days)
    return dt.datetime(d.year, d.month, d.day, DEADLINE_HOUR_UTC, tzinfo=dt.timezone.utc)


def evaluate(through, now, rows):
    """{'missing': [(date, deadline, overdue)], 'late': [dates]} for game nights after `through` that
    have started by `now`."""
    missing = []
    for day, tip in sorted(game_nights(rows).items()):
        if day <= through:
            continue
        started = tip <= now if tip else dt.datetime.fromisoformat(day + "T23:59:00+00:00") <= now
        if not started:
            continue
        dl = deadline(day)
        missing.append((day, dl, now >= dl))
    return {"missing": missing, "late": [d for d, _, o in missing if o]}


# ---------- whose side ----------

def whose_side(cur, live, night):
    """'export', 'refused', 'pipeline' or 'unknown' for a missing game night (see the module notes)."""
    if not live:
        return "unknown"
    if live["through"] < night:
        return "export"
    refused = ((cur or {}).get("sources") or {}).get("exportRefused") or {}
    return "refused" if refused.get("etag") == live["etag"] else "pipeline"


def court_nights(cur, now):
    """(nights with games Ramiro's lineups do not have, those past the 3-day limit), from current.json."""
    dates = {g[0]: g[1] for g in ((cur.get("log") or {}).get("games") or [])}
    nights = sorted({dates[g] for g in cur.get("courtMissing") or [] if g in dates and DATE_RE.match(dates[g])})
    return nights, [d for d in nights if now >= deadline(d, COURT_DAYS)]


SIDE_TEXT = {
    "export": ("The Stat Streaks box score export is late: it does not have these games either. Check its nightly "
               "job (streaks-bdl-nightly.yml in jsierrahoopshype/nba-stat-streaks). The site updates by itself "
               "once the export has them."),
    "refused": ("The export has these games, but our update refused it because it looked wrong, so the site keeps "
                "the last good records. Reason: {why}. Check the Stat Streaks nightly job."),
    "pipeline": ("Our own update is late: the Stat Streaks box score export already has these games. "
                 "Check the last runs of both workflows:\n" + "\n".join(f"- {u}" for u in RUNS)),
    "unknown": ("The Stat Streaks box score export could not be read right now, so it is not clear whose side is "
                "late. If this stays open, open " + BX.BASE + "manifest.json by hand."),
}


# ---------- wording ----------

def madrid(d):
    """'Mon, Nov. 30, 13:48 Madrid time'."""
    if d is None:
        return "unknown"
    loc = d.astimezone(MADRID) if MADRID else d.astimezone(dt.timezone.utc)
    md = DS.nice_md(loc.date().isoformat())
    return f"{loc:%a}, {md}, {loc:%H:%M} {'Madrid time' if MADRID else 'UTC'}"


def join_dates(days):
    parts = [DS.nice_md(d) for d in days]
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def report(through, now, ev, side, court=((), ()), why=None, live=None):
    """(state, title, body) for a finished evaluation. court = court_nights()'s answer."""
    nights, court_late = court
    if not ev["late"]:
        lines = [f"Games through {DS.nice_md(through)} are on the site."]
        for d, dl, _ in ev["missing"]:
            lines.append(f"Not in yet (normal): {DS.nice_md(d)} games, due by {madrid(dl)}.")
        if not ev["missing"]:
            lines.append("No game night is missing.")
        if court_late:
            return court_report(through, now, nights)
        if nights:
            lines.append(f"On-court numbers still wait for Ramiro's lineups of {join_dates(nights)} (normal for up "
                         f"to {COURT_DAYS} days).")
        return "OK", f"Caught up: games through {DS.nice_md(through)} are live ({madrid(now)})", "\n".join(lines)
    title = f"Team Success data is late: games from {join_dates(ev['late'])} not on the site"
    lines = [
        f"The Team Success page still shows games through {DS.nice_md(through)}.",
        "",
        "Missing game nights:",
    ]
    for d, dl, overdue in ev["missing"]:
        state = f"late, it was due by {madrid(dl)}" if overdue else f"not due yet (due by {madrid(dl)})"
        lines.append(f"- {DS.nice_md(d)}: {state}")
    lines += [
        "",
        "Whose side is late:",
        SIDE_TEXT[side].format(why=BX.WHY.get(why, "it failed a check")) if side == "refused" else SIDE_TEXT[side],
        "",
        *([f"The export has games through {DS.nice_md(live['through'])}."] if live else []),
        *([f"On-court numbers also wait for Ramiro's lineups of {join_dates(nights)}."] if nights else []),
        f"Checked at: {madrid(now)}.",
        "",
        f"Live page: {PAGE}",
        "",
        "This issue closes itself with a comment once the missing games are on the site. "
        "No more emails are sent while it stays open.",
    ]
    return "LATE", title, "\n".join(lines)


def court_report(through, now, nights):
    """Records are fine; Ramiro's lineups have been missing for 3 days or more."""
    title = f"Team Success on-court numbers are late: no lineups for the games of {join_dates(nights)}"
    return "COURT", title, "\n".join([
        f"Records are fine: games through {DS.nice_md(through)} are on the site.",
        "",
        f"On/off, starts, bench and close games are missing the games of {join_dates(nights)}. They come from "
        "Ramiro's files, which do not have those games yet. The pages say which date those numbers go through.",
        "",
        "Nothing to fix on our side: they fill in within ~10 minutes of his files changing. You can check "
        "https://github.com/ramirobentes/nba_data/releases by hand.",
        "",
        f"Checked at: {madrid(now)}.",
        "",
        f"Live page: {PAGE}",
        "",
        "This issue closes itself with a comment once the numbers are in. No more emails are sent while it stays open.",
    ])


def error_report(now, why):
    title = "Team Success late-data check is failing"
    body = "\n".join([
        "The late-data check could not run for 12+ hours in a row, so it cannot tell whether the site is late.",
        "",
        f"Last reason: {why}",
        f"Checked at: {madrid(now)}.",
        "",
        f"Live page: {PAGE}",
        f"Runs: {REPO}/actions/workflows/stale-check.yml",
    ])
    return "ERROR", title, body


# ---------- main ----------

def run(now, through_override=None, rows=None, live=None, cur=None):
    """(state, title, body). rows / live (the export's stamp, {} = unreadable) / cur are injectable for tests."""
    cur = cur or load_json(os.path.join(DATA, "current.json"), {}) or {}
    through = through_override or cur.get("through")
    if not through or not DATE_RE.match(str(through)):
        return error_report(now, "data/current.json has no valid \"through\" date")
    try:
        rows = read_schedule() if rows is None else rows
        if not rows:
            raise ValueError("schedule has no rows")
    except Exception as e:
        # never copy fetched text into the body: name the error type only
        return error_report(now, f"the schedule CSV could not be read ({type(e).__name__})")
    ev = evaluate(through, now, rows)
    side = why = None
    if ev["late"]:
        live = BX.live_stamp() if live is None else live
        side = whose_side(cur, live, ev["late"][0])
        why = ((cur.get("sources") or {}).get("exportRefused") or {}).get("why")
    return report(through, now, ev, side, court_nights(cur, now), why, live or None)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--now", help="pretend it is this UTC time, e.g. 2026-11-29T03:00:00Z")
    ap.add_argument("--through", help="pretend current.json is through this date, e.g. 2026-11-25")
    ap.add_argument("--json-out", help="also write {state, title, body} here")
    a = ap.parse_args(argv)
    now = dt.datetime.now(dt.timezone.utc)
    if a.now:
        now = parse_utc(a.now)
        if now is None:
            ap.error("--now must look like 2026-11-29T03:00:00Z")
    if a.through and not DATE_RE.match(a.through):
        ap.error("--through must look like 2026-11-25")
    state, title, body = run(now, a.through)
    print(state)
    print(title)
    print(body)
    if a.json_out:
        with open(a.json_out, "w", encoding="utf-8") as fh:
            json.dump({"state": state, "title": title, "body": body}, fh)
    return 0


if __name__ == "__main__":
    sys.exit(main())
