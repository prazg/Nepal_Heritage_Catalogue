# Nepalese heritage in collections abroad | Nepal Heritage Catalogue

### विदेशमा रहेका नेपाली सम्पदा

A static, searchable catalogue of **8,133 Nepalese objects, manuscripts, photographs and archival records** held across **32 collections** outside Nepal, built from institutional open data and permitted exports, with hand-curated archival finding aids, interactive provenance insights, and a sourced repatriation tracker.

Works completely offline (even opened directly via `file://` from disk) and on GitHub Pages with **zero runtime dependencies, zero tracking, and zero runtime costs**.

---

## Features

- **Smart multilingual & script-agnostic search** — search in English, Nepali Devanagari (`पाटन`, `भक्तपुर`, `तारा`, `अवलोकितेश्वर`, `पौभा`, `भैरव`), Sanskrit IAST diacritics (`Avalokiteśvara`, `Gaṇḍavyūha`, `Mañjuśrī`), French (`Katmandou`, `bol chantant`), or local/historic names (`Patan` ↔ `Lalitpur` ↔ `Yala`; `Bhaktapur` ↔ `Bhadgaon` ↔ `Khwopa`), with typo-tolerant suggestions and an instant exact-match toggle.
- **Historical & South Asian calendar normalisation** — free-text dates are bucketed across `Pre-1st c. (BCE)` through `21st c.`, handling prehistoric BCE finds, French `siècle` labels, and standalone **Nepal Sambat / Newar Samvat** (+880 CE), **Vikram Samvat** (−57 CE), and **Saka Samvat** (+78 CE) dates.
- **Harmonised 16-category taxonomy** — maps 500+ raw museum object-type strings (and untyped records) into 16 consistent categories while preserving each institution's original classification on the detail card.
- **Interactive Insights & filtered exports** — explore chronological timelines, collection openness, categories, and recurring named collectors/donors in published credit lines; export any filtered slice to CSV or JSON in one click.
- **Deep-linkable object cards, citations & related objects** — every object has a shareable `#object=<id>` permalink, one-click academic citation copy, keyboard navigation (`←` / `→`), bidirectional links with the Repatriation tracker, and content-based **Related objects across collections**.
- **AI & researcher ready** — includes [`llms.txt`](llms.txt), Schema.org `Dataset` JSON-LD, [`data/provenance_report.json`](data/provenance_report.json), [`data/catalogue_summary.json`](data/catalogue_summary.json), and an optional build-time Gemini enrichment CLI (`scripts/ai_enrich.py`).

---

## Refresh & build the data

Requires **Python 3.9+** and no third-party packages for core harvesting, building, and validation (`Pillow` is needed only for `fetch_thumbnails.py`; `pandas`/`openpyxl` only if re-importing `.xlsx` Joconde files).

```bash
# Optional: free Harvard Art Museums API key (cached data/raw/harvard.json is preserved if omitted)
export HARVARD_API_KEY=your-key

# 1. Re-query open APIs
python3 scripts/harvest.py               # AIC, Met, Cleveland, V&A, Wellcome, Harvard
python3 scripts/harvest_mia.py           # Minneapolis Institute of Art (open search API)
python3 scripts/harvest_rijksmuseum.py   # Rijksmuseum Linked Art Search API
python3 scripts/harvest_wikidata.py      # Wikidata SPARQL (non-overlapping museums worldwide)
python3 scripts/harvest_rubin.py         # Rubin Museum via WordPress API + object pages (~3 min)
python3 scripts/harvest_lacma.py         # LACMA via collections.lacma.org (~1 min)
python3 scripts/harvest_smithsonian.py   # Streams Smithsonian Open Access S3 bucket (~10–15 min)

# 2. Optional: download max-480px copies of openly licensed images (requires Pillow)
python3 scripts/fetch_thumbnails.py

# 3. Optional: offline build-time Gemini enrichment (bilingual Nepali titles, tags, provenance parsing)
export GEMINI_API_KEY=your-key
python3 scripts/ai_enrich.py --mode bilingual --limit 25

# 4. Rebuild static bundles, CSV/JSON exports, provenance report & llms.txt, then validate
python3 scripts/build_data.py
python3 scripts/validate_data.py
python3 -m unittest discover -s tests -v
```

