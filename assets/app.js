(function () {
  "use strict";
  const D = window.NEPAL_DATA;
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const PAGE = 60;
  const INITIAL_SOURCES_SHOWN = 12;
  const TABS = ["objects", "insights", "archives", "institutions", "repatriation", "about"];

  if (!D || !window.CatalogueSearch) {
    $("#main").innerHTML = '<p class="empty">The data file did not load. Run <code>python3 scripts/build_data.py</code> to create <code>data/data.js</code>.</p>';
    return;
  }

  // Collapse filter drawer by default on narrow viewports so results appear immediately
  if (window.matchMedia && window.matchMedia("(max-width: 860px)").matches) {
    const dr = $("#filter-drawer");
    if (dr) dr.removeAttribute("open");
  }

  // ---------- search rules (assets/search.js) ----------
  const { words, haystack, has, matches } = window.CatalogueSearch;
  const search = window.CatalogueSearch.create(D.synonyms);

  // ---------- precompute ----------
  const bySource = {};
  D.objects.forEach((o) => (bySource[o.source] = (bySource[o.source] || 0) + 1));
  const SOURCE_ORDER = Object.keys(bySource).sort((a, b) => bySource[b] - bySource[a]);
  const ObjectById = new Map();
  const ObjectByUrl = new Map();

  function centuryNum(c) {
    if (!c || c === "Undated") return 999;
    if (c.startsWith("Pre-1st")) return 0;
    const m = /^(\d+)/.exec(c);
    return m ? +m[1] : 998;
  }

  const vocabCounts = new Map();
  const STOP_WORDS = new Set(["the", "and", "with", "from", "for", "that", "this", "his", "her", "its", "are", "was", "not", "only", "check", "part", "made", "unknown", "untitled", "museum", "collection"]);

  D.objects.forEach((o, i) => {
    o._i = i;
    ObjectById.set(o.id, o);
    if (o.url) ObjectByUrl.set(o.url.replace(/\/$/, ""), o);
    o._title = haystack(o.title, o.title_ne);
    o._what = haystack(o.type, o.place, o.accession, o.tags || []);
    o._hay = o._title + o._what + haystack(o.id, o.date, o.medium, o.credit, o.provenance, o.description, o.source, o.actors || []);

    // Build lightweight vocabulary for typo suggestions & similarity
    const sigWords = words([o.title, o.place, o.category, o.type, o.medium, (o.actors || []).join(" ")].join(" "))
      .split(" ")
      .filter((w) => w.length >= 4 && !STOP_WORDS.has(w) && !/^\d+$/.test(w));
    o._terms = [...new Set(sigWords)];
    o._terms.forEach((w) => vocabCounts.set(w, (vocabCounts.get(w) || 0) + 1));
  });

  search.synonyms.forEach((_, k) => {
    if (k.length >= 4 && !k.includes(" ")) vocabCounts.set(k, (vocabCounts.get(k) || 0) + 5);
  });
  const VOCAB = [...vocabCounts.entries()].filter(([, n]) => n >= 2).map(([w]) => w);

  const hayOf = (obj) => haystack(Object.values(obj).flat());
  D.archives.forEach((a) => (a._hay = hayOf(a)));
  D.repatriation.forEach((r) => (r._hay = hayOf(r)));
  D.institutions.forEach((r) => (r._hay = hayOf(r)));

  const state = {
    q: "",
    sources: new Set(),
    type: "",
    century: "",
    open: false,
    prov: false,
    claim: false,
    weak: false,
    smart: true,
    sort: "rel",
    shown: PAGE,
    status: "All",
    showAllSources: false,
    activeTab: "objects",
  };

  let currentFiltered = [];
  let currentModalObj = null;

  // ---------- query parsing, synonym expansion & typo suggestions ----------
  let activeQuery = search.parse("", true);
  const matchQ = (hay) => matches(hay, activeQuery);

  // Name first, then what and where it is, then everything else.
  function relevance(o) {
    let score = 0;
    for (const alts of activeQuery.groups) score += has(o._title, alts) ? 4 : has(o._what, alts) ? 2 : 0;
    if (o._title.includes(` ${activeQuery.text} `)) score += 2;
    return score + (hasPicture(o) ? 0.5 : 0);
  }

  function editDistance(a, b) {
    if (Math.abs(a.length - b.length) > 2) return 3;
    const dp = Array.from({ length: a.length + 1 }, (_, i) => i);
    for (let j = 1; j <= b.length; j++) {
      let prev = dp[0];
      dp[0] = j;
      let rowMin = dp[0];
      for (let i = 1; i <= a.length; i++) {
        const tmp = dp[i];
        const cost = a[i - 1] === b[j - 1] ? 0 : 1;
        dp[i] = Math.min(dp[i] + 1, dp[i - 1] + 1, prev + cost);
        prev = tmp;
        if (dp[i] < rowMin) rowMin = dp[i];
      }
      if (rowMin > 2) return 3;
    }
    return dp[a.length];
  }

  function suggestCorrections(query) {
    const typed = words(query).split(" ").filter((w) => w.length >= 4);
    if (!typed.length) return [];
    const target = typed[0];
    const scored = [];
    for (const cand of VOCAB) {
      if (cand === target) continue;
      if (cand[0] !== target[0] && cand.slice(0, 2) !== target.slice(0, 2)) continue;
      const d = editDistance(target, cand);
      if (d <= 2) scored.push([d, -(vocabCounts.get(cand) || 0), cand]);
    }
    scored.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    return scored.slice(0, 4).map((x) => x[2]);
  }

  // ---------- header ----------
  const fmt = (n) => Number(n || 0).toLocaleString("en-GB");
  const STRONG_TOTAL = D.objects.filter((o) => o.strength !== "weak").length;
  const WEAK_TOTAL = D.objects.length - STRONG_TOTAL;
  const HOLDERS = new Set(D.objects.filter((o) => o.strength !== "weak").map((o) => o.source)).size;
  $("#stamp").textContent = `${fmt(D.objects.length)} records across ${HOLDERS} collections, gathered from museum open APIs, the Smithsonian Open Access dataset, Joconde, Wikidata and collection exports used with permission. Built ${D.built}; each museum's own date is under Institutions.`;

  // ---------- filter controls ----------
  function renderSourceCheckboxes() {
    const visible = SOURCE_ORDER.filter((s, idx) => state.showAllSources || idx < INITIAL_SOURCES_SHOWN || state.sources.has(s));
    $("#f-source").innerHTML = visible.map((s, i) =>
      `<div class="src"><label><input type="checkbox" value="${esc(s)}" id="src${i}" ${state.sources.has(s) ? "checked" : ""}> <span>${esc(s)}</span></label><span class="n">${fmt(bySource[s])}</span></div>`
    ).join("");
    const toggleBtn = $("#toggle-sources");
    if (SOURCE_ORDER.length > INITIAL_SOURCES_SHOWN) {
      toggleBtn.hidden = false;
      toggleBtn.textContent = state.showAllSources
        ? "Show fewer collections"
        : "Show all collections";
    } else {
      toggleBtn.hidden = true;
    }
  }
  renderSourceCheckboxes();

  const byCat = {};
  D.objects.forEach((o) => {
    const c = o.category || o.type || "Other";
    byCat[c] = (byCat[c] || 0) + 1;
  });
  const catOrder = (D.categories || Object.keys(byCat)).filter((c) => byCat[c]);
  $("#f-type").insertAdjacentHTML("beforeend", catOrder.map((c) =>
    `<option value="${esc(c)}">${esc(c)} (${fmt(byCat[c])})</option>`
  ).join(""));

  const byCent = {};
  D.objects.forEach((o) => (byCent[o.century] = (byCent[o.century] || 0) + 1));
  const cents = Object.keys(byCent).sort((a, b) => centuryNum(a) - centuryNum(b));
  $("#f-century").insertAdjacentHTML("beforeend", cents.map((c) =>
    `<option value="${esc(c)}">${esc(c)} (${fmt(byCent[c])})</option>`
  ).join(""));

  function updateFilterBadge() {
    const n = state.sources.size + (state.type ? 1 : 0) + (state.century ? 1 : 0) +
      (state.open ? 1 : 0) + (state.prov ? 1 : 0) + (state.claim ? 1 : 0) + (state.weak ? 1 : 0);
    const badge = $("#active-filter-badge");
    if (badge) {
      badge.hidden = !n;
      badge.textContent = n ? `(${n} active)` : "";
    }
  }

  // ---------- objects ----------
  function sortYearAsc(a, b) {
    const ya = typeof a.sortYear === "number" ? a.sortYear : (centuryNum(a.century) < 900 ? centuryNum(a.century) * 100 - 50 : 99999);
    const yb = typeof b.sortYear === "number" ? b.sortYear : (centuryNum(b.century) < 900 ? centuryNum(b.century) * 100 - 50 : 99999);
    return ya - yb || a._i - b._i;
  }

  function sortYearDesc(a, b) {
    const ya = typeof a.sortYear === "number" ? a.sortYear : (centuryNum(a.century) < 900 ? centuryNum(a.century) * 100 - 50 : -99999);
    const yb = typeof b.sortYear === "number" ? b.sortYear : (centuryNum(b.century) < 900 ? centuryNum(b.century) * 100 - 50 : -99999);
    return yb - ya || a._i - b._i;
  }

  function filteredObjects() {
    let list = D.objects.filter((o) =>
      (state.weak || o.strength !== "weak") &&
      (!state.sources.size || state.sources.has(o.source)) &&
      (!state.type || (o.category || o.type) === state.type) &&
      (!state.century || o.century === state.century) &&
      (!state.open || (o.openImage && (o.image || o.thumb))) &&
      (!state.prov || o.provenance) &&
      (!state.claim || o.claim) &&
      matchQ(o._hay));
    if (state.sort === "rel") list = activeQuery.groups.length
      ? list.map((o) => [relevance(o), o]).sort((a, b) => b[0] - a[0] || a[1]._mix - b[1]._mix).map((x) => x[1])
      : list.sort((a, b) => a._mix - b._mix);
    if (state.sort === "source") list = list.slice().sort((a, b) => a._i - b._i);
    if (state.sort === "old") list = list.slice().sort(sortYearAsc);
    if (state.sort === "new") list = list.slice().sort(sortYearDesc);
    if (state.sort === "title") list = list.slice().sort((a, b) => a.title.localeCompare(b.title));
    return list;
  }

  // ---------- images ----------
  const BLOCKED_REMOTE = new Set(["Art Institute of Chicago"]);
  function imageSources(o, preferLarge) {
    const remote = o.image && !BLOCKED_REMOTE.has(o.source) ? o.image : "";
    const list = preferLarge ? [remote, o.thumb] : [o.thumb, remote];
    return list.filter(Boolean);
  }
  const hasPicture = (o) => imageSources(o).length > 0;

  // Default order: one illustrated record from each kind of object in each museum, then the next one of each,
  // so the first screen shows the range of the catalogue instead of one museum's list.
  (function mixRecords() {
    const seen = new Map();
    const kinds = new Map();
    const keyed = D.objects.map((o) => {
      const kind = `${o.source}|${o.category}`;
      if (!kinds.has(o.source)) kinds.set(o.source, new Map());
      const ofSource = kinds.get(o.source);
      if (!ofSource.has(o.category)) ofSource.set(o.category, ofSource.size);
      const shown = hasPicture(o) && o.strength !== "weak";
      const nth = seen.get(kind + shown) || 0;
      seen.set(kind + shown, nth + 1);
      const nearby = o.thumb ? 0 : o.openImage ? 1 : 2; // pictures kept here load fastest
      return [shown ? 0 : 1, nth, nearby, ofSource.get(o.category), SOURCE_ORDER.indexOf(o.source), o];
    });
    keyed.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2] || a[3] - b[3] || a[4] - b[4]);
    keyed.forEach((k, i) => (k[5]._mix = i));
  })();

  function placeholder(o) {
    if (o.lqip) {
      return `<span class="lqip" style="background-image:url('${esc(o.lqip)}')" aria-hidden="true"></span>
        <span class="noimg over">Colour preview only. The museum&#39;s image server currently refuses display on other websites — view at source</span>`;
    }
    if (o.image || o.thumb) return `<span class="noimg">Image did not load — view at source</span>`;
    return `<span class="noimg">No picture that can be shown here — view at source</span>`;
  }
  window.__nextImg = function (img) {
    const rest = JSON.parse(img.dataset.rest || "[]");
    if (rest.length) {
      img.dataset.rest = JSON.stringify(rest.slice(1));
      img.src = rest[0];
    } else {
      const o = D.objects[+img.dataset.i];
      if (o) img.insertAdjacentHTML("afterend", placeholder(o));
      img.remove();
    }
  };
  function imgTag(o, preferLarge, cls) {
    const srcs = imageSources(o, preferLarge);
    if (!srcs.length) return placeholder(o);
    return `<img ${cls ? `class="${cls}"` : ""} src="${esc(srcs[0])}" data-rest='${esc(JSON.stringify(srcs.slice(1)))}' data-i="${o._i}"
      alt="${esc(o.alt || o.title)}" loading="lazy" decoding="async" referrerpolicy="no-referrer" onerror="__nextImg(this)">`;
  }

  function card(o) {
    return `<li class="card"><button type="button" data-i="${o._i}" aria-label="${esc(o.title)}, details">
      <div class="thumb">${imgTag(o, false)}</div>
      <h3>${esc(o.title)}</h3>
      <p class="meta">${esc(o.date || "Undated")}<br>${esc(o.source)}</p>
      ${o.claim ? `<span class="flag claim">${o.claimed ? "Return requested" : "Listed as stolen"}</span>` : ""}
    </button></li>`;
  }

  function renderSearchMeta() {
    const meta = $("#search-meta");
    $("#q-clear").hidden = !state.q;
    if (!state.q) {
      meta.innerHTML = "";
      return;
    }
    if (state.smart && activeQuery.expandedTerms.length) {
      const preview = activeQuery.expandedTerms.slice(0, 6).map((t) => `<strong>${esc(t)}</strong>`).join(", ");
      const extra = activeQuery.expandedTerms.length > 6 ? ` +${activeQuery.expandedTerms.length - 6} more` : "";
      meta.innerHTML = `Smart match also includes ${preview}${extra} · <button type="button" id="toggle-exact">Use exact words only</button>`;
    } else if (!state.smart && state.q) {
      meta.innerHTML = `Exact word match active · <button type="button" id="toggle-exact">Enable smart multilingual &amp; synonym search</button>`;
    } else {
      meta.innerHTML = "";
    }
  }

  function renderObjects() {
    const list = filteredObjects();
    currentFiltered = list;
    const grid = $("#grid");
    const basePool = state.weak ? D.objects.length : STRONG_TOTAL;
    const unFiltered = !state.q && !state.sources.size && !state.type && !state.century && !state.open && !state.prov && !state.claim;

    if (unFiltered && !state.weak) {
      $("#resultline").textContent = `Showing all ${fmt(list.length)} strong records (${fmt(WEAK_TOTAL)} weak keyword matches hidden)`;
    } else if (unFiltered && state.weak) {
      $("#resultline").textContent = `Showing all ${fmt(list.length)} records (including weak keyword matches)`;
    } else {
      $("#resultline").textContent = `${fmt(list.length)} of ${fmt(basePool)} records match`;
    }

    const dym = $("#did-you-mean");
    if (!list.length) {
      const suggestions = state.q ? suggestCorrections(state.q) : [];
      if (suggestions.length) {
        dym.hidden = false;
        dym.innerHTML = `Did you mean: ${suggestions.map((s) => `<button type="button" data-suggest="${esc(s)}">${esc(s)}</button>`).join(" · ")}?`;
      } else {
        dym.hidden = true;
      }
      grid.innerHTML = `<li class="empty">No records match. Try fewer words, enable smart synonym search, or clear filters. ${!state.weak ? "Weak keyword matches are currently hidden." : ""}</li>`;
    } else {
      dym.hidden = true;
      grid.innerHTML = list.slice(0, state.shown).map(card).join("");
    }
    $("#more").hidden = list.length <= state.shown;
    $("#more").textContent = `Show ${fmt(Math.min(PAGE, list.length - state.shown))} more`;
    $('[data-count="objects"]').textContent = `(${fmt(list.length)})`;
    updateFilterBadge();
  }

  // ---------- content-based related objects engine ----------
  function relatedObjects(target, maxCount = 4) {
    if (!target) return [];
    const targetTerms = new Set(target._terms || []);
    const targetActors = new Set(target.actors || []);
    const tCent = centuryNum(target.century);
    const scored = [];

    for (const cand of D.objects) {
      if (cand.id === target.id || cand.strength === "weak") continue;
      let score = 0;
      if (cand.category && cand.category === target.category) score += 3;
      const cCent = centuryNum(cand.century);
      if (tCent < 900 && cCent < 900) {
        const diff = Math.abs(tCent - cCent);
        if (diff === 0) score += 2.5;
        else if (diff === 1) score += 1.2;
      }
      for (const w of cand._terms || []) {
        if (targetTerms.has(w)) {
          // Rare iconographic/place terms carry higher weight than common materials
          const freq = vocabCounts.get(w) || 100;
          score += freq < 40 ? 4.5 : freq < 200 ? 2.5 : 1.0;
        }
      }
      for (const a of cand.actors || []) {
        if (targetActors.has(a)) score += 2.5;
      }
      if (score < 4.5) continue;
      // Encourage cross-collection discovery & illustrated records
      if (cand.source !== target.source) score += 1.5;
      if (cand.thumb || (cand.image && !BLOCKED_REMOTE.has(cand.source))) score += 0.8;
      scored.push([score, cand]);
    }
    scored.sort((a, b) => b[0] - a[0]);
    return scored.slice(0, maxCount).map(([, c]) => c);
  }

  function buildCitation(o) {
    const parts = [
      o.title,
      o.date ? `(${o.date})` : "",
      o.accession ? `Accession ${o.accession}` : "",
      `${o.source}, ${o.country}`,
    ].filter(Boolean);
    return `${parts.join(", ")}. ${o.url || location.href} (via Nepal Heritage Catalogue).`;
  }

  function openDetail(o, pushHash = true) {
    if (!o) return;
    currentModalObj = o;
    const idxInFiltered = currentFiltered.indexOf(o);
    $("#d-prev").disabled = idxInFiltered <= 0;
    $("#d-next").disabled = idxInFiltered < 0 || idxInFiltered >= currentFiltered.length - 1;

    const row = (k, v) => (v ? `<dt>${k}</dt><dd>${esc(v)}</dd>` : "");
    const related = relatedObjects(o, 4);
    const shareUrl = `${location.origin && location.origin !== "null" ? location.origin : ""}${location.pathname}#object=${encodeURIComponent(o.id)}`;

    $("#d-body").innerHTML = `<div class="d-grid">
      <div>
        <div class="dimg">${imageSources(o, true).length ? imgTag(o, true) : `<div class="thumb">${placeholder(o)}</div>`}</div>
        ${o.imageCredit && o.image ? `<p class="meta small">${esc(o.imageCredit)}</p>` : ""}
        ${o.source === "British Museum" && o.image ? `<p class="meta small">Image © The Trustees of the British Museum, CC BY-NC-SA 4.0, shown from the Museum&#39;s server.</p>` : ""}
        ${o.thumb ? `<p class="meta small">Image copy hosted with this catalogue under its open licence (${esc(o.dataLicence)}).</p>` : ""}
      </div>
      <div>
        ${o.title_ne ? `<p class="d-deva" lang="ne">${esc(o.title_ne)}</p>` : ""}
        <h2 id="d-title">${esc(o.title)}</h2>
        <p class="meta">${esc(o.source)}, ${esc(o.country)}</p>
        ${o.claim ? `<p class="flag claim">${esc(o.claim)} <button type="button" class="linkish" id="jump-repat">View Repatriation tracker →</button></p>` : ""}
        ${(o.tags && o.tags.length) ? `<div class="tag-list">${o.tags.map((t) => `<span class="tag-pill">${esc(t)}</span>`).join("")}</div>` : ""}
        <dl class="facts">
          ${row("Description", o.description)}
          ${row("Date", o.date)}${row("Period", o.century !== "Undated" ? o.century : "")}
          ${row("Category", o.category)}${row("Object type", o.type && o.type !== o.category ? o.type : "")}
          ${row("Medium", o.medium)}${row("Place", o.place)}
          ${row("Accession", o.accession)}${row("Credit", o.credit)}
          ${row("Data terms", o.dataLicence)}${row("Why listed", o.matchBasis)}
        </dl>
        ${o.provenance ? `<h3>${o.source === "British Museum" ? "Acquisition history as recorded by the British Museum" : "Provenance as published by the institution"}</h3><p class="prov">${esc(o.provenance)}</p>` : ""}
        <div class="d-actions">
          ${o.url ? `<a class="btnlink" href="${esc(o.url)}" target="_blank" rel="noopener">View record at ${esc(o.source)}</a>` : `<span class="meta">No direct online URL in source export</span>`}
          <button type="button" class="btn-secondary" id="copy-link" data-url="${esc(shareUrl)}">Copy link</button>
          <button type="button" class="btn-secondary" id="copy-cite">Copy citation</button>
        </div>
        ${o.harUrl ? `<p class="meta small"><a href="${esc(o.harUrl)}" target="_blank" rel="noopener">Himalayan Art Resources record ${esc(o.har)}</a></p>` : ""}
      </div></div>
      ${related.length ? `<div class="related-box">
        <h3>Related objects across collections</h3>
        <ul class="related-grid">${related.map((r) => `<li><button type="button" data-rel="${esc(r.id)}">
          <div class="thumb">${imgTag(r, false)}</div>
          <h4>${esc(r.title)}</h4>
          <p class="meta">${esc(r.date || "Undated")} · ${esc(r.source)}</p>
        </button></li>`).join("")}</ul>
      </div>` : ""}`;

    const dlg = $("#detail");
    if (!dlg.open) dlg.showModal();
    dlg.scrollTop = 0;
    if (pushHash) {
      history.replaceState(null, "", `#object=${encodeURIComponent(o.id)}`);
    }
  }

  // ---------- insights (interactive zero-dependency visual analytics) ----------
  function renderInsights() {
    const strongObjs = D.objects.filter((o) => o.strength !== "weak");
    const openCount = D.objects.filter((o) => o.openImage && (o.image || o.thumb)).length;
    const provCount = D.objects.filter((o) => o.provenance).length;

    // 1. Chronological bars (excluding Undated for cleaner timeline)
    const pCounts = {};
    strongObjs.forEach((o) => { if (o.century && o.century !== "Undated") pCounts[o.century] = (pCounts[o.century] || 0) + 1; });
    const pSorted = Object.keys(pCounts).sort((a, b) => centuryNum(a) - centuryNum(b));
    const maxP = Math.max(1, ...Object.values(pCounts));

    // 2. Top collections + open image share
    const topSrcs = SOURCE_ORDER.slice(0, 12);
    const maxSrc = Math.max(1, bySource[topSrcs[0]] || 1);
    const openBySrc = {};
    D.objects.forEach((o) => { if (o.openImage && (o.image || o.thumb)) openBySrc[o.source] = (openBySrc[o.source] || 0) + 1; });

    // 3. Categories
    const cSorted = Object.entries(byCat).sort((a, b) => b[1] - a[1]);
    const maxC = Math.max(1, cSorted[0]?.[1] || 1);

    // 4. Named collectors / donors in credit & provenance
    const actorCounts = {};
    D.objects.forEach((o) => (o.actors || []).forEach((a) => (actorCounts[a] = (actorCounts[a] || 0) + 1)));
    const topActors = Object.entries(actorCounts).sort((a, b) => b[1] - a[1]).slice(0, 10);
    const maxActor = Math.max(1, topActors[0]?.[1] || 1);

    $("#insights-body").innerHTML = `
      <div class="kpi-strip">
        <div class="kpi"><div class="num">${fmt(STRONG_TOTAL)}</div><div class="lbl">Strong Nepal records (${fmt(D.objects.length)} incl. weak)</div></div>
        <div class="kpi green"><div class="num">${fmt(HOLDERS)}</div><div class="lbl">Holding collections outside Nepal</div></div>
        <div class="kpi green"><div class="num">${fmt(openCount)}</div><div class="lbl">Openly licensed images</div></div>
        <div class="kpi gold"><div class="num">${fmt(provCount)}</div><div class="lbl">Records with published provenance</div></div>
        <div class="kpi red"><div class="num">${fmt(D.repatriation.length)}</div><div class="lbl">Sourced repatriation entries</div></div>
      </div>

      <div class="insight-card">
        <h2>Top holding collections</h2>
        <p class="sub">Green indicates openly licensed images; blue indicates metadata or live-server images. Click to filter.</p>
        <ul class="bar-list">${topSrcs.map((s) => {
          const tot = bySource[s] || 0;
          const opn = openBySrc[s] || 0;
          const wOpen = ((opn / maxSrc) * 100).toFixed(1);
          const wRest = (((tot - opn) / maxSrc) * 100).toFixed(1);
          return `<li class="bar-row"><button type="button" class="bar-btn" data-filter-source="${esc(s)}">
            <span class="bar-label" title="${esc(s)}">${esc(s)}</span>
            <span class="bar-track"><span class="bar-fill open" style="width:${wOpen}%"></span><span class="bar-fill" style="width:${wRest}%"></span></span>
            <span class="bar-val">${fmt(tot)}</span>
          </button></li>`;
        }).join("")}</ul>
      </div>

      <div class="insight-card">
        <h2>Objects by category</h2>
        <p class="sub">Harmonised across 500+ institutional object-type terms. Click any category to filter.</p>
        <ul class="bar-list">${cSorted.slice(0, 12).map(([cat, n]) => `
          <li class="bar-row"><button type="button" class="bar-btn" data-filter-cat="${esc(cat)}">
            <span class="bar-label" title="${esc(cat)}">${esc(cat)}</span>
            <span class="bar-track"><span class="bar-fill" style="width:${((n / maxC) * 100).toFixed(1)}%"></span></span>
            <span class="bar-val">${fmt(n)}</span>
          </button></li>`).join("")}</ul>
      </div>

      <div class="insight-card wide">
        <h2>Chronological distribution (strong matches with dates)</h2>
        <p class="sub">Derived from free-text museum dates (including BCE prehistoric finds and Nepal Sambat conversions). ${fmt(byCent["Undated"] || 0)} records lack a parseable date.</p>
        <ul class="bar-list">${pSorted.map((p) => {
          const n = pCounts[p];
          return `<li class="bar-row"><button type="button" class="bar-btn" data-filter-cent="${esc(p)}">
            <span class="bar-label">${esc(p)}</span>
            <span class="bar-track"><span class="bar-fill gold" style="width:${((n / maxP) * 100).toFixed(1)}%"></span></span>
            <span class="bar-val">${fmt(n)}</span>
          </button></li>`;
        }).join("")}</ul>
      </div>

      <div class="insight-card wide">
        <h2>Recurring collectors, donors &amp; scholars in published credit lines</h2>
        <p class="sub">Indexed automatically from museum credit and provenance fields to aid archival cross-referencing. Appearing here reflects institutional documentation (such as research donations, gifts, bequests or sales) and implies nothing about legal status.</p>
        <ul class="bar-list">${topActors.map(([actor, n]) => `
          <li class="bar-row"><button type="button" class="bar-btn" data-filter-q="${esc(actor.split(" ").pop())}">
            <span class="bar-label">${esc(actor)}</span>
            <span class="bar-track"><span class="bar-fill" style="width:${((n / maxActor) * 100).toFixed(1)}%"></span></span>
            <span class="bar-val">${fmt(n)}</span>
          </button></li>`).join("")}</ul>
      </div>`;
  }

  // ---------- archives ----------
  function renderArchives() {
    const list = D.archives.filter((a) => matchQ(a._hay));
    $('[data-count="archives"]').textContent = `(${list.length})`;
    $("#archive-list").innerHTML = list.length ? list.map((a) => `<li>
      <div><h3><a href="${esc(a.url)}" target="_blank" rel="noopener">${esc(a.title)}</a></h3>
        <p class="holder">${esc(a.holder)}, ${esc(a.country)}</p></div>
      <div><p>${esc(a.note)}</p>
        <p class="small">${esc(a.kind)}. ${esc(a.dates)}. ${esc(a.extent)}. Reference: ${esc(a.ref)}. ${esc(a.open)}.</p></div>
    </li>`).join("") : `<li class="empty">No archival collections match “${esc(state.q)}”.</li>`;
  }

  // ---------- institutions (accurate per-record counting without double-counting) ----------
  function countForInstitution(r) {
    if (r.name === "Smithsonian Institution") {
      return D.objects.reduce((s, o) => s + (o.source.startsWith("Smithsonian") ? 1 : 0), 0);
    }
    if (r.name === "French museums (Joconde)") {
      return D.objects.reduce((s, o) => s + (o.id.startsWith("jc-") ? 1 : 0), 0);
    }
    if (r.name === "Wikidata (other collections)") {
      return D.objects.reduce((s, o) => s + (o.id.startsWith("wd-") ? 1 : 0), 0);
    }
    return bySource[r.name] || 0;
  }

  const DATE_KEYS = {
    "Smithsonian Institution": "Smithsonian Open Access",
    "Musée Guimet": "Musée Guimet",
    "Asian Art Museum, San Francisco": "Asian Art Museum, San Francisco",
  };
  function lastRead(r) {
    const e = (D.sourceDates || {})[DATE_KEYS[r.name] || r.name];
    if (!e || !e.updated) return "";
    return `<br><span class="no">${e.status === "kept" ? "Last refresh failed; data" : "Data"} from ${esc(e.updated)}</span>`;
  }

  function renderInstitutions() {
    const list = D.institutions.filter((r) => matchQ(r._hay));
    $('[data-count="institutions"]').textContent = `(${list.length})`;
    $("#inst-table tbody").innerHTML = !list.length ? `<tr><td colspan="6">No institutions match “${esc(state.q)}”.</td></tr>` : list.map((r) => {
      const n = countForInstitution(r);
      const canFilter = bySource[r.name] > 0;
      const countCell = n > 0
        ? (canFilter
            ? `<button type="button" class="linkish yes" data-inst-filter="${esc(r.name)}">${fmt(n)}</button>`
            : `<span class="yes">${fmt(n)}</span>`)
        : '<span class="no">Not harvested</span>';
      return `<tr>
        <td data-l="Institution">${esc(r.name)}<br><span class="no">${esc(r.country)}</span></td>
        <td data-l="Records here">${countCell}${n > 0 ? lastRead(r) : ""}</td>
        <td data-l="Access">${esc(r.access)}</td><td data-l="Reuse terms">${esc(r.licence)}</td><td data-l="Notes">${esc(r.notes)}</td>
        <td data-l="Links">
          ${r.web ? `<a href="${esc(r.web)}" target="_blank" rel="noopener">Institution</a>` : ""}
          ${r.har && r.har !== r.web ? `<a href="${esc(r.har)}" target="_blank" rel="noopener">Himalayan Art Resources</a>` : ""}
        </td>
      </tr>`;
    }).join("");
  }

  // ---------- repatriation ----------
  const STATUSES = ["All", "Returned", "Back in place", "Claimed", "Listed as stolen", "Auction halted"];
  const inStatus = (r, s) => s === "All" || (s === "Back in place" ? !!r.back : r.status.startsWith(s));
  $("#statusfilter").innerHTML = STATUSES.map((s) =>
    `<button type="button" aria-pressed="${s === "All"}" data-s="${esc(s)}">${esc(s)} <span class="n">${D.repatriation.filter((r) => inStatus(r, s)).length}</span></button>`).join("");

  const totals = D.repatriationTotals;
  if (totals) {
    $("#repat-total").innerHTML = `<a href="${esc(totals.source)}" target="_blank" rel="noopener">The Rising Nepal</a> reported in ${esc(totals.asOf)} that ${fmt(totals.fromAllCountries)} objects had been returned from all countries, ${fmt(totals.fromUnitedStates)} of them from the United States. The list here covers only cases with a published source that names the object; one entry can hold several.`;
  }

  function safeHost(u) {
    if (u.includes("web.archive.org")) return "web.archive.org";
    try { return new URL(u).hostname.replace(/^www\./, ""); } catch { return "source"; }
  }

  function findLinkedCatalogueObject(rep) {
    for (const u of rep.sources || []) {
      const m = ObjectByUrl.get(u.replace(/\/$/, ""));
      if (m) return m;
    }
    return null;
  }

  function renderClaims() {
    const list = D.repatriation.filter((r) => inStatus(r, state.status) && matchQ(r._hay));
    $('[data-count="repatriation"]').textContent = `(${list.length})`;
    $("#claim-list").innerHTML = list.length ? list.map((r) => {
      const linkedObj = findLinkedCatalogueObject(r);
      const place = /^(not stated|original location unknown)$/i.test(r.origin) ? "" : `From ${esc(r.origin)}. `;
      return `<li data-s="${esc(r.status)}">
        <div><div class="st">${esc(r.status)}</div><div class="yr">${esc(r.year)}</div></div>
        <div><h3>${esc(r.object)}</h3>
          <p class="who">${esc(r.holder)}</p>
          <p>${place}${esc(r.detail)}</p>
          ${r.now && r.now !== "Not stated" ? `<p class="now${r.back ? " back" : ""}"><strong>Now:</strong> ${esc(r.now)}.</p>` : ""}
          <p class="srcs">Sources: ${(r.sources || []).map((u) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(safeHost(u))}</a>`).join("")}</p>
          ${linkedObj ? `<button type="button" class="cat-jump" data-open-id="${esc(linkedObj.id)}">View object in catalogue (${esc(linkedObj.accession || linkedObj.id)}) →</button>` : ""}
        </div>
      </li>`;
    }).join("") : `<li class="empty">No entries match.</li>`;
  }

  // Records that a museum has taken out of its own data
  (function renderWithdrawn() {
    const rows = [...(D.withdrawn || []), ...(D.changes || []).map((c) => ({
      ...c, date: `Noticed ${c.date}`, reason: "No longer in the museum's data; the reason has not been looked into",
    }))];
    $("#withdrawn").innerHTML = rows.map((w) => `<tr>
      <td data-l="Object">${esc(w.title)}${w.accession ? `<br><span class="no">${esc(w.accession)}</span>` : ""}</td>
      <td data-l="Museum">${esc(w.source)}</td>
      <td data-l="When">${esc(w.date || "Not stated")}</td>
      <td data-l="What the museum says">${esc(w.reason)}${w.url ? ` <a href="${esc(w.url)}" target="_blank" rel="noopener">${esc(safeHost(w.url))}</a>` : ""}</td>
    </tr>`).join("");
  })();

  // ---------- about ----------
  const openPictures = D.objects.filter((o) => o.openImage && (o.image || o.thumb)).length;
  $("#about").innerHTML = `
    <h2>What this is</h2>
    <p>A catalogue of Nepalese material held outside Nepal, built from data that institutions publish openly or allow to be exported for non-commercial research, plus archival collections entered by hand and a repatriation tracker drawn from published reports. It is not complete: several major holders publish no open data.</p>
    <p>It has two sister sites: <a href="https://prazg.github.io/Nepal_Living_Heritage/">Nepal Living Heritage</a>, on the monuments, shrines and traditions that these objects come from, including returned images now back in their shrines, and <a href="https://prazg.github.io/Nepal_Open_Observatory/">Nepal Open Observatory</a>, on the country's land, weather and wildlife.</p>

    <h2>How records were chosen</h2>
    <p>Each record carries a “Why listed” note. Records that name Nepal only in their notes, or whose place is something else, are marked weak and hidden unless you ask for them.</p>
    <dl class="how">
      <dt>Art Institute of Chicago</dt><dd>Place of origin names Nepal or a Kathmandu Valley city.</dd>
      <dt>Metropolitan Museum of Art</dt><dd>The API's <code>geoLocation=Nepal</code> filter.</dd>
      <dt>Cleveland Museum of Art</dt><dd>Culture field names Nepal.</dd>
      <dt>Victoria and Albert Museum</dt><dd>Place name Nepal.</dd>
      <dt>Harvard Art Museums</dt><dd>Place Nepal and culture Nepalese, merged.</dd>
      <dt>Wellcome Collection</dt><dd>Keyword search; weak unless the title or place names Nepal.</dd>
      <dt>Minneapolis Institute of Art</dt><dd>Records naming Nepal, a Valley city or Newar culture.</dd>
      <dt>Rijksmuseum</dt><dd>Titles and descriptions that name Nepal, Kathmandu or the Malla dynasty, in Dutch or English.</dd>
      <dt>LACMA</dt><dd>Searches of collections.lacma.org for Nepal and Nepalese place names.</dd>
      <dt>Smithsonian</dt><dd>Open Access dataset; place, culture or title names Nepal or a Valley city.</dd>
      <dt>Rubin Museum</dt><dd>Objects grouped under “Nepalese Regions”.</dd>
      <dt>British Museum</dt><dd>Export of its collection search, used with the Museum's permission. CC BY-NC-SA 4.0, © The Trustees of the British Museum.</dd>
      <dt>Ashmolean Museum</dt><dd>Export from Collections Online, with credit lines and image links added.</dd>
      <dt>Asian Art Museum, San Francisco</dt><dd>Place of Origin Nepal in the Himalayan Art department, saved from a browser.</dd>
      <dt>French museums</dt><dd>Joconde, the national catalogue of the Musées de France (Licence Ouverte 2.0), where the school or place of creation names Nepal; Musée Guimet highlights entered by hand.</dd>
      <dt>Other museums</dt><dd>Wikidata items made or found in Nepal and held by a museum not read directly here.</dd>
    </dl>
    <p>Periods are worked out from each museum's free-text date, including BCE dates, French <code>siècle</code> and Nepal Sambat, Vikram Samvat or Saka years. A range such as “10th–14th century” is filed under its first century. Categories group more than 500 museum terms into ${D.categories.length} classes; the museum's own term stays on the record.</p>

    <h2>Search</h2>
    <p>Search runs in your browser; nothing you type is sent anywhere. It ignores diacritics (<code>Avalokiteśvara</code>, <code>Avalokitesvara</code>) and, with smart search on, also matches other names for the same thing in English, Nepali and Sanskrit: <code>पाटन</code>, Patan, Lalitpur and Yala, or <code>थाङ्का</code>, thangka and paubha. Short words match whole words only.</p>

    <h2>Provenance and legal status</h2>
    <p>Provenance text is copied as each museum publishes it. Missing provenance, or a clean-looking one, is not evidence that an object left Nepal lawfully; and being listed here says nothing about an object's legal status. “Return requested” means that a published source reports a request for that object. “Listed as stolen” means that the Nepal Heritage Recovery Campaign has matched it to a record of theft; it is not a finding by a court or by the museum.</p>

    <h2>Terms and pictures</h2>
    <p>Terms differ by institution and sometimes by record; each record states its own. ${fmt(openPictures)} records have an openly licensed picture (CC0, public domain or CC BY). Those from the Met, Cleveland, Wellcome, Minneapolis, the Rijksmuseum, the Smithsonian and LACMA are small copies kept with this catalogue. Those on Wikimedia Commons load from there.</p>
    <p>Pictures from the V&amp;A, Harvard, the British Museum, the Ashmolean, the Rubin, Joconde and the Musée Guimet are not openly licensed. They are shown from each museum's server, with credit, under its terms or its permission, and are never copied. Your browser asks those servers for them as it would on the museum's own site. Pictures that a museum marks as in copyright or rights reserved are not shown. The Art Institute of Chicago's image server refuses to serve other websites, so its records show a colour preview and a link.</p>

    <h2>Downloads</h2>
    <p><a href="data/objects.csv">objects.csv</a> (flat table, ${fmt(D.objects.length)} rows), <a href="data/all_objects.json">all_objects.json</a> (all records), <a href="data/curated.json">curated.json</a> (archives, institutions, repatriation), <a href="data/catalogue_summary.json">catalogue_summary.json</a> (counts), <a href="data/provenance_report.json">provenance_report.json</a> (provenance and claim checks), <a href="data/harvest_log.json">harvest_log.json</a> (when each museum was read, and which records came and went) and <a href="llms.txt">llms.txt</a>. Built ${esc(D.built)}.</p>`;

  // ---------- export current filtered view ----------
  function downloadBlob(filename, content, mime) {
    const blob = new Blob([content], { type: mime });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 200);
  }

  $("#export-json").addEventListener("click", () => {
    const clean = currentFiltered.map((o) => Object.fromEntries(Object.entries(o).filter(([k]) => !k.startsWith("_"))));
    downloadBlob(`nepal_heritage_filtered_${clean.length}.json`, JSON.stringify(clean, null, 2), "application/json;charset=utf-8");
  });

  $("#export-csv").addEventListener("click", () => {
    const cols = ["id", "source", "country", "title", "date", "century", "category", "type", "medium", "place", "accession", "credit", "provenance", "openImage", "url", "dataLicence", "strength", "claim"];
    const q = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const lines = [cols.join(","), ...currentFiltered.map((r) => cols.map((c) => q(r[c])).join(","))];
    downloadBlob(`nepal_heritage_filtered_${currentFiltered.length}.csv`, "\ufeff" + lines.join("\n"), "text/csv;charset=utf-8");
  });

  // ---------- tabs & WAI-ARIA keyboard navigation ----------
  function showTab(name, updateHash = true) {
    if (!TABS.includes(name)) return;
    state.activeTab = name;
    $$("[role=tab]").forEach((b) => {
      const sel = b.dataset.tab === name;
      b.setAttribute("aria-selected", String(sel));
      b.tabIndex = sel ? 0 : -1;
    });
    $$("[data-panel]").forEach((p) => (p.hidden = p.dataset.panel !== name));
    if (name === "insights") renderInsights();
    const sel = $(`[role=tab][data-tab="${name}"]`);
    if (sel) sel.scrollIntoView({ block: "nearest", inline: "nearest" });
    if (updateHash && location.hash !== "#" + name) {
      history.replaceState(null, "", "#" + name);
    }
  }

  $$("[role=tab]").forEach((b, idx, arr) => {
    b.addEventListener("click", () => showTab(b.dataset.tab));
    b.addEventListener("keydown", (e) => {
      let nextIdx = -1;
      if (e.key === "ArrowRight") nextIdx = (idx + 1) % arr.length;
      else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + arr.length) % arr.length;
      else if (e.key === "Home") nextIdx = 0;
      else if (e.key === "End") nextIdx = arr.length - 1;
      if (nextIdx >= 0) {
        e.preventDefault();
        arr[nextIdx].focus();
        showTab(arr[nextIdx].dataset.tab);
      }
    });
  });

  // ---------- URL hash deep-linking ----------
  function applyHash() {
    const h = location.hash.slice(1);
    if (!h) return;
    if (h.startsWith("object=")) {
      const id = decodeURIComponent(h.slice("object=".length));
      const target = ObjectById.get(id);
      if (target) {
        if (target.strength === "weak" && !state.weak) {
          state.weak = true;
          $("#f-weak").checked = true;
          renderObjects();
        }
        openDetail(target, false);
      }
      return;
    }
    if (TABS.includes(h)) showTab(h, false);
  }
  window.addEventListener("hashchange", applyHash);

  // ---------- events ----------
  function renderAll() {
    activeQuery = search.parse(state.q, state.smart);
    renderSearchMeta();
    renderObjects();
    renderArchives();
    renderInstitutions();
    renderClaims();
    if (state.activeTab === "insights") renderInsights();
  }

  let debounceTimer;
  $("#q").addEventListener("input", (e) => {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => {
      state.q = e.target.value.trim();
      state.shown = PAGE;
      renderAll();
    }, 140);
  });

  $(".search-hint").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-try]");
    if (!b) return;
    $("#q").value = b.dataset.try;
    state.q = b.dataset.try;
    state.shown = PAGE;
    renderAll();
  });

  $("#q-clear").addEventListener("click", () => {
    $("#q").value = "";
    state.q = "";
    state.shown = PAGE;
    renderAll();
    $("#q").focus();
  });

  $("#search-meta").addEventListener("click", (e) => {
    if (e.target.id === "toggle-exact") {
      state.smart = !state.smart;
      $("#f-smart").checked = state.smart;
      state.shown = PAGE;
      renderAll();
    }
  });

  $("#did-you-mean").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-suggest]");
    if (!b) return;
    $("#q").value = b.dataset.suggest;
    state.q = b.dataset.suggest;
    state.shown = PAGE;
    renderAll();
  });

  // Global `/` shortcut to focus search
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && !$("#detail").open && !["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement?.tagName)) {
      e.preventDefault();
      $("#q").focus();
      $("#q").select();
    }
  });

  $("#f-source").addEventListener("change", (e) => {
    if (e.target.type !== "checkbox") return;
    e.target.checked ? state.sources.add(e.target.value) : state.sources.delete(e.target.value);
    state.shown = PAGE;
    renderObjects();
  });

  $("#toggle-sources").addEventListener("click", () => {
    state.showAllSources = !state.showAllSources;
    renderSourceCheckboxes();
  });

  $("#f-type").addEventListener("change", (e) => { state.type = e.target.value; state.shown = PAGE; renderObjects(); });
  $("#f-century").addEventListener("change", (e) => { state.century = e.target.value; state.shown = PAGE; renderObjects(); });
  $("#f-sort").addEventListener("change", (e) => { state.sort = e.target.value; renderObjects(); });

  [["#f-open", "open"], ["#f-prov", "prov"], ["#f-claim", "claim"], ["#f-weak", "weak"]].forEach(([sel, key]) =>
    $(sel).addEventListener("change", (e) => { state[key] = e.target.checked; state.shown = PAGE; renderObjects(); })
  );
  $("#f-smart").addEventListener("change", (e) => { state.smart = e.target.checked; state.shown = PAGE; renderAll(); });

  function resetFilters(keepSearch = true) {
    Object.assign(state, {
      q: keepSearch ? state.q : "",
      sources: new Set(),
      type: "",
      century: "",
      open: false,
      prov: false,
      claim: false,
      weak: false,
      smart: true,
      sort: "rel",
      shown: PAGE,
    });
    if (!keepSearch) $("#q").value = "";
    renderSourceCheckboxes();
    ["#f-open", "#f-prov", "#f-claim", "#f-weak"].forEach((s) => ($(s).checked = false));
    $("#f-smart").checked = true;
    $$(".filters select").forEach((s) => (s.selectedIndex = 0));
    renderAll();
  }
  $("#reset").addEventListener("click", () => resetFilters(false));

  $("#more").addEventListener("click", () => { state.shown += PAGE; renderObjects(); });
  $("#grid").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-i]");
    if (b) openDetail(D.objects[+b.dataset.i]);
  });

  // Insights & Institutions interactive click-to-filter handlers
  $("#insights-body").addEventListener("click", (e) => {
    const btn = e.target.closest("button");
    if (!btn) return;
    resetFilters(false);
    if (btn.dataset.filterSource) {
      state.sources.add(btn.dataset.filterSource);
      renderSourceCheckboxes();
    } else if (btn.dataset.filterCat) {
      state.type = btn.dataset.filterCat;
      $("#f-type").value = state.type;
    } else if (btn.dataset.filterCent) {
      state.century = btn.dataset.filterCent;
      $("#f-century").value = state.century;
    } else if (btn.dataset.filterQ) {
      state.q = btn.dataset.filterQ;
      $("#q").value = state.q;
    }
    renderAll();
    showTab("objects");
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  $("#inst-table").addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-inst-filter]");
    if (!btn) return;
    resetFilters(false);
    state.sources.add(btn.dataset.instFilter);
    renderSourceCheckboxes();
    renderObjects();
    showTab("objects");
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  $("#statusfilter").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-s]");
    if (!b) return;
    state.status = b.dataset.s;
    $$("#statusfilter button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    renderClaims();
  });

  $("#claim-list").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-open-id]");
    if (!b) return;
    const obj = ObjectById.get(b.dataset.openId);
    if (obj) openDetail(obj);
  });

  // Detail modal interactions (Prev/Next, Copy Link/Citation, Related Objects, Repatriation Jump)
  function stepDetail(delta) {
    if (!currentModalObj) return;
    const idx = currentFiltered.indexOf(currentModalObj);
    const next = currentFiltered[idx + delta];
    if (next) openDetail(next);
  }
  $("#d-prev").addEventListener("click", () => stepDetail(-1));
  $("#d-next").addEventListener("click", () => stepDetail(1));

  $("#detail").addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft") { e.preventDefault(); stepDetail(-1); }
    if (e.key === "ArrowRight") { e.preventDefault(); stepDetail(1); }
  });

  $("#d-body").addEventListener("click", (e) => {
    const relBtn = e.target.closest("button[data-rel]");
    if (relBtn) {
      const target = ObjectById.get(relBtn.dataset.rel);
      if (target) openDetail(target);
      return;
    }
    if (e.target.id === "jump-repat") {
      $("#detail").close();
      showTab("repatriation");
      return;
    }
    if (e.target.id === "copy-link" && currentModalObj) {
      const btn = e.target;
      navigator.clipboard?.writeText(btn.dataset.url).then(() => {
        btn.textContent = "Link copied!";
        setTimeout(() => (btn.textContent = "Copy link"), 1600);
      });
    }
    if (e.target.id === "copy-cite" && currentModalObj) {
      const btn = e.target;
      navigator.clipboard?.writeText(buildCitation(currentModalObj)).then(() => {
        btn.textContent = "Citation copied!";
        setTimeout(() => (btn.textContent = "Copy citation"), 1600);
      });
    }
  });

  $("#detail").addEventListener("close", () => {
    currentModalObj = null;
    if (location.hash.startsWith("#object=")) {
      history.replaceState(null, "", "#" + state.activeTab);
    }
  });
  $("#detail").addEventListener("click", (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });

  renderAll();
  applyHash();
})();
