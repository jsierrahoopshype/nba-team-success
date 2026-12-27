# (c) 2026 HoopsMatic. All rights reserved.
# Team Success: this season's results and appearances from HoopsMatic's own Stat Streaks box score export.
# Fingerprint: hm-ts-7f3a91c2-export
"""Read, check and stamp the Stat Streaks box score export (public, no key; regular season only; rebuilt
around 09:27 UTC). Its rows have the format of aderoa/nba-boxscores: games.ndjson + boxscores.ndjson.

load(season, site_games)   -> (box, stamp, why): box = (games, app, names) when the export is good, else
                              None and a short reason code from WHY (never text copied from the files)
live_stamp(season)         -> which version is published now, without downloading the box scores
state(cur, live)           -> 'changed' / 'unchanged' / 'unknown' against data/current.json

GitHub Pages gives every file a new ETag on every deploy, even when nothing in it changed, so a version is
identified by its content: the manifest's season entry + games.ndjson + the size of boxscores.ndjson.
"""
import datetime as dt
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CURRENT_SEASON, era_lookup  # noqa: E402

BASE = "https://jsierrahoopshype.github.io/nba-stat-streaks/exports/nba-boxscores/"
MIN_PLAYERS = 5                       # a side with fewer players than this means a cut-off file
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
GID_RE = re.compile(r"002\d{7}")      # regular season (NBA Cup group games included)
STATS = ("fgm", "fga", "tpm", "tpa", "ftm", "fta", "oreb", "dreb", "reb", "ast", "stl", "blk", "tov", "pf", "pts")

# why an export was refused: fixed words only, they end up in the log and in the late-data issue
WHY = {
    "unreadable": "it could not be downloaded",
    "broken": "a file is cut off or not in the expected format",
    "mismatch": "its files do not agree with its own game and row counts",
    "unknown-team": "a game has a team code we do not know",
    "tie": "a game has a tied or empty score",
    "bad-date": "a game has an impossible date",
    "no-players": "a game has fewer than five players on a side",
    "fewer-games": "it has fewer games than the site, or is missing games the site already has",
    "earlier-date": "its last game date is earlier than the site's",
}


class Bad(Exception):
    """The export fails a check; args[0] is a WHY code."""


def fetch(url, timeout=120):
    for _ in range(4):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except Exception:
            pass
    return None


