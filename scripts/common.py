#!/usr/bin/env python3
"""
Shared utilities for the Nepal Heritage Catalogue pipeline:
  - Cross-platform UTF-8 JSON I/O
  - Historical & calendar-aware period bucketing (BCE, CE, Nepal Sambat, Vikram Samvat, Saka, French siècle)
  - Harmonised object category taxonomy (maps 500+ raw museum types + untyped records into 16 clean categories)
  - Canonical URL repair & licence text consistency
  - Devanagari / IAST / transliteration & heritage synonym lexicon for static client-side smart search
"""
from __future__ import annotations

import json
import pathlib
import re
import unicodedata
from typing import Any, Optional, Tuple

ROOT = pathlib.Path(__file__).resolve().parent.parent


def read_json(path: pathlib.Path | str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: pathlib.Path | str, data: Any, *, indent: Optional[int] = 1, sort_keys: bool = False) -> None:
    p = pathlib.Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=indent, ensure_ascii=False, sort_keys=sort_keys)
        f.write("\n")


def write_raw(path: pathlib.Path | str, data: Any) -> None:
    """Keep an API answer as it came: one record a line, so that files stay small and changes readable."""
    dump = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    text = "[\n" + ",\n".join(map(dump, data)) + "\n]\n" if isinstance(data, list) else dump(data) + "\n"
    pathlib.Path(path).write_text(text, encoding="utf-8", newline="\n")


# Does this text name Nepal, one of its Valley cities, or a people or dynasty of Nepal?
# Whole words only: "malla" must not match "Mallarmé", nor "patan" match "Patanjali".
NEPAL_RE = re.compile(
    r"\b(nepal\w*|nipal|kathmandu|katmandu|katmandou|patan|bhaktapur|bhadgaon|lalitpur|"
    r"gurkha\w*|gorkha\w*|newar(?!k)\w*|sherpas?|licchavis?|mallas?)\b", re.I)


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


_ROMAN_MAP = {
    "i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7,
    "viii": 8, "ix": 9, "x": 10, "xi": 11, "xii": 12, "xiii": 13, "xiv": 14,
    "xv": 15, "xvi": 16, "xvii": 17, "xviii": 18, "xix": 19, "xx": 20, "xxi": 21,
}

_BCE_CENTURY_RE = re.compile(
    r"\b(\d{1,2})\s*(?:st|nd|rd|th)?\s*(?:century|centuries|cent\.?|cenutry|c\.?)\s*(?:bce|bc|b\.c\.e\.|b\.c\.|av\.\s*j\.-c\.)",
    re.I,
)
_BCE_YEAR_RE = re.compile(
    r"(?<!\d)(\d{2,4})\s*(?:[-–—/]\s*\d{2,4}\s*)?(?:bce|bc|b\.c\.e\.|b\.c\.|av\.\s*j\.-c\.)\b",
    re.I,
)
_EN_CENTURY_RE = re.compile(
    r"(?<!\d)(\d{1,2})\s*(?:st|nd|rd|th)\s*(?:[-–—/]\s*\d{1,2}\s*(?:st|nd|rd|th)\s*)?(?:century|centuries|cent\.?|cenutry|c\b|c\.)",
    re.I,
)
_FR_CENTURY_RE = re.compile(
    r"(?<!\d)(\d{1,2})\s*(?:er|e|ème|eme)\s*si[èe]cle",
    re.I,
)
_FR_ROMAN_CENTURY_RE = re.compile(
    r"\b(xxi|xx|xix|xviii|xvii|xvi|xv|xiv|xiii|xii|xi|ix|viii|vii|vi|iv|iii|ii|x|v|i)\s*(?:er|e|ème|eme)?\s*si[èe]cle",
    re.I,
)
# Slash/ISO date like 17/09/2009 or 2009-09-17
_FULL_DATE_RE = re.compile(r"\b(?:(\d{4})-\d{2}-\d{2}|\d{1,2}/\d{1,2}/(\d{4}))\b")

