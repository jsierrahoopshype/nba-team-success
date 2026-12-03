# (c) 2026 HoopsMatic. All rights reserved.
# Team Success: titles from nba-player-data's awards.json. Fingerprint: hm-ts-7f3a91c2-titles
"""Which seasons each player won the title, from the "NBA Champion" rows of nba-player-data's awards.json
(the Awards sheet, with that repo's own corrections applied), joined to our player ids.

Why not from the rosters: a player used to get a title for any season he spent on the champion, even
when he was traded, waived or retired before the playoffs (Elgin Baylor 1971-72, Anderson Varejao
2016-17). The awards rows also credit players who were on the title team but did not play
(James Wiseman 2021-22, Nikola Topic 2024-25, Phil Jackson 1969-70).

Join: awards name -> our player id, on the RS-Stats name, the display name or the box-score name
(accents, periods and case ignored). data/title_aliases.json maps the names that differ. A name that
fits two players goes to the one on the champion's roster that season. Unmatched names are listed in
data/titles.json ("unmatched") and printed.

python scripts/titles.py        # also run by build_history.py (full build and --awards-only)
A player who played playoff games for the champion also gets the title when the awards rows miss him.
Writes data/titles.json: {"titles": {pid: [season, ...]}, "unmatched": [[name, season], ...],
"played": [[pid, season], ...] (titles added that way)}.
"""
import os
import re
import sys
import unicodedata
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DATA, SRC, dump_json, load_json  # noqa: E402

AWARDS = os.path.join(SRC, "nba-player-data", "awards.json")
ALIASES = os.path.join(DATA, "title_aliases.json")
OUT = os.path.join(DATA, "titles.json")


def norm(name):
    s = unicodedata.normalize("NFKD", str(name or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[.\s]+", " ", s.replace("'", "").replace("’", "")).strip().lower()


def title_rows(awards):
    """[(awards name, season)] of the "NBA Champion" rows."""
    out = []
    for r in awards:
        y = str(r.get("YEAR") or "").strip()
        if str(r.get("AWARD") or "").strip() == "NBA Champion" and y.isdigit():
            out.append((str(r.get("PLAYER / COACH") or "").strip(), int(y)))
    return out


def build(awards, ids, players, teams, aliases):
    """-> ({pid: sorted seasons}, [[name, season] unmatched], [[pid, season] added: played for the champion])."""
    index = defaultdict(set)
    for pid, v in ids.items():
        for n in (v.get("rsName"), v.get("name"), v.get("bxName")):
            if n:
                index[norm(n)].add(pid)
    champ = {t["s"]: t["f"] for t in teams.values() if t.get("po") == "Champion"}
    seasons = defaultdict(dict)                       # pid -> season -> set of franchises
    for pid, p in players.items():
        for s in p.get("seasons", []):
            seasons[pid].setdefault(s["s"], set()).add(s["f"])
    alias = {norm(k): str(v) for k, v in aliases.items() if not k.startswith("_")}
    out = defaultdict(set)
    unmatched = []
    for name, y in title_rows(awards):
        k = norm(name)
        cands = {alias[k]} if k in alias else set(index.get(k, ()))
        if len(cands) > 1:
            # same name, two players: the one on the champion that season, else the one who played that season
            on = {p for p in cands if champ.get(y) in seasons[p].get(y, ())}
            cands = on or {p for p in cands if y in seasons[p]} or cands
        if len(cands) != 1:
            unmatched.append([name, y])
            continue
        out[cands.pop()].add(y)
    # A player who played playoff games for the champion won the title, even when the awards rows miss
    # him (Sam Hauser 2023-24 is not in the sheet's 2024 Boston rows). Listed in "played" when added.
    played = []
    for pid, p in players.items():
        for s in p.get("seasons", []):
            if (s.get("po") or {}).get("g") and champ.get(s["s"]) == s["f"] and s["s"] not in out.get(pid, ()):
                out[pid].add(s["s"])
                played.append([pid, s["s"]])
    return ({pid: sorted(v) for pid, v in sorted(out.items(), key=lambda x: int(x[0]))}, sorted(unmatched),
            sorted(played))


def main(quiet=False):
    awards = load_json(AWARDS)
    if not awards:
        raise SystemExit(f"titles.py: {AWARDS} is missing or empty (run scripts/fetch_sources.sh)")
    ids = load_json(os.path.join(DATA, "player_ids.json"))
    titles, unmatched, played = build(awards, ids, load_json(os.path.join(DATA, "players.json")),
                                      load_json(os.path.join(DATA, "team_seasons.json")), load_json(ALIASES, {}))
    changed = dump_json(OUT, {"titles": titles, "unmatched": unmatched, "played": played})
    if not quiet:
        print(f"titles.py: {sum(len(v) for v in titles.values())} titles for {len(titles)} players; "
              f"{len(unmatched)} unmatched rows" + (": " + "; ".join(f"{n} {y}" for n, y in unmatched) if unmatched else ""))
        for pid, y in played:
            print(f"  not in awards.json, played playoff games for the champion: {ids.get(pid, {}).get('name', pid)} {y}")
    return changed


if __name__ == "__main__":
    main()
