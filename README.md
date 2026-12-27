# Team Success (HoopsMatic)

Every NBA player's team record with him and without him, every season since 1946-47.
Served at https://hoopsmatic.com/team-success/.

## Data pipeline

```
bash scripts/fetch_sources.sh          # public repos + Ramiro's Parquet files into _src/ (git-ignored)
python scripts/build_history.py        # rebuilds everything in data/ (about 1 minute)
python scripts/step0_report.py         # docs/step0-report.md
python scripts/audit.py                # docs/audit-report.md + data/audit.json (no network)
python scripts/build_help.py           # data/help.json: teammate help per team-season + peers
python -m pytest tests/ -q             # sanity checks on the committed data
```

| File | What it is |
|---|---|
| `data/team_standings.csv` | the owner's standings file (records, finish, RNK, playoff finish) |
| `data/standings_corrections.json` | cells of the standings file that were wrong; `scripts/fix_standings.py` writes them into the CSV before every rebuild |
| `data/franchise_map.json` | (era code, season) -> current franchise + the team's real name that season |
| `data/player_ids.json` | NBA personId -> stable slug (Career Map style) + display name + headshot file |
| `data/team_seasons.json` | one row per franchise-season: record, finish, RNK, playoff series |
| `data/players.json` | one row per player-team-season: games, with/without records, on/off, starts, close games; best duos; accolade score |
| `data/step0.json` | the numbers behind `docs/step0-report.md` (incl. `impossible_rows_dropped`) |
| `data/gamelog/<season>.json` | every counted game and who appeared for each side (audit, opponent tables) |
| `data/audit.json` | the numbers behind `docs/audit-report.md`, re-checked by `tests/test_audit.py` |

## Pages

```
python scripts/build_site.py           # every page (about 5 seconds); writes only files that changed
python -m pytest tests/ -q             # data + page checks (canonical, footer, links, escaping, JS = Python ranks)
node tests/layout.js                   # no horizontal scroll, every template, 320-1920 px (Playwright)
```

Output is served from the repo root (GitHub Pages: main, / (root)), and will be served at
https://hoopsmatic.com/team-success/ through the HoopsMatic Worker:
`index.html` (hub), `player/<slug>.html`, `lists/<list>.html` (incl. the eight career boards,
filtered in the browser by `assets/boards.js` from `assets/board.json`), `seasons/<1997-98>.html`
(every team ranked by final finish), `players/<a-z>.html`,
`how-we-count.html`, `sitemap.xml`, `assets/` (CSS, fonts, headshots, share card, search).
Internal links are relative; canonical, og:url, og:image and the sitemap use hoopsmatic.com.

## Current season updates

Two sources, each on its own clock (`scripts/update_current.py` -> `data/current.json`):