APIs change without notice. If a harvester fails, check that institution's current API documentation before editing the script.

---

## What is in `data/`

| File | Contents |
|---|---|
| `data.js` | Generated static bundle loaded by `index.html` — **do not edit by hand** |
| `all_objects.json`, `objects.csv` | Complete normalised dataset across all 32 collections (8,133 records) |
| `objects.json` | Records harvested by `scripts/harvest.py` (AIC, Met, Cleveland, V&A, Wellcome, Harvard) |
| `smithsonian_objects.json`, `bm_objects.json`, `ashmolean_objects.json`, `rubin_objects.json`, `aam_objects.json`, `lacma_objects.json`, `joconde_objects.json`, `mia_objects.json`, `rijksmuseum_objects.json`, `wikidata_objects.json`, `manual_objects.json` | Normalised per-source object files merged by `build_data.py` |
| `curated.json` | Archival collections, institutional profiles, and sourced repatriation entries |
| `settings.json` | Per-institution `live_images` switches and documented permission basis |
| `harvest_log.json` | Harvest date and Met object IDs that returned `404` |
| `thumbs.json` | Map of record ID to self-hosted thumbnail path (`images/thumbs/...`) |
| `catalogue_summary.json` | Generated counts by collection, country, period, category, and repatriation status |
| `provenance_report.json` | Generated cross-reference audit between museum records, collectors/donors, and claims |
| `raw/` | Unmodified API responses and exports kept for verification (excluded from GitHub Pages deployment) |

---

## Sources harvested & imported

| Institution | Endpoint / Source | Selection rule |
|---|---|---|
| Art Institute of Chicago | `api.artic.edu/api/v1/artworks/search` | `place_of_origin` matches Nepal, Kathmandu, Patan, Bhaktapur or Lalitpur |
| Metropolitan Museum of Art | `collectionapi.metmuseum.org/public/collection/v1` | `geoLocation=Nepal` |
| Cleveland Museum of Art | `openaccess-api.clevelandart.org/api/artworks/` | `culture=Nepal`, kept only if culture names Nepal |
| Victoria and Albert Museum | `api.vam.ac.uk/v2` | `q_place_name=Nepal` |
| Wellcome Collection | `api.wellcomecollection.org/catalogue/v2/works` | keyword `Nepal`; weak matches flagged |
| Harvard Art Museums | `api.harvardartmuseums.org/object` | `place=2035424` (Nepal) or `culture=37528164` (Nepalese), merged |
| Smithsonian Institution | Public AWS S3 bucket `smithsonian-open-access` | Nepal term in place, culture, geoLocation or title (strong); elsewhere (weak) |
| British Museum | Collection online CSV export (`scripts/import_bm.py`) | Keyword `nepal` (3,678 records); strong if place, findspot, ethnic group, culture or ruler names Nepal |
| Los Angeles County Museum of Art | `collections.lacma.org/api/search` | Searches for Nepal & Kathmandu Valley terms; strong if place made is Nepal or Newar |
| Rubin Museum of Himalayan Art | `rubinmuseum.org/wp-json/wp/v2/collection?region=49` | Objects in 'Nepalese Regions'; strong if origin names Nepal |
| Asian Art Museum, San Francisco | Saved eMuseum search HTML (`scripts/import_aam.py`) | Place of Origin = Nepal, Department = Himalayan Art |
| Ashmolean Museum, Oxford | Collections Online CSV + item JSON (`scripts/import_ashmolean.py`, `enrich_ashmolean.py`) | Place or period names Nepal/Licchavi/Malla (strong) |
| French museums (Joconde) | `pop.culture.gouv.fr` / `data.gouv.fr` (`scripts/import_joconde.py`) | Nepal in school or place fields across 8 French museums |
| Minneapolis Institute of Art | `search.artsmia.org` (`scripts/harvest_mia.py`) | Open search API for Nepal, Kathmandu Valley cities & Newar culture |
| Rijksmuseum | `data.rijksmuseum.nl/search/collection` (`scripts/harvest_rijksmuseum.py`) | Linked Art Search API records associated with Nepal |
| Wikidata (other collections) | `query.wikidata.org/sparql` (`scripts/harvest_wikidata.py`) | Origin/creation/discovery in Nepal or Newar/Licchavi culture, excluding directly harvested museums |

### British Museum records

