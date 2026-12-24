# Nepalese heritage in collections abroad | Nepal Heritage Catalogue

### विदेशमा रहेका नेपाली सम्पदा

**Live site: <https://prazg.github.io/Nepal_Heritage_Catalogue/>**

A static, searchable catalogue of more than **8,200 Nepalese objects, manuscripts, photographs and archival records** held outside Nepal, built from museums' open data and permitted exports, with archival finding aids entered by hand and a sourced repatriation tracker. Exact counts are in [`data/catalogue_summary.json`](data/catalogue_summary.json).

The site has no server, no tracking and no runtime dependencies. Fonts, data and copies of openly licensed pictures are served with the page, and it also opens from disk (`index.html`) without a connection. Pictures that may only be shown from a museum's own server need a connection.

Sister sites: [Nepal Living Heritage](https://prazg.github.io/Nepal_Living_Heritage/), on the places these objects come from, and [Nepal Open Observatory](https://prazg.github.io/Nepal_Open_Observatory/).

---

## What it does

- **Search in several languages.** English, Nepali (`पाटन`, `तारा`, `थाङ्का`), Sanskrit with or without diacritics, and older place names (`Patan`, `Lalitpur`, `Yala`). Short words match whole words, so `rai` does not find "portrait". The rules are in [`assets/search.js`](assets/search.js), the names in `SYNONYM_GROUPS` in [`scripts/common.py`](scripts/common.py).
- **Dates.** Free-text dates become periods, including BCE, French `siècle`, Nepal Sambat (+880), Vikram Samvat (−57) and Saka (+78). A range is filed under its first century.
- **Categories.** More than 500 museum terms map to 16 classes. The museum's own term decides, and stays on the record.
- **Repatriation.** Returns, claims, thefts and halted sales, each with its sources and, for returns, where the object is now. A second list shows records that have left a museum's own data.
- **Insights and exports.** Counts by collection, period, category and collector; any filtered view downloads as CSV or JSON.
- **Permanent links.** Each record has an address (`#object=<id>`), a citation to copy and related objects in other museums.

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
python3 scripts/harvest_wikidata.py      # Wikidata SPARQL (museums not read directly)
python3 scripts/harvest_rubin.py         # Rubin Museum via WordPress API + object pages (~3 min)
python3 scripts/harvest_lacma.py         # LACMA via collections.lacma.org (~1 min)
python3 scripts/harvest_smithsonian.py   # Streams about 3 GB of the Smithsonian Open Access bucket (~15–40 min)
python3 scripts/refresh_summary.py       # What came, what went, and which museum did not answer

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

To refresh one source only: `python3 scripts/harvest.py met` (or `aic`, `cleveland`, `vam`, `wellcome`, `harvard`).

### When a museum does not answer

APIs change without notice. The Met retired its old search address on 1 October 2026, and the refresh of 1 December then dropped all 227 Met records and failed. Since then every harvester goes through [`scripts/harvest_store.py`](scripts/harvest_store.py):

- a source that fails, stops early or returns fewer than 90% of its last records keeps its last good copy;
- `data/harvest_log.json` records when each source was last checked and last updated, and any problem;
- every record that appears or disappears is logged. A disappearance can mean a return, a sale, a merged record or a moved page. Once looked into, add it to `withdrawn` in `data/curated.json` with a reason and a link.

`validate_data.py` also has a minimum count for each museum.

### Automatic refresh

`.github/workflows/refresh-data.yml` runs on the 1st of each month for all sources, and every Monday for the V&A and Harvard. It opens a pull request; nothing is published until you merge it. GitHub must be allowed to open pull requests: *Settings → Actions → General → Allow GitHub Actions to create and approve pull requests*. Harvard also needs a `HARVARD_API_KEY` secret.

### Terms that limit storage

| Source | Term | What it means here |
|---|---|---|
| Harvard Art Museums | API content may not be stored for more than two weeks without written permission | The copy here dates from 16 September 2026. Refresh it with a key at least every two weeks, ask for permission, or remove it |
| Victoria and Albert Museum | API content may not be stored for more than four weeks | Merge the weekly refresh |

Both were read on 24 December 2026.

---

## What is in `data/`

| File | Contents |
|---|---|
| `data.js` | Generated static bundle loaded by `index.html` — **do not edit by hand** |
| `all_objects.json`, `objects.csv` | All records, in one format |
| `objects.json` | Records harvested by `scripts/harvest.py` (AIC, Met, Cleveland, V&A, Wellcome, Harvard) |
| `smithsonian_objects.json`, `bm_objects.json`, `ashmolean_objects.json`, `rubin_objects.json`, `aam_objects.json`, `lacma_objects.json`, `joconde_objects.json`, `mia_objects.json`, `rijksmuseum_objects.json`, `wikidata_objects.json`, `manual_objects.json` | Normalised per-source object files merged by `build_data.py` |
| `curated.json` | Entered by hand: archival collections, institution profiles, repatriation entries, records withdrawn by museums |
| `settings.json` | Per-institution `live_images` switches and documented permission basis |
| `harvest_log.json` | When each source was last read, any problem, and every record that came or went |
| `thumbs.json` | Map of record ID to self-hosted thumbnail path (`images/thumbs/...`) |
| `catalogue_summary.json` | Generated counts by collection, country, period, category, and repatriation status |
| `provenance_report.json` | Generated cross-reference audit between museum records, collectors/donors, and claims |
| `raw/` | Unmodified API responses and exports kept for verification (excluded from GitHub Pages deployment) |

---

## Sources harvested & imported

| Institution | Endpoint / Source | Selection rule |
|---|---|---|
| Art Institute of Chicago | `api.artic.edu/api/v1/artworks/search` | `place_of_origin` matches Nepal, Kathmandu, Patan, Bhaktapur or Lalitpur |
| Metropolitan Museum of Art | `collectionapi.metmuseum.org/public/collection` (`v1.1/search`, `v1/objects`) | `geoLocation=Nepal` |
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
| Rijksmuseum | `data.rijksmuseum.nl/search/collection` (`scripts/harvest_rijksmuseum.py`) | Titles and descriptions naming Nepal, Kathmandu or the Malla dynasty, in Dutch or English |
| Wikidata (other collections) | `query.wikidata.org/sparql` (`scripts/harvest_wikidata.py`) | Origin, creation or discovery in Nepal, or Newar or Licchavi culture, in museums not read directly |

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

Some images are shown from the holding institution's own server and are **never copied** into this repository. Every source whose images are not openly licensed has a switch in [`data/settings.json`](data/settings.json) under `live_images`, with the basis written beside it:

| Key | Institution | On | Basis |
|---|---|---|---|
| `ashmolean` | Ashmolean Museum, Oxford | yes | Written permission (Ashmolean Picture Library, 21 Sep 2026) |
| `rubin` | Rubin Museum of Himalayan Art | yes | Website terms allow limited non-commercial educational use with citation |
| `joconde` | French museums (POP / Joconde) | yes | Permission from the rights holders (21 Sep 2026); `DIFFU=non` excluded |
| `guimet` | Musée Guimet / RMN-Grand Palais | yes | Permission (21 Sep 2026) |
| `bm` | British Museum | yes | CC BY-NC-SA 4.0, and the Museum's permission |
| `vam` | Victoria and Albert Museum | yes | Terms allow non-commercial use of V&A-owned content, with credit, from the API's image address |
| `harvard` | Harvard Art Museums | yes | API terms allow non-commercial display from Harvard's address where `imagepermissionlevel` is 0 |
| `lacma_rights_reserved` | LACMA, 22 images | **no** | Marked rights reserved; no permission recorded |
| `wellcome_in_copyright` | Wellcome Collection, 3 images | **no** | Marked in copyright; no permission recorded |

Set `"on": false` in `data/settings.json` and rerun `python3 scripts/build_data.py` to disable live images for any source immediately.

## Self-hosted open-licence thumbnails

- `images/thumbs/<source>/` holds small (max 480 px) copies of **openly licensed images only**: Met Open Access, Cleveland, Smithsonian Open Access (all CC0), Wellcome images marked Public Domain Mark / CC0 / CC BY 4.0, and the public-domain works of LACMA, the Minneapolis Institute of Art and the Rijksmuseum.
- Thumbnails are split into one folder per source (`met/`, `cma/`, `wc/`, `si/`, `lacma/`, `mia/`, `rijks/`) because GitHub's web interface displays at most 1,000 files per directory; sources exceeding 900 thumbnails split automatically into 16 MD5-prefix subfolders (`scripts/thumbpaths.py`).
- Art Institute of Chicago's IIIF server returns `403` with `Cross-Origin-Resource-Policy: same-origin`, so Chicago cards display the API's tiny `lqip` colour preview and link to the museum record.

---

## Reuse and caveats

- Reuse terms belong to each institution and can differ per record; every record carries a `dataLicence` note. Check V&A, Harvard, and British Museum (`CC BY-NC-SA 4.0`) terms before republishing.
- Inclusion in this catalogue says nothing about an object's legal status. Published provenance is reproduced as given; its absence is not evidence either way.
- Repatriation entries summarise published reporting and can go out of date. Follow the linked primary sources.
- Never commit API keys (`HARVARD_API_KEY`, `GEMINI_API_KEY`). `.gitignore` excludes `.env` files automatically.

## Adding a repatriation link to an object

Two labels are used. "Return requested" (id also in `CLAIMED`) needs a source that reports a request for that object. "Listed as stolen" is for objects that the Nepal Heritage Recovery Campaign lists as Found Heritage, which means matched to a record of theft, not claimed.

Edit `CLAIM_LINKS` in `scripts/build_data.py`, then run `python3 scripts/build_data.py` and `python3 scripts/validate_data.py`. Only add a link when a published source identifies that exact object.
