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
from common import century_bucket
from harvest_store import settle_file

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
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


def one(x):
    """Linked Art gives some properties as an object and sometimes as a list of them."""
    return (x[0] if x else {}) if isinstance(x, list) else (x or {})


uris = []
seen = set()
problem = ""
# `place` is no longer an accepted parameter (24 Dec 2026), so search titles and descriptions
for param in ("title=Nepal", "description=Nepal", "description=Nepalees", "description=Nepalese",
              "title=Kathmandu", "description=Kathmandu", "description=Malla-dynastie"):
    page_url = f"https://data.rijksmuseum.nl/search/collection?{param}"
    pages = 0
    while page_url and pages < 5:
        doc = get_json(page_url)
        if not doc:
            problem = f"the search for {param} failed"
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
if len(raw_items) < len(uris[:250]):
    problem = problem or f"{len(uris[:250]) - len(raw_items)} of {len(uris[:250])} item records did not load"

AAT = "http://vocab.getty.edu/aat/"
OBJECT_NUMBER, ENGLISH = AAT + "300312355", AAT + "300388277"
CREDIT, PROVENANCE, SIZE = AAT + "300026687", AAT + "300444174", AAT + "300435430"
PUBLIC_DOMAIN = "https://creativecommons.org/publicdomain/"


def label(x):
    """The museum's English name for a type, material or place, else its Dutch name."""
    notation = x.get("notation") or []
    names = {n.get("@language"): n.get("@value") for n in ([notation] if isinstance(notation, dict) else notation)}
    return names.get("en") or names.get("nl") or x.get("_label") or next(
        (n.get("content") for n in x.get("identified_by") or [] if n.get("type") == "Name"), "") or ""


def classes(x):
    return {c.get("id") for c in x.get("classified_as") or [] if isinstance(c, dict)}


def image_of(d):
    """(IIIF address, rights) for the object's picture, following object -> visual item -> digital file."""
    shown = one(d.get("shows"))
    item = get_json(shown["id"]) if shown.get("id") else None
    if not item:
        return "", ""
    rights = next((c.get("id", "") for r in item.get("subject_to") or [] for c in r.get("classified_as") or []), "")
    if not rights.startswith(PUBLIC_DOMAIN):
        return "", rights
    for dig in item.get("digitally_shown_by") or []:
        time.sleep(0.15)
        for ap in (get_json(dig["id"]) or {}).get("access_point") or []:
            if "/full/max/" in ap.get("id", ""):
                return ap["id"].replace("/full/max/", "/full/!600,600/"), rights
    return "", rights


objects = []
for d in raw_items:
    rid = d.get("id", "").rsplit("/", 1)[-1]
    idents = d.get("identified_by") or []
    acc = next((i["content"] for i in idents if i.get("type") == "Identifier" and OBJECT_NUMBER in classes(i)), "")
    names = [i for i in idents if i.get("type") == "Name" and i.get("content")]
    english = [n for n in names if ENGLISH in {l.get("id") for l in n.get("language") or []}]
    title = ((english or names or [{}])[0].get("content") or d.get("_label") or "Untitled").strip()

    prod = one(d.get("produced_by"))
    parts = [prod] + [x for x in prod.get("part") or [] if isinstance(x, dict)]
    ts = one(prod.get("timespan"))
    date_str = next((n["content"].strip() for n in ts.get("identified_by") or [] if n.get("content")), "")
    if not date_str and ts.get("begin_of_the_begin"):
        date_str = str(ts["begin_of_the_begin"])[:4]

    places = list(dict.fromkeys(filter(None, (label(x) for pt in parts for x in pt.get("took_place_at") or [] if isinstance(x, dict)))))
    types = list(dict.fromkeys(filter(None, (label(c) for c in d.get("classified_as") or [] if isinstance(c, dict)))))
    mats = list(dict.fromkeys(filter(None, (label(m) for m in d.get("made_of") or [] if isinstance(m, dict)))))

    descs, credits, history = [], [], []
    for ref in d.get("referred_to_by") or []:
        c = re.sub(r"\s+", " ", ref.get("content") or "").strip()
        if not c:
            continue
        in_english = ENGLISH in {l.get("id") for l in ref.get("language") or []}
        if CREDIT in classes(ref):
            credits.insert(0, c) if in_english else credits.append(c)
        elif PROVENANCE in classes(ref):
            history.insert(0, c) if in_english else history.append(c)
        elif SIZE not in classes(ref):
            descs.append(c)

    place_str = "; ".join(places)
    if not NEPAL.search(" ".join([title, place_str, " ".join(descs)])):
        continue
    strong = bool(NEPAL.search(place_str) or NEPAL.search(title))
    time.sleep(0.15)
    img_url, rights = image_of(d)

    objects.append({
        "source": "Rijksmuseum",
        "country": "Netherlands",
        "id": f"rijks-{rid}",
        "title": title[:300],
        "date": date_str,
        "century": century_bucket(date_str),
        "type": "; ".join(types[:3]),
        "medium": "; ".join(mats[:3]),
        "place": place_str or ("Nepal (named in title)" if strong else ""),
        "accession": acc,
        "credit": credits[0][:400] if credits else "",
        "provenance": re.sub(r"\{Note RMA\.\}", "", history[0])[:900] if history else "",
        "description": " ".join(descs)[:400],
        "image": img_url,
        "openImage": bool(img_url),
        "url": f"https://www.rijksmuseum.nl/en/collection/{urllib.parse.quote(acc)}" if acc else d.get("id", ""),
        "dataLicence": "CC0 1.0 (Rijksmuseum data); " + ("public-domain image" if img_url else
                       "image in copyright, not shown" if rights and not rights.startswith(PUBLIC_DOMAIN) else "no image published"),
        "matchBasis": f"Rijksmuseum place/title: {place_str or title[:60]}" if strong else "Nepal mentioned in description — check",
        "strength": "strong" if strong else "weak",
    })

objects = settle_file("Rijksmuseum", objects, "rijksmuseum_objects.json", problem, raw_items, "rijksmuseum.json")
from collections import Counter
print(f"Rijksmuseum: {len(objects)} objects; {Counter(o['strength'] for o in objects)}; open images: {sum(o['openImage'] for o in objects)}")
