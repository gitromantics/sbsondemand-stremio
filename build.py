"""Build a static Stremio catalogue (manifest.json + catalog pages) from SBS On Demand.

Run by .github/workflows/daily.yml. Needs TMDB_API_KEY (v3 key or v4 token) in the environment.
The scraper (script.py) is downloaded fresh from upstream on every run; see the workflow.
"""
import json
import os
import sys
import time
from pathlib import Path

import requests

PAGE = 100  # items per catalogue page (matches Stremio's usual page size)
CATALOG_ID = "sbs-movies"
MATCHES = Path("matches.json")  # cache: SBS id -> {"tmdb": 123} or {"tmdb": null}
OUT = Path("site")


def tmdb_search(title, year, key):
    headers, params = {}, {"query": title, "include_adult": "false"}
    if len(key) > 40:  # v4 read-access token
        headers["Authorization"] = f"Bearer {key}"
    else:
        params["api_key"] = key
    for yr in ([year, None] if year else [None]):  # exact year first, then any year
        p = dict(params, **({"year": yr} if yr else {}))
        r = requests.get("https://api.themoviedb.org/3/search/movie", params=p, headers=headers, timeout=30)
        r.raise_for_status()
        res = r.json().get("results") or []
        if res:
            if yr is None and year:  # loose match: accept only if release year is within 1
                res = [x for x in res if x.get("release_date", "")[:4].isdigit()
                       and abs(int(x["release_date"][:4]) - year) <= 1]
                if not res:
                    continue
            return res[0]["id"]
        time.sleep(0.05)
    return None


def fetch_recent_ids():
    """SBS's own 'Recently added movies' order (newest first). Empty list if it can't be read."""
    import base64
    cursor = base64.b64encode(json.dumps({"genre": "", "language": "", "limit": "100", "page": "1",
                                          "sort": "", "subtitle": "", "type": ""}).encode()).decode()
    try:
        r = requests.get("https://catalogue.pr.sbsod.com/collections/recently-added-movies",
                         params={"cursor": cursor}, timeout=30)
        r.raise_for_status()
        return [i["id"] for i in r.json().get("items", [])]
    except Exception as e:  # fall back to date order only; the daily run should not fail for this
        print(f"Could not read recently-added list: {e}")
        return []


def order_items(items, recent_ids):
    """Newest first: SBS's recently-added list as-is, then everything else by date it became available."""
    rank = {sid: n for n, sid in enumerate(recent_ids)}
    rest = sorted((i for i in items if i["id"] not in rank),
                  key=lambda i: (i.get("availability") or {}).get("start", ""), reverse=True)
    top = sorted((i for i in items if i["id"] in rank), key=lambda i: rank[i["id"]])
    return top + rest


def build_catalogue(items, cache, lookup):
    metas, seen, unmatched = [], set(), []
    for it in items:
        sid = it["id"]
        if sid not in cache:
            cache[sid] = {"tmdb": lookup(it.get("title", ""), it.get("releaseYear"))}
        tmdb = cache[sid]["tmdb"]
        if not tmdb:
            unmatched.append(f"{it.get('title')} ({it.get('releaseYear')})")
            continue
        if tmdb in seen:
            continue
        seen.add(tmdb)
        meta = {"id": f"tmdb:{tmdb}", "type": "movie", "name": it["title"]}
        if it.get("releaseYear"):
            meta["releaseInfo"] = str(it["releaseYear"])
        if it.get("description"):
            meta["description"] = it["description"]
        if it.get("genres"):
            meta["genres"] = it["genres"]
        metas.append(meta)
    return metas, unmatched


def write_site(metas, out=OUT):
    cat = out / "catalog" / "movie"
    (cat / CATALOG_ID).mkdir(parents=True, exist_ok=True)
    manifest = {
        "id": "community.sbsondemand.movies",
        "version": time.strftime("%Y.%m.%d"),
        "name": "SBS On Demand Movies",
        "description": "Movies currently on SBS On Demand (Australia), refreshed daily.",
        "resources": ["catalog"],
        "types": ["movie"],
        "idPrefixes": ["tmdb:"],
        "catalogs": [{"type": "movie", "id": CATALOG_ID, "name": "SBS On Demand",
                      "extra": [{"name": "skip", "isRequired": False}]}],
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    pages = max(1, -(-len(metas) // PAGE))
    for i in range(pages):
        chunk = {"metas": metas[i * PAGE:(i + 1) * PAGE]}
        text = json.dumps(chunk)
        if i == 0:
            (cat / f"{CATALOG_ID}.json").write_text(text)
        (cat / CATALOG_ID / f"skip={i * PAGE}.json").write_text(text)
    # one empty page past the end so a client asking for more gets a clean "no more"
    (cat / CATALOG_ID / f"skip={pages * PAGE}.json").write_text('{"metas": []}')
    (out / "index.html").write_text(
        "<!doctype html><title>SBS On Demand for Stremio</title>"
        "<p>Paste <code>manifest.json</code> from this address into AIOmetadata's Custom Manifest.</p>")


def load_items(path=Path("items.json")):
    if path.exists():
        return json.loads(path.read_text())
    import script  # fallback if run locally with script.py next to this file
    return script.scrape(delay_seconds=0.3)


def main():
    key = os.environ.get("TMDB_API_KEY", "").strip()
    if not key:
        sys.exit("TMDB_API_KEY is not set")
    items = load_items()
    if len(items) < 200:  # SBS lists ~1,400; a tiny result means the API changed or failed
        sys.exit(f"Only {len(items)} items scraped; refusing to publish. Last good site stays live.")
    items = order_items(items, fetch_recent_ids())
    cache = json.loads(MATCHES.read_text()) if MATCHES.exists() else {}
    metas, unmatched = build_catalogue(items, cache, lambda t, y: tmdb_search(t, y, key))
    MATCHES.write_text(json.dumps(cache, indent=0, sort_keys=True))
    write_site(metas)
    Path("unmatched.txt").write_text("\n".join(sorted(unmatched)))
    print(f"{len(items)} scraped, {len(metas)} published, {len(unmatched)} unmatched")


if __name__ == "__main__":
    main()
