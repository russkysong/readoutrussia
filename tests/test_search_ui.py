#!/usr/bin/env python3
"""Balanced search polish: typeahead markup + digests-index famous parity."""
from app import _load_index, app


def test_search_suggest_markup():
    r = app.test_client().get("/youtube/")
    assert r.status_code == 200
    html = r.data.decode()
    assert 'id="search-suggest"' in html
    assert 'id="search-match-chip"' in html
    assert 'id="list-empty"' in html
    assert "SEARCH_KEYWORDS" in html
    assert "onSearchInput" in html
    assert "pickSuggest" in html
    assert 'placeholder="Search titles and topics"' in html
    assert "DIGEST_INDEX_URL" in html
    assert "bootDigestList" in html
    assert "/digests-index.json" in html  # one merged list (owner, 2026-11-24)


def test_server_q_preserves_search_box():
    items = [i for i in _load_index() if i.get("famous_labels")]
    assert items, "need at least one digest with famous labels"
    label = items[0]["famous_labels"][0]
    needle = label[: min(12, len(label))].strip()
    assert needle
    r = app.test_client().get("/youtube/", query_string={"q": needle})
    assert r.status_code == 200
    html = r.data.decode()
    assert f'value="{needle}"' in html or f"value='{needle}'" in html


def test_digests_index_carries_famous_and_filter_fields():
    items = [i for i in _load_index() if i["kind"] == "youtube"]
    assert items
    r = app.test_client().get("/digests-index-youtube.json")
    assert r.status_code == 200
    data = r.get_json()
    assert data["kind"] == "youtube"
    assert data["count"] == len(items)
    assert len(data["items"]) == len(items)
    row = data["items"][0]
    for key in ("id", "rel", "date", "title", "display_title", "categories",
                "format", "topics", "keywords", "has_famous", "length"):
        assert key in row
    famous = [i for i in data["items"] if i.get("has_famous")]
    assert famous, "index should include at least one famous digest"
    assert famous[0]["famous_labels"] or famous[0]["famous_snippets"]



def test_digest_list_skeleton_markup():
    """Sidebar shows DigestListSkeleton row bones while index hydrates."""
    from pathlib import Path
    r = app.test_client().get("/youtube/")
    assert r.status_code == 200
    html = r.data.decode()
    assert 'id="list-loading"' in html
    assert 'digest-list-skel' in html
    assert 'skel-digest-row' in html
    assert 'aria-busy="true"' in html
    assert 'aria-label="Loading"' in html
    assert "Loading digests" not in html
    assert html.count("skel-digest-row") == 6
    # Panel reading-pane skeleton helper kept
    assert "function skeletonHtml()" in html
    assert 'class="skel w40"' in html or "skel w40" in html
    css = (Path(__file__).resolve().parents[1] / "static/css/readout.css").read_text(encoding="utf-8")
    assert ".skel-digest-row" in css
    assert ".digest-list-skel" in css
    assert "prefers-reduced-motion" in css
    # Reduced-motion kills shimmer on .skel without dropping the global nuke
    assert "background-image: none" in css
    assert "animation-duration: 0.001ms" in css


def test_articles_index_route():
    r = app.test_client().get("/digests-index-articles.json")
    assert r.status_code == 200
    data = r.get_json()
    assert data["kind"] == "article"
    assert data["count"] == len(data["items"])


def test_one_merged_list():
    """Video and Articles are one list; old /youtube/ and /articles/ links still work."""
    import json
    c = app.test_client()
    for url in ("/", "/youtube/", "/articles/"):
        html = c.get(url).data.decode()
        assert ">Summaries</a>" in html and ">Video</a>" not in html and ">Articles</a>" not in html
        assert '"/digests-index.json"' in html
    merged = json.loads(c.get("/digests-index.json").data)
    yt = json.loads(c.get("/digests-index-youtube.json").data)["count"]
    art = json.loads(c.get("/digests-index-articles.json").data)["count"]
    assert merged["count"] == yt + art
    assert {i["kind"] for i in merged["items"]} == {"youtube", "article"}
