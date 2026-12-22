import datetime as dt
import xml.etree.ElementTree as ET
from pathlib import Path

from typer.testing import CliRunner

from mosaic import cli
from mosaic.calendar import merge
from mosaic.svg import render

D = dt.date
NS = "{http://www.w3.org/2000/svg}"


def test_render_draws_one_square_per_day_with_mixed_hue() -> None:
    days = merge({D(2026, 1, 4): 2, D(2026, 1, 5): 1}, {D(2026, 1, 5): 1}, D(2026, 1, 4), D(2026, 1, 10))
    root = ET.fromstring(render(days, "light"))
    rects = root.findall(f"{NS}rect")
    assert len(rects) == 7
    fills = [r.get("fill") for r in rects]
    rgb = [tuple(int(v) for v in (f or "").removeprefix("rgb(").removesuffix(")").split(",")) for f in fills]
    assert rgb[0][2] > rgb[0][0]  # GitHub only: blue
    assert rgb[1][0] > rgb[0][0]  # half GitLab: pulled toward orange
    assert fills[2] == "rgb(230, 228, 220)"  # empty day
    assert "4 contributions" in (root.get("aria-label") or "")


def test_sunday_starts_the_first_row() -> None:
    monday = merge({}, {}, D(2026, 1, 5), D(2026, 1, 5))
    rect = ET.fromstring(render(monday, "dark")).find(f"{NS}rect")
    assert rect is not None
    assert rect.get("y") == "15"  # second row: 2 + (10 + 3)


def test_svg_command_writes_both_themes(tmp_path: Path) -> None:
    snap = tmp_path / "s.json"
    snap.write_text(
        '{"generated_at":"2026-01-02T00:00:00Z","start":"2026-01-01","end":"2026-01-01","sources":[],'
        '"days":[{"date":"2026-01-01","github":1,"gitlab":0}]}'
    )
    res = CliRunner().invoke(cli.app, ["svg", str(snap), "--out-dir", str(tmp_path / "out")])
    assert res.exit_code == 0, res.output
    assert (tmp_path / "out" / "mosaic.svg").is_file()
    assert (tmp_path / "out" / "mosaic-dark.svg").is_file()
    assert (tmp_path / "out" / "mosaic-auto.svg").is_file()


def test_auto_theme_uses_opacity_and_has_no_scripts_or_links() -> None:
    days = merge({D(2026, 1, 4): 2}, {}, D(2026, 1, 4), D(2026, 1, 5))
    svg = render(days, "auto")
    rects = ET.fromstring(svg).findall(f"{NS}rect")
    assert rects[0].get("fill-opacity") is not None
    assert rects[1].get("fill-opacity") == "0.2"
    for banned in ("<script", "href", "<foreignObject", "<image", "url("):
        assert banned not in svg
    assert ET.fromstring(svg).find(f"{NS}text") is None  # no caption: no grey reads on both themes
