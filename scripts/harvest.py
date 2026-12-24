#!/usr/bin/env python3
"""
Harvest Nepal-related records from open museum collection APIs.

Every endpoint and field used here was tested live on 24 Dec 2026.
APIs change; if a harvester fails, check the institution's current API docs. A failure never removes
records: the last good copy of that museum is kept and the problem is written to data/harvest_log.json
(see scripts/harvest_store.py).

Output: data/raw/<source>.json and data/objects.json (normalised).
Run:    python3 scripts/harvest.py            (all sources)
        python3 scripts/harvest.py met vam    (choose sources: aic met cleveland vam wellcome harvard)
"""
from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import NEPAL_RE, century_bucket, read_json, write_json, write_raw
from harvest_store import read_log, save_log, settle

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "nepal-heritage-abroad-catalogue/1.2 (+https://github.com/prazg/Nepal_Heritage_Catalogue; research, non-commercial)",
      "AIC-User-Agent": "nepal-heritage-abroad-catalogue/1.2"}


class Incomplete(RuntimeError):
    """A source answered, but not with everything it said it had."""


def get(url, data=None, retries=3, missing_ok=False):
    """Fetch JSON, or raise. With missing_ok, a 404 answers None instead."""
    for i in range(retries):
        try:
            req = urllib.request.Request(url, data=data, headers={**UA, **({"Content-Type": "application/json"} if data else {})})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404 and missing_ok:
                return None
            if e.code in (400, 401, 404, 410) or i == retries - 1:
                raise Incomplete(f"HTTP {e.code} from {url.split('?')[0]}") from e
        except Exception as e:
            if i == retries - 1:
                raise Incomplete(f"{type(e).__name__} from {url.split('?')[0]}") from e
        time.sleep(3 * (i + 1))


def clean(s, n=600):
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", str(s))
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


# ---------------------------------------------------------------- Art Institute of Chicago (CC0 data)
def aic():
    body = {"query": {"bool": {"should": [{"match_phrase": {"place_of_origin": t}} for t in
                                          ["Nepal", "Kathmandu", "Patan", "Bhaktapur", "Lalitpur"]]}}, "limit": 100,
            "fields": ["id", "title", "date_display", "medium_display", "place_of_origin", "artwork_type_title",
                       "credit_line", "main_reference_number", "provenance_text", "image_id", "is_public_domain", "thumbnail"]}
    rows, page = [], 1
    while True:
        d = get("https://api.artic.edu/api/v1/artworks/search", data=json.dumps({**body, "page": page}).encode())
        rows += d["data"]
        if page >= d["pagination"]["total_pages"]:
            break
        page += 1
    if len(rows) < d["pagination"]["total"]:
        raise Incomplete(f"{len(rows)} of {d['pagination']['total']} records")
    out = [{
        "source": "Art Institute of Chicago", "country": "USA", "id": f"aic-{a['id']}",
        "title": a["title"], "date": a.get("date_display") or "", "type": a.get("artwork_type_title") or "",
        "medium": a.get("medium_display") or "", "place": a.get("place_of_origin") or "",
        "accession": a.get("main_reference_number") or "", "credit": a.get("credit_line") or "",
        "provenance": clean(a.get("provenance_text"), 900),
        "image": f"https://www.artic.edu/iiif/2/{a['image_id']}/full/843,/0/default.jpg" if a.get("image_id") and a.get("is_public_domain") else "",
        "openImage": bool(a.get("is_public_domain") and a.get("image_id")),
        "url": f"https://www.artic.edu/artworks/{a['id']}",
        "dataLicence": "CC0 (description field CC-BY)", "matchBasis": "place_of_origin: " + (a.get("place_of_origin") or ""),
        "lqip": ((a.get("thumbnail") or {}).get("lqip") or ""), "alt": ((a.get("thumbnail") or {}).get("alt_text") or "")}
        for a in rows]
    return out, {"data": rows}, {}


# ---------------------------------------------------------------- Metropolitan Museum of Art (Open Access, CC0 for public-domain works)
MET = "https://collectionapi.metmuseum.org/public/collection"


