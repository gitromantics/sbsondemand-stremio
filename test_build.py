import json
import build


def items(n):
    return [{"id": f"s{i}", "title": f"Film {i}", "releaseYear": 2000 + i % 20,
             "genres": ["Drama"], "description": "d"} for i in range(n)]


def test_pages_and_matching(tmp_path):
    cache = {}
    metas, unmatched = build.build_catalogue(items(250), cache, lambda t, y: None if t == "Film 3" else int(t.split()[1]) + 1000)
    assert len(metas) == 249 and unmatched == ["Film 3 (2003)"]
    build.write_site(metas, tmp_path)
    m = json.loads((tmp_path / "manifest.json").read_text())
    assert m["catalogs"][0]["id"] == "sbs-movies" and "tmdb:" in m["idPrefixes"]
    base = tmp_path / "catalog/movie"
    assert len(json.loads((base / "sbs-movies.json").read_text())["metas"]) == 100
    assert len(json.loads((base / "sbs-movies/skip=200.json").read_text())["metas"]) == 49
    assert json.loads((base / "sbs-movies/skip=300.json").read_text())["metas"] == []


def test_cache_is_reused():
    cache = {"s0": {"tmdb": 5}}
    calls = []
    build.build_catalogue(items(2), cache, lambda t, y: calls.append(t) or 9)
    assert calls == ["Film 1"]


def test_newest_first_order():
    its = [{"id": "a", "availability": {"start": "2026-01-01"}},
           {"id": "b", "availability": {"start": "2026-03-01"}},
           {"id": "c", "availability": {"start": "2026-02-01"}},
           {"id": "d", "availability": {"start": "2020-01-01"}}]
    # SBS's own list wins (d, then a); the rest follow by date, newest first
    assert [i["id"] for i in build.order_items(its, ["d", "a"])] == ["d", "a", "b", "c"]
    assert [i["id"] for i in build.order_items(its, [])] == ["b", "c", "a", "d"]


def test_load_items_from_json(tmp_path):
    p = tmp_path / "items.json"
    p.write_text(json.dumps(items(2)))
    assert len(build.load_items(p)) == 2
