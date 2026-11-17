#!/usr/bin/env python3
"""
Harvest Nepal-related museum holdings outside Nepal via Wikidata's public SPARQL service.

Why: Major collections without open REST APIs (e.g. Museum of Fine Arts Boston, Walters Art Museum,
Brooklyn Museum, Philadelphia Museum of Art, Museum Rietberg, Ethnologisches Museum Berlin,
Kunsthistorisches Museum, Art Gallery of New South Wales, Royal Ontario Museum, Norton Simon Museum)
have Nepalese objects catalogued in Wikidata (CC0) with inventory numbers and Wikimedia Commons images.

Deduplication: Skips institutions already harvested directly in this repository so no object is
counted twice.

Output: data/raw/wikidata.json and data/wikidata_objects.json
Run:    python3 scripts/harvest_wikidata.py
"""
import json
import pathlib
import re
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import century_bucket, write_json

ROOT = pathlib.Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
ENDPOINT = "https://query.wikidata.org/sparql"
UA = "nepal-heritage-abroad-catalogue/1.0 (https://github.com/prazg/Nepal_Heritage_Catalogue; non-commercial research)"

# Institutions already directly harvested via dedicated scripts — skip to prevent duplicates
ALREADY_HARVESTED_QIDS = {
    "Q160236",    # Metropolitan Museum of Art
    "Q239303",    # Art Institute of Chicago
    "Q657415",    # Cleveland Museum of Art
    "Q213322",    # Victoria and Albert Museum
    "Q1519045",   # Wellcome Collection
    "Q3783572",   # Harvard Art Museums
    "Q6373",      # British Museum
    "Q1641836",   # Los Angeles County Museum of Art
    "Q1275567",   # Rubin Museum of Art
    "Q636400",    # Ashmolean Museum
    "Q727496",    # Asian Art Museum (San Francisco)
    "Q1700481",   # Minneapolis Institute of Art
    "Q131626",    # Smithsonian Institution
    "Q748576",    # Freer Gallery of Art
    "Q1970945",   # Arthur M. Sackler Gallery
    "Q190804",    # Rijksmuseum
    "Q1568434",   # Yale University Art Gallery
}

ALREADY_HARVESTED_NAMES = re.compile(
    r"metropolitan museum of art|art institute of chicago|cleveland museum of art|"
    r"victoria and albert|wellcome|harvard|british museum|los angeles county museum|"
    r"lacma|rubin museum|ashmolean|asian art museum|minneapolis institute|smithsonian|"
    r"freer|sackler|rijksmuseum|yale university art gallery|musée de la musique|"
    r"explorations du monde|vivenel",
    re.I,
)

SPARQL = """
SELECT DISTINCT ?item ?itemLabel ?itemDescription ?coll ?collLabel ?countryLabel
                ?inv ?inception ?materialLabel ?typeLabel ?image ?url
WHERE {
  { ?item wdt:P495 wd:Q837 . }                              # country of origin: Nepal
  UNION
  { ?item wdt:P1071 ?loc . ?loc wdt:P131* wd:Q837 . }       # location of creation within Nepal
  UNION
  { ?item wdt:P189 ?disc . ?disc wdt:P131* wd:Q837 . }      # location of discovery within Nepal
  UNION
  { ?item wdt:P2596 wd:Q842400 . }                          # culture: Newar
  UNION
  { ?item wdt:P2596 wd:Q1292296 . }                         # culture: Licchavi

  ?item wdt:P195 ?coll .                                    # held in collection
  FILTER(?coll != wd:Q13204098)                             # exclude generic private collection
  OPTIONAL { ?coll wdt:P17 ?country . }
  FILTER(!BOUND(?country) || ?country != wd:Q837)           # outside Nepal

  OPTIONAL { ?item wdt:P217 ?inv . }
  OPTIONAL { ?item wdt:P571 ?inception . }
  OPTIONAL { ?item wdt:P186 ?material . }
  OPTIONAL { ?item wdt:P31 ?type . }
  OPTIONAL { ?item wdt:P18 ?image . }
  OPTIONAL { ?item wdt:P973 ?url . }

  SERVICE wikibase:label { bd:serviceParam wikibase:language "en,fr,de,nl". }
}
LIMIT 2000
"""

COLLECTION_ALIASES = {
    "Guimet Museum": "Musée Guimet",
    "Musée national des arts asiatiques - Guimet": "Musée Guimet",
}


def query_sparql(q: str):
    params = urllib.parse.urlencode({"query": q, "format": "json"})
    req = urllib.request.Request(
        f"{ENDPOINT}?{params}",
        headers={"User-Agent": UA, "Accept": "application/sparql-results+json"},
    )
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8"))


