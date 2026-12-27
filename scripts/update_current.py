# (c) 2026 HoopsMatic. All rights reserved.
# Team Success nightly current-season update. Fingerprint: hm-ts-7f3a91c2-current
"""Pull ONLY the current season and write data/current.json (+ any new headshots).

Sources (public, no keys):
  - Records (games, scores, dates, who played): HoopsMatic's Stat Streaks box score export
    (scripts/boxscore_export.py). If it cannot be read or fails a check, new games come from
    aderoa/nba-boxscores if it has the season, then from Ramiro's play-by-play; if neither has any,
    the games already on the site stay. Records never go backwards.
  - On-court numbers (on/off, last 30 days, starts, bench, close games): Ramiro's lineup_stats and
    possessions. A player his lineups put on the floor also counts as having played.
Two dates: "through" (records) and "courtThrough" (on-court numbers: the last night his files cover in
full). Games after courtThrough, and any game he does not have ("courtMissing"), count in records only.
Writes data/current.json only when something changed. Prints CHANGED or UNCHANGED.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (CURRENT_SEASON, DATA, ROOT, SRC, dump_json, era_lookup, load_json,  # noqa: E402
                    slugify)
import build_history as bh  # noqa: E402
from fetch_ramiro import fetch  # noqa: E402
import boxscore_export as BX  # noqa: E402
import source_stamps as SS  # noqa: E402

BOX_RAW = "https://raw.githubusercontent.com/aderoa/nba-boxscores/main/data/{s}/{f}"
PBP_URL = "https://github.com/ramirobentes/nba_data/releases/download/pbp/pbp_regular_{s}.parquet"
HS_LIST = ("https://raw.githubusercontent.com/jsierrahoopshype/nba-headshots/main/"
           "players/headshots/face-fill/.hashes.json")
HS_FILE = ("https://raw.githubusercontent.com/jsierrahoopshype/nba-headshots/main/"
           "players/headshots/face-fill/{f}")
HS_DIR = os.path.join(ROOT, "assets", "hs")
NAME_RE = re.compile(r"(\d+) ([^,]+)")


def get(url, timeout=120):
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except Exception:
            pass
    return None


def games_from_boxscores(sy):
    """Use nba-boxscores when it has the season. Returns (games, appearances) or None."""
    g_raw = get(BOX_RAW.format(s=sy, f="games.ndjson"))
    b_raw = get(BOX_RAW.format(s=sy, f="boxscores.ndjson"))
    if not g_raw or not b_raw:
        return None
    games = {}
    for line in g_raw.decode().splitlines():
        g = json.loads(line)
        if g["gameId"][2] != "2" or g.get("homeScore") in (None, 0) or not g.get("home"):
            continue
        h, a = era_lookup(g["home"], sy), era_lookup(g["away"], sy)
        if h and a:
            games[g["gameId"]] = {"gid": g["gameId"], "sy": sy, "t": "2", "date": g["date"],
                                  "h": h[0], "a": a[0], "hs": g["homeScore"], "as": g["awayScore"]}
    app = {}
    names = {}
    for line in b_raw.decode().splitlines():
        b = json.loads(line)
        if b["gameId"] not in games:
            continue
        fr = era_lookup(b["team"], sy)
        if not fr:
            continue
        anystat = any((b.get(k) or 0) > 0 for k in bh.STATS)
        if (b.get("min") or 0) > 0 or anystat:
            app[(b["personId"], b["gameId"])] = fr[0]
        names[b["personId"]] = b["name"]
    return games, app, names


def games_from_ramiro(sy):
    import pyarrow.parquet as pq
    raw = get(PBP_URL.format(s=sy), timeout=300)
    if not raw:
        return None
    path = os.path.join(SRC, "ramiro", f"pbp_regular_{sy}.parquet")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(raw)
    t = pq.read_table(path, columns=["game_id", "game_date", "team_home", "team_away",
                                     "hs", "vs"]).to_pylist()
    games = {}
    for r in t:
        gid = r["game_id"]
        if gid[2] != "2":
            continue
        g = games.get(gid)
        if not g:
            h, a = era_lookup(r["team_home"], sy), era_lookup(r["team_away"], sy)
            if not (h and a):
                continue
            g = games[gid] = {"gid": gid, "sy": sy, "t": "2", "date": str(r["game_date"]),
                              "h": h[0], "a": a[0], "hs": 0, "as": 0}
        g["hs"] = max(g["hs"], r["hs"] or 0)
        g["as"] = max(g["as"], r["vs"] or 0)
    return {k: v for k, v in games.items() if v["hs"] != v["as"]}


def lineup_names(sy):
    import pyarrow.parquet as pq
    path = os.path.join(SRC, "ramiro", f"lineup_stats_regular_{sy}.parquet")
    names = {}
    for r in pq.read_table(path, columns=["lineup_team"]).to_pylist():
        for pid, nm in NAME_RE.findall(r["lineup_team"] or ""):
            names[int(pid)] = nm.strip()
    return names


def add(a, b):
    for i in range(4):
        a[i] += b[i]


def site_games(old, sy):
    """(games, appearances) already on the site (current.json's game log): the last good data."""
    if old.get("season") != sy:
        return {}, {}
    lg = old.get("log") or {}
    games = {g[0]: {"gid": g[0], "sy": sy, "t": "2", "date": g[1], "h": g[2], "a": g[3], "hs": g[4], "as": g[5]}
             for g in lg.get("games", [])}
    app = {(int(p), gid): games[gid][side] for gid, v in lg.get("app", {}).items() if gid in games
           for side, pids in zip(("h", "a"), v) for p in pids}
    return games, app


def load_records(sy, old):
    """Games, appearances and names for the records: (games, app, names, source, export stamps to keep)."""
    have, have_app = site_games(old, sy)
    src = old.get("sources") or {}
    stamps = {k: src[k] for k in ("export", "exportRefused") if src.get(k)}
    box, stamp, why = BX.load(sy, have)
    if box:
        return (*box, "Stat Streaks box score export + Ramiro lineups", {"export": stamp})
    print(f"::warning::Stat Streaks export not used: {BX.WHY[why]} ({why})")
    if stamp and not BX.behind(stamp, old):
        stamps["exportRefused"] = {**stamp, "why": why}      # the watcher does not retry the same version
    # fallback: the last good games stay as they are, plus the games only the fallback has
    for label, load in (("nba-boxscores", games_from_boxscores), ("Ramiro play-by-play", games_from_ramiro)):
        try:
            got = load(sy)
        except Exception as e:
            print(f"{label}: could not be read ({type(e).__name__})")
            continue
        games, app, names = got if isinstance(got, tuple) else (got or {}, {}, {})
        new = {k: g for k, g in games.items() if k not in have and g["hs"] != g["as"]}
        if new:
            print(f"fallback: {len(new)} new games from {label}")
            app = {**{k: v for k, v in app.items() if k[1] in new}, **have_app}
            return {**have, **new}, app, names, f"{label} (fallback) + Ramiro lineups", stamps
    print(f"no newer games in the fallbacks: keeping the {len(have)} games already on the site")
    return have, have_app, {}, old.get("source"), stamps


def load_court(sy, games, old):
    """Ramiro's on-court data: (r, gids his lineups cover on both sides, retry). r is None when his files
    cannot be used or cover less than the site already shows; retry = the download itself failed."""
    if not all([fetch(t, "regular", sy, force=True) for t in ("lineup_stats", "possessions")]):
        print("::warning::Ramiro's files could not be downloaded: on-court numbers stay as they are")
        return None, set(), True
    try:
        r = bh.ramiro_season(sy, "regular", games)
    except Exception as e:
        print(f"::warning::Ramiro's files could not be read ({type(e).__name__}): on-court numbers stay as they are")
        return None, set(), False
    if r is None:
        return None, set(), False
    have = {gid for gid, g in games.items() if all(r["starters"].get((gid, g[s])) for s in ("h", "a"))}
    before, _ = site_games(old, sy)
    was = set(before) - set(old.get("courtMissing", []))
    if len(have) < len(was):
        print("::warning::Ramiro's lineups have fewer games than the site: on-court numbers stay as they are")
        return None, set(), False
    return r, have, False


def full_through(games, have):
    """The last game night that Ramiro's lineups cover in full (None if there is none)."""
    nights = defaultdict(list)
    for gid, g in games.items():
        nights[g["date"]].append(gid in have)
    return max((d for d, v in nights.items() if all(v)), default=None)


COURT_KEYS = ("on", "off", "on30", "off30", "st", "bn", "cl")


def keep_court(out, old):
    """Ramiro's files cannot be used: put back the on-court numbers the site already shows."""
    for pid, sts in out.items():
        was = {x["f"]: x for x in (old.get("players") or {}).get(pid, [])}
        for pt in sts:
            for k in COURT_KEYS:
                if k in was.get(pt["f"], {}):
                    pt[k] = was[pt["f"]][k]


def build(sy=CURRENT_SEASON):
    # what the watcher compares (scripts/source_stamps.py): the published versions of Ramiro's files,
    # read just before downloading them; a file that cannot be read keeps its previous stamp
    old_doc = load_json(os.path.join(DATA, "current.json"), {}) or {}
    if old_doc.get("season") != sy:
        old_doc = {}
    sources = SS.merged(old_doc.get("sources"), SS.live_stamps(sy))
    games, app_box, names, source, stamps = load_records(sy, old_doc)
    if not games:
        print("no games found; leaving data/current.json as it is")
        return False
    r, have, retry = load_court(sy, games, old_doc)
    if retry and old_doc.get("sources"):
        sources = {t: old_doc["sources"].get(t) for t in SS.FILES}   # not read: the watcher tries again
    sources.update(stamps)
    app = dict(app_box)
    on_site, site_app = site_games(old_doc, sy)
    site_court = old_doc.get("courtThrough", old_doc.get("through"))
    if r:
        names = {**lineup_names(sy), **names}
    # appeared = a box-score row with minutes/stats, or on the floor in Ramiro's lineups (any stint). When his
    # files cannot be used, the appearances already on the site (his seconds-long ones included) stay.
    for (pid, gid), fr in (r["pteam"] if r else site_app).items():
        app.setdefault((pid, gid), fr)
    # a new game with no line-ups for a side yet would count as missed by that whole team: wait for them
    sides = defaultdict(set)
    for (pid, gid), fr in app.items():
        sides[(gid, fr)].add(pid)
    for gid in [k for k, g in games.items() if k not in on_site
                and any(len(sides[(k, g[s])]) < BX.MIN_PLAYERS for s in ("h", "a"))]:
        print(f"game {gid} left out for now: nobody listed for one side")
        del games[gid]
        app = {k: v for k, v in app.items() if k[1] != gid}
    if not games:
        print("no games found; leaving data/current.json as it is")
        return False
    if r:
        court_through = max((x for x in (full_through(games, have), site_court) if x), default=None)
        covered = {gid for gid in have if gid in games and court_through and games[gid]["date"] <= court_through}
        missing = set(games) - covered
    else:
        court_through = site_court
        covered = set()                       # nothing is added below; keep_court() puts the numbers back
        missing = set(old_doc.get("courtMissing", [])) | (set(games) - set(on_site))
    dates = sorted(g["date"] for g in games.values())
    start, through = dates[0], dates[-1]
    # the last-30-days on/off window ends on the on-court date, not on the records date
    cutoff = (dt.date.fromisoformat(court_through or through) - dt.timedelta(days=29)).isoformat()
    team_games = defaultdict(list)
    for g in games.values():
        team_games[g["h"]].append(g)
        team_games[g["a"]].append(g)
    for k in team_games:
        team_games[k].sort(key=lambda x: (x["date"], x["gid"]))
    by_pid = defaultdict(list)
    for (pid, gid), fr in app.items():
        by_pid[pid].append((games[gid]["date"], gid, fr))
    out = {}
    for pid, lst in by_pid.items():
        lst.sort()
        stints = []
        for d, gid, fr in lst:
            if stints and stints[-1]["fr"] == fr:
                stints[-1]["games"].append((d, gid))
            else:
                stints.append({"fr": fr, "games": [(d, gid)]})
        per = {}
        for i, st in enumerate(stints):
            a = start if i == 0 else (dt.date.fromisoformat(stints[i - 1]["games"][-1][0])
                                      + dt.timedelta(days=1)).isoformat()
            b = through if i == len(stints) - 1 else (dt.date.fromisoformat(stints[i + 1]["games"][0][0])
                                                      - dt.timedelta(days=1)).isoformat()
            mine = {gid for _, gid in st["games"]}
            pt = per.setdefault(st["fr"], {"f": st["fr"], "s": sy, "g": 0, "w": 0, "l": 0, "ow": 0,
                                           "ol": 0, "on": [0, 0, 0, 0], "off": [0, 0, 0, 0],
                                           "on30": [0, 0, 0, 0], "off30": [0, 0, 0, 0],
                                           "st": [0, 0], "bn": [0, 0], "cl": [0, 0],
                                           "last": st["games"][-1][0]})
            pt["last"] = max(pt["last"], st["games"][-1][0])
            for g in team_games[st["fr"]]:
                if not (a <= g["date"] <= b):
                    continue
                won = bh.team_won(g, st["fr"])
                gid = g["gid"]
                if gid not in mine:
                    pt["o" + ("w" if won else "l")] += 1
                    # appearance span: missed games between his first and last game of this stint
                    if st["games"][0][0] <= g["date"] <= st["games"][-1][0]:
                        pt["s" + ("w" if won else "l")] = pt.get("s" + ("w" if won else "l"), 0) + 1
                    continue
                pt["g"] += 1
                pt["w" if won else "l"] += 1
                if gid not in covered:
                    continue                  # no lineup data yet: a record, never a zero or a bench game
                o = r["on"].get((pid, gid), [0, 0, 0, 0])
                tm = r["team"].get((gid, st["fr"]), [0, 0, 0, 0])
                off = [tm[i] - o[i] for i in range(4)]
                add(pt["on"], o)
                add(pt["off"], off)
                if g["date"] >= cutoff:
                    add(pt["on30"], o)
                    add(pt["off30"], off)
                if pid in r["starters"].get((gid, st["fr"]), ()):
                    pt["st"][0 if won else 1] += 1
                else:
                    pt["bn"][0 if won else 1] += 1
                if gid in r["clutch_games"] and (pid, gid) in r["clutch_on"]:
                    pt["cl"][0 if won else 1] += 1
        ends = [st["fr"] for st in stints]
        for fr, pt in per.items():
            pt["endTeam"] = fr == ends[-1]
        out[str(pid)] = sorted(per.values(), key=lambda x: x["last"])
    if not r:
        keep_court(out, old_doc)
    # identities for players with no history page yet (once given, a slug never changes)
    ids = load_json(os.path.join(DATA, "player_ids.json"), {})
    taken = {v["slug"] for v in ids.values()}
    old_ids = old_doc.get("newIds") or {}
    taken |= {v["slug"] for v in old_ids.values()}
    hs_stems = None
    raw = get(HS_LIST)
    if raw:
        hs_stems = sorted(json.loads(raw)["files"])
    new_ids = {}
    for pid in sorted(out, key=int):
        if pid in ids:
            continue
        was = old_ids.get(pid)
        if was:
            slug, nm, hs = was["slug"], was["name"], was.get("hs")
        else:
            nm, hs = names.get(int(pid), f"Player {pid}"), None
            slug = slugify(nm)
            if slug in taken:
                slug = f"{slug}-{pid}"
            taken.add(slug)
        if hs_stems:
            pick = [s for s in hs_stems if s.startswith(f"{pid}-")]
            hs = (pick[0] + ".webp") if pick else None
        new_ids[pid] = {"slug": slug, "name": nm, "rsName": None, "bxName": nm, "cm": False, "hs": hs}
    # download any headshot we do not have yet
    os.makedirs(HS_DIR, exist_ok=True)
    for pid, v in {**{k: ids[k] for k in out if k in ids}, **new_ids}.items():
        f = v.get("hs")
        if f and not os.path.exists(os.path.join(HS_DIR, f)):
            body = get(HS_FILE.format(f=f))
            if body:
                with open(os.path.join(HS_DIR, f), "wb") as fh:
                    fh.write(body)
            else:
                v["hs"] = None
    # team records to date (the current-season standings)
    trec = {}
    for f, gl in team_games.items():
        w = sum(1 for g in gl if bh.team_won(g, f))
        trec[f] = [w, len(gl) - w]
    for sts in out.values():
        for pt in sts:
            pt.setdefault("sw", 0)
            pt.setdefault("sl", 0)
    # game log of the season so far: [gid, date, home, away, home score, away score] and who
    # appeared for each side (person IDs). daily_story.py / fun_facts.py use it for "last night".
    glog = []
    gapp = defaultdict(lambda: [[], []])
    for (pid, gid), fr in app.items():
        g = games[gid]
        gapp[gid][0 if fr == g["h"] else 1].append(int(pid))
    for g in sorted(games.values(), key=lambda x: (x["date"], x["gid"])):
        glog.append([g["gid"], g["date"], g["h"], g["a"], int(g["hs"]), int(g["as"])])
    log = {"games": glog, "app": {gid: [sorted(v[0]), sorted(v[1])] for gid, v in sorted(gapp.items())}}
    doc = {"season": sy, "source": source, "sources": sources, "start": start, "through": through, "teams": trec,
           "courtThrough": court_through,
           "courtMissing": sorted(missing),
           "cutoff30": cutoff, "games": len(games), "players": out, "newIds": new_ids, "log": log}
    changed = dump_json(os.path.join(DATA, "current.json"), doc)
    print("CHANGED" if changed else "UNCHANGED", f"{len(games)} games through {through};",
          f"on-court numbers through {court_through}, {len(missing)} games without them")
    return changed


if __name__ == "__main__":
    build()
