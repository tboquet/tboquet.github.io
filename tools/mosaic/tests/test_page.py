import datetime as dt
import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from mosaic import cli
from mosaic.models import Day
from mosaic.page import NO_DAY, stamp_html, stamp_sitemap, summarize

runner = CliRunner()

HTML = """<script type="application/ld+json">{"@type": "ProfilePage", "dateModified": "2000-01-01"}</script>
<span data-total>…</span>
<dd data-stat="github">-</dd><dd data-stat="gitlab">-</dd>
<dd data-stat="streak">-</dd><dd data-stat="busiest">-</dd>
<p>© <span data-year>2000</span> Thomas Boquet</p>"""
SITEMAP = "<url><loc>https://tboquet.github.io/</loc><lastmod>2000-01-01</lastmod></url>"


def _days() -> list[Day]:
    counts = [(1, 0), (0, 2), (0, 0), (900, 400), (3, 0)]
    start = dt.date(2026, 12, 1)
    return [Day(date=start + dt.timedelta(i), github=g, gitlab=gl) for i, (g, gl) in enumerate(counts)]


def test_summarize_matches_the_page_script() -> None:
    s = summarize(_days())
    assert (s.github, s.gitlab, s.total, s.streak) == (904, 402, 1306, 2)
    assert s.busiest is not None and s.busiest.date == dt.date(2026, 12, 4)


def test_stamp_html_fills_numbers_and_date() -> None:
    out = stamp_html(HTML, _days(), dt.date(2027, 1, 2), 2027)
    assert "<span data-total>1,306</span>" in out
    assert '<dd data-stat="github">904</dd>' in out
    assert '<dd data-stat="gitlab">402</dd>' in out
    assert '<dd data-stat="streak">2 days</dd>' in out
    assert '<dd data-stat="busiest">Dec 4 · 1,300</dd>' in out
    assert '"dateModified": "2027-01-02"' in out
    assert "<span data-year>2027</span>" in out


def test_empty_year_reads_as_zero() -> None:
    days = [Day(date=dt.date(2026, 12, 1), github=0, gitlab=0)]
    out = stamp_html(HTML, days, dt.date(2027, 1, 2), 2027)
    assert '<dd data-stat="streak">0 days</dd>' in out
    assert f'<dd data-stat="busiest">{NO_DAY}</dd>' in out


def test_missing_marker_fails() -> None:
    with pytest.raises(ValueError, match="data-total"):
        stamp_html(HTML.replace("data-total", "data-sum"), _days(), dt.date(2027, 1, 2), 2027)


def test_stamp_sitemap() -> None:
    assert "<lastmod>2027-01-02</lastmod>" in stamp_sitemap(SITEMAP, dt.date(2027, 1, 2))


def test_page_command_edits_files(tmp_path: Path) -> None:
    snap = {
        "generated_at": "2027-01-02T00:00:00Z",
        "start": "2026-12-01",
        "end": "2026-12-05",
        "sources": [],
        "days": [d.model_dump(mode="json") for d in _days()],
    }
    (tmp_path / "s.json").write_text(json.dumps(snap))
    (tmp_path / "index.html").write_text(HTML)
    (tmp_path / "sitemap.xml").write_text(SITEMAP)
    result = runner.invoke(
        cli.app,
        [
            "page",
            str(tmp_path / "s.json"),
            "--html",
            str(tmp_path / "index.html"),
            "--sitemap",
            str(tmp_path / "sitemap.xml"),
            "--modified",
            "2027-01-02",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "<span data-total>1,306</span>" in (tmp_path / "index.html").read_text()
    assert "<lastmod>2027-01-02</lastmod>" in (tmp_path / "sitemap.xml").read_text()
