#!/usr/bin/env python3
"""Update the "N+ placed" number across Hired in Data pages.

Usage:
    python3 update_placed_count.py <client_succeeded.xlsx> <hired-in-data dir> <webinar dir> [--dry-run]

Count rule: unique, non-empty names in column A of the "Client Succeeded"
tab (header row skipped). A client placed twice counts once.

The pages only change when the count is ABOVE the floor (70). The shown
number never goes down: if the pages already say a higher number, they stay.

Only these exact spots are touched (everything else is left alone):
  every .html under hired-in-data/{root,egor,mandy,mandy-lead-magnets}/ (main pages, /scholarship,
  Mandy's lead magnets)
    - <div class="stat-value">N+</div>   (directly above the "...placed" label)
    - <h2>N+ placed. Here's a few.</h2>
    - meta description / og:description "N+ placed"
    - "N+ data professionals placed" (lead magnet bylines and trust lines)
  webinar/index.html
    - <div class="stat"><b>N+</b><span>Data, ML and AI professionals placed</span></div>
"""
import re
import sys
from pathlib import Path

import openpyxl

FLOOR = 70

PATTERNS = [
    # stat tile: value followed by a "placed" label
    re.compile(r'(<div class="stat-value">)(\d+)(\+</div>\s*<div class="stat-label">[^<]*placed)'),
    # section heading
    re.compile(r'(<h2>)(\d+)(\+ placed\.)'),
    # meta descriptions
    re.compile(r'(content="[^"]*?)(\d+)(\+ placed,)'),
    # lead magnets: "50+ data professionals placed"
    re.compile(r'(\b)(\d+)(\+ data professionals placed)', re.IGNORECASE),
    # webinar stat
    re.compile(r'(<div class="stat"><b>)(\d+)(\+</b><span>[^<]*placed)'),
]


def count_placed(xlsx_path):
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    ws = wb["Client Succeeded"] if "Client Succeeded" in wb.sheetnames else wb.worksheets[0]
    names = set()
    for row in ws.iter_rows(min_row=2, max_col=1, values_only=True):
        v = row[0]
        if v is not None and str(v).strip():
            names.add(" ".join(str(v).split()).lower())
    return len(names)


def main():
    args = [a for a in sys.argv[1:] if a != "--dry-run"]
    dry = "--dry-run" in sys.argv
    xlsx, hid, webinar = args
    files = sorted(f for d in ("root", "egor", "mandy", "mandy-lead-magnets") for f in (Path(hid) / d).rglob("*.html"))
    files.append(Path(webinar) / "index.html")

    count = count_placed(xlsx)
    print(f"Placed count from sheet: {count}")

    current = set()
    for f in files:
        text = f.read_text(encoding="utf-8")
        for p in PATTERNS:
            current.update(int(m.group(2)) for m in p.finditer(text))
    shown = max(current) if current else FLOOR
    print(f"Pages currently show: {sorted(current)}")

    target = max(count, shown) if count > FLOOR else shown
    if target == shown and current == {shown}:
        print("NO_CHANGE")
        return

    changed = []
    for f in files:
        text = f.read_text(encoding="utf-8")
        new = text
        for p in PATTERNS:
            new = p.sub(lambda m: f"{m.group(1)}{target}{m.group(3)}", new)
        if new != text:
            changed.append(str(f))
            if not dry:
                f.write_text(new, encoding="utf-8")
    print(f"UPDATED_TO {target}+")
    for c in changed:
        print(f"  changed: {c}")


if __name__ == "__main__":
    main()
