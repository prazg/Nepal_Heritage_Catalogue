#!/usr/bin/env python3
"""
Validate data integrity, schema compliance, thumbnail mapping, and build artefacts
for the Nepal Heritage Catalogue.

Exits with status 0 if all checks pass, or status 1 with detailed error messages.
Run:  python3 scripts/validate_data.py
"""
from __future__ import annotations

import json
import pathlib
import re
import sys
import urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from build_data import CLAIM_LINKS
from common import CATEGORIES, read_json

ROOT = pathlib.Path(__file__).resolve().parent.parent
HTTP_RE = re.compile(r"^https?://\S+$")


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

    # 4. Validate CLAIM_LINKS resolve to merged objects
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
    for rep in curated.get("repatriation", []):
        if not rep.get("sources"):
            errors.append(f"Repatriation entry {rep.get('object')!r}: has no source URLs")
        for u in rep.get("sources", []):
            parsed = urllib.parse.urlparse(u)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                errors.append(f"Repatriation entry {rep.get('object')!r}: malformed source URL {u!r}")

    # 7. Validate static exports exist
    for out_rel in ("data/all_objects.json", "data/objects.csv", "data/catalogue_summary.json", "data/provenance_report.json", "llms.txt"):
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