def met():
    # The /v1/search address was retired on 1 Oct 2026 (it answers "410 Gone"). v1.1 returns pages of up to 500.
    ids, offset = [], 0
    while True:
        d = get(f"{MET}/v1.1/search?geoLocation=Nepal&q=*&limit=500&offset={offset}")
        page = d.get("objectIDs") or []
        ids += page
        offset += len(page)
        if not page or offset >= d.get("total", 0):
            break
    if not ids:
        raise Incomplete(f"the search answered without any object IDs: {str(d)[:120]}")
    if len(set(ids)) < d.get("total", 0):
        raise Incomplete(f"{len(set(ids))} of {d['total']} object IDs")

    def one(oid):
        time.sleep(0.2)
        return oid, get(f"{MET}/v1/objects/{oid}", retries=4, missing_ok=True)

    raw, out, missing = [], [], []
    with ThreadPoolExecutor(3) as ex:
        for oid, d in ex.map(one, dict.fromkeys(ids)):
            if not d or not d.get("objectID"):
                missing.append(oid)
                continue
            raw.append(d)
            geo = " ".join([d.get("country", ""), d.get("culture", ""), d.get("region", ""), d.get("geographyType", "")])
            open_ = bool(d.get("isPublicDomain"))
            out.append({
                "source": "Metropolitan Museum of Art", "country": "USA", "id": f"met-{d['objectID']}",
                "title": d.get("title") or d.get("objectName") or "Untitled", "date": d.get("objectDate") or "",
                "type": d.get("classification") or d.get("objectName") or "", "medium": d.get("medium") or "",
                "place": d.get("culture") or d.get("country") or "", "accession": d.get("accessionNumber") or "",
                "credit": d.get("creditLine") or "", "provenance": "",
                "image": (d.get("primaryImageSmall") or "") if open_ else "",
                "openImage": bool(open_ and d.get("primaryImageSmall")), "url": d.get("objectURL") or "",
                "dataLicence": "CC0 (Open Access)" if open_ else "Metadata via API; image rights reserved",
                "matchBasis": "geoLocation=Nepal" + ("" if "nepal" in geo.lower() else " (Nepal not in culture/country field — check)")})
    if not out:
        raise Incomplete(f"none of the {len(ids)} object records could be read")
    # The search index still lists some objects whose records are gone. What the Met says about each one
    # is kept by hand in data/curated.json ("withdrawn").
    return out, raw, {"met_ids_returned_404": sorted(missing)}


# ---------------------------------------------------------------- Cleveland Museum of Art (CC0 open access)
def cleveland():
    d = get("https://openaccess-api.clevelandart.org/api/artworks/?culture=Nepal&limit=1000")
    if len(d["data"]) < d["info"]["total"]:
        raise Incomplete(f"{len(d['data'])} of {d['info']['total']} records")
    out = []
    for a in d["data"]:
        cultures = " ".join(a.get("culture") or [])
        if "nepal" not in cultures.lower():
            continue  # API culture filter is fuzzy; keep only records naming Nepal
        img = ((a.get("images") or {}).get("web") or {}).get("url") or ""
        cc0 = a.get("share_license_status") == "CC0"
        out.append({
            "source": "Cleveland Museum of Art", "country": "USA", "id": f"cma-{a['id']}",
            "title": a.get("title") or "", "date": a.get("creation_date") or "", "type": a.get("type") or "",
            "medium": a.get("technique") or "", "place": cultures, "accession": a.get("accession_number") or "",
            "credit": a.get("creditline") or "",
            "provenance": clean("; ".join(f"{p.get('description','')} {p.get('date','') or ''}".strip() for p in (a.get("provenance") or [])), 900),
            "image": img if cc0 else "", "openImage": bool(cc0 and img), "url": a.get("url") or "",
            "dataLicence": a.get("share_license_status") or "", "matchBasis": "culture field contains 'Nepal'"})
    return out, d, {}


