# SBS On Demand for Stremio

Daily-updated Stremio catalogue of movies on SBS On Demand (Australia), for AIOmetadata's **Custom Manifest**.

- Scraper: [muhashi/sbs-on-demand-scraper](https://github.com/muhashi/sbs-on-demand-scraper), downloaded fresh on every run.
- `build.py` matches each title to TMDB (needs the `TMDB_API_KEY` repo secret) and writes `site/`.
- GitHub Pages serves it at `https://<owner>.github.io/sbsondemand-stremio/manifest.json`.
- `matches.json` caches title matches, so only new titles are looked up each day.
