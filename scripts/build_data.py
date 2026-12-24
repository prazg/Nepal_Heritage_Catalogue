#!/usr/bin/env python3
"""
Merge harvested & imported collection files + `data/curated.json` into:
  - `data/data.js`                (static bundle loaded by `index.html`, works offline & on GitHub Pages)
  - `data/all_objects.json`       (complete normalised JSON dataset across all collections)
  - `data/objects.csv`            (complete flat CSV dataset across all collections)
  - `data/catalogue_summary.json` (machine-readable statistics & metadata summary)
  - `data/provenance_report.json` (automated provenance & repatriation cross-reference report)
  - `llms.txt`                    (structured guide for AI research assistants & crawlers)

Run:  python3 scripts/build_data.py
"""
from __future__ import annotations

from collections import Counter
import csv
import datetime
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import (
    CATEGORIES,
    SYNONYM_GROUPS,
    extract_actors,
    harmonize_live_licence,
    normalize_category,
    parse_period,
    read_json,
    repair_url,
    write_json,
)
from provenance_audit import run_audit

ROOT = pathlib.Path(__file__).resolve().parent.parent

# Explicit links between harvested records and repatriation entries.
# Only add a link when a published source names or unambiguously identifies that exact object.
CLAIM_LINKS = {
    "aic-130700": "Nepal asked for its return in 2021 (see Repatriation).",
    "aic-148368": "NHRC lists this as stolen from Sakhona village, Lazimpat (see Repatriation).",
    "aic-153537": "NHRC lists this as stolen from I Baha Bahi, Patan (see Repatriation).",
    "aic-151120": "NHRC lists this as stolen from Khapinchhen Tole, Patan (see Repatriation).",
    "aic-148361": "NHRC lists this as stolen, from Lalitpur (see Repatriation).",
    "aic-148371": "NHRC lists this accession number as stolen, under the title Dancing Bhairav (see Repatriation).",
    "ash-358255": "Matches NHRC's description of a 7th–8th-c. stone Avalokiteshvara stolen from Ta Baha, Lagan Tole, Kathmandu (see Repatriation).",
    "lacma-40129": "Matches the 12th-c. copper Buddha with life scenes that activists have asked LACMA to return (see Repatriation).",
    "bm-1970-0720-1": "Very probably the Uma-Maheshvara that the Department of Archaeology wrote about in 2023, stolen from Thapahiti, Patan (see Repatriation).",
}
# A claim means that someone has asked for the object. NHRC's "Found Heritage" list is not that: it holds
# objects matched to records of theft. The two get different labels.
CLAIMED = {"aic-130700", "lacma-40129", "bm-1970-0720-1"}

SOURCE_FILES = [
    "objects.json",              # AIC, Met, Cleveland, V&A, Wellcome, Harvard (scripts/harvest.py)
    "smithsonian_objects.json",  # Smithsonian Open Access on AWS (scripts/harvest_smithsonian.py)
    "bm_objects.json",           # British Museum export, CC BY-NC-SA 4.0 (scripts/import_bm.py)
    "ashmolean_objects.json",    # Ashmolean Museum Oxford (scripts/import_ashmolean.py)
    "rubin_objects.json",        # Rubin Museum of Himalayan Art (scripts/harvest_rubin.py)
    "aam_objects.json",          # Asian Art Museum San Francisco (scripts/import_aam.py)
    "lacma_objects.json",        # LACMA collections.lacma.org (scripts/harvest_lacma.py)
    "joconde_objects.json",      # Musées de France / Joconde (scripts/import_joconde.py)
    "mia_objects.json",          # Minneapolis Institute of Art (scripts/harvest_mia.py)
    "rijksmuseum_objects.json",  # Rijksmuseum Amsterdam (scripts/harvest_rijksmuseum.py)
    "yale_objects.json",         # Yale LUX Linked Art (scripts/harvest_yale.py, optional)
    "wikidata_objects.json",     # Wikidata SPARQL cross-collection holdings (scripts/harvest_wikidata.py)
    "manual_objects.json",       # Hand-entered sourced records (Musée Guimet highlights)
]

