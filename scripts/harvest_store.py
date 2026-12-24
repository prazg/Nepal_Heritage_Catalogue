#!/usr/bin/env python3
"""
Keep the last good copy of every source, and write down what changed.

Museum feeds move, close and time out. Before this module existed, a source that failed was simply
written as empty: when the Met retired its old search address on 1 Oct 2026, the next monthly refresh
dropped all 227 Met records. Every harvester now hands its result to `settle()`, which

  - keeps the previous records when a run fails, stops early or loses more than 10% of a source;
  - records when each source was last checked and last updated (`data/harvest_log.json`);
  - lists every record that appeared in or disappeared from a museum's data. A disappearance is worth
    a look: it can mean a return, a sale, a merged record or just a moved page.
"""
from __future__ import annotations

import datetime
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import read_json, write_json, write_raw

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOG = ROOT / "data" / "harvest_log.json"
KEEP_AT_LEAST = 0.9     # a source that returns fewer than 90% of its last count is not believed
MAX_CHANGES = 2000      # enough for years of monthly runs


def today() -> str:
    return datetime.date.today().isoformat()


def read_log(path: pathlib.Path = LOG) -> dict:
    log = read_json(path) if path.exists() else {}
    log.setdefault("sources", {})
    log.setdefault("changes", [])
    log.setdefault("met_ids_returned_404", [])
    return log


def warn(message: str) -> None:
    """Shown on the run's summary page in GitHub Actions, and plainly everywhere else."""
    print(f"::warning::{message}")


def settle(source: str, new: list[dict] | None, previous: list[dict], log: dict,
           problem: str = "", floor: float = KEEP_AT_LEAST, checked: str | None = None) -> list[dict]:
    """Return the records to use for `source`, updating `log` in place."""
    checked = checked or today()
    entry = log["sources"].setdefault(source, {})
    entry["checked"] = checked
    new = new or []
    if not problem and not new and previous:
        problem = "the source returned no records"
    if not problem and previous and len(new) < floor * len(previous):
        problem = f"the source returned {len(new)} records, down from {len(previous)}"
    if problem:
        entry.update({"status": "kept", "records": len(previous), "problem": problem})
        entry.setdefault("updated", "")
        warn(f"{source}: {problem}. Kept the last good copy ({len(previous)} records).")
        return previous

    entry.update({"status": "updated", "updated": checked, "records": len(new)})
    entry.pop("problem", None)
    if previous:
        before, after = {o["id"]: o for o in previous}, {o["id"]: o for o in new}
        for change, ids, pool in (("disappeared", before.keys() - after.keys(), before),
                                  ("appeared", after.keys() - before.keys(), after)):
            for oid in sorted(ids):
                o = pool[oid]
                log["changes"].append({
                    "date": checked, "change": change, "source": o.get("source") or source, "id": oid,
                    "title": o.get("title", ""), "accession": o.get("accession", ""), "url": o.get("url", ""),
                    "strength": o.get("strength", ""),
                })
        log["changes"] = log["changes"][-MAX_CHANGES:]
    print(f"{source}: {len(new)} records (last good copy had {len(previous)})")
    return new


def save_log(log: dict, path: pathlib.Path = LOG) -> None:
    updated = [e.get("updated") for e in log["sources"].values() if e.get("updated")]
    if updated:
        log["harvested"] = max(updated)
    write_json(path, {k: log[k] for k in ("harvested", "sources", "met_ids_returned_404", "changes") if k in log})


def settle_file(source: str, new: list[dict] | None, filename: str, problem: str = "",
                raw: object = None, raw_name: str = "") -> list[dict]:
    """For a harvester that owns one file in data/: settle the records, then write file, raw copy and log."""
    path = ROOT / "data" / filename
    previous = read_json(path) if path.exists() else []
    log = read_log()
    records = settle(source, new, previous, log, problem)
    if log["sources"][source]["status"] == "updated":
        write_json(path, records)
        if raw_name:
            write_raw(ROOT / "data" / "raw" / raw_name, raw)
    save_log(log)
    return records
