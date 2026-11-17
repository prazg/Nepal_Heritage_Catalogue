#!/usr/bin/env python3
"""
Harvest Nepal-related objects from the Minneapolis Institute of Art (Mia) open search API.

Source: https://search.artsmia.org  (CC0 metadata; public-domain images marked unrestricted)
No API key required. Polite sequential requests.

Output: data/raw/mia.json and data/mia_objects.json
Run:    python3 scripts/harvest_mia.py
"""
import json
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import century_bucket, write_json

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "nepal-heritage-abroad-catalogue/1.0 (non-commercial research; open data)"}
NEPAL = re.compile(r"\b(nepal\w*|kathmandu|katmandu|bhaktapur|bhadgaon|lalitpur|patan|newar\w*|licchavi|malla)\b", re.I)
QUERIES = ["country:Nepal", "Nepal", "Kathmandu", "Newar", "Patan Nepal", "Bhaktapur"]


def fetch_json(url: str):
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=45) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if attempt == 2:
                print(f"  ! failed {url}: {e}", file=sys.stderr)
                return None
            time.sleep(2 * (attempt + 1))


def clean(s, limit=800):
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", str(s))
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= limit else s[:limit].rsplit(" ", 1)[0] + "…"


hits_by_id = {}
for q in QUERIES:
    encoded = urllib.parse.quote(q)
    data = fetch_json(f"https://search.artsmia.org/{encoded}?size=250")
    if not data:
        continue
    raw_hits = ((data.get("hits") or {}).get("hits")) or []
    for h in raw_hits:
        src = h.get("_source") or h
        oid = str(src.get("id") or h.get("_id") or "").strip()
        if oid and oid not in hits_by_id:
            hits_by_id[oid] = src
    time.sleep(0.8)

write_json(RAW / "mia.json", list(hits_by_id.values()))

objects = []
for oid, s in sorted(hits_by_id.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else kv[0]):
    country_field = str(s.get("country") or "")
    culture_field = str(s.get("culture") or "")
    title = clean(s.get("title") or "Untitled", 300)
    place_blob = " ".join(x for x in [country_field, culture_field, str(s.get("locus") or "")] if x)
    full_blob = " ".join(str(s.get(k) or "") for k in ("title", "country", "culture", "text", "provenance", "inscription", "markings"))
    if not NEPAL.search(full_blob):
        continue
    strong = bool(NEPAL.search(place_blob) or NEPAL.search(title))
    has_img = s.get("image") == "valid"
    is_pd = str(s.get("restricted", "")).strip() in ("0", "false", "False", "") and not s.get("image_copyright")
    img_url = f"https://1.api.artsmia.org/800/{oid}.jpg" if has_img and is_pd else ""
    objects.append({
        "source": "Minneapolis Institute of Art",
        "country": "USA",
        "id": f"mia-{oid}",
        "title": title,
        "date": str(s.get("dated") or ""),
        "century": century_bucket(s.get("dated") or ""),
        "type": str(s.get("classification") or s.get("object_name") or ""),
        "medium": str(s.get("medium") or ""),
        "place": "; ".join(x for x in [country_field, culture_field] if x),
        "accession": str(s.get("accession_number") or ""),
        "credit": str(s.get("creditline") or ""),
        "provenance": clean(s.get("provenance"), 900),
        "description": clean(s.get("text") or s.get("description"), 400),
        "image": img_url,
        "openImage": bool(img_url),
        "url": f"https://collections.artsmia.org/art/{oid}",
        "dataLicence": "CC0 (Minneapolis Institute of Art Open Access)" if is_pd else "Metadata CC0; image rights reserved",
        "matchBasis": (f"country/culture: {place_blob}" if strong and place_blob
                       else "Nepal in title" if strong
                       else f"Keyword match in description/notes (country given as: {country_field or 'not stated'}) — check"),
        "strength": "strong" if strong else "weak",
    })

write_json(ROOT / "data" / "mia_objects.json", objects)
from collections import Counter
print(f"Mia: {len(objects)} objects; {Counter(o['strength'] for o in objects)}; open images: {sum(o['openImage'] for o in objects)}")
