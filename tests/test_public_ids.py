#!/usr/bin/env python3
"""Short public digest ids — no path/title leak in the address bar."""
from app import app, digest_public_id, _load_index, _rel_from_public_id


def test_id_stable_and_short():
    rel = "2026-07-09/mfa_africa_trip_roundup_20260709.md"
    a = digest_public_id(rel)
    b = digest_public_id(rel)
    assert a == b
    assert len(a) == 10
    assert a.isalnum()
    assert "/" not in a
    assert "mfa" not in a


def test_roundtrip_live_index():
    items = _load_index()
    assert items
    it = items[0]
    assert it["id"] == digest_public_id(it["rel"])
    assert _rel_from_public_id(it["id"]) == it["rel"]


def test_content_by_id_route():
    items = _load_index()
    it = items[0]
    c = app.test_client()
    r = c.get("/c/" + it["id"])
    assert r.status_code == 200
    assert b"digest-meta" in r.data or b"theme" in r.data or len(r.data) > 100


def test_index_uses_short_query():
    c = app.test_client()
    r = c.get("/youtube/")
    html = r.data.decode()
    assert "?d=" in html
    assert "data-id=" in html
    # Should not put full .md paths in href query for list items
    assert 'href="?item=' not in html


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("OK", name)
    print("PASS")