# Calendar eras used on Nepalese manuscripts, coins & inscriptions:
#   - Nepal Sambat / Newar(i) Samvat (epoch +880 CE)
#   - Vikram(a) Samvat / Bikram Sambat (epoch -57 CE)
#   - Saka Samvat (epoch +78 CE)
_NEPAL_SAMBAT_RE = re.compile(
    r"(?:"
    r"(?:nepal|newar[i]?|nevari)\s*sam[vb]at\s*(\d{2,4})"
    r"|(\d{2,4})\s*\(?\s*(?:of\s+the\s+)?(?:nepal|newar[i]?|nevari)\s*sam[vb]at"
    r"|\bn\.?\s*s\.?\s*(\d{3,4})\b"
    r")",
    re.I,
)
_VIKRAM_SAMVAT_RE = re.compile(
    r"(?:"
    r"(?:vikrama?|bikram)\s*sam[vb]at\s*(\d{3,4})"
    r"|(\d{3,4})\s*\(?\s*(?:vikrama?|bikram)\s*sam[vb]at"
    r"|\b[vb]\.\s*s\.\s*(\d{4})\b"
    r")",
    re.I,
)
_SAKA_SAMVAT_RE = re.compile(
    r"(?:[śs]aka\s*(?:sam[vb]at|era)?\s*(\d{2,4})|(\d{2,4})\s*\(?\s*[śs]aka\b)",
    re.I,
)

# Gregorian / CE years (supports attached AD/CE like "1621AD", "700s", "c. 1450")
_CE_YEAR_RE = re.compile(
    r"(?<!\d)(\d{3,4})(?:s|\s*(?:ad|ce|a\.d\.|c\.e\.))?(?![\d])",
    re.I,
)
# Early 1st-century CE two-digit dates when explicitly qualified, e.g. "30-75 (circa)" or "50 CE"
_EARLY_CE_RE = re.compile(
    r"(?<!\d)(\d{2})\s*(?:[-–—]\s*(\d{2,3}))?\s*(?:\(circa\)|ad\b|ce\b|a\.d\.|c\.e\.)",
    re.I,
)


def _year_to_century(year: int) -> str:
    if year <= 0:
        return "Pre-1st c. (BCE)"
    c = year // 100 + 1
    if c > 21:
        return "Undated"
    return f"{ordinal(c)} c."


def _century_midpoint(c: int, text_lower: str) -> int:
    base = (c - 1) * 100
    if "early" in text_lower or "1er quart" in text_lower or "1st quarter" in text_lower:
        return base + 18
    if "late" in text_lower or "4e quart" in text_lower or "4th quarter" in text_lower or "fin " in text_lower:
        return base + 82
    if "1re moitié" in text_lower or "first half" in text_lower:
        return base + 25
    if "2e moitié" in text_lower or "second half" in text_lower:
        return base + 75
    return base + 50


