import contextlib
import io
import pathlib
import shutil
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from common import (  # noqa: E402
    NEPAL_RE,
    extract_actors,
    fold_diacritics,
    harmonize_live_licence,
    normalize_category,
    parse_period,
    repair_url,
)
from harvest_store import settle  # noqa: E402
from validate_data import validate_all  # noqa: E402


class PeriodParsingTests(unittest.TestCase):
    def test_bce_dates_never_bucket_as_ce(self):
        self.assertEqual(parse_period("1500–1000 BCE"), ("Pre-1st c. (BCE)", -1500))
        self.assertEqual(parse_period("2000BC"), ("Pre-1st c. (BCE)", -2000))
        self.assertEqual(parse_period("3rd century BCE"), ("Pre-1st c. (BCE)", -250))

    def test_french_joconde_centuries(self):
        self.assertEqual(parse_period("19e siècle"), ("19th c.", 1850))
        self.assertEqual(parse_period("1er quart 21e siècle"), ("21st c.", 2018))
        self.assertEqual(parse_period("2e moitié 13e siècle ; 14e siècle"), ("13th c.", 1275))
        self.assertEqual(parse_period("XIXe siècle"), ("19th c.", 1850))

    def test_nepal_sambat_and_samvat_eras(self):
        # Standalone Nepal Sambat (799 + 880 = 1679 CE -> 17th c.)
        self.assertEqual(parse_period("799 (Newar samvat)"), ("17th c.", 1679))
        # Gregorian + Nepal Sambat together should prefer the explicit Gregorian year
        self.assertEqual(parse_period("Dated to 1777 (Samvat 897)"), ("18th c.", 1777))
        self.assertEqual(
            parse_period("Sunday, September 14, 1119 (year 239 of the Newar Samvat in the month of Ashvina)"),
            ("12th c.", 1119),
        )
        # Standalone Vikram Samvat (2015 - 57 = 1958 CE -> 20th c.)
        self.assertEqual(parse_period("Vikram Samvat 2015"), ("20th c.", 1958))

    def test_typos_attached_suffixes_and_early_ce(self):
        self.assertEqual(parse_period("18th cenutry"), ("18th c.", 1750))
        self.assertEqual(parse_period("1621AD"), ("17th c.", 1621))
        self.assertEqual(parse_period("30-75 (circa)"), ("1st c.", 30))
        self.assertEqual(parse_period("17/09/2009"), ("21st c.", 2009))
        self.assertEqual(parse_period("1700 - 1725"), ("18th c.", 1700))
        self.assertEqual(parse_period("Undated"), ("Undated", None))


class NormalizationAndUtilityTests(unittest.TestCase):
    def test_category_harmonization(self):
        self.assertEqual(normalize_category("coin")[0], "Coins & currency")
        self.assertEqual(normalize_category("bol chantant")[0], "Musical instruments & sound")
        # Untyped Asian Art Museum items inferred from title & medium
        cat, disp = normalize_category("", "The deity Green Tara", "Gilded bronze and semi precious stones")
        self.assertEqual(cat, "Sculpture & figures")
        self.assertIn("Sculpture", disp)
        cat2, _ = normalize_category("", "The Buddhist deity Naro Dakini", "Colors on cotton")
        self.assertEqual(cat2, "Paintings & paubhas")

    def test_url_repair_and_licence_harmonization(self):
        self.assertEqual(
            repair_url("si-siris_arc_340139", ""),
            "https://collections.si.edu/search/detail/siris_arc_340139",
        )
        lic = harmonize_live_licence(
            "Facts from the museum's website; image © RMN-Grand Palais (MNAAG, Paris), not reproduced",
            has_live_image=True,
        )
        self.assertNotIn("not reproduced", lic)
        self.assertIn("shown with permission", lic)

    def test_diacritic_folding_and_actors(self):
        self.assertEqual(fold_diacritics("Avalokiteśvara"), "avalokiteshvara")
        self.assertEqual(fold_diacritics("Gaṇḍavyūha Prajñāpāramitā"), "gandavyuha prajnyaparamita")
        self.assertEqual(fold_diacritics("Musée Guimet, Népal"), "musee guimet, nepal")
        self.assertIn("Mary Shepherd Slusser", extract_actors("Gift of Dr. Mary Shepherd Slusser", ""))


    def test_museum_type_decides_the_category_before_the_material(self):
        for raw, title, medium, want in [
            ("purse", "Purse", "cotton", "Textiles & costume"),
            ("plough", "Plough", "wood; iron", "Tools, weapons & archaeological"),
            ("Teapot", "Teapot, brass", "Brass", "Vessels, containers & domestic"),
            ("Chordophone-Bowed", "Fiddle", "Wood, hide", "Musical instruments & sound"),
            ("harness-fitting", "Harness-fitting; bell; coin", "leather; brass", "Tools, weapons & archaeological"),
            ("Metalwork", "Processional Mask", "Gilt copper", "Masks, crowns & regalia"),
            ("Metalwork", "Hindu Deity", "Bronze", "Sculpture & figures"),
            ("sample", "Sample", "cotton", "Other"),
        ]:
            self.assertEqual(normalize_category(raw, title, medium)[0], want, raw)

    def test_naming_nepal_needs_a_whole_word(self):
        for text in ("Nepal", "Nepalese", "Patan, Nepal", "Newari", "Malla dynasty", "Sherpas", "Katmandu"):
            self.assertTrue(NEPAL_RE.search(text), text)
        for text in ("Mallarmé", "Patanjali", "Newark, New Jersey", "Marshall"):
            self.assertFalse(NEPAL_RE.search(text), text)


