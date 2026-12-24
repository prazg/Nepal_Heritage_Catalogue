#!/usr/bin/env python3
"""
Validate data integrity, schema compliance, thumbnail mapping, and build artefacts
for the Nepal Heritage Catalogue.

Exits with status 0 if all checks pass, or status 1 with detailed error messages.
Run:  python3 scripts/validate_data.py
"""
from __future__ import annotations

from collections import Counter
import json
import pathlib
import re
import sys
import urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_data import CLAIM_LINKS, CLAIMED
from common import CATEGORIES, SYNONYM_GROUPS, read_json

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTTP_RE = re.compile(r"^https?://\S+$")

# The least each museum should have. A single total once hid the loss of every Met record: 7,901 objects
# looked almost right. Lower a number only when a museum really holds, or publishes, fewer.
FLOORS = {
    "Art Institute of Chicago": 75, "Metropolitan Museum of Art": 200, "Cleveland Museum of Art": 400,
    "Victoria and Albert Museum": 600, "Wellcome Collection": 330, "Harvard Art Museums": 100,
    "British Museum": 3500, "Los Angeles County Museum of Art": 750, "Rubin Museum of Himalayan Art": 70,
    "Asian Art Museum, San Francisco": 90, "Ashmolean Museum, Oxford": 75, "Minneapolis Institute of Art": 55,
    "Rijksmuseum": 50, "Musée Guimet": 5, "Musée de la musique, Paris": 20,
}
SMITHSONIAN_FLOOR = 1100
OPEN_LICENCE = re.compile(r"cc0|public[- ]domain|cc[- ]by\b(?![- ]nc)|attribution 4\.0|open licence", re.I)
NOT_OPEN = re.compile(r"rights reserved|in copyright|image rights:|\bnc\b", re.I)
STATUSES = ("Returned", "Claimed", "Listed as stolen", "Auction halted")