def parse_period(date_text: Any) -> Tuple[str, Optional[int]]:
    """
    Parse free-text museum date into (century_bucket, sort_year).
    Returns e.g. ('12th c.', 1145), ('Pre-1st c. (BCE)', -1500), or ('Undated', None).
    """
    if not date_text:
        return "Undated", None
    raw = str(date_text).strip()
    if not raw:
        return "Undated", None
    t = raw.lower()
    if t in ("undated", "unknown", "not dated", "n.d.", "s.d.", "—", "-"):
        return "Undated", None

    # 1. Explicit BCE / BC dates (must precede CE regexes so '1500–1000 BCE' or '2000BC' are never read as CE)
    m = _BCE_YEAR_RE.search(t)
    if m:
        yr = int(m.group(1))
        return "Pre-1st c. (BCE)", -yr
    m = _BCE_CENTURY_RE.search(t)
    if m:
        c = int(m.group(1))
        return "Pre-1st c. (BCE)", -(c * 100 - 50)

    # 2. Full ISO or DD/MM/YYYY dates (prevents '17/09/2009' matching day/month)
    m = _FULL_DATE_RE.search(t)
    if m:
        yr = int(m.group(1) or m.group(2))
        if 100 <= yr <= 2099:
            return _year_to_century(yr), yr

    # 3. Explicit century notations (English, French numeric, French Roman)
    cent_num: Optional[int] = None
    for rx in (_EN_CENTURY_RE, _FR_CENTURY_RE):
        m = rx.search(t)
        if m:
            val = int(m.group(1))
            if 1 <= val <= 21:
                cent_num = val
                break
    if cent_num is None:
        m = _FR_ROMAN_CENTURY_RE.search(t)
        if m:
            cent_num = _ROMAN_MAP.get(m.group(1).lower())

    # 4. Strip parenthetical or trailing Samvat clauses to inspect standalone CE years cleanly
    t_no_era = _NEPAL_SAMBAT_RE.sub(" ", t)
    t_no_era = _VIKRAM_SAMVAT_RE.sub(" ", t_no_era)
    t_no_era = _SAKA_SAMVAT_RE.sub(" ", t_no_era)
    t_no_era = re.sub(r"\bsam[vb]at\s*\d{2,4}\b", " ", t_no_era, flags=re.I)

    ce_years = [int(x) for x in _CE_YEAR_RE.findall(t_no_era) if 100 <= int(x) <= 2099]

    if cent_num is not None:
        # If an explicit CE year inside or adjacent to that century is also given, use it for finer sort_year
        sort_y = ce_years[0] if ce_years else _century_midpoint(cent_num, t)
        return f"{ordinal(cent_num)} c.", sort_y

    if ce_years:
        yr = ce_years[0]
        return _year_to_century(yr), yr

    # 5. Indigenous / South Asian calendar eras when no Gregorian year is stated
    m = _NEPAL_SAMBAT_RE.search(t)
    if m:
        ns_year = int(next(g for g in m.groups() if g is not None))
        ce_year = ns_year + 880
        if 880 <= ce_year <= 2099:
            return _year_to_century(ce_year), ce_year

    m = _VIKRAM_SAMVAT_RE.search(t)
    if m:
        vs_year = int(next(g for g in m.groups() if g is not None))
        ce_year = vs_year - 57
        if 1 <= ce_year <= 2099:
            return _year_to_century(ce_year), ce_year

    m = _SAKA_SAMVAT_RE.search(t)
    if m:
        saka_year = int(next(g for g in m.groups() if g is not None))
        ce_year = saka_year + 78
        if 78 <= ce_year <= 2099:
            return _year_to_century(ce_year), ce_year

    # 6. Early 1st-century CE 2-digit dates with explicit qualifier (e.g. "30-75 (circa)")
    m = _EARLY_CE_RE.search(t)
    if m:
        yr = int(m.group(1))
        if 1 <= yr <= 99:
            return "1st c.", yr

    return "Undated", None


def century_bucket(date_text: Any) -> str:
    """Backwards-compatible wrapper returning only the century label."""
    return parse_period(date_text)[0]


# Ordered list of canonical object categories
CATEGORIES = [
    "Coins & currency",
    "Sculpture & figures",
    "Paintings & paubhas",
    "Manuscripts & books",
    "Archival & field records",
    "Photographs & film",
    "Prints, drawings & posters",
    "Ritual & temple objects",
    "Masks, crowns & regalia",
    "Architectural elements",
    "Jewellery & personal ornament",
    "Textiles & costume",
    "Musical instruments & sound",
    "Tools, weapons & archaeological",
    "Vessels, containers & domestic",
    "Other",
]

