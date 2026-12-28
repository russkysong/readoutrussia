"""crawl_site_corpus.parse_page: sections -> themes, q-ru/q-en -> quotes.

main(): the snapshot JSON plus a sibling .json.gz of the same bytes.
"""
import gzip
import json

from scripts.devtools.crawl_site_corpus import main, parse_page

PAGE = """
<section class="theme" id="theme-1">
  <h3 class="theme-title">1. Dialogue on equal footing</h3>
  <div class="theme-grid">
    <p class="s-ru" data-lang="RU">Россия готова к диалогу.</p>
    <p class="s-en" data-lang="EN">Russia is ready for dialogue.</p>
    <div class="x-col x-ru" data-lang="RU">
      <div class="x-label">Ключевой обмен</div>
      <div class="x-turn x-q"><span class="x-role">Q</span><span class="x-text">О чём?</span></div>
      <div class="x-turn x-a"><span class="x-role">A</span><span class="x-text">О равноправии.</span></div>
    </div>
    <blockquote class="q-ru" data-lang="RU">Мы готовы к диалогу.</blockquote>
    <blockquote class="q-en" data-lang="EN">We are ready for dialogue.</blockquote>
  </div>
</section>
<section class="theme" id="theme-2">
  <h3 class="theme-title">2. Treaty</h3>
  <p class="s-ru" data-lang="RU">Договор истекает.</p>
  <p class="s-en" data-lang="EN">The treaty expires.</p>
  <blockquote class="q-ru" data-lang="RU">СНВ-3 истекает.</blockquote>
</section>
"""


def test_parse_page_extracts_themes_and_quote_pairs():
    d = parse_page(PAGE)
    assert [t["n"] for t in d["themes"]] == [1, 2]
    assert d["themes"][0]["title"] == "1. Dialogue on equal footing"
    assert d["themes"][0]["ru"] == "Россия готова к диалогу."
    assert d["themes"][0]["en"] == "Russia is ready for dialogue."
    assert d["quotes"] == [["Мы готовы к диалогу.", "We are ready for dialogue."],
                           ["СНВ-3 истекает.", ""]]


def test_parse_page_without_sections_is_empty():
    d = parse_page("<main>nothing</main>")
    assert d == {"themes": [], "quotes": []}


def test_main_writes_snapshot_and_sibling_gz(tmp_path, monkeypatch):
    out = tmp_path / "snapshot.json"
    monkeypatch.setattr(
        "scripts.devtools.crawl_site_corpus.fetch",
        lambda url, **kw: json.dumps({"count": 0, "items": []})
        if url.endswith(".json") else PAGE)
    monkeypatch.setattr("sys.argv", ["crawl_site_corpus.py", "--out", str(out)])
    assert main() == 0
    snap = json.loads(out.read_text(encoding="utf-8"))
    assert snap["count"] == 0
    gz = out.with_suffix(out.suffix + ".gz")
    assert gz.exists(), "main() must write a .json.gz sibling"
    assert gzip.decompress(gz.read_bytes()) == out.read_bytes()