- **Records** (games, scores, dates, team records, with and without): HoopsMatic's Stat Streaks box score
  export (`scripts/boxscore_export.py`; source: Ball Don't Lie; regular season only; rebuilt around 09:27 UTC).
  It is checked before use: if it cannot be read, or has fewer games than the site, an earlier date, a cut-off
  file, a tie or an unknown team, it is refused and the log says why. New games then come from
  aderoa/nba-boxscores if it has the season, then from Ramiro's play-by-play; else the last good data stays.
- **On-court numbers** (on/off, last 30 days, starts, bench, close games): Ramiro's lineups and possessions.
  A player his lineups put on the floor also counts as having played.

`through` is the records date and `courtThrough` the on-court date (the last night his files cover in full);
`courtMissing` lists the games without lineup data. Those count in records only, never as zeros or bench games,
and the 30-day on/off window ends on `courtThrough`. The pages show both dates only when they differ.

`watch-and-update.yml` checks both sources every 10 minutes and runs `nightly.yml` when either changes;
`nightly.yml` also has its own schedule (09:43 UTC for the export, then hourly slots) as a fallback. A run
updates the data, writes the day's "Last night" list (`scripts/daily_story.py`) and fun facts when a new game
night arrived, rebuilds the site and commits only when something changed. On-court numbers that arrive later
do not rewrite that day's list. `data/sitemap_lastmod.json` keeps each page's content hash, so a `<lastmod>`
date moves only when that page's content changes.

## Late-data warning

`.github/workflows/stale-check.yml` runs `scripts/stale_check.py` every 2 hours and opens one GitHub issue per
incident (GitHub emails the repo owner), then comments once and closes it when the data is in:

- **Records late** (label `stale-data`): a game night in the public schedule CSV is still missing at 21:00 UTC the
  day after (22:00 Madrid); nights with no games never count. The issue says whether the box score export is
  late, our update refused it, or our own update is late (links to both workflows' runs).
- **On-court numbers late** (labels `stale-data` + `on-court`): records are fine, but Ramiro's lineups for a game
  night are still missing at 21:00 UTC three days after it.

A failing check (schedule CSV down) only opens an issue after 12+ hours of failed runs in a row. Test
by hand: Actions > Late-data check > Run workflow with dry_run, pretend_through and pretend_now.
GitHub's cron does not fire reliably here, so every watch-and-update run also runs it at the end (job `late-check`).

## When a season ends

Add the season to `data/team_standings.csv`, bump `LAST_COMPLETE` and `CURRENT_SEASON` in
`scripts/common.py`, run `bash scripts/fetch_sources.sh`, `python scripts/build_history.py`,
`python scripts/build_site.py`, and the tests. Pasting a fresh copy of the sheet is safe:
`build_history.py` first runs `scripts/fix_standings.py`, which writes `data/standings_corrections.json` back in.
To fix a record by hand, add it to that file, then `python scripts/build_history.py --standings-only`,
`python scripts/step0_report.py`, `python scripts/build_site.py` and the tests.

No keys or tokens are needed anywhere.

## Copy rules

Every factual sentence is a template filled from data; the rules are in `docs/story-rules.md`.

## Round 2 (Nov 2026)

- Look: the Head-to-Head design system (nba-head-to-head `src/styles.css`): black links, tinted leader
  cells, H2H faces (initials when there is no file) and H2H's logo rule (`assets/logos/`: the current
  logo only for a current name, 8 historical files for exact old names, otherwise none). Search at the
  top and the bottom of every page.
- Data: career W-L, with/without and every career board count the season to date (`data/current.json`,
  team records in `teams`); season counts and finishes use completed seasons. Boards have "Completed
  seasons only". The nightly job runs the full `build_site.py` (about 40 seconds).
- New board `lists/no-allstar-teammate.html`; `seasons/2026-27.html` (standings to date).
- `assets/card/<slug>.json`, `assets/card/lists/<list>.json`, `assets/card/seasons/<season>.json`: data
  for the hoopsmatic-og-card social cards.

## Round 3 (Nov 2026)

- Share cards: og:image / twitter:image point at hoopsmatic-og-card (`https://hoopsmatic.com/og/team-success/`):
  `player/<slug>.png` (players with a completed season), `list/<list>.png` (the 9 career boards),
  `season/<season>.png` (completed seasons), `compare/<a>--<b>.png`. Everything else keeps
  `assets/og-team-success.png`. The pre-rendered `compare/img/` PNGs and their scripts are gone; the
  in-browser "Download image" button stays.
- No-All-Star board: team-seasons whose All-Stars are not in the awards data (or no `data/help.json` rows)
  are left out, not counted as "no All-Star" (`boards.honors_missing`); they return on the next
  rebuild once nba-player-data has them.
- Honors come from nba-player-data's `awards.json` (same fields as the old Awards.csv, which stops at
  2024-25). After awards.json changes: `python scripts/build_history.py --awards-only`, then
  `build_help.py`, `step0_report.py`, `build_site.py`.
- Average finish: league-size-adjusted by default, shown as a 30-team equivalent (1 + adjusted x 29).
- Tables and cards name teams by city that season (`city_of`); headings, titles and prose keep full names.
- `tests/layout.js` also fails on a lone ":" "," or "·" line in tables/cards and on a team name that wraps
  inside a word (390 and 1366 px).

## Round 4 (Nov 2026)

- Nightly (schedule since replaced, see "Current season updates"): the
  first run of a date writes the story and fun facts; a later run rewrites them only when newer
  games arrive; nothing is committed otherwise. `data/current.json` now carries the season's game
  log (`log`), so "last night" passes come from the games, not from the previous run's totals.
- Fun facts strip under the homepage title (`scripts/fun_facts.py` -> `data/facts.json`), rules in
  `docs/story-rules.md`. Daily story: no lead repeats within 30 days, quiet days always have a
  comparison, supporting links are about the story's players.
- Compare any two players: `compare/?a=<slug>&b=<slug>` (`compare/index.html`, `assets/compare.js`),
  noindex, canonical `compare/` or the pre-built pair page. Player pages: "Compare X with..." block
  under the lead; `?peer=` links redirect there (ts.js). Pre-built pair pages unchanged otherwise.
- "Download image" links the og-card PNG (`/og/team-success/compare/<a>--<b>.png`,
  `/og/team-success/player/<slug>.png`); the canvas card is gone.
- Homepage with/without: 10+ played and 8+ missed, career leaders when fewer than 3 qualify.
  Comparison of the day: `scripts/picks.py` (300+ games each, one All-Star, same era, 120-day cycle).
- Result wording: "Missed playoffs", "Lost in play-in".
