#!/usr/bin/env python3
"""Write the text of the refresh pull request: what each museum returned today, and which records came or went.

Run:  python3 scripts/refresh_summary.py [YYYY-MM-DD]
"""
from __future__ import annotations

from collections import defaultdict
import sys

from harvest_store import read_log, today


def main(day: str) -> None:
    log = read_log()
    print("Museum records as read on", day + ".", "Merging this publishes them.\n")
    kept = {n: e for n, e in log["sources"].items() if e.get("checked") == day and e.get("status") == "kept"}
    if kept:
        print("**Not refreshed; the last good copy is kept:**\n")
        for name, e in kept.items():
            print(f"- {name}: {e.get('problem', 'unknown problem')}")
        print()
    by = defaultdict(list)
    for c in log["changes"]:
        if c["date"] == day:
            by[c["change"]].append(c)
    for change, heading in (("disappeared", "Records that have gone. Worth checking: a return, a sale, a merged record or a moved page"),
                            ("appeared", "New records")):
        rows = by[change]
        print(f"**{heading} ({len(rows)}):**\n")
        for c in rows[:60]:
            print(f"- {c['source']}: [{c['title'] or c['id']}]({c['url']}) {c.get('accession', '')}".rstrip())
        if len(rows) > 60:
            print(f"- … and {len(rows) - 60} more in `data/harvest_log.json`")
        print()
    print("To explain a disappearance, add it to `withdrawn` in `data/curated.json` with a reason and a link.")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else today())