# ---------------------------------------------------------------- Victoria and Albert Museum
def vam():
    recs, page = [], 1
    while True:
        r = get(f"https://api.vam.ac.uk/v2/objects/search?q_place_name=Nepal&page_size=100&page={page}")
        recs += r.get("records") or []
        if page >= r["info"]["pages"]:
            break
        page += 1
    if len(recs) < r["info"]["record_count"]:
        raise Incomplete(f"{len(recs)} of {r['info']['record_count']} records")

    def one(rec):
        time.sleep(0.1)
        return rec, (get(f"https://api.vam.ac.uk/v2/object/{rec['systemNumber']}", missing_ok=True) or {}).get("record", {})

    raw, out = [], []
    with ThreadPoolExecutor(5) as ex:
        for rec, full in ex.map(one, {r["systemNumber"]: r for r in recs}.values()):
            raw.append(full)
            title = (full.get("titles") or [{}])[0].get("title") if full.get("titles") else ""
            base = (rec.get("_images") or {}).get("_iiif_image_base_url") or ""
            out.append({
                "source": "Victoria and Albert Museum", "country": "UK", "id": f"vam-{rec['systemNumber']}",
                "title": title or full.get("briefDescription") or rec.get("objectType") or "Untitled",
                "date": rec.get("_primaryDate") or "", "type": rec.get("objectType") or "",
                "medium": full.get("materialsAndTechniques") or "", "place": rec.get("_primaryPlace") or "",
                "accession": rec.get("accessionNumber") or "", "credit": full.get("creditLine") or "",
                "provenance": clean(full.get("objectHistory"), 900),
                "image": "", "openImage": False,
                "imageKey": "vam", "imageCandidate": base + "full/!400,400/0/default.jpg" if base else "",
                "imageCreditText": "Image © Victoria and Albert Museum, London, shown from the Museum's server for non-commercial use.",
                "url": f"https://collections.vam.ac.uk/item/{rec['systemNumber']}/",
                "dataLicence": "V&A API — check V&A terms before reuse",
                "matchBasis": "place name Nepal (" + ("primary place" if "nepal" in (rec.get("_primaryPlace") or "").lower() else "secondary/associated place — check") + ")"})
    return out, raw, {}


# ---------------------------------------------------------------- Wellcome Collection
WELLCOME_OPEN = {"pdm": "Public Domain Mark", "cc-0": "CC0", "cc-by": "CC BY 4.0"}


def wellcome():
    api = "https://api.wellcomecollection.org/catalogue/v2/works"
    found, url, total = {}, f"{api}?query=Nepal&pageSize=100&include=production,subjects", 0
    while url:
        r = get(url)
        found.update({w["id"]: w for w in r.get("results", [])})
        total, url = r.get("totalResults", 0), r.get("nextPage")
    # Results of equal relevance can swap between pages, so a few works are listed twice and a few not at all.
    # Ask for each one we knew about before treating it as gone.
    known = read_json(RAW / "wellcome.json") if (RAW / "wellcome.json").exists() else []
    for wid in {w["id"] for w in known} - found.keys():
        w = get(f"{api}/{wid}?include=production,subjects", missing_ok=True)
        if w and w.get("type") == "Work":
            found[wid] = w
    recs = list(found.values())
    if len(recs) < 0.97 * total:
        raise Incomplete(f"{len(recs)} of {total} records")
    out = []
    for w in recs:
        places = [p.get("label", "") for pe in (w.get("production") or []) for p in (pe.get("places") or [])]
        dates = [d.get("label", "") for pe in (w.get("production") or []) for d in (pe.get("dates") or [])]
        thumb = w.get("thumbnail") or {}
        lic = thumb.get("license") or {}
        img, open_ = thumb.get("url", ""), lic.get("id") in WELLCOME_OPEN
        reserved = lic.get("id") in ("inc", "copyright-not-cleared", None)
        rec = {
            "source": "Wellcome Collection", "country": "UK", "id": f"wc-{w['id']}",
            "title": w.get("title") or "", "date": ", ".join(dates), "type": (w.get("workType") or {}).get("label", ""),
            "medium": w.get("physicalDescription") or "", "place": ", ".join(places),
            "accession": w.get("referenceNumber") or "", "credit": "", "provenance": "",
            "image": "" if reserved else img, "openImage": bool(open_ and img),
            "url": f"https://wellcomecollection.org/works/{w['id']}",
            "dataLicence": ("Image: " + lic.get("label", "")) if lic else "See record",
            "matchBasis": "keyword 'Nepal'" + (" (production place Nepal)" if any("nepal" in p.lower() for p in places) else " — relevance not guaranteed")}
        if reserved and img:
            rec.update({"imageKey": "wellcome_in_copyright", "imageCandidate": img,
                        "imageCreditText": "Image: Wellcome Collection, in copyright, shown from Wellcome's server."})
        out.append(rec)
    return out, recs, {}


