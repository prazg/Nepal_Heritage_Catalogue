#!/usr/bin/env python3
"""
Harvest Nepal-related objects from the Rijksmuseum (Amsterdam) Linked Art Search API.

Source: https://data.rijksmuseum.nl/search/collection  (CC0; no API key required)
Resolves each Linked Open Data item as Linked Art JSON-LD.

Output: data/raw/rijksmuseum.json and data/rijksmuseum_objects.json
Run:    python3 scripts/harvest_rijksmuseum.py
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
UA = {"User-Agent": "nepal-heritage-abroad-catalogue/1.0 (non-commercial research)", "Accept": "application/ld+json, application/json"}
NEPAL = re.compile(r"\b(nepal\w*|kathmandu|katmandu|bhaktapur|bhadgaon|lalitpur|patan|newar\w*|licchavi|malla)\b", re.I)


def get_json(url: str):
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=45) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if "11001" in str(e) or "getaddrinfo" in str(e):
                raise
            if attempt == 2:
                return None
            time.sleep(1.5 * (attempt + 1))


uris = []
seen = set()
for param in ("place=Nepal", "description=Nepal", "description=Kathmandu"):
    page_url = f"https://data.rijksmuseum.nl/search/collection?{param}"
    pages = 0
    while page_url and pages < 5:
        doc = get_json(page_url)
        if not doc:
            break
        for it in doc.get("orderedItems") or []:
            u = it.get("id") if isinstance(it, dict) else ""
            if u and u not in seen:
                seen.add(u)
                uris.append(u)
        nxt = doc.get("next")
        page_url = nxt.get("id") if isinstance(nxt, dict) else ""
        pages += 1
        time.sleep(0.4)

print(f"Rijksmuseum candidate URIs: {len(uris)}")

raw_items = []
for u in uris[:250]:
    time.sleep(0.2)
    # Convert id.rijksmuseum.nl/<num> if needed or follow redirects
    d = get_json(u)
    if d and d.get("id"):
        raw_items.append(d)

write_json(RAW / "rijksmuseum.json", raw_items)

objects = []
for d in raw_items:
    rid = d.get("id", "").rsplit("/", 1)[-1]
    titles = []
    acc = ""
    for ident in d.get("identified_by") or []:
        t = ident.get("type")
        c = (ident.get("content") or "").strip()
        if not c:
            continue
        if t == "Name":
            titles.append(c)
        elif t == "Identifier" and not acc:
            acc = c
    title = titles[0] if titles else (d.get("_label") or "Untitled")

    prod = d.get("produced_by") or {}
    ts = prod.get("timespan") or {}
    date_str = ""
    for nm in ts.get("identified_by") or []:
        if nm.get("content"):
            date_str = nm["content"].strip()
            break
    if not date_str and ts.get("begin_of_the_begin"):
        date_str = str(ts["begin_of_the_begin"])[:4]

    places = [p.get("_label", "") for p in (prod.get("took_place_at") or []) if isinstance(p, dict) and p.get("_label")]
    types = [c.get("_label", "") for c in (d.get("classified_as") or []) if isinstance(c, dict) and c.get("_label")]
    mats = [m.get("_label", "") for m in (d.get("made_of") or []) if isinstance(m, dict) and m.get("_label")]

    descs, credits = [], []
    for ref in d.get("referred_to_by") or []:
        c = (ref.get("content") or "").strip()
        if not c:
            continue
        cls = json.dumps(ref.get("classified_as") or []).lower()
        if "credit" in cls or "acquisition" in cls:
            credits.append(c)
        else:
            descs.append(c)

    img_url = ""
    for rep in d.get("shows") or d.get("representation") or []:
        if isinstance(rep, dict):
            for dig in rep.get("digitally_shown_by") or []:
                for ap in dig.get("access_point") or []:
                    if ap.get("id", "").startswith("http"):
                        img_url = ap["id"]
                        break

    web_url = f"https://www.rijksmuseum.nl/en/collection/{urllib.parse.quote(acc)}" if acc else d.get("id", "")
    place_str = "; ".join(places)
    all_blob = " ".join([title, place_str, " ".join(descs)])
    if not NEPAL.search(all_blob):
        continue
    strong = bool(NEPAL.search(place_str) or NEPAL.search(title))

    objects.append({
        "source": "Rijksmuseum",
        "country": "Netherlands",
        "id": f"rijks-{rid}",
        "title": title[:300],
        "date": date_str,
        "century": century_bucket(date_str),
        "type": "; ".join(types[:2]),
        "medium": "; ".join(mats[:3]),
        "place": place_str or "Nepal (associated)",
        "accession": acc,
        "credit": "; ".join(credits)[:400],
        "provenance": "",
        "description": " ".join(descs)[:400],
        "image": img_url,
        "openImage": bool(img_url),
        "url": web_url,
        "dataLicence": "CC0 1.0 (Rijksmuseum Open Data)",
        "matchBasis": f"Rijksmuseum place/title: {place_str or title[:60]}" if strong else "Nepal mentioned in description — check",
        "strength": "strong" if strong else "weak",
    })

write_json(ROOT / "data" / "rijksmuseum_objects.json", objects)
from collections import Counter
print(f"Rijksmuseum: {len(objects)} objects; {Counter(o['strength'] for o in objects)}; open images: {sum(o['openImage'] for o in objects)}")