class HarvestStoreTests(unittest.TestCase):
    """A museum's feed failing must never empty its part of the catalogue."""

    def setUp(self):
        self.old = [{"id": f"x-{i}", "source": "X", "title": f"T{i}", "url": "https://x/"} for i in range(100)]
        self.log = {"sources": {}, "changes": []}

    def settle(self, new, problem=""):
        with contextlib.redirect_stdout(io.StringIO()):
            return settle("X", new, self.old, self.log, problem, checked="2026-12-24")

    def test_failure_keeps_the_last_good_copy(self):
        for new, problem in ((None, "HTTP 410"), ([], ""), (self.old[:80], "")):
            self.assertIs(self.settle(new, problem), self.old)
            self.assertEqual(self.log["sources"]["X"]["status"], "kept")
            self.assertTrue(self.log["sources"]["X"]["problem"])
        self.assertEqual(self.log["changes"], [])

    def test_changes_are_logged(self):
        new = self.old[1:] + [{"id": "x-new", "source": "X", "title": "New"}]
        self.assertIs(self.settle(new), new)
        self.assertEqual([(c["change"], c["id"]) for c in self.log["changes"]], [("disappeared", "x-0"), ("appeared", "x-new")])
        self.assertNotIn("problem", self.log["sources"]["X"])

    def test_met_search_reads_every_page(self):
        import harvest
        calls = []

        def fake(url, **kw):
            calls.append(url)
            if "/search" in url:
                offset = int(url.rsplit("offset=", 1)[1])
                return {"total": 3, "objectIDs": [[1, 2], [3]][0 if offset == 0 else 1]}
            oid = int(url.rsplit("/", 1)[1])
            return None if oid == 3 else {"objectID": oid, "title": "T", "culture": "Nepal"}

        real, harvest.get = harvest.get, fake
        try:
            out, _, extra = harvest.met()
        finally:
            harvest.get = real
        self.assertEqual([o["id"] for o in out], ["met-1", "met-2"])
        self.assertEqual(extra, {"met_ids_returned_404": [3]})
        self.assertIn("/v1.1/search", calls[0])


class FullCatalogueValidationTests(unittest.TestCase):
    def test_built_catalogue_passes_all_checks(self):
        errors = validate_all()
        self.assertEqual(errors, [], f"Catalogue validation failed: {errors[:10]}")

    def test_all_python_scripts_compile(self):
        import py_compile
        for py in list((ROOT / "scripts").glob("*.py")) + list((ROOT / "tests").glob("*.py")):
            py_compile.compile(str(py), doraise=True)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_search_rules(self):
        run = subprocess.run(["node", str(ROOT / "tests" / "search.test.js")], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr[-1500:])

    def test_page_asks_no_third_party_for_fonts_or_scripts(self):
        import re
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "assets" / "style.css").read_text(encoding="utf-8")
        loaded = re.findall(r'<(?:script|img|iframe)[^>]+src="([^"]+)"', html) + re.findall(r'<link[^>]+rel="(?:stylesheet|preload|preconnect)"[^>]*href="([^"]+)"', html)
        self.assertEqual([u for u in loaded + re.findall(r"url\(\"?([^)\"]+)", css) if u.startswith(("http", "//"))], [])
        for f in re.findall(r'url\("?(fonts/[^)"]+)', css):
            self.assertTrue((ROOT / "assets" / f).exists(), f)

    def test_frontend_dom_ids_and_institution_counts(self):
        import json
        import re

        html = (ROOT / "index.html").read_text(encoding="utf-8")
        js = (ROOT / "assets" / "app.js").read_text(encoding="utf-8")
        html_ids = set(re.findall(r'id="([^"]+)"', html))
        dynamic_ids = {"d-title", "toggle-exact", "jump-repat", "copy-link", "copy-cite"}
        js_ids = set(re.findall(r'\$\("#([a-zA-Z0-9_-]+)"\)', js)) - dynamic_ids
        self.assertEqual(js_ids - html_ids, set())

        raw = (ROOT / "data" / "data.js").read_text(encoding="utf-8")
        d = json.loads(raw[len("window.NEPAL_DATA = "):].strip().rstrip(";"))
        objs = d["objects"]
        # Exact numbers for live museums would fail on every refresh, so those have floors in validate_data.py.
        self.assertEqual(sum(o["id"].startswith("jc-") for o in objs), 47)
        self.assertGreaterEqual(sum(o["id"].startswith("wd-") for o in objs), 8)
        self.assertGreaterEqual(sum(o["source"] == "Musée Guimet" for o in objs), 7)
        self.assertTrue(any("पाटन" in grp and "patan" in grp and "lalitpur" in grp for grp in d.get("synonyms", [])))


if __name__ == "__main__":
    unittest.main()