def format_inception(val: str) -> str:
    if not val or val.startswith("http") or "genid" in val:
        return ""
    m = re.match(r"^(-?\d{1,4})-", val)
    if not m:
        return val
    yr = int(m.group(1))
    if yr < 0:
        return f"{abs(yr)} BCE"
    return str(yr)


data = query_sparql(SPARQL)
bindings = (data.get("results") or {}).get("bindings") or []
write_json(RAW / "wikidata.json", bindings)

grouped = {}
for b in bindings:
    v = lambda k: (b.get(k) or {}).get("value", "").strip()
    item_uri = v("item")
    qid = item_uri.rsplit("/", 1)[-1]
    coll_uri = v("coll")
    coll_qid = coll_uri.rsplit("/", 1)[-1]
    coll_label = v("collLabel")
    if not qid or coll_qid in ALREADY_HARVESTED_QIDS:
        continue
    if not coll_label or re.match(r"^Q\d+$", coll_label) or ALREADY_HARVESTED_NAMES.search(coll_label):
        continue
    coll_label = COLLECTION_ALIASES.get(coll_label, coll_label)
    # Skip Musée Guimet duplicates if accession matches manual/Joconde Guimet entries
    inv = v("inv")
    if "guimet" in coll_label.lower() and inv.replace(" ", "") in ("MA4929", "MA1779", "MA5941", "MA6148"):
        continue

    rec = grouped.setdefault(qid, {
        "qid": qid,
        "title": v("itemLabel"),
        "desc": v("itemDescription"),
        "source": coll_label,
        "country": v("countryLabel") or "International",
        "invs": [],
        "dates": [],
        "materials": [],
        "types": [],
        "image": v("image"),
        "url": v("url") or item_uri,
    })
    if inv and inv not in rec["invs"]:
        rec["invs"].append(inv)
    inc = format_inception(v("inception"))
    if inc and inc not in rec["dates"]:
        rec["dates"].append(inc)
    mat = v("materialLabel")
    if mat and not re.match(r"^Q\d+$", mat) and mat not in rec["materials"]:
        rec["materials"].append(mat)
    tp = v("typeLabel")
    if tp and not re.match(r"^Q\d+$", tp) and tp not in rec["types"]:
        rec["types"].append(tp)
    if not rec["image"] and v("image"):
        rec["image"] = v("image")
    if rec["url"].startswith("http://www.wikidata.org") and v("url"):
        rec["url"] = v("url")

objects = []
for qid, r in sorted(grouped.items()):
    title = r["title"] if r["title"] and not re.match(r"^Q\d+$", r["title"]) else (r["desc"] or "Untitled")
    date_str = "; ".join(r["dates"][:2])
    commons_img = r["image"]
    if commons_img and "Special:FilePath/" in commons_img:
        commons_img = commons_img.replace("http://", "https://") + "?width=600"
    suspect = bool(re.search(r"qur[ʼ']?[aā]n|koran|egypt", f"{title} {r['desc']} {' '.join(r['invs'])}", re.I))
    objects.append({
        "source": r["source"],
        "country": {"United States of America": "USA", "United Kingdom": "UK"}.get(r["country"], r["country"]),
        "id": f"wd-{qid}",
        "title": title,
        "date": date_str,
        "century": century_bucket(date_str),
        "type": "; ".join(r["types"][:2]),
        "medium": "; ".join(r["materials"][:4]),
        "place": "Nepal",
        "accession": "; ".join(r["invs"][:2]),
        "credit": f"Catalogued via Wikidata ({qid})",
        "provenance": "",
        "description": r["desc"],
        "image": commons_img,
        "openImage": bool(commons_img),
        "url": r["url"].replace("http://www.wikidata.org/", "https://www.wikidata.org/"),
        "dataLicence": "Metadata CC0 (Wikidata); image via Wikimedia Commons (open licence)" if commons_img else "CC0 (Wikidata)",
        "matchBasis": ("Wikidata P495=Nepal, though title/description suggests possible non-Nepalese origin — check"
                       if suspect else "Wikidata: country of origin / creation or discovery place in Nepal, or Newar/Licchavi culture"),
        "strength": "weak" if suspect else "strong",
    })

write_json(ROOT / "data" / "wikidata_objects.json", objects)
from collections import Counter
print(f"Wikidata: {len(objects)} objects across {len(set(o['source'] for o in objects))} institutions; with Commons image: {sum(o['openImage'] for o in objects)}")
print("Top institutions:", Counter(o["source"] for o in objects).most_common(12))
