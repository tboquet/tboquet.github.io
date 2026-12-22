import datetime as dt
import xml.etree.ElementTree as ET
from pathlib import Path

from typer.testing import CliRunner

from mosaic import cli
from mosaic.calendar import merge
from mosaic.svg import SCALES, auto_style, level, render

D = dt.date
NS = "{http://www.w3.org/2000/svg}"


def _day_rects(svg: str) -> list[ET.Element]:
    return [r for r in ET.fromstring(svg).findall(f"{NS}rect") if r.find(f"{NS}title") is not None]


def test_levels_follow_quartiles() -> None:
    cuts = (1, 2, 5)
    assert [level(n, cuts) for n in (0, 1, 2, 3, 9)] == [0, 1, 2, 3, 4]


def test_light_uses_githubs_green_scale_and_gitlabs_labels() -> None:
    github = {D(2026, 1, 4) + dt.timedelta(days=i): i + 1 for i in range(8)}  # 1..8, then an empty day
    days = merge(github, {D(2026, 1, 11): 2}, D(2026, 1, 4), D(2026, 1, 12))
    svg = render(days, "light")
    rects = _day_rects(svg)
    assert len(rects) == 9
    assert rects[7].get("fill") == SCALES["light"][4]  # busiest day (8 + 2): darkest green
    assert rects[0].get("fill") == SCALES["light"][1]  # quietest active day: lightest green
    assert rects[8].get("fill") == SCALES["light"][0]  # empty day
    root = ET.fromstring(svg)
    assert {"Mon", "Wed", "Fri", "Less", "More"} <= {t.text for t in root.findall(f"{NS}text")}
    assert "38 contributions" in (root.get("aria-label") or "")


def test_sunday_starts_the_first_row() -> None:
    monday = merge({}, {}, D(2026, 1, 5), D(2026, 1, 5))
    rect = _day_rects(render(monday, "dark"))[0]
    assert rect.get("y") == "32"  # second row: 18 + (11 + 3)


def test_auto_theme_uses_classes_and_one_known_stylesheet() -> None:
    days = merge({D(2026, 1, 4): 2}, {}, D(2026, 1, 4), D(2026, 1, 5))
    svg = render(days, "auto")
    root = ET.fromstring(svg)
    style = root.find(f"{NS}style")
    assert style is not None and style.text == auto_style()
    assert all(
        r.get("class", "").startswith("l") and r.get("fill") is None for r in root.findall(f"{NS}rect")
    )
    for banned in ("<script", "href", "<foreignObject", "<image", "url(", "@import"):
        assert banned not in svg


def test_svg_command_writes_all_themes(tmp_path: Path) -> None:
    snap = tmp_path / "s.json"
    snap.write_text(
        '{"generated_at":"2026-01-02T00:00:00Z","start":"2026-01-01","end":"2026-01-01","sources":[],'
        '"days":[{"date":"2026-01-01","github":1,"gitlab":0}]}'
    )
    res = CliRunner().invoke(cli.app, ["svg", str(snap), "--out-dir", str(tmp_path / "out")])
    assert res.exit_code == 0, res.output
    for name in ("mosaic.svg", "mosaic-dark.svg", "mosaic-auto.svg"):
        assert (tmp_path / "out" / name).is_file()


def test_auto_stylesheet_is_the_one_the_profile_checker_accepts() -> None:
    # tboquet/tboquet/.github/scripts/check_svg.py holds this same text; change both together.
    assert auto_style() == (
        ".l0{fill:#ebedf0}.l1{fill:#9be9a8}.l2{fill:#40c463}.l3{fill:#30a14e}.l4{fill:#216e39}.t{fill:#57606a}"
        "@media (prefers-color-scheme: dark){"
        ".l0{fill:#161b22}.l1{fill:#0e4429}.l2{fill:#006d32}.l3{fill:#26a641}.l4{fill:#39d353}.t{fill:#8b949e}}"
    )