def size_of(url, timeout=30):
    """A file's uncompressed size (HEAD only), or None."""
    req = urllib.request.Request(url, method="HEAD", headers={"Accept-Encoding": "identity"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return int(r.headers["Content-Length"])
    except Exception:
        return None


def files(season):
    return tuple(f"{BASE}data/{season}/{f}.ndjson" for f in ("games", "boxscores"))


def entry_of(manifest_raw, season):
    """The manifest's entry for one season, or None if it cannot be used."""
    try:
        e = json.loads(manifest_raw)["seasons"][str(season)]
        ok = isinstance(e["games"], int) and isinstance(e["player_lines"], int) and DATE_RE.fullmatch(e["through"])
        return e if ok else None
    except Exception:
        return None


def make_stamp(entry, games_raw, box_size):
    h = hashlib.sha256(json.dumps(entry, sort_keys=True).encode() + b"\n" + games_raw + b"\n%d" % box_size)
    return {"etag": h.hexdigest()[:32], "games": entry["games"], "through": entry["through"], "size": box_size}


def live_stamp(season=CURRENT_SEASON):
    """The published version now, or None if it could not be read."""
    man = fetch(BASE + "manifest.json", timeout=30)
    entry = entry_of(man, season) if man else None
    if not entry:
        return None
    g_url, b_url = files(season)
    g_raw, size = fetch(g_url, timeout=30), size_of(b_url)
    return make_stamp(entry, g_raw, size) if g_raw and size else None


def behind(stamp, cur):
    """This version has fewer games or an earlier date than the site: nothing to update from."""
    return (stamp["games"], stamp["through"]) != (cur.get("games"), cur.get("through")) and (
        stamp["games"] < (cur.get("games") or 0) or stamp["through"] < (cur.get("through") or ""))


def state(cur, live):
    """'changed' when a version the site has not used or already refused is published. A version behind the
    site (an old copy still in a cache, or a bad rebuild) is never a reason to update."""
    if not live:
        return "unknown"
    src = (cur or {}).get("sources") or {}
    seen = {(src.get(k) or {}).get("etag") for k in ("export", "exportRefused")}
    return "unchanged" if live["etag"] in seen or behind(live, cur or {}) else "changed"


def parse(entry, games_raw, box_raw, season, today):
    """(games, app, names) in update_current.py's shapes. Raises Bad on anything that looks wrong."""
    try:
        g_rows = [json.loads(x) for x in games_raw.decode("utf-8").splitlines() if x.strip()]
        b_rows = [json.loads(x) for x in box_raw.decode("utf-8").splitlines() if x.strip()]
        if len(g_rows) != entry["games"] or len(b_rows) != entry["player_lines"]:
            raise Bad("mismatch")
        games = {}
        for g in g_rows:
            gid, date = g["gameId"], g["date"]
            if not GID_RE.fullmatch(gid) or gid in games or g["sy"] != season:
                raise Bad("broken")
            # its season runs from the July before to the June it is named after, and no later than today
            if not DATE_RE.fullmatch(date) or not f"{season - 1}-07-01" <= date <= min(today, f"{season}-06-30"):
                raise Bad("bad-date")
            h, a = era_lookup(g["home"], season), era_lookup(g["away"], season)
            if not h or not a or h[0] == a[0]:
                raise Bad("unknown-team")
            hs, as_ = g["homeScore"], g["awayScore"]
            if not (isinstance(hs, int) and isinstance(as_, int) and hs > 0 and as_ > 0) or hs == as_:
                raise Bad("tie")
            games[gid] = {"gid": gid, "sy": season, "t": "2", "date": date, "h": h[0], "a": a[0], "hs": hs, "as": as_}
        app, names, sides = {}, {}, {}
        for b in b_rows:
            g, pid = games.get(b["gameId"]), b["personId"]
            fr = era_lookup(b["team"], season)
            if not g or not isinstance(pid, int) or not fr or fr[0] not in (g["h"], g["a"]):
                raise Bad("broken")
            names[pid] = str(b["name"])
            # "played": minutes or any stat, the rule every past season uses (build_history.py)
            if (b.get("min") or 0) > 0 or any((b.get(k) or 0) > 0 for k in STATS):
                app[(pid, g["gid"])] = fr[0]
                sides.setdefault((g["gid"], fr[0]), set()).add(pid)
        if max(g["date"] for g in games.values()) != entry["through"]:
            raise Bad("mismatch")
    except Bad:
        raise
    except Exception:
        raise Bad("broken")
    if any(len(sides.get((k, g[s]), ())) < MIN_PLAYERS for k, g in games.items() for s in ("h", "a")):
        raise Bad("no-players")
    return games, app, names


def check_forward(games, site_games):
    """Never go backwards: every game on the site must still be there, and the last date cannot move back."""
    if not site_games:
        return
    if set(site_games) - set(games):
        raise Bad("fewer-games")
    if max(g["date"] for g in games.values()) < max(g["date"] for g in site_games.values()):
        raise Bad("earlier-date")


def load(season, site_games, today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date().isoformat()
    man = fetch(BASE + "manifest.json")
    if not man:
        return None, None, "unreadable"
    entry = entry_of(man, season)
    if not entry:
        return None, None, "broken"
    g_raw, b_raw = (fetch(u) for u in files(season))
    if not g_raw or not b_raw:
        return None, None, "unreadable"
    stamp = make_stamp(entry, g_raw, len(b_raw))
    try:
        box = parse(entry, g_raw, b_raw, season, today)
        check_forward(box[0], site_games)
    except Bad as e:
        return None, stamp, e.args[0]
    return box, stamp, None