# ---------------------------------------------------------------- Harvard Art Museums (requires free API key)
# Set the key in your shell, never in this file:  export HARVARD_API_KEY=...
def harvard():
    key = os.environ.get("HARVARD_API_KEY")
    if not key:
        if not (RAW / "harvard.json").exists():
            return None, None, {}
        print("Harvard: no HARVARD_API_KEY, so using the cached data/raw/harvard.json")
        recs = read_json(RAW / "harvard.json")
    else:
        found = {}
        # IDs looked up via the /place and /culture endpoints on 16 Sep 2026
        for flt in ("place=2035424", "culture=37528164"):
            page = 1
            while True:
                try:
                    r = get(f"https://api.harvardartmuseums.org/object?apikey={key}&{flt}&size=100&page={page}")
                except Incomplete as e:
                    raise Incomplete(str(e).replace(key, "***")) from None
                for rec in r.get("records") or []:
                    found.setdefault(rec["id"], rec).setdefault("_matched", []).append(flt)
                if page >= r["info"]["pages"]:
                    break
                page += 1
        recs = list(found.values())
    out = []
    for rec in recs:
        img = rec.get("primaryimageurl") or ""
        matched = rec.get("_matched") or ["place=2035424"]
        # imagepermissionlevel 0 means "OK to display the images at any size". It is a display
        # permission under Harvard's terms, not an open licence, so these are not counted as open.
        show = bool(img and rec.get("imagepermissionlevel") == 0)
        out.append({
            "source": "Harvard Art Museums", "country": "USA", "id": f"ham-{rec['id']}",
            "title": rec.get("title") or "Untitled", "date": rec.get("dated") or rec.get("century") or "",
            "type": rec.get("classification") or "", "medium": rec.get("medium") or "",
            "place": rec.get("culture") or "", "accession": rec.get("objectnumber") or "",
            "credit": rec.get("creditline") or "", "provenance": clean(rec.get("provenance"), 900),
            "image": "", "openImage": False,
            "imageKey": "harvard", "imageCandidate": (img + "?width=400") if show else "",
            "imageCreditText": "Image © President and Fellows of Harvard College, shown from the museums' server.",
            "url": rec.get("url") or "",
            "dataLicence": "Harvard Art Museums API — check Harvard API terms before reuse",
            "matchBasis": " + ".join(sorted(set("place Nepal" if "place" in m else "culture Nepalese" for m in matched)))})
    return out, recs if key else None, {"cached": not key}


SOURCES = {
    "aic": ("Art Institute of Chicago", aic),
    "met": ("Metropolitan Museum of Art", met),
    "cleveland": ("Cleveland Museum of Art", cleveland),
    "vam": ("Victoria and Albert Museum", vam),
    "wellcome": ("Wellcome Collection", wellcome),
    "harvard": ("Harvard Art Museums", harvard),
}


def grade(objects):
    """Period and match strength, set the same way for every source here."""
    for o in objects:
        o["century"] = century_bucket(o["date"])
        doubtful = "check" in o["matchBasis"] or "not guaranteed" in o["matchBasis"]
        o["strength"] = "weak" if doubtful and not NEPAL_RE.search(o["title"] + " " + o["place"]) else "strong"
    return objects


def main(argv: list[str]) -> int:
    unknown = [a for a in argv if a not in SOURCES]
    if unknown:
        print("Unknown source(s):", ", ".join(unknown), "— choose from", ", ".join(SOURCES), file=sys.stderr)
        return 2
    path = ROOT / "data" / "objects.json"
    before = read_json(path) if path.exists() else []
    log, result = read_log(), []
    for key, (label, harvest) in SOURCES.items():
        previous = [o for o in before if o["source"] == label]
        if argv and key not in argv:
            result += previous
            continue
        print(f"{label} …")
        try:
            new, raw, extra = harvest()
            problem = ""
        except Exception as e:  # one museum failing must never stop, or empty, the others
            new, raw, extra, problem = None, None, {}, str(e) or type(e).__name__
        if new is None and not problem:
            print(f"{label}: skipped (no API key and no cached copy)")
            result += previous
            continue
        if extra.pop("cached", False):
            result += grade(new)  # same data as last time, so the "last updated" date must not move
            continue
        records = settle(label, grade(new or []), previous, log, problem)
        if log["sources"][label]["status"] == "updated":
            if raw is not None:
                write_raw(RAW / f"{key}.json", raw)
            log.update(extra)
        result += records
    write_json(path, result)
    save_log(log)
    print(dict(Counter(o["source"] for o in result)), "total", len(result))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