Exported from the British Museum's Collection Online search (`keyword=nepal`) with the Museum's permission for text and data mining (`scripts/import_bm.py`; browser fallback in `scripts/bm_export_console.js`). Kept in `data/bm_objects.json` and marked `CC BY-NC-SA 4.0 — © The Trustees of the British Museum` on every record so they remain clearly distinguished from CC0 metadata elsewhere.

### Ashmolean Museum, Oxford

Imported from an Ashmolean Collections Online CSV export (`scripts/import_ashmolean.py`, which repairs `"undefined"` row delimiters in the museum's export) and enriched via `scripts/enrich_ashmolean.py` with credit lines, acquisition dates, and verified IIIF image sizes.

### Asian Art Museum, San Francisco

Because `searchcollection.asianart.org` sits behind an AWS WAF browser challenge and requests a 30-second crawl delay, the search (`Place of Origin = Nepal`, `Department = Himalayan Art`) is saved from a normal browser as HTML and parsed offline with `scripts/import_aam.py`. Images are not reproduced.

### French museums (Joconde) & Musée Guimet

French museum records are drawn from **Joconde** (Licence Ouverte 2.0, Ministère de la Culture) via `scripts/filter_joconde.py` and `scripts/import_joconde.py`, with POP image metadata checked via `scripts/fetch_joconde_images.py` (records marked `DIFFU=non` are never displayed). Because Joconde currently includes only one Nepalese attribution for the Musée Guimet (`MA 6148`), three Nepalese highlights from Guimet's website (`data/manual_objects.json`) and three Wikidata/Commons records are also included.

---

## Live images (one switch per institution)

Some images are shown directly from the holding institution's own server and are **never copied** into this repository. Each non-CC0 live source is controlled by an explicit switch in [`data/settings.json`](data/settings.json) under `live_images`, with the basis for display recorded alongside it:

| Key | Institution | Default | Basis recorded in `data/settings.json` |
|---|---|---|---|
| `ashmolean` | Ashmolean Museum, Oxford | `true` | Written permission confirmed (Ashmolean Picture Library, 21 Sep 2026) |
| `rubin` | Rubin Museum of Himalayan Art | `true` | Website terms permit limited non-commercial educational use with citation |
| `joconde` | French museums (POP / Joconde) | `true` | Permission confirmed with Joconde rights holders (21 Sep 2026); `DIFFU=non` excluded |
| `guimet` | Musée Guimet / RMN-Grand Palais | `true` | Permission confirmed with Guimet / RMN-Grand Palais (21 Sep 2026) |

Set `"on": false` in `data/settings.json` and rerun `python3 scripts/build_data.py` to disable live images for any source immediately.

## Self-hosted open-licence thumbnails

- `images/thumbs/<source>/` holds small (max 480 px) copies of **openly licensed images only**: Met Open Access, Cleveland, Smithsonian Open Access (all CC0), Wellcome images marked Public Domain Mark / CC0 / CC BY 4.0, and LACMA public-domain works.
- Thumbnails are split into one folder per source (`met/`, `cma/`, `wc/`, `si/`, `lacma/`) because GitHub's web interface displays at most 1,000 files per directory; sources exceeding 900 thumbnails split automatically into 16 MD5-prefix subfolders (`scripts/thumbpaths.py`).
- Art Institute of Chicago's IIIF server returns `403` with `Cross-Origin-Resource-Policy: same-origin`, so Chicago cards display the API's tiny `lqip` colour preview and link to the museum record.

---

## Reuse and caveats

- Reuse terms belong to each institution and can differ per record; every record carries a `dataLicence` note. Check V&A, Harvard, and British Museum (`CC BY-NC-SA 4.0`) terms before republishing.
- Inclusion in this catalogue says nothing about an object's legal status. Published provenance is reproduced as given; its absence is not evidence either way.
- Repatriation entries summarise published reporting and can go out of date. Follow the linked primary sources.
- Never commit API keys (`HARVARD_API_KEY`, `GEMINI_API_KEY`). `.gitignore` excludes `.env` files automatically.

## Adding a repatriation link to an object

Edit `CLAIM_LINKS` in `scripts/build_data.py`, then run `python3 scripts/build_data.py` and `python3 scripts/validate_data.py`. Only add a link when a published source identifies that exact object.
