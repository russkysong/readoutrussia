#!/usr/bin/env python3
"""Freeze the Flask tracker to static files in public/ for Cloudflare Pages.

Run:  python3 freeze.py    →  public/   →  npx wrangler pages deploy public
The SPA fetches short /c/<id> URLs; legacy /content/<rel> still freezes for
old links. ponytail: snapshot deploy — search/status stay inert statically.

After freeze, navigable short routes (/t/, /d/) are rewritten from extensionless
files into <id>/index.html so Cloudflare Pages serves text/html instead of
application/octet-stream (which forces a download in the browser).
"""
import fcntl
import os
import shutil
from pathlib import Path

from flask_frozen import Freezer
from app import app, _load_index, _topic_views
from transcript_view import has_backfill_transcript

app.config["FREEZER_DESTINATION"] = "public"
app.config["FREEZER_IGNORE_MISSING"] = True          # /status fetch etc. can 404 statically
app.config["FREEZER_REDIRECT_POLICY"] = "ignore"

freezer = Freezer(app)
PUBLIC = Path(__file__).parent / "public"
LOCK = Path(__file__).parent / ".freeze.lock"

# CF Pages: force HTML for navigable pages that Freezer wrote without .html
_HEADERS = """\
/*
  Strict-Transport-Security: max-age=31536000; includeSubDomains
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  X-Frame-Options: SAMEORIGIN
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()
  Content-Security-Policy: default-src 'self'; base-uri 'self'; form-action 'self'; object-src 'none'; script-src 'self' 'unsafe-inline' https://static.cloudflareinsights.com; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com data:; img-src 'self' data: blob: https:; connect-src 'self' https:; worker-src 'self' blob:; frame-src 'none'

/t/*
  Content-Type: text/html; charset=utf-8
/d/*
  Content-Type: text/html; charset=utf-8
/transcript/*
  Content-Type: text/html; charset=utf-8
/digest/*
  Content-Type: text/html; charset=utf-8

/.well-known/security.txt
  Content-Type: text/plain; charset=utf-8

/sitemap.xml
  Content-Type: application/xml; charset=utf-8

/robots.txt
  Content-Type: text/plain; charset=utf-8
"""

# The security contact comes from the environment so the address is not kept in code.
# Set READOUT_SECURITY_CONTACT (for example "mailto:you@example.org") before freezing.
_SECURITY_TXT = """\
Contact: {contact}
Preferred-Languages: en
Canonical: https://readoutrussia.russkysong.com/.well-known/security.txt
Expires: 2027-09-09T00:00:00.000Z
"""


@freezer.register_generator
def topic_page():
    _, views = _topic_views()
    for slug, view in views.items():
        if view["n_themes"]:
            yield {"slug": slug}


@freezer.register_generator
def content_by_id():
    for it in _load_index():
        yield {"pid": it["id"]}


@freezer.register_generator
def digest_by_id():
    for it in _load_index():
        yield {"pid": it["id"]}


@freezer.register_generator
def transcript_by_id():
    for it in _load_index():
        if has_backfill_transcript(it.get("source", ""), it["rel"]):
            yield {"pid": it["id"]}


@freezer.register_generator
def transcript_legacy():
    for it in _load_index():
        if has_backfill_transcript(it.get("source", ""), it["rel"]):
            yield {"rel": it["rel"]}


@freezer.register_generator
def content():
    # legacy paths (roundups may still link here)
    for it in _load_index():
        yield {"rel": it["rel"]}


@freezer.register_generator
def digest():
    for it in _load_index():
        yield {"rel": it["rel"]}


def _promote_to_index_html(prefix: str) -> int:
    """public/<prefix>/<id> (file) → public/<prefix>/<id>/index.html."""
    root = PUBLIC / prefix
    if not root.is_dir():
        return 0
    n = 0
    for path in list(root.iterdir()):
        if not path.is_file() or path.suffix:
            continue
        tmp = path.with_name(path.name + ".__html__")
        path.rename(tmp)
        path.mkdir()
        tmp.rename(path / "index.html")
        n += 1
    return n


def _clear_promoted_dirs(prefix: str) -> None:
    """Remove <id>/index.html dirs so Freezer can rewrite extensionless files."""
    root = PUBLIC / prefix
    if not root.is_dir():
        return
    for path in list(root.iterdir()):
        if path.is_dir() and (path / "index.html").is_file():
            shutil.rmtree(path)


def _take_lock():
    """Hold an exclusive lock on LOCK for the whole run; a second freeze here exits.

    Two freezes in one folder delete each other's /d/ and /t/ pages: on 2026-11-30
    one finished with /t×0 /d×0 and that build went live. The OS releases the lock
    when the process ends, so a crashed run leaves nothing stale behind.
    """
    fh = open(LOCK, "w")
    try:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fh.close()
        raise SystemExit("another freeze.py is running in this folder; wait for it to finish, then run again.")
    return fh


def _check_pages(n_t: int, n_d: int) -> None:
    """Fail when the index has summaries or transcripts but public/ ended up with none."""
    items = _load_index()
    want = {
        "d": len(items),
        "t": sum(1 for it in items if has_backfill_transcript(it.get("source", ""), it["rel"])),
    }
    got = {"d": n_d, "t": n_t}
    missing = [f"/{p}×0 (index has {want[p]})" for p in ("t", "d") if want[p] and not got[p]]
    if missing:
        raise SystemExit("broken build, do not deploy: " + ", ".join(missing) + ". Run freeze.py again.")