# Rules tested against lowered raw `type` first; if raw `type` is empty or generic ("Other"),
# fallback rules inspect `title` + `medium`.
_CATEGORY_RULES = [
    ("Coins & currency", re.compile(
        r"\b(coins?|bracteates?|banknotes?|paper money|currency|medals?|tokens?|mohar|suk[ai]|dam|ashrafi|numismat|credit cards?|cash cards?|telephone cards?)\b", re.I)),
    ("Masks, crowns & regalia", re.compile(
        r"\b(masks?|masques?|crowns?|tiaras?|tiares?|diadems?|headdress|head-dress|mukut)\b", re.I)),
    ("Architectural elements", re.compile(
        r"\b(architectur\w*|struts?|tundals?|toranas?|tympan\w*|lintels?|windows?|doors?|doorways?|columns?|pillars?|capitals?|brackets?|roof\b|bricks?|tiles?|pediments?|carved wood panel)\b", re.I)),
    ("Manuscripts & books", re.compile(
        r"\b(manuscripts?|manuscrits?|books?|folios?|book covers?|manuscript covers?|sketchbooks?|palm[- ]leaf|pothi|texts?|albums?|rubbings?|inscriptions?|scrolls? \(manuscript\)|charters?|documents?|letters?|leaf\b|leaves\b|bindings?|periodicals?|monographs?|cards \(information)\b", re.I)),
    ("Archival & field records", re.compile(
        r"\b(archival|archives|collection descriptions?|field notes|papers|correspondence|oral histor\w*|finding aids?|maps?|plans?|notebooks?|diaries|journals?)\b", re.I)),
    ("Photographs & film", re.compile(
        r"\b(photographs?|photography|photos?|digital images?|slides?|negatives?|films?|videos?|motion pictures?|moving images?|transparenc\w*|postcards?|stereographs?|lantern slides?|pictures?)\b", re.I)),
    ("Paintings & paubhas", re.compile(
        r"\b(paintings?|peintures?|schildering\w*|paubhas?|thangkas?|tankas?|scroll paintings?|mandalas?|watercolou?rs?|gouaches?|miniatures?|cloth paintings?|painted scroll|colors on cotton|opaque watercolou?r)\b", re.I)),
    ("Prints, drawings & posters", re.compile(
        r"\b(prints?|estampes?|drawings?|dessins?|posters?|affiches?|etchings?|lithographs?|woodcuts?|woodblocks?|engravings?|sketches|graphics?|illustrations?|chromolithograph)\b", re.I)),
    ("Musical instruments & sound", re.compile(
        r"\b(musical|instruments? de musique|bols? chantants?|singing bowls?|drums?|tambours?|flutes?|horns?|trumpets?|lutes?|luths?|sarangis?|cymbals?|jew's harps?|bells? \(musical\)|gongs?|sound recordings?|audio|phonograph|cassettes?|audiotapes?)\b", re.I)),
    ("Jewellery & personal ornament", re.compile(
        r"\b(jewel\w*|ornaments?|adornments?|necklaces?|neckwear|earrings?|ear-studs?|ear ornaments?|bracelets?|armbands?|bangles?|anklets?|rings?|signet-rings?|brooches?|pendants?|amulet box\w*|gau\b|hairpins?|belts?|buckles?|badges?|beads?|charms?|pectorals?)\b", re.I)),
    ("Textiles & costume", re.compile(
        r"\b(textiles?|cloths?|fabrics?|garments?|costumes?|scarves|scarf|shawls?|hats?|caps?|coats?|jackets?|shirts?|aprons?|skirts?|dresses|shoes?|boots?|sandals?|bags?|pouches?|tumplines?|blankets?|rugs?|carpets?|mats?|embroider\w*|weavings?|looms?|spinning wheels?|spindles?|tapestr\w*|banners?|belts? \(costume\)|sashes|wrappers?|tunics?|vests?|trousers|umbrellas?)\b", re.I)),
    ("Tools, weapons & archaeological", re.compile(
        r"\b(celts?|axes?|adze|chisels?|sickles?|grindstones?|traps?|tools?|implements?|arrows?|arrowheads?|bows?|quivers?|swords?|daggers?|knives|knife|kukris?|khukuris?|shields?|armou?r|weapons?|spears?|firearms?|guns?|powder horns?|archaeolog\w*|shards?|sherds?|lithics?|prehistoric|weights?|scales?|steelyards?|measures?|moulds?|molds?|dies?|seals?|stamps?)\b", re.I)),
    ("Ritual & temple objects", re.compile(
        r"\b(ritual|religious|ceremonial|lamps?|butter lamps?|sukunda|vajras?|dorjes?|kartik\w*|kartrik\w*|ghantas?|bells?|prayer wheels?|altar\w*|shrines?|incense|censers?|reliquar\w*|stupas?|chaityas?|votives?|tsha-tsha|tsatsa|ts'a-ts'a|offerings?|amulets?|talismans?|conch\w*|skull cups?|kapalas?|phurbas?|kilas?|malas?|rosar\w*|libation|ewers? \(ritual\)|linga|shivalinga|yantra)\b", re.I)),
    ("Sculpture & figures", re.compile(
        r"\b(sculptures?|statues?|statuettes?|figures?|figurines?|steles?|stelae|reliefs?|busts?|heads?|plaques?|panels? \(sculpture\)|images? \(sculpture\)|bronzes?|repouss[ée]|terracottas?|carvings?|models?|effig\w*)\b", re.I)),
    ("Vessels, containers & domestic", re.compile(
        r"\b(vessels?|bowls?|cups?|plates?|dishes|jars?|pots?|frying-pans?|slicers?|jugs?|ewers?|pitchers?|bottles?|flasks?|vases?|boxes|box\b|containers?|baskets?|trays?|ladles?|spoons?|brushes?|utensils?|furnishings?|furniture|domestic|pipes?|smoking|hookahs?|locks?|keys?|toys?|dolls?|games?|mirrors?|combs?|pens?|inkwells?)\b", re.I)),
]


