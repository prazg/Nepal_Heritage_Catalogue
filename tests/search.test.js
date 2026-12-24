/* Search rules. Run: node tests/search.test.js */
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const S = require("../assets/search.js");

const bundle = fs.readFileSync(path.join(__dirname, "../data/data.js"), "utf8");
const D = JSON.parse(bundle.slice("window.NEPAL_DATA = ".length).trim().replace(/;$/, ""));
const search = S.create(D.synonyms);
const find = (text, query, smart = true) => S.matches(S.haystack(text), search.parse(query, smart));

// short words are whole words
assert.equal(find("Portrait of a painter in the rain", "rai"), false);
assert.equal(find("Woman's necklace, Rai people", "rai"), true);
assert.equal(find("A carpet from the Tarai", "tara"), false);
assert.equal(find("Four Taras in a temple", "tara"), true);
// longer ones match while you type, but only from the start of a word
assert.equal(find("Kathmandu Valley", "kathm"), true);
assert.equal(find("Dakathmand", "kathm"), false);

// one thing, many names
for (const [text, query] of [
  ["Patan, Nepal", "पाटन"], ["Lalitpur", "yala"], ["Paubha of Vishnu", "थाङ्का"], ["Avalokiteśvara", "avalokiteshvara"],
  ["Avalokitesvara, gilt bronze", "Avalokiteśvara"], ["Viṣṇu on Garuda", "vishnu"], ["Bhadgaon", "bhaktapur"],
  ["Uma-Mahesvara stele", "uma maheshvara"], ["Kukri knife", "khukuri"], ["Coins of Pratap Malla", "सिक्का"],
]) assert.equal(find(text, query), true, `${query} should find ${text}`);
assert.equal(find("Patan, Nepal", "yala", false), false, "exact search uses no synonyms");

// related is not the same
for (const [text, query] of [
  ["Vasudhara, goddess of abundance", "tara"], ["Garuda, kneeling", "vishnu"], ["Kumari, the living goddess", "durga"],
  ["Tibetan butter lamp", "sukunda"], ["Coin: tanka of Bengal", "thangka"], ["Hevajra", "chakrasamvara"],
  ["Shah dynasty coin", "gorkha"], ["Prajnaparamita manuscript", "pancharaksha"],
]) assert.equal(find(text, query), false, `${query} should not find ${text}`);

// numbers stay in one piece
assert.equal(find("1970,0720.1", "1970,0720.1"), true);
assert.equal(find("1970,0720.1", "1970,0720.2"), false);
assert.equal(find("M.82.165.6", "M.82.165.6"), true);
// every word must match
assert.equal(find("Coin of Pratap Malla, silver", "malla gold"), false);
assert.equal(search.parse("   ", true).groups.length, 0);

// on the real records
const count = (query) => {
  const q = search.parse(query, true);
  return D.objects.filter((o) => S.matches(S.haystack(o.title, o.type, o.place, o.medium, o.credit, o.provenance, o.description), q)).length;
};
const thangkas = count("thangka");
assert.ok(thangkas > 15 && thangkas < 120, `thangka finds ${thangkas}: it once found every painting (634)`);
assert.ok(count("rai") < 100, "rai once found every portrait (751)");
assert.ok(count("काठमाडौं") > 1000);
console.log("search: all checks passed");