def _check_quotes() -> None:
    """Fail before building when a digest quotes words its cached source does not have."""
    from quote_support import check_all

    root = Path(__file__).parent / "digests"
    results = check_all(root)
    bad = [(p, q) for p, _has_source, q in results if q]
    if bad:
        listed = "\n".join(f"  {p.relative_to(root)}: {len(q)}" for p, q in bad[:20])
        raise SystemExit(f"{len(bad)} digests have unsupported quotes, not building:\n{listed}\n"
                         "Fix them or run scripts/repair/drop_unsupported_quotes.py --apply.")
    unsourced = sum(not has for p, has, _q in results if not p.name.endswith("_core.md"))
    print(f"quotes checked: {len(results)} files, none unsupported; {unsourced} digests have no source to check")


def _drop_empty_positions() -> None:
    """The arms-control page stays off the site until a reviewed record exists."""
    from position_history import load_records

    records, _pending = load_records(drafts=False)
    if not records:
        shutil.rmtree(PUBLIC / "positions", ignore_errors=True)


def _write_headers() -> None:
    (PUBLIC / "_headers").write_text(_HEADERS, encoding="utf-8")


def _write_security_txt() -> None:
    well_known = PUBLIC / ".well-known"
    well_known.mkdir(parents=True, exist_ok=True)
    contact = os.environ.get("READOUT_SECURITY_CONTACT", "").strip()
    if not contact:
        raise SystemExit("READOUT_SECURITY_CONTACT is not set; security.txt needs a Contact line.")
    (well_known / "security.txt").write_text(_SECURITY_TXT.format(contact=contact), encoding="utf-8")


_ROBOTS_TXT = """User-agent: *
Allow: /

Sitemap: https://readoutrussia.russkysong.com/sitemap.xml
"""


def _write_robots_txt() -> None:
    """Real robots.txt — CF Pages otherwise SPA-falls-back HTML here."""
    (PUBLIC / "robots.txt").write_text(_ROBOTS_TXT, encoding="utf-8")


# Only canonical, indexable HTML pages belong in sitemap.xml. Freezer also
# returns raw fragments (/c/, octet-stream), legacy /content/*.md, legacy
# /digest|/transcript/<rel> duplicates, JSON feeds, /status and /static/ assets.
# /t/<id> and /d/<id> are promoted to <id>/index.html, so Pages serves them at
# <id>/ and 308-redirects the slashless form: list the trailing-slash URL.
_SITEMAP_PROMOTED_PREFIXES = ("/t/", "/d/")


def _sitemap_path(u: str) -> str | None:
    """Map a frozen URL to its canonical sitemap path, or None to skip it."""
    from urllib.parse import urlsplit

    base = "https://readoutrussia.russkysong.com"
    if u.startswith("http"):
        parts = urlsplit(u)
        if f"{parts.scheme}://{parts.netloc}" != base:
            return None
        path = parts.path or "/"
    else:
        path = u if u.startswith("/") else "/" + u
    path = path.split("?", 1)[0].split("#", 1)[0]
    if path == "/":
        return "/"
    if path.startswith("/topics/") and path.endswith("/"):
        return path
    for prefix in _SITEMAP_PROMOTED_PREFIXES:
        if path.startswith(prefix):
            pid = path[len(prefix):].strip("/")
            if pid and "/" not in pid and "." not in pid:
                return f"{prefix}{pid}/"
    return None


def _write_sitemap_xml(urls: list[str]) -> None:
    """Real sitemap.xml — without it, /sitemap.xml SPA-falls-back to HTML."""
    from urllib.parse import quote
    from xml.sax.saxutils import escape

    base = "https://readoutrussia.russkysong.com"
    paths = {p for p in (_sitemap_path(u) for u in urls) if p}
    paths.add("/")
    ordered = ["/"] + sorted(paths - {"/"})
    body = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path in ordered:
        loc = escape(base + quote(path, safe="/-._~!$&'()*+,;=:@%"))
        body.append(f"  <url><loc>{loc}</loc></url>")
    body.append("</urlset>")
    body.append("")
    (PUBLIC / "sitemap.xml").write_text("\n".join(body), encoding="utf-8")


if __name__ == "__main__":
    if not os.environ.get("READOUT_SECURITY_CONTACT", "").strip():
        raise SystemExit("READOUT_SECURITY_CONTACT is not set; security.txt needs a Contact line.")
    if not os.environ.get("READOUT_POSTHOG_KEY", "").strip():
        raise SystemExit("READOUT_POSTHOG_KEY is not set; the site would stop counting feature use.")
    _lock = _take_lock()
    _check_quotes()
    _clear_promoted_dirs("t")
    _clear_promoted_dirs("d")
    urls = freezer.freeze()
    n_t = _promote_to_index_html("t")
    n_d = _promote_to_index_html("d")
    _check_pages(n_t, n_d)
    _drop_empty_positions()
    _write_headers()
    _write_security_txt()
    _write_robots_txt()
    _write_sitemap_xml(list(urls) if urls is not None else [])
    print(f"frozen {len(urls)} urls → public/")
    print(f"promoted index.html: /t×{n_t} /d×{n_d}; wrote _headers + security.txt + robots.txt + sitemap.xml")