# Museum type terms that the broad rules above miss. Checked after them, on the museum's own type only.
# Without these, a purse was filed under Paintings because its medium said "cotton", and a plough under
# Sculpture because it was made of wood.
_TYPE_TERMS = [
    ("Musical instruments & sound", re.compile(
        r"\b(stringed instruments?|wind instruments?|chordophones?|aerophones?|idiophones?|membranophones?|"
        r"percussion beaters?|claquette|vi[eè]le|fl[uû]te traversi[eè]re)\b", re.I)),
    ("Masks, crowns & regalia", re.compile(
        r"\b(helmets?|throne|canop(?:y|ies)|elephant trappings|flags?|fly-whisk|parasols?)\b", re.I)),
    ("Jewellery & personal ornament", re.compile(
        r"\b(armlets?|brooch|ear drops?|nose-studs?|pins?|buttons?|gemstones?)\b", re.I)),
    ("Textiles & costume", re.compile(
        r"\b(purses?|waist-?bands?|accessory-waist|accessor(?:y|ies) \(?worn\)?|saris?|blouses?|slippers?|chador|chaddar|"
        r"petticoats?|underwear|dress|ensembles?|waistcoats?|garters?|wallets?|pouch|headbands?|handkerchiefs?|"
        r"towels?|rain-capes?|rain-guards?|eye-shades?|length of silk|seat-covers?|mattress(?:es)?|sacks?)\b", re.I)),
    ("Tools, weapons & archaeological", re.compile(
        r"\b(sheaths?|purba|dague|katar|khanjar|ramdao|bowcases?|bracers?|slings?|stirrups?|saddles?|harness-fittings?|"
        r"muzzles?|elephant goads?|ploughs?|hoes?|tongs|scissors|bellows|fishing-nets?|carders?|beaters?|spatulas?|"
        r"bobbins?|shed sticks?|spinning-wheels?|gauge rods?|press|pellets?|ropes?|string|sundials?|matrice|moule|"
        r"wash paddles?|cages?|miscellaneous equipment|fragments?|fuel samples?)\b", re.I)),
    ("Ritual & temple objects", re.compile(
        r"\b(prayer-?wheels?|oil feeders?|burners?|candleholders?|candles?|chortens?|mantras?|prayers?|"
        r"grave markers?|cintamani)\b", re.I)),
    ("Prints, drawings & posters", re.compile(
        r"\b(aquatints?|wood ?blocks?|printing-blocks?|calendars?|ephemera|clay impressions?|decorated paper|paper-sheet)\b", re.I)),
    ("Paintings & paubhas", re.compile(r"\b(k[eé]k[eé]mono|volumen)\b", re.I)),
    ("Photographs & film", re.compile(r"\b(photographies?|time based media)\b", re.I)),
    ("Manuscripts & books", re.compile(r"\b(writing boards?|tablets)\b", re.I)),
    ("Architectural elements", re.compile(r"\b(doorknobs?|doorstops?)\b", re.I)),
    ("Sculpture & figures", re.compile(r"\b(st[eè]les?|ivory)\b", re.I)),
    ("Vessels, containers & domestic", re.compile(
        r"\b(teapots?|teacup|dish|basins?|lota|pails?|huqqa|spittoons?|urns?|cases?|[eé]crin|bo[iî]tes?|baratte|"
        r"betel holders?|brush|padlocks?|handles?|cradles?|seats?|cosmetic-stands?|stands?|dice|vegetable cutters?|"
        r"grain grinders?)\b", re.I)),
]

