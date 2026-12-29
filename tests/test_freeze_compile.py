"""Hermetic checks for freeze.py: must compile, sitemap writer must be sound.

Importing freeze.py pulls Flask / Frozen-Flask / app.py (and would touch digests/).
We therefore always py_compile, and exercise _write_sitemap_xml / robots via AST
extraction so the suite stays hermetic (no network, no digests/).
"""
from __future__ import annotations

import ast
import fcntl
import py_compile
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]  # repo root (tests/ moved, 2026-11-24)
FREEZE_PY = ROOT / "freeze.py"


def test_freeze_py_compiles():
    py_compile.compile(str(FREEZE_PY), doraise=True)


def _ns_from_freeze(*names: str) -> dict:
    """Exec selected freeze.py defs/assigns into a minimal namespace."""
    tree = ast.parse(FREEZE_PY.read_text(encoding="utf-8"), filename=str(FREEZE_PY))
    wanted = set(names)
    body = [
        node
        for node in tree.body
        if (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in wanted)
        or (isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id in wanted for t in node.targets
        ))
        or (isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in wanted)
    ]
    missing = wanted - {
        n.name if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) else (
            n.targets[0].id if isinstance(n, ast.Assign) else n.target.id
        )
        for n in body
    }
    # Assign targets may be multiple; recompute missing carefully
    found: set[str] = set()
    for n in body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found.add(n.name)
        elif isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    found.add(t.id)
        elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
            found.add(n.target.id)
    missing = wanted - found
    if missing:
        raise AssertionError(f"freeze.py missing symbols: {sorted(missing)}")
    mod = ast.Module(body=body, type_ignores=[])
    ast.fix_missing_locations(mod)
    ns: dict = {"Path": Path}
    # PUBLIC is referenced by the writers; tests monkeypatch it after load.
    ns["PUBLIC"] = Path("/nonexistent-public-for-freeze-tests")
    exec(compile(mod, str(FREEZE_PY), "exec"), ns)
    return ns


_SITEMAP_NAMES = ("_SITEMAP_PROMOTED_PREFIXES", "_sitemap_path", "_write_sitemap_xml")
_SM_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"


