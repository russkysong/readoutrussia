"""Feature-use counting is on only when a key is set, and never sends what a reader typed or read."""
from pathlib import Path

import pytest

from app import app

SCRIPT = (Path(__file__).parent.parent / "static/js/usage-counts.js").read_text(encoding="utf-8")


@pytest.mark.parametrize("path", ["/", "/topics/"])
def test_no_key_means_no_counting(monkeypatch, path):
    monkeypatch.delenv("READOUT_POSTHOG_KEY", raising=False)
    html = app.test_client().get(path).get_data(as_text=True)
    assert "usage-counts.js" not in html
    assert "PostHog" not in html


@pytest.mark.parametrize("path", ["/", "/topics/"])
def test_key_adds_script_and_footer_line(monkeypatch, path):
    monkeypatch.setenv("READOUT_POSTHOG_KEY", "phc_test")
    html = app.test_client().get(path).get_data(as_text=True)
    assert html.count('src="/static/js/usage-counts.js" data-key="phc_test"') == 1
    assert "feature use with PostHog" in html


def test_script_respects_opt_outs_and_marks_the_site():
    assert "globalPrivacyControl === true" in SCRIPT
    assert "doNotTrack === '1'" in SCRIPT
    assert "app: 'readoutrussia'" in SCRIPT
    assert "location.href" not in SCRIPT
