/* Search rules for the catalogue: no page code, so that tests/search.test.js can run them in Node. */
(function (root) {
  "use strict";

  /* Lower case without diacritics: Avalokiteśvara, Avalokiteshvara -> avalokiteshvara. Devanagari is kept. */
  function fold(str) {
    if (!str) return "";
    return String(str).toLowerCase()
      .replace(/ś|ṣ/g, "sh")
      .replace(/ñ/g, "ny")
      .replace(/ṛ|ṝ/g, "ri")
      .replace(/ḷ/g, "li")
      .replace(/ṁ|ṃ/g, "m")
      .replace(/ḥ/g, "h")
      .replace(/æ/g, "ae")
      .replace(/œ/g, "oe")
      .normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
  }

  /* Plain words with single spaces. Records and queries both go through this, so that a search can ask for
     whole words or word beginnings: "rai" must not find "portrait". */
  function words(str) {
    return fold(str).replace(/<[^>]+>/g, " ").replace(/[^a-z0-9\u0900-\u097f]+/g, " ").trim();
  }

  function create(synonymGroups) {
    const synonyms = new Map();
    (synonymGroups || []).forEach((group) => {
      const terms = [...new Set(group.map(words).filter(Boolean))];
      terms.forEach((t) => synonyms.set(t, [...new Set([...(synonyms.get(t) || []), ...terms])]));
    });

    /* Terms of up to 3 letters, and known names of up to 5 such as "tara", match whole words (with a plural s).
       Longer ones match the beginning of a word, so that results appear while you type. */
    function alternative(term) {
      const whole = term.length <= 3 || (term.length <= 5 && synonyms.has(term));
      return whole ? [` ${term} `, ` ${term}s `] : [` ${term}`];
    }

    /* Each word of the query becomes a group of alternatives; a record must match one from every group. */
    function parse(query, smart) {
      const text = words(query);
      if (!text) return { groups: [], expandedTerms: [], text: "" };
      // split on spaces first, so that an accession number such as 1970,0720.1 stays in one piece
      const tokens = String(query).trim().split(/\s+/).map(words).filter(Boolean);
      const expanded = new Set();
      const withSynonyms = (term) => {
        const same = (smart && synonyms.get(term)) || [];
        same.forEach((x) => { if (x !== term) expanded.add(x); });
        return [...new Set([term, ...same])].flatMap(alternative);
      };
      // a phrase such as "uma maheshvara" or "singing bowl" is one thing when it is a known name
      const groups = smart && tokens.length > 1 && synonyms.has(text) ? [withSynonyms(text)] : tokens.map(withSynonyms);
      return { groups, expandedTerms: [...expanded], text };
    }

    return { synonyms, parse };
  }

  const has = (hay, alternatives) => alternatives.some((term) => hay.includes(term));
  const matches = (hay, query) => query.groups.every((alternatives) => has(hay, alternatives));
  /* Text to search in: words with a space at each end */
  const haystack = (...parts) => ` ${words(parts.flat().filter(Boolean).join(" "))} `;

  const api = { fold, words, haystack, create, has, matches };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.CatalogueSearch = api;
})(typeof window !== "undefined" ? window : globalThis);