# Museum types that name a material, a shape or a shelf rather than an object: the title says more.
_GENERAL_TYPES = {"metalwork", "woodwork", "decorative arts", "artefact", "headdresses", "tablets", "mantra", "gemstone", "ivory"}

_INFERRED_TYPE = {
    "Sculpture & figures": "Sculpture (inferred)",
    "Paintings & paubhas": "Painting (inferred)",
    "Manuscripts & books": "Manuscript / book (inferred)",
    "Photographs & film": "Photograph (inferred)",
    "Jewellery & personal ornament": "Jewellery (inferred)",
    "Ritual & temple objects": "Ritual object (inferred)",
    "Masks, crowns & regalia": "Mask / crown (inferred)",
    "Architectural elements": "Architectural element (inferred)",
}


def normalize_category(raw_type: str, title: str = "", medium: str = "") -> Tuple[str, str]:
    """
    Return (canonical_category, display_type).
    The museum's own type decides whenever it says anything usable. Only when it is empty or too general
    ("Metalwork", "artefact") do the title, and last the medium, decide.
    """
    rt = (raw_type or "").strip()
    general = rt.lower() in _GENERAL_TYPES
    if rt and not general:
        for cat, rx in _CATEGORY_RULES + _TYPE_TERMS:
            if rx.search(rt):
                return cat, rt

    for text in ((title or "", medium or "") if rt else (f"{title or ''} {medium or ''}",)):
        for cat, rx in _CATEGORY_RULES + (_TYPE_TERMS if general else []):
            if rx.search(text):
                return cat, rt or _INFERRED_TYPE.get(cat, cat)

    # Untyped museum artworks: a work in bronze or stone is most likely sculpture, one in pigment on cotton a painting.
    # A museum that did give a type (a bone, a cane, a fibre sample) is not overruled by its material.
    if not rt or general:
        med_l = (medium or "").lower()
        if any(k in med_l for k in ("bronze", "copper", "brass", "gilt", "stone", "schist", "chlorite", "terracotta", "wood", "ivory")):
            return "Sculpture & figures", rt or "Sculpture (inferred)"
        if any(k in med_l for k in ("cotton", "pigment", "opaque watercolor", "gouache", "distemper")):
            return "Paintings & paubhas", rt or "Painting (inferred)"

    return "Other", rt or "Unspecified"


def repair_url(record_id: str, url: str, source: str = "") -> str:
    """Ensure records with constructible institutional URLs never have an empty URL."""
    u = (url or "").strip()
    if u:
        return u
    # Smithsonian SIRIS / EDAN archival & folklife records without explicit record_link
    if record_id.startswith("si-"):
        si_id = record_id[3:]
        if si_id:
            return f"https://collections.si.edu/search/detail/{si_id}"
    return ""


def harmonize_live_licence(data_licence: str, has_live_image: bool) -> str:
    """Fix contradictory '(images not reproduced)' text when live image display is enabled."""
    lic = (data_licence or "").strip()
    if not has_live_image or not lic:
        return lic
    lic = re.sub(r"\s*\(images?\s+not\s+reproduced\)", " (image shown from institution's server)", lic, flags=re.I)
    lic = re.sub(r",?\s*not\s+reproduced\b", ", shown with permission", lic, flags=re.I)
    return lic


def fold_diacritics(text: str) -> str:
    """Fold IAST Sanskrit, French, and general Latin diacritics to plain ASCII for search indexing."""
    if not text:
        return ""
    # Explicit IAST transliteration expansions before stripping combining marks
    s = text.lower()
    s = (
        s.replace("ś", "sh")
        .replace("ṣ", "sh")
        .replace("ñ", "ny")
        .replace("ṛ", "ri")
        .replace("ṝ", "ri")
        .replace("ḷ", "li")
        .replace("ṁ", "m")
        .replace("ṃ", "m")
        .replace("ḥ", "h")
        .replace("æ", "ae")
        .replace("œ", "oe")
    )
    nfkd = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