def validate_all() -> list[str]:
    errors: list[str] = []

    # 1. All JSON files in data/ (top-level) must parse cleanly as UTF-8
    for jf in sorted((ROOT / "data").glob("*.json")):
        try:
            read_json(jf)
        except Exception as e:
            errors.append(f"Invalid JSON in {jf.relative_to(ROOT)}: {e}")

    # 2. Validate data/data.js bundle
    data_js_path = ROOT / "data" / "data.js"
    if not data_js_path.exists():
        errors.append("Missing data/data.js — run `python3 scripts/build_data.py`")
        return errors

    raw_js = data_js_path.read_text(encoding="utf-8")
    prefix = "window.NEPAL_DATA = "
    if not raw_js.startswith(prefix):
        errors.append("data/data.js does not start with 'window.NEPAL_DATA = '")
        return errors

    try:
        payload = json.loads(raw_js[len(prefix):].strip().rstrip(";"))
    except Exception as e:
        errors.append(f"data/data.js payload is not valid JSON: {e}")
        return errors

    objects = payload.get("objects", [])
    if len(objects) < 8000:
        errors.append(f"Unexpectedly low object count in data.js: {len(objects)} (expected >= 8000)")
    counts = Counter(o.get("source", "") for o in objects)
    counts["Smithsonian (all units)"] = sum(n for s, n in counts.items() if s.startswith("Smithsonian"))
    for source, floor in {**FLOORS, "Smithsonian (all units)": SMITHSONIAN_FLOOR}.items():
        if counts[source] < floor:
            errors.append(f"{source}: only {counts[source]} records (expected at least {floor})")

    # 3. Validate object records
    seen_ids: set[str] = set()
    valid_cats = set(CATEGORIES)

    for idx, o in enumerate(objects):
        oid = o.get("id", "")
        if not oid:
            errors.append(f"Object at index {idx} has empty 'id'")
            continue
        if oid in seen_ids:
            errors.append(f"Duplicate object id: {oid}")
        seen_ids.add(oid)

        for req in ("source", "country", "title", "century", "category", "type", "dataLicence", "matchBasis", "strength"):
            if not str(o.get(req) or "").strip():
                errors.append(f"{oid}: missing required field '{req}'")

        if o.get("strength") not in ("strong", "weak"):
            errors.append(f"{oid}: invalid strength {o.get('strength')!r}")

        if o.get("category") not in valid_cats:
            errors.append(f"{oid}: unknown category {o.get('category')!r}")

        url = o.get("url", "")
        if not HTTP_RE.match(url):
            errors.append(f"{oid}: invalid or empty institutional url {url!r}")

        date_val = str(o.get("date") or "")
        if "genid" in date_val or date_val.startswith("http"):
            errors.append(f"{oid}: uncleaned URI/blank-node in date field {date_val!r}")

        if o.get("image") and not o.get("openImage") and "not reproduced" in (o.get("dataLicence") or "").lower():
            errors.append(f"{oid}: contradictory 'not reproduced' in dataLicence while live image is active")

        # Image rights: "open" must be backed by the record's own licence text, and a picture that is not
        # open must say whose it is and rest on a switch in settings.json.
        lic = o.get("dataLicence") or ""
        if o.get("openImage"):
            if not (o.get("image") or o.get("thumb")):
                errors.append(f"{oid}: openImage is true but there is no image")
            if NOT_OPEN.search(lic) or not OPEN_LICENCE.search(lic):
                errors.append(f"{oid}: openImage is true but the licence says {lic!r}")
        elif o.get("image") and not o.get("imageCredit"):
            errors.append(f"{oid}: image shown without an open licence or a credit")
        if o.get("thumb") and not o.get("openImage"):
            errors.append(f"{oid}: a copy of an image that is not openly licensed is stored here")

    # 4. Validate CLAIM_LINKS resolve to merged objects
    if CLAIMED - CLAIM_LINKS.keys():
        errors.append(f"CLAIMED ids without a CLAIM_LINKS text: {sorted(CLAIMED - CLAIM_LINKS.keys())}")
    for cid in CLAIM_LINKS:
        if cid not in seen_ids:
            errors.append(f"CLAIM_LINKS key {cid!r} not found in merged objects")

    # 5. Validate thumbnails mapping & absence of stray files
    thumbs = read_json(ROOT / "data" / "thumbs.json")
    mapped_paths = set()
    for tid, rel in thumbs.items():
        mapped_paths.add(rel)
        if not (ROOT / rel).exists():
            errors.append(f"thumbs.json entry {tid} -> {rel} does not exist on disk")

    thumbs_dir = ROOT / "images" / "thumbs"
    if thumbs_dir.exists():
        for f in thumbs_dir.rglob("*"):
            if f.is_file():
                rel_posix = f.relative_to(ROOT).as_posix()
                if f.suffix.lower() != ".jpg":
                    errors.append(f"Non-JPEG stray file in images/thumbs: {rel_posix}")
                elif rel_posix not in mapped_paths:
                    errors.append(f"Unmapped thumbnail file on disk: {rel_posix}")

    # 5b. Live-image switches must each record their basis
    for key, sw in read_json(ROOT / "data" / "settings.json").get("live_images", {}).items():
        if not isinstance(sw.get("on"), bool) or not str(sw.get("basis") or "").strip():
            errors.append(f"settings.json: live_images.{key} needs 'on' and a written 'basis'")

    # 5c. Synonym groups: a term in two groups would silently join them
    seen_terms: dict[str, int] = {}
    for i, group in enumerate(SYNONYM_GROUPS):
        for term in group:
            if seen_terms.setdefault(term, i) != i:
                errors.append(f"Synonym {term!r} is in two groups")

    # 6. Validate curated.json URLs
    curated = read_json(ROOT / "data" / "curated.json")
    for a in curated.get("archives", []):
        if not HTTP_RE.match(a.get("url", "")):
            errors.append(f"Archive {a.get('title')!r}: invalid url {a.get('url')!r}")
    for inst in curated.get("institutions", []):
        if not HTTP_RE.match(inst.get("web", "")):
            errors.append(f"Institution {inst.get('name')!r}: invalid web url {inst.get('web')!r}")
        if inst.get("har") and not HTTP_RE.match(inst["har"]):
            errors.append(f"Institution {inst.get('name')!r}: invalid har url {inst.get('har')!r}")
    entries = Counter((r.get("holder"), r.get("object")) for r in curated.get("repatriation", []))
    for (holder, obj), n in entries.items():
        if n > 1:
            errors.append(f"Repatriation entry listed {n} times: {obj!r} ({holder})")
    for w in curated.get("withdrawn", []):
        if w.get("id") in seen_ids:
            errors.append(f"Withdrawn record {w['id']} is still in the catalogue")
        if not w.get("reason") or not HTTP_RE.match(w.get("url", "")):
            errors.append(f"Withdrawn record {w.get('id')}: needs a reason and a url")
    for rep in curated.get("repatriation", []):
        if not str(rep.get("status", "")).startswith(STATUSES):
            errors.append(f"Repatriation entry {rep.get('object')!r}: unknown status {rep.get('status')!r}")
        if rep.get("back") and not (rep["status"] == "Returned" and rep.get("now")):
            errors.append(f"Repatriation entry {rep.get('object')!r}: 'back' needs status Returned and a 'now' text")
        if not re.fullmatch(r"0|\d{4}(-\d{2}(-\d{2})?)?", str(rep.get("date", ""))):
            errors.append(f"Repatriation entry {rep.get('object')!r}: date must be YYYY, YYYY-MM, YYYY-MM-DD or 0")
        if not rep.get("sources"):
            errors.append(f"Repatriation entry {rep.get('object')!r}: has no source URLs")
        for u in rep.get("sources", []):
            parsed = urllib.parse.urlparse(u)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                errors.append(f"Repatriation entry {rep.get('object')!r}: malformed source URL {u!r}")

    # 7. Validate static exports exist
    for out_rel in ("data/all_objects.json", "data/objects.csv", "data/catalogue_summary.json", "data/provenance_report.json", "data/harvest_log.json", "llms.txt"):
        p = ROOT / out_rel
        if not p.exists() or p.stat().st_size == 0:
            errors.append(f"Missing or empty generated artefact: {out_rel}")

    return errors


def main() -> None:
    errs = validate_all()
    if errs:
        print(f"VALIDATION FAILED ({len(errs)} error(s)):", file=sys.stderr)
        for e in errs[:50]:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(1)
    print("Validation passed: all catalogue schemas, URLs, thumbnails, claim links, and static exports are clean.")


if __name__ == "__main__":
    main()
