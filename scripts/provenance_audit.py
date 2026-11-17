#!/usr/bin/env python3
"""
Offline provenance transparency & repatriation cross-reference audit.

Runs deterministically with Python's standard library (no API keys, no network).
Cross-checks harvested museum records against `data/curated.json` repatriation entries,
verifies `CLAIM_LINKS` completeness, confirms whether returned objects no longer appear
in institutional feeds, and summarises provenance completeness by institution.

Output: data/provenance_report.json
Run:    python3 scripts/provenance_audit.py
"""
from __future__ import annotations

from collections import Counter, defaultdict
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import extract_actors, read_json, write_json

ROOT = pathlib.Path(__file__).resolve().parent.parent
ACC_IN_PARENS = re.compile(r"\(([A-Za-z0-9.\-; /]+)\)")


def _norm_acc(s: str) -> str:
    return re.sub(r"[\s._-]+", "", (s or "").lower())


def run_audit(objects: list[dict], curated: dict) -> dict:
    by_url = {o.get("url", "").rstrip("/"): o for o in objects if o.get("url")}
    by_acc = defaultdict(list)
    by_har = {}
    for o in objects:
        if o.get("accession"):
            na = _norm_acc(o["accession"])
            if len(na) >= 4:
                by_acc[na].append(o)
        if o.get("har"):
            by_har[str(o["har"]).strip()] = o

    claim_matches = []
    returned_verifications = []
    unlinked_candidates = []

    for idx, rep in enumerate(curated.get("repatriation", [])):
        status = rep.get("status", "")
        obj_label = rep.get("object", "")
        holder = rep.get("holder", "")
        matched_objs = []

        # 1. Check direct object URLs cited in repatriation entry sources
        for src_url in rep.get("sources") or []:
            u_clean = src_url.rstrip("/")
            if u_clean in by_url:
                matched_objs.append((by_url[u_clean], f"source URL {src_url}"))

        # 2. Check parenthetical accession / HAR identifiers in repatriation object title
        for m in ACC_IN_PARENS.findall(obj_label):
            for part in re.split(r"[;,]", m):
                part = part.strip()
                if part.upper().startswith("HAR "):
                    har_no = part[4:].strip()
                    if har_no in by_har:
                        matched_objs.append((by_har[har_no], f"HAR {har_no}"))
                else:
                    na = _norm_acc(part)
                    if len(na) >= 5 and na in by_acc:
                        for cand in by_acc[na]:
                            matched_objs.append((cand, f"accession {part}"))

        dedup = {}
        for mo, reason in matched_objs:
            dedup.setdefault(mo["id"], (mo, reason))

        if status.startswith("Returned"):
            returned_verifications.append({
                "repatriationIndex": idx,
                "holder": holder,
                "object": obj_label,
                "year": rep.get("year", ""),
                "stillInCatalogue": [
                    {"id": mo["id"], "source": mo["source"], "matchedBy": reason}
                    for mo, reason in dedup.values()
                ],
            })
        else:
            for oid, (mo, reason) in dedup.items():
                entry = {
                    "id": oid,
                    "source": mo["source"],
                    "title": mo["title"],
                    "accession": mo.get("accession", ""),
                    "repatriationStatus": status,
                    "matchedBy": reason,
                    "hasClaimFlag": bool(mo.get("claim")),
                }
                claim_matches.append(entry)
                if not mo.get("claim"):
                    unlinked_candidates.append(entry)

    # Provenance & credit completeness per institution
    inst_stats = {}
    for src, count in Counter(o["source"] for o in objects).most_common():
        sub = [o for o in objects if o["source"] == src]
        inst_stats[src] = {
            "total": count,
            "strong": sum(o.get("strength") != "weak" for o in sub),
            "withProvenance": sum(bool(o.get("provenance")) for o in sub),
            "withCredit": sum(bool(o.get("credit")) for o in sub),
            "withOpenImage": sum(bool(o.get("openImage") and o.get("image")) for o in sub),
            "withAnyImage": sum(bool(o.get("image") or o.get("thumb")) for o in sub),
        }

    actor_counts = Counter()
    for o in objects:
        for actor in extract_actors(o.get("credit", ""), o.get("provenance", "")):
            actor_counts[actor] += 1

    return {
        "note": (
            "Automated cross-reference report generated from open museum metadata and published repatriation "
            "entries. Presence of a collector/donor name or unlinked accession match is a research pointer, "
            "not a statement on legal status."
        ),
        "totalObjects": len(objects),
        "totalWithProvenance": sum(bool(o.get("provenance")) for o in objects),
        "totalWithCredit": sum(bool(o.get("credit")) for o in objects),
        "linkedClaimMatches": claim_matches,
        "unlinkedClaimCandidates": unlinked_candidates,
        "returnedStillListedCheck": [r for r in returned_verifications if r["stillInCatalogue"]],
        "namedActorsInMetadata": [{"name": k, "records": v} for k, v in actor_counts.most_common()],
        "byInstitution": inst_stats,
    }


def main() -> None:
    raw_js = (ROOT / "data" / "data.js").read_text(encoding="utf-8")
    payload = __import__("json").loads(raw_js[len("window.NEPAL_DATA = "):].strip().rstrip(";"))
    curated = read_json(ROOT / "data" / "curated.json")
    report = run_audit(payload["objects"], curated)
    out_path = ROOT / "data" / "provenance_report.json"
    write_json(out_path, report, indent=2)
    print(
        f"Audit complete -> {out_path.relative_to(ROOT)}: "
        f"{len(report['linkedClaimMatches'])} active claim matches, "
        f"{len(report['unlinkedClaimCandidates'])} unlinked candidates, "
        f"{report['totalWithProvenance']}/{report['totalObjects']} records with provenance text."
    )


if __name__ == "__main__":
    main()