# Bidirectional synonym & Devanagari/IAST equivalence groups for client-side smart search.
# Each group links English, Nepali/Newar (Devanagari), IAST/Sanskrit, French, and historic spellings of ONE thing.
# Keep related but different things apart: Tara is not Vasudhara, Garuda is not Vishnu, a butter lamp is not a
# sukunda, and "tanka" is also a coin. The app matches short terms (up to 5 letters) as whole words only.
SYNONYM_GROUPS = [
    # Places & polities
    ["nepal", "nipal", "nepaul", "नेपाल", "नेपाली"],
    ["kathmandu", "katmandu", "katmandou", "kantipur", "yen", "काठमाडौं", "काठमाण्डौ", "कान्तिपुर", "यें"],
    ["patan", "lalitpur", "yala", "पाटन", "ललितपुर", "यल"],
    ["bhaktapur", "bhadgaon", "bhatgaon", "khwopa", "भक्तपुर", "भादगाउँ", "ख्वप"],
    ["kirtipur", "कीर्तिपुर"],
    ["bungamati", "बुंगमती"],
    ["panauti", "पनौती"],
    ["pharpings", "pharping", "फर्पिङ"],
    ["dolakha", "दोलखा"],
    ["dhulikhel", "धुलिखेल"],
    ["mustang", "lo manthang", "मुस्ताङ"],
    ["solukhumbu", "khumbu", "सोलुखुम्बु", "खुम्बु"],
    ["lumbini", "लुम्बिनी"],
    ["svayambhu", "swayambhu", "swayambhunath", "swoyambhunath", "स्वयम्भू", "स्वयम्भूनाथ"],
    ["boudhanath", "baudhanath", "bodhnath", "बौद्धनाथ", "बौद्ध"],
    ["pashupatinath", "pashupati", "pasupati", "पशुपतिनाथ", "पशुपति"],
    ["changu narayan", "changunarayan", "चाँगुनारायण"],
    # Peoples, dynasties & eras
    ["newar", "newari", "nepal bhasa", "nepalbhasa", "नेवार", "नेवारी", "नेपालभाषा"],
    ["licchavi", "lichhavi", "lichchhavi", "लिच्छवि"],
    ["malla", "मल्ल"],
    ["shah", "शाह"],
    ["gorkha", "gurkha", "ghurka", "goorkha", "गोर्खा"],
    ["tamang", "तामाङ"],
    ["sherpa", "शेर्पा"],
    ["gurung", "गुरुङ"],
    ["tharu", "थारू", "थारु"],
    ["magar", "मगर"],
    ["limbu", "लिम्बू"],
    ["rai", "राई"],
    ["kirat", "kirati", "kiranti", "किरात"],
    # Deities & iconography
    ["avalokiteshvara", "avalokitesvara", "lokeshvara", "lokesvara", "lokeswor", "padmapani", "karunamaya", "machhindranath", "matsyendranath", "अवलोकितेश्वर", "लोकेश्वर", "पद्मपाणि", "करुणामय", "मच्छिन्द्रनाथ", "बुंगद्यः"],
    ["tara", "sitatara", "syamatara", "shyamatara", "तारा", "हरित तारा", "श्वेत तारा"],
    ["vasudhara", "वसुधारा"],
    ["buddha", "बुद्ध"],
    ["shakyamuni", "sakyamuni", "gautama", "शाक्यमुनि"],
    ["maitreya", "मैत्रेय"],
    ["manjushri", "manjusri", "मञ्जुश्री"],
    ["vajrapani", "वज्रपाणि"],
    ["vajrasattva", "वज्रसत्त्व"],
    ["vajrayogini", "वज्रयोगिनी", "बज्रयोगिनी"],
    ["vajravarahi", "वज्रवाराही"],
    ["dakini", "डाकिनी"],
    ["chakrasamvara", "samvara", "चक्रसंवर"],
    ["hevajra", "हेवज्र"],
    ["vishnu", "visnu", "narayana", "sridhara", "shridhara", "विष्णु", "नारायण", "श्रीधर"],
    ["garuda", "गरुड"],
    ["lakshmi-narayana", "lakshmi narayana", "laxmi narayan", "लक्ष्मीनारायण"],
    ["uma-maheshvara", "uma maheshvara", "uma mahesvara", "uma-mahesvara", "shiva parvati", "उमामहेश्वर", "उमा महेश्वर"],
    ["shiva", "siva", "mahadeva", "महेश्वर", "शिव", "महादेव"],
    ["bhairava", "bhairav", "bhairab", "भैरव"],
    ["mahakala", "महाकाल"],
    ["durga", "mahishasuramardini", "mahisasuramardini", "दुर्गा", "महिषासुरमर्दिनी"],
    ["chamunda", "चामुण्डा"],
    ["kumari", "कुमारी"],
    ["ganesha", "ganesh", "ganapati", "vinayaka", "गणेश", "गणपति", "विनायक"],
    ["indra", "इन्द्र"],
    ["surya", "सूर्य"],
    ["kubera", "jambhala", "कुबेर", "जम्भल"],
    ["dipankara", "दिपंकर", "दीपंकर"],
    ["pancharaksha", "pancaraksha", "पञ्चरक्षा"],
    ["prajnaparamita", "प्रज्ञापारमिता"],
    # Object types & materials
    ["paubha", "thangka", "thanka", "पौभा", "थाङ्का"],
    ["torana", "tympanum", "तोरण"],
    ["tundal", "tunal", "strut", "टुँडाल"],
    ["salabhanjika", "shalabhanjika", "शालभञ्जिका"],
    ["chaitya", "stupa", "चैत्य", "स्तूप"],
    ["singing bowl", "bol chantant"],
    ["kukri", "khukuri", "khukri", "खुकुरी"],
    ["sukunda", "सुकुन्दा"],
    ["coin", "सिक्का"],
    ["manuscript", "पाण्डुलिपि"],
    ["mask", "मुखौटा", "मुकुण्डो"],
    ["photograph", "तस्बिर", "फोटो"],
    ["sculpture", "statue", "figure", "मूर्ति"],
    ["vajra", "dorje", "वज्र"],
    ["ghanta", "ritual bell", "घण्टा"],
    ["mukut", "priest crown", "vajracharya crown", "tiare", "मुकुट"],
    ["palm leaf", "palm-leaf", "tadpatra", "pothi", "ताडपत्र"],
]


