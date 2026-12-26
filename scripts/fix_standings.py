# (c) 2026 HoopsMatic. All rights reserved.
"""Write data/standings_corrections.json into data/team_standings.csv.

The CSV is the owner's sheet, committed as it came; no job regenerates it, but a fresh paste would
bring back its wrong records. build_history.py calls apply() before it reads the sheet. Only the
listed cells change; running it twice changes nothing.

Run: python scripts/fix_standings.py
"""
import csv
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DATA, STANDINGS_CODE_FIX  # noqa: E402

CSV_PATH = os.path.join(DATA, "team_standings.csv")
FIX_PATH = os.path.join(DATA, "standings_corrections.json")


def apply(csv_path=CSV_PATH, fix_path=FIX_PATH):
    """Returns the changed cells: [(row key, column, old, new)]."""
    with open(fix_path, encoding="utf-8") as fh:
        fixes = json.load(fh)["rows"]
    with open(csv_path, encoding="utf-8", newline="") as fh:     # keeps a BOM and the line endings
        txt = fh.read()
    bom = "\ufeff" if txt.startswith("\ufeff") else ""
    rows = list(csv.reader(io.StringIO(txt[len(bom):], newline="")))
    ix = {h: i for i, h in enumerate(rows[0]) if h}
    changed, seen = [], set()
    for r in rows[1:]:
        code = r[ix["Team ABR"]]
        key = f'{STANDINGS_CODE_FIX.get(code, code)}-{r[ix["SEASON"]]}'
        if key not in fixes:
            continue
        seen.add(key)
        for col, new in fixes[key].items():
            if r[ix[col]] != new:
                changed.append((key, col, r[ix[col]], new))
                r[ix[col]] = new
    if seen != set(fixes):
        raise SystemExit(f"team_standings.csv has no row for {sorted(set(fixes) - seen)}")
    if changed:
        out = io.StringIO()
        csv.writer(out, lineterminator="\r\n" if "\r\n" in txt else "\n").writerows(rows)
        with open(csv_path, "w", encoding="utf-8", newline="") as fh:
            fh.write(bom + out.getvalue())
    return changed


if __name__ == "__main__":
    done = apply()
    for key, col, old, new in done:
        print(f"{key} {col}: {old} -> {new}")
    print(f"{len(done)} cells corrected")
