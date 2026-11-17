#!/usr/bin/env python3
"""
Optional build-time AI enrichment pipeline using the Gemini REST API (Python stdlib only).

Architecture note:
  The live GitHub Pages site is 100% static and makes ZERO runtime AI calls.
  This optional offline CLI enriches records at build time (cached in `data/ai_enrichment.json`)
  and `scripts/build_data.py` merges any cached enrichments automatically.

Capabilities (`--mode`):
  - `bilingual`  : Generates Nepali (Devanagari) titles (`title_ne`) and concise iconography tags (`tags`)
  - `provenance` : Parses unstructured provenance strings into structured `{actor, role, date, place}` steps
  - `triage`     : Evaluates `weak` keyword matches to flag likely false positives vs genuine Nepal holdings

Usage:
  export GEMINI_API_KEY=your-key   # never commit keys
  python3 scripts/ai_enrich.py --mode bilingual --limit 25
  python3 scripts/ai_enrich.py --mode provenance --limit 20
  python3 scripts/ai_enrich.py --dry-run --limit 5
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from common import read_json, write_json

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE_PATH = ROOT / "data" / "ai_enrichment.json"
DEFAULT_MODEL = "gemini-2.5-flash"

PROMPTS = {
    "bilingual": (
        "You are a specialist in Nepalese art history, Newar Buddhism, Hindu iconography, and Himalayan manuscripts. "
        "For each museum object JSON in the input list, return a JSON array of objects with keys: "
        "`id` (string), `title_ne` (accurate Nepali Devanagari translation/transliteration of the object title, concise), "
        "and `tags` (array of up to 4 lowercase English iconographic, material, or cultural terms, e.g. "
        "['licchavi', 'avalokiteshvara', 'gilt-copper', 'kathmandu-valley']). Do not invent provenance or dates."
    ),
    "provenance": (
        "You are a museum provenance researcher. For each museum object JSON in the input list, parse its `credit` and "
        "`provenance` text strictly as written (never guess unstated facts) and return a JSON array of objects with keys: "
        "`id` (string) and `provenanceChain` (array of `{actor, event, date, location}` strings, empty string if unknown)."
    ),
    "triage": (
        "You evaluate museum catalogue records matched by keyword 'Nepal'. For each item, return a JSON array of objects "
        "with keys: `id` (string), `nepalRelevance` ('high', 'medium', or 'unrelated'), and `reason` (1 short sentence)."
    ),
}


def call_gemini(api_key: str, model: str, system_prompt: str, batch: list[dict]) -> list[dict]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps(batch, ensure_ascii=False)}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    text = body["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(text)


def load_merged_objects() -> list[dict]:
    js_path = ROOT / "data" / "data.js"
    if js_path.exists():
        raw = js_path.read_text(encoding="utf-8")
        return json.loads(raw[len("window.NEPAL_DATA = "):].strip().rstrip(";"))["objects"]
    return read_json(ROOT / "data" / "objects.json")


def select_candidates(objects: list[dict], cache: dict, mode: str, limit: int) -> list[dict]:
    out = []
    for o in objects:
        oid = o["id"]
        existing = cache.get(oid, {})
        if mode == "bilingual" and ("title_ne" in existing or o.get("strength") == "weak"):
            continue
        if mode == "provenance" and ("provenanceChain" in existing or not o.get("provenance")):
            continue
        if mode == "triage" and ("nepalRelevance" in existing or o.get("strength") != "weak"):
            continue
        out.append({
            "id": oid,
            "title": o.get("title", ""),
            "type": o.get("type", ""),
            "medium": o.get("medium", ""),
            "place": o.get("place", ""),
            "date": o.get("date", ""),
            "credit": o.get("credit", ""),
            "provenance": o.get("provenance", ""),
            "description": o.get("description", ""),
        })
        if len(out) >= limit:
            break
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Build-time Gemini enrichment for Nepal Heritage Catalogue.")
    ap.add_argument("--mode", choices=sorted(PROMPTS), default="bilingual")
    ap.add_argument("--limit", type=int, default=20, help="Maximum records to enrich in this run")
    ap.add_argument("--batch-size", type=int, default=10, help="Records per API request")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--dry-run", action="store_true", help="Show candidate records without calling the API")
    args = ap.parse_args()

    cache = read_json(CACHE_PATH) if CACHE_PATH.exists() else {}
    objects = load_merged_objects()
    candidates = select_candidates(objects, cache, args.mode, args.limit)
    print(f"Mode '{args.mode}': selected {len(candidates)} candidate record(s) (cached total: {len(cache)}).")

    if args.dry_run or not candidates:
        for c in candidates[:5]:
            print(f"  - {c['id']}: {c['title'][:70]} ({c['place'] or 'no place'})")
        return

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print("GEMINI_API_KEY is not set. Run with --dry-run to preview, or export GEMINI_API_KEY=... to enrich.", file=sys.stderr)
        sys.exit(1)

    enriched_count = 0
    for i in range(0, len(candidates), args.batch_size):
        batch = candidates[i:i + args.batch_size]
        try:
            results = call_gemini(api_key, args.model, PROMPTS[args.mode], batch)
        except urllib.error.HTTPError as e:
            print(f"  ! HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}", file=sys.stderr)
            break
        for item in results:
            oid = item.get("id")
            if oid:
                cache.setdefault(oid, {}).update({k: v for k, v in item.items() if k != "id"})
                enriched_count += 1
        write_json(CACHE_PATH, cache, indent=1, sort_keys=True)
        print(f"  saved batch {i // args.batch_size + 1} ({enriched_count}/{len(candidates)})")
        time.sleep(1.0)

    print(f"Done. Enriched {enriched_count} record(s) -> {CACHE_PATH.relative_to(ROOT)}. Run `python3 scripts/build_data.py` to bundle.")


if __name__ == "__main__":
    main()