# Curated list of recurring named collectors, donors, scholars & provenance entities in Nepalese museum data
NAMED_PROVENANCE_ACTORS = [
    ("Mary Shepherd Slusser", re.compile(r"\bslusser\b", re.I)),
    ("Marilynn & James Alsdorf", re.compile(r"\balsdorf\b", re.I)),
    ("Nasli & Alice Heeramaneck", re.compile(r"\bheeramaneck\b", re.I)),
    ("Philip Hofer", re.compile(r"\bphilip hofer\b", re.I)),
    ("Robert S. Coles", re.compile(r"\brobert s\.?\s*coles\b", re.I)),
    ("Brian Houghton Hodgson", re.compile(r"\bhodgson\b", re.I)),
    ("Daniel Wright", re.compile(r"\bdaniel wright\b|\bd\.\s*wright\b", re.I)),
    ("John T. Hitchcock", re.compile(r"\bhitchcock\b", re.I)),
    ("Evelyn Kossak", re.compile(r"\bkossak\b", re.I)),
    ("Samuel Eilenberg", re.compile(r"\beilenberg\b", re.I)),
    ("Zimmerman Family", re.compile(r"\bzimmerman\b", re.I)),
    ("John D. Rockefeller 3rd", re.compile(r"\brockefeller\b", re.I)),
    ("Avery Brundage", re.compile(r"\bbrundage\b", re.I)),
    ("Florence & Herbert Irving", re.compile(r"\birving\b", re.I)),
    ("Krishna Riboud", re.compile(r"\briboud\b", re.I)),
    ("Lionel Fournier", re.compile(r"\bfournier\b", re.I)),
    ("Subhash Kapoor", re.compile(r"\bsubhash kapoor\b|\bart of the past\b", re.I)),
    ("Spink & Son", re.compile(r"\bspink\b", re.I)),
    ("Sotheby's", re.compile(r"\bsotheby", re.I)),
    ("Christie's", re.compile(r"\bchristie", re.I)),
    ("Bonhams", re.compile(r"\bbonhams\b", re.I)),
]


def extract_actors(credit: str = "", provenance: str = "") -> list[str]:
    blob = f"{credit or ''} {provenance or ''}"
    if not blob.strip():
        return []
    return [name for name, rx in NAMED_PROVENANCE_ACTORS if rx.search(blob)]