COUNTRY_ALIASES = {
    "United States": "USA",
    "United States of America": "USA",
    "United Kingdom": "UK",
    "The Netherlands": "Netherlands",
}


def build() -> None:
    raw_objects: list[dict] = []
    for fname in SOURCE_FILES:
        p = ROOT / "data" / fname
        if p.exists():
            items = read_json(p)
            if isinstance(items, list):
                raw_objects.extend(items)

    # Deduplicate by record ID while preserving source order
    seen_ids: set[str] = set()
    objects: list[dict] = []
    for item in raw_objects:
        oid = str(item.get("id") or "").strip()
        if not oid or oid in seen_ids:
            continue
        seen_ids.add(oid)
        objects.append(dict(item))

    curated = read_json(ROOT / "data" / "curated.json")
    log = read_json(ROOT / "data" / "harvest_log.json")

    settings_path = ROOT / "data" / "settings.json"
    live = (read_json(settings_path).get("live_images", {}) if settings_path.exists() else {})

    thumbs_path = ROOT / "data" / "thumbs.json"
    thumbs = read_json(thumbs_path) if thumbs_path.exists() else {}
    if isinstance(thumbs, list):
        thumbs = {t: f"images/thumbs/{t}.jpg" for t in thumbs}

    ai_path = ROOT / "data" / "ai_enrichment.json"
    ai_cache = read_json(ai_path) if ai_path.exists() else {}

    for o in objects:
        o["country"] = COUNTRY_ALIASES.get(o.get("country", ""), o.get("country", ""))

        # Live images switch per institution
        key = o.pop("imageKey", None)
        cand = o.pop("imageCandidate", "")
        credit = o.pop("imageCreditText", "")
        enabled_live = False
        if key:
            enabled_live = bool(cand and (live.get(key) or {}).get("on"))
            o["image"] = cand if enabled_live else ""
            if enabled_live:
                o["imageCredit"] = credit

        o["dataLicence"] = harmonize_live_licence(o.get("dataLicence", ""), enabled_live)

        # Unified historical period & sort year
        century, sort_year = parse_period(o.get("date", ""))
        o["century"] = century
        if sort_year is not None:
            o["sortYear"] = sort_year
        else:
            o.pop("sortYear", None)

        # Harmonised category & inferred type fallback
        cat, disp_type = normalize_category(o.get("type", ""), o.get("title", ""), o.get("medium", ""))
        o["category"] = cat
        if not (o.get("type") or "").strip():
            o["type"] = disp_type

        # Repair empty institutional URLs (e.g. Smithsonian SIRIS/EDAN records)
        o["url"] = repair_url(o["id"], o.get("url", ""), o.get("source", ""))

        # Self-hosted open-licence thumbnail
        if o["id"] in thumbs and (ROOT / thumbs[o["id"]]).exists():
            o["thumb"] = thumbs[o["id"]]
        else:
            o.pop("thumb", None)

        # Repatriation claim cross-link
        if o["id"] in CLAIM_LINKS:
            o["claim"] = CLAIM_LINKS[o["id"]]
            o["claimed"] = o["id"] in CLAIMED

        # Named collectors/donors/dealers in credit or provenance
        actors = extract_actors(o.get("credit", ""), o.get("provenance", ""))
        if actors:
            o["actors"] = actors

        # Optional build-time AI enrichment fields (`title_ne`, `tags`, `provenanceChain`)
        if o["id"] in ai_cache:
            extra = ai_cache[o["id"]]
            for k in ("title_ne", "tags", "provenanceChain"):
                if extra.get(k):
                    o[k] = extra[k]

    # Records that left a museum's own data. Those looked into by hand are in curated.json ("withdrawn");
    # the rest come from the harvest log, unless the record has since come back.
    known = {w["id"] for w in curated.get("withdrawn", [])} | {o["id"] for o in objects}
    changes = [{k: c[k] for k in ("date", "source", "id", "title", "accession", "url") if c.get(k)}
               for c in log.get("changes", []) if c["change"] == "disappeared" and c.get("strength") != "weak" and c["id"] not in known]

    built_date = datetime.date.today().isoformat()
    payload = {
        "built": built_date,
        "harvested": log.get("harvested"),
        "sourceDates": {name: {k: e[k] for k in ("updated", "status") if e.get(k)} for name, e in log.get("sources", {}).items()},
        "changes": changes,
        "categories": CATEGORIES,
        "synonyms": SYNONYM_GROUPS,
        "objects": objects,
        **curated,
    }

    out_js = ROOT / "data" / "data.js"
    out_js.write_text(
        "window.NEPAL_DATA = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n",
        encoding="utf-8",
        newline="\n",
    )

    # Complete normalised JSON export
    write_json(ROOT / "data" / "all_objects.json", objects, indent=1)

    # Complete flat CSV export
    cols = [
        "id", "source", "country", "title", "date", "century", "category", "type",
        "medium", "place", "accession", "credit", "provenance", "openImage",
        "image", "url", "dataLicence", "matchBasis", "strength", "claim",
    ]
    with open(ROOT / "data" / "objects.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(objects)

    # Provenance & repatriation cross-reference report
    prov_report = run_audit(objects, curated)
    write_json(ROOT / "data" / "provenance_report.json", prov_report, indent=2)

    # Machine-readable summary for researchers & static consumers
    by_source = Counter(o["source"] for o in objects)
    by_country = Counter(o["country"] for o in objects)
    # a museum counts as a holder only if at least one of its records is a strong match
    strong_sources = len({o["source"] for o in objects if o.get("strength") != "weak"})
    by_category = Counter(o["category"] for o in objects)
    by_century = Counter(o["century"] for o in objects)
    by_rep_status = Counter(r["status"] for r in curated.get("repatriation", []))
    summary = {
        "title": "Nepalese heritage in collections abroad — Nepal Heritage Catalogue",
        "built": built_date,
        "harvested": log.get("harvested"),
        "totals": {
            "objects": len(objects),
            "strongMatches": sum(o.get("strength") != "weak" for o in objects),
            "weakMatches": sum(o.get("strength") == "weak" for o in objects),
            "collections": strong_sources,
            "countries": len(by_country),
            "openLicenceImages": sum(bool(o.get("openImage") and (o.get("image") or o.get("thumb"))) for o in objects),
            "selfHostedThumbnails": sum(bool(o.get("thumb")) for o in objects),
            "recordsWithProvenance": sum(bool(o.get("provenance")) for o in objects),
            "recordsWithClaimLink": sum(bool(o.get("claim")) for o in objects),
            "archivalCollections": len(curated.get("archives", [])),
            "institutionsProfiled": len(curated.get("institutions", [])),
            "repatriationEntries": len(curated.get("repatriation", [])),
        },
        "byCollection": dict(by_source.most_common()),
        "byCountry": dict(by_country.most_common()),
        "byCategory": dict(by_category.most_common()),
        "byPeriod": dict(by_century.most_common()),
        "repatriationByStatus": dict(by_rep_status.most_common()),
    }
    write_json(ROOT / "data" / "catalogue_summary.json", summary, indent=2)

    # Generate `llms.txt` at repository root for AI research agents & crawlers
    top_sources_md = "\n".join(f"- {src}: {cnt:,} records" for src, cnt in by_source.most_common(15))
    llms_txt = f"""# Nepal Heritage Catalogue (विदेशमा रहेका नेपाली सम्पदा)

> A static, open-source, searchable catalogue of {len(objects):,} Nepalese objects, manuscripts, photographs, and archival records held across {strong_sources} collections outside Nepal, built from institutional open data, museum exports used with permission, hand-curated archival finding aids, and a sourced repatriation tracker.

Last built: {built_date}

## Key Datasets & Machine-Readable Endpoints

- [data/all_objects.json](data/all_objects.json): Complete normalised object catalogue ({len(objects):,} records, UTF-8 JSON).
- [data/objects.csv](data/objects.csv): Flat CSV export of all object records.
- [data/curated.json](data/curated.json): Hand-curated archival collections ({len(curated.get('archives', []))}), institutional access profiles ({len(curated.get('institutions', []))}), and sourced repatriation register ({len(curated.get('repatriation', []))} cases).
- [data/catalogue_summary.json](data/catalogue_summary.json): Aggregate statistics by institution, country, period, category, and repatriation status.
- [data/harvest_log.json](data/harvest_log.json): When each museum was last read, and every record that appeared in or disappeared from its data.
- [data/provenance_report.json](data/provenance_report.json): Automated cross-reference audit between harvested museum records, named collectors/donors, and repatriation entries.

## Object Record Schema

Each object in `data/all_objects.json` and `window.NEPAL_DATA.objects` contains:
- `id`: Stable prefixed identifier (`met-`, `aic-`, `cma-`, `vam-`, `wc-`, `ham-`, `si-`, `bm-`, `ash-`, `rubin-`, `aam-`, `lacma-`, `jc-`, `mia-`, `rijks-`, `wd-`, `guimet-`).
- `source`, `country`: Holding institution and country.
- `title`, `date`, `century`, `sortYear`: Title, museum date text, normalised period bucket (including `Pre-1st c. (BCE)` and Nepal Sambat / Vikram Samvat / Saka conversions), and approximate sort year.
- `category`, `type`, `medium`, `place`, `accession`: Harmonised category ({len(CATEGORIES)} classes), museum object type, materials/technique, origin/culture, and inventory number.
- `credit`, `provenance`, `actors`: Credit line, published provenance/acquisition text, and indexed collector/donor names.
- `url`, `image`, `thumb`, `openImage`, `dataLicence`: Direct link to holding institution, image URLs, and per-record reuse terms.
- `matchBasis`, `strength`: Why the record matched (`strong` = Nepal/Kathmandu Valley/Newar in place, culture, or title; `weak` = keyword match in notes/citations).
- `claim`, `claimed`: `claim` is present only when a published source links that object to a request for its return (`claimed` true) or to a listing as stolen by the Nepal Heritage Recovery Campaign (`claimed` false). A listing is not a finding by a court or by the museum.

## Top Holding Collections Covered

{top_sources_md}

## Ethical & Legal Caveats

1. Inclusion in this catalogue implies nothing about an object's legal or ethical status. Published provenance is reproduced as given by each institution; absence of provenance is not evidence either way.
2. Reuse terms belong to each holding institution (`CC0` for Met Open Access, AIC, Cleveland, Smithsonian, Mia, Rijksmuseum, Wikidata; `CC BY-NC-SA 4.0` for British Museum records used with permission; `Licence Ouverte 2.0` for French Joconde metadata; per-item licences for Wellcome, LACMA, Rubin, Ashmolean and Guimet; V&A and Harvard allow non-commercial use only and limit how long API data may be stored). `openImage` is true only for CC0, public-domain and CC BY images.
3. Repatriation entries summarise published reporting and NHRC documentation as of the cited dates; always verify against the linked primary sources.
"""
    (ROOT / "llms.txt").write_text(llms_txt, encoding="utf-8", newline="\n")

    print(
        f"wrote {out_js.relative_to(ROOT)} ({out_js.stat().st_size / 1e6:.2f} MB), "
        f"{len(objects):,} objects across {strong_sources} collections"
    )


if __name__ == "__main__":
    build()
