"""Pure rendering of a snapshot as a static SVG mosaic, for the GitHub profile README."""

from collections.abc import Sequence
from typing import Final, Literal

from mosaic.models import Day

type Theme = Literal["light", "dark", "auto"]
type Rgb = tuple[int, int, int]

CELL: Final[int] = 10
GAP: Final[int] = 3
MARGIN: Final[int] = 2
CAPTION_H: Final[int] = 22

# Same palette as assets/site.css.
PALETTES: Final[dict[Theme, dict[str, Rgb]]] = {
    "light": {"gh": (43, 89, 195), "gl": (226, 85, 44), "empty": (230, 228, 220), "ink": (85, 84, 79)},
    "dark": {"gh": (111, 149, 240), "gl": (240, 120, 79), "empty": (29, 29, 27), "ink": (163, 161, 153)},
    # Reads on both light and dark backgrounds: strength is opacity, not a blend with the page colour.
    "auto": {"gh": (72, 118, 222), "gl": (234, 104, 60), "empty": (128, 128, 128), "ink": (128, 128, 128)},
}
AUTO_EMPTY_OPACITY: Final[float] = 0.2


def _mix(a: Rgb, b: Rgb, t: float) -> Rgb:
    return (round(a[0] + (b[0] - a[0]) * t), round(a[1] + (b[1] - a[1]) * t), round(a[2] + (b[2] - a[2]) * t))


def _levels(totals: Sequence[int]) -> tuple[int, int, int]:
    """Quartile cut points of active days, as on the page, so one huge day doesn't wash out the year."""
    active = sorted(n for n in totals if n > 0)
    if not active:
        return (0, 0, 0)
    a, b, c = (active[min(len(active) - 1, int(p * len(active)))] for p in (0.25, 0.5, 0.75))
    return (a, b, c)


def _level(n: int, cuts: tuple[int, int, int]) -> float:
    if n <= 0:
        return 0.0
    if n <= cuts[0]:
        return 0.32
    if n <= cuts[1]:
        return 0.52
    if n <= cuts[2]:
        return 0.74
    return 1.0


def render(days: Sequence[Day], theme: Theme) -> str:
    """Weeks run left to right, Sunday on top; hue is the GitHub/GitLab mix, strength the day's total."""
    pal = PALETTES[theme]
    cuts = _levels([d.github + d.gitlab for d in days])
    pad = (days[0].date.weekday() + 1) % 7 if days else 0  # Sunday-first rows
    weeks = (pad + len(days) + 6) // 7
    width = MARGIN * 2 + weeks * (CELL + GAP) - GAP
    grid_h = MARGIN * 2 + 7 * (CELL + GAP) - GAP
    rects: list[str] = []
    for i, d in enumerate(days):
        slot = pad + i
        x = MARGIN + (slot // 7) * (CELL + GAP)
        y = MARGIN + (slot % 7) * (CELL + GAP)
        total = d.github + d.gitlab
        opacity = ""
        if total == 0:
            color = pal["empty"]
            if theme == "auto":
                opacity = f' fill-opacity="{AUTO_EMPTY_OPACITY}"'
        else:
            hue = _mix(pal["gh"], pal["gl"], d.gitlab / total)
            if theme == "auto":
                color, opacity = hue, f' fill-opacity="{_level(total, cuts)}"'
            else:
                color = _mix(pal["empty"], hue, _level(total, cuts))
        title = f"{d.date.isoformat()}: {d.github} GitHub, {d.gitlab} GitLab"
        rects.append(
            f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="1" fill="rgb{color}"{opacity}>'
            f"<title>{title}</title></rect>"
        )
    total = sum(d.github + d.gitlab for d in days)
    caption = f"{total:,} contributions in the last year · GitHub and GitLab"
    # No grey works on both GitHub themes at text contrast, so the theme-neutral image has no
    # caption line; the README carries the words and the image keeps them as its accessible name.
    show_caption = theme != "auto"
    height = grid_h + (CAPTION_H if show_caption else 0)
    text = (
        f'<text x="{MARGIN}" y="{grid_h + 15}" fill="rgb{pal["ink"]}" '
        'font-family="ui-monospace, SFMono-Regular, Menlo, Consolas, monospace" font-size="11">'
        f"{caption}</text>"
        if show_caption
        else ""
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" '
        f'role="img" aria-label="{caption}">'
        f"<title>{caption}</title>" + "".join(rects) + text + "</svg>\n"
    )