def _run_sitemap(tmp_path, monkeypatch, urls):
    ns = _ns_from_freeze(*_SITEMAP_NAMES)
    monkeypatch.setitem(ns, "PUBLIC", tmp_path)
    write = ns["_write_sitemap_xml"]
    # Call with explicit globals so PUBLIC lookup hits our tmp_path
    write.__globals__.update(ns)
    write(urls)
    text = (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    root = ET.fromstring(text)
    locs = [u.find(f"{{{_SM_NS}}}loc").text for u in root.findall(f"{{{_SM_NS}}}url")]
    return text, locs


def test_write_sitemap_xml_valid(tmp_path, monkeypatch):
    urls = [
        "/t/abc123",
        "https://readoutrussia.russkysong.com/d/xyz",
        "t/dup",
        "/t/abc123",  # duplicate path form
        "/",
    ]
    text, locs = _run_sitemap(tmp_path, monkeypatch, urls)
    assert text.startswith("<?xml")
    assert "<urlset" in text
    # No accidental raw-newline join damage: every URL entry is a single line
    for line in text.splitlines():
        if "<url>" in line:
            assert "</url>" in line, f"broken url line: {line!r}"

    # Home always first, even when Freezer yields it late (it returns an unordered set)
    assert locs[0] == "https://readoutrussia.russkysong.com/"
    # /t/<id> and /d/<id> are promoted to <id>/index.html; Pages serves <id>/ and
    # 308s the slashless form, so the sitemap must list the final (slash) URL.
    assert "https://readoutrussia.russkysong.com/t/abc123/" in locs
    assert "https://readoutrussia.russkysong.com/d/xyz/" in locs
    assert "https://readoutrussia.russkysong.com/t/dup/" in locs
    assert len(locs) == len(set(locs)) == 4


def test_sitemap_excludes_non_canonical_and_non_html(tmp_path, monkeypatch):
    """Regression: live sitemap (deploy a21c0dd) listed 4170 URLs incl. /c/ octet-stream
    fragments, /content/*.md, legacy /digest|/transcript/<rel>, JSON feeds, /status,
    /static/ assets, and 1385 slashless /t|/d URLs that 308."""
    urls = [
        "/",
        "/t/aa11", "/d/bb22",
        "/c/bb22",
        "/content/2025-11-18/midru_Вступительное_слово_20260622_1016.md",
        "/digest/2025-10-01/midru_x.md",
        "/transcript/2025-12-24/midru_y.md",
        "/digests-index-youtube.json", "/topics.json", "/keyword-map.json",
        "/status", "/static/app.css", "/static/og.png",
        "/youtube/", "/articles/",  # canonical -> /
        "https://example.com/t/zz",  # off-host
        "/t/foo.json",
    ]
    _, locs = _run_sitemap(tmp_path, monkeypatch, urls)
    assert locs == [
        "https://readoutrussia.russkysong.com/",
        "https://readoutrussia.russkysong.com/d/bb22/",
        "https://readoutrussia.russkysong.com/t/aa11/",
    ]


def test_sitemap_locs_are_escaped_ascii(tmp_path, monkeypatch):
    urls = ["/t/a&b", "/d/Вступ"]
    text, locs = _run_sitemap(tmp_path, monkeypatch, urls)
    text.encode("ascii")  # every loc percent-encoded / entity-escaped
    assert "&amp;" in text and "a&b" not in text
    assert "https://readoutrussia.russkysong.com/t/a&b/" in locs  # ET un-escapes &amp;
    assert "https://readoutrussia.russkysong.com/d/%D0%92%D1%81%D1%82%D1%83%D0%BF/" in locs


def test_write_robots_txt(tmp_path, monkeypatch):
    ns = _ns_from_freeze("_ROBOTS_TXT", "_write_robots_txt")
    monkeypatch.setitem(ns, "PUBLIC", tmp_path)
    write = ns["_write_robots_txt"]
    write.__globals__.update(ns)
    write()
    robots = (tmp_path / "robots.txt").read_text(encoding="utf-8")
    assert "User-agent: *" in robots
    assert "Sitemap: https://readoutrussia.russkysong.com/sitemap.xml" in robots


def test_sitemap_lists_topic_pages(tmp_path, monkeypatch):
    _, locs = _run_sitemap(tmp_path, monkeypatch, ["/", "/topics/", "/topics/ai/", "/topics.json"])
    assert locs == [
        "https://readoutrussia.russkysong.com/",
        "https://readoutrussia.russkysong.com/topics/",
        "https://readoutrussia.russkysong.com/topics/ai/",
    ]


def test_second_freeze_in_the_same_folder_is_refused(tmp_path):
    ns = _ns_from_freeze("_take_lock")
    ns.update(fcntl=fcntl, LOCK=tmp_path / ".freeze.lock")
    first = ns["_take_lock"]()
    with pytest.raises(SystemExit, match="another freeze.py is running"):
        ns["_take_lock"]()
    first.close()  # the first run ends, so the next one may start
    ns["_take_lock"]().close()


def _check_pages(n_t, n_d, items, with_transcript):
    ns = _ns_from_freeze("_check_pages")
    ns.update(_load_index=lambda: items, has_backfill_transcript=lambda source, rel: rel in with_transcript)
    ns["_check_pages"](n_t, n_d)


def test_build_without_summary_or_transcript_pages_fails():
    """Regression: on 2026-11-30 a clobbered freeze printed /t×0 /d×0, exited 0 and was deployed."""
    items = [{"rel": "a.md"}, {"rel": "b.md", "source": "youtube"}]
    with pytest.raises(SystemExit, match=r"/t×0 \(index has 1\), /d×0 \(index has 2\)"):
        _check_pages(0, 0, items, {"a.md"})
    with pytest.raises(SystemExit, match=r"broken build, do not deploy: /d×0"):
        _check_pages(1, 0, items, {"a.md"})
    _check_pages(1, 2, items, {"a.md"})  # a whole build passes
    _check_pages(0, 2, items, set())     # a corpus with no transcripts yet is not an error
