#!/usr/bin/env python3
"""
Harvest Nepal-related objects from Yale University collections via LUX (Linked Art JSON-LD API).

Source: https://lux.collections.yale.edu  (CC0 Linked Open Usable Data; no API key required)
Covers Yale University Art Gallery, Beinecke Rare Book and Manuscript Library, and Yale Peabody Museum.

Output: data/raw/yale.json and data/yale_objects.json
Run:    python3 scripts/harvest_yale.py
"""
from concurrent.futures import ThreadPoolExecutor
import json
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import century_bucket, write_json
from harvest_store import settle_file

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
BASE = "https://lux.collections.yale.edu"
UA = {"User-Agent": "nepal-heritage-abroad-catalogue/1.0 (non-commercial research)", "Accept": "application/ld+json, application/json"}
NEPAL = re.compile(r"\b(nepal\w*|kathmandu|katmandu|bhaktapur|bhadgaon|lalitpur|patan|newar(?!k)\w*|licchavi|malla)\b", re.I)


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


# 1. Search LUX item scope for Nepal
item_uris = []
seen_uris = set()
for term in ("Nepal", "Nepalese", "Kathmandu", "Newar"):
    q_json = json.dumps({"text": term})
    page_url = f"{BASE}/api/search/item?q={urllib.parse.quote(q_json)}"
    pages = 0
    while page_url and pages < 8:
        doc = get_json(page_url)
        if not doc:
            break
        for it in doc.get("orderedItems") or []:
            uri = it.get("id") if isinstance(it, dict) else ""
            if uri and uri not in seen_uris:
                seen_uris.add(uri)
                item_uris.append(uri)
        nxt = doc.get("next")
        page_url = nxt.get("id") if isinstance(nxt, dict) else ""
        pages += 1
        time.sleep(0.5)

print(f"LUX candidate item URIs: {len(item_uris)}")


def fetch_item(uri: str):
    time.sleep(0.15)
    return get_json(uri)


raw_docs = []
with ThreadPoolExecutor(4) as ex:
    for d in ex.map(fetch_item, item_uris[:400]):
        if d and d.get("id"):
            raw_docs.append(d)

write_json(RAW / "yale.json", raw_docs)


def extract_notes(doc: dict):
    notes = {}
    for ref in doc.get("referred_to_by") or []:
        content = (ref.get("content") or "").strip()
        if not content:
            continue
        cls_labels = " ".join(
            (c.get("_label") or "").lower()
            for c in (ref.get("classified_as") or [])
            if isinstance(c, dict)
        )
        lbl = (ref.get("_label") or "").lower()
        tag = cls_labels + " " + lbl
        if "credit" in tag or "acknowledgment" in tag:
            notes.setdefault("credit", content)
        elif "provenance" in tag:
            notes.setdefault("provenance", content)
        elif "material" in tag or "medium" in tag:
            notes.setdefault("medium", content)
        elif "place" in tag or "geography" in tag or "culture" in tag:
            notes.setdefault("place", content)
        elif "description" in tag:
            notes.setdefault("description", content)
    return notes


objects = []
for d in raw_docs:
    uri = d.get("id", "")
    uuid = uri.rsplit("/", 1)[-1]
    title = (d.get("_label") or "Untitled").strip()

    # Accession & holder
    acc = ""
    for ident in d.get("identified_by") or []:
        cls = " ".join((c.get("_label") or "").lower() for c in (ident.get("classified_as") or []) if isinstance(c, dict))
        if "accession" in cls or "call number" in cls or "identifier" in cls or not acc:
            if ident.get("type") == "Identifier" and ident.get("content"):
                acc = ident["content"].strip()
                if "accession" in cls or "call number" in cls:
                    break

    holder = "Yale University Collections"
    for cur in d.get("member_of") or []:
        lbl = (cur.get("_label") or "")
        if any(k in lbl for k in ("Art Gallery", "Beinecke", "Peabody", "Center for British Art", "Library")):
            holder = f"Yale — {lbl}" if "Yale" not in lbl else lbl
            break

    prod = d.get("produced_by") or {}
    ts = prod.get("timespan") or {}
    date_str = ""
    for nm in ts.get("identified_by") or []:
        if nm.get("content"):
            date_str = nm["content"].strip()
            break

    places = [p.get("_label", "") for p in (prod.get("took_place_at") or []) if isinstance(p, dict) and p.get("_label")]
    types = [c.get("_label", "") for c in (d.get("classified_as") or []) if isinstance(c, dict) and c.get("_label")]
    mats = [m.get("_label", "") for m in (d.get("made_of") or []) if isinstance(m, dict) and m.get("_label")]
    notes = extract_notes(d)

    place_str = notes.get("place") or "; ".join(places)
    medium_str = notes.get("medium") or "; ".join(mats)
    type_str = types[0] if types else ""

    # Image & open access check via Linked Art representation
    img_url = ""
    open_img = False
    subj_text = json.dumps(d.get("subject_to") or []).lower()
    is_cc0 = "creativecommons.org/publicdomain" in subj_text or "rightsstatements.org/vocab/nkcr" in subj_text or "public domain" in subj_text
    for rep in d.get("representation") or []:
        for dig in rep.get("digitally_shown_by") or []:
            for ap in dig.get("access_point") or []:
                ap_id = ap.get("id", "")
                if ap_id.startswith("http"):
                    img_url = ap_id
                    break
    if img_url and not is_cc0:
        img_url = ""  # Only show openly licensed images directly
    else:
        open_img = bool(img_url and is_cc0)

    web_url = f"{BASE}/view/object/{uuid}"
    for eq in d.get("subject_of") or []:
        for dig in eq.get("digitally_carried_by") or []:
            for ap in dig.get("access_point") or []:
                u = ap.get("id", "")
                if any(h in u for h in ("artgallery.yale.edu", "collections.library.yale.edu", "peabody.yale.edu")):
                    web_url = u
                    break

    strong_blob = f"{title} {place_str}"
    all_blob = json.dumps([title, place_str, notes, types])
    if not NEPAL.search(all_blob):
        continue
    strong = bool(NEPAL.search(strong_blob))

    objects.append({
        "source": holder,
        "country": "USA",
        "id": f"yale-{uuid[:12]}",
        "title": title[:300],
        "date": date_str,
        "century": century_bucket(date_str),
        "type": type_str,
        "medium": medium_str,
        "place": place_str,
        "accession": acc,
        "credit": notes.get("credit", ""),
        "provenance": (notes.get("provenance") or "")[:900],
        "description": (notes.get("description") or "")[:400],
        "image": img_url,
        "openImage": open_img,
        "url": web_url,
        "dataLicence": "CC0 (Yale LUX Linked Art metadata)" + ("; public-domain image" if open_img else ""),
        "matchBasis": f"Yale LUX place/title: {place_str or title[:60]}" if strong else "Yale LUX keyword match in notes — check",
        "strength": "strong" if strong else "weak",
    })

objects = settle_file("Yale University (LUX)", objects, "yale_objects.json")
from collections import Counter
print(f"Yale LUX: {len(objects)} objects; {Counter(o['strength'] for o in objects)}; open images: {sum(o['openImage'] for o in objects)}")
