"""Pure rendering of a snapshot as a static SVG calendar for the GitHub profile README.

GitLab's calendar layout, in GitHub's green scale.
"""

from collections.abc import Sequence
from typing import Final, Literal

from mosaic.models import Day

type Theme = Literal["light", "dark", "auto"]
type Scheme = Literal["light", "dark"]

CELL: Final[int] = 11
GAP: Final[int] = 3
STEP: Final[int] = CELL + GAP
LEFT: Final[int] = 30  # weekday label column
TOP: Final[int] = 18  # month label row
LEGEND_H: Final[int] = 24
FONT: Final[str] = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
WEEKDAYS: Final[tuple[tuple[int, str], ...]] = ((1, "Mon"), (3, "Wed"), (5, "Fri"))

# GitHub's contribution scale, empty day first; the same values as assets/site.css.
SCALES: Final[dict[Scheme, tuple[str, ...]]] = {
    "light": ("#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"),
    "dark": ("#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"),
}
INK: Final[dict[Scheme, str]] = {"light": "#57606a", "dark": "#8b949e"}


def render(days: Sequence[Day], theme: Theme) -> str:
    """Weeks run left to right, Sunday on top; colour is the day's GitHub + GitLab total."""
    cuts = _cuts([d.github + d.gitlab for d in days])
    pad = (days[0].date.weekday() + 1) % 7 if days else 0  # Sunday-first rows
    weeks = (pad + len(days) + 6) // 7
    width = LEFT + weeks * STEP - GAP
    grid_bottom = TOP + 7 * STEP - GAP
    height = grid_bottom + LEGEND_H

    parts = _month_labels(days, theme, pad, weeks)
    parts.extend(_text(theme, 0, TOP + row * STEP + CELL - 2, name) for row, name in WEEKDAYS)
    for i, d in enumerate(days):
        slot = pad + i
        title = f"{d.date.isoformat()}: {d.github} GitHub, {d.gitlab} GitLab"
        parts.append(
            f'<rect x="{LEFT + (slot // 7) * STEP}" y="{TOP + (slot % 7) * STEP}" width="{CELL}" '
            f'height="{CELL}" rx="2" {_paint(theme, level(d.github + d.gitlab, cuts))}>'
            f"<title>{title}</title></rect>"
        )
    parts.extend(_legend(theme, width, grid_bottom + 10))

    total = sum(d.github + d.gitlab for d in days)
    caption = f"{total:,} contributions in the last year · GitHub and GitLab"
    style = f"<style>{auto_style()}</style>" if theme == "auto" else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{caption}">'
        f"<title>{caption}</title>{style}" + "".join(parts) + "</svg>\n"
    )


def level(n: int, cuts: tuple[int, int, int]) -> int:
    """0 for an empty day, then 1 to 4 by quartile."""
    if n <= 0:
        return 0
    if n <= cuts[0]:
        return 1
    if n <= cuts[1]:
        return 2
    if n <= cuts[2]:
        return 3
    return 4


def auto_style() -> str:
    """The "auto" image's stylesheet. tboquet/tboquet's checker accepts only this exact text."""
    light, dark = (
        "".join(f".l{i}{{fill:{c}}}" for i, c in enumerate(SCALES[s])) + f".t{{fill:{INK[s]}}}"
        for s in ("light", "dark")
    )
    return f"{light}@media (prefers-color-scheme: dark){{{dark}}}"


def _cuts(totals: Sequence[int]) -> tuple[int, int, int]:
    """Quartile cut points of active days, as on the page, so one huge day doesn't wash out the year."""
    active = sorted(n for n in totals if n > 0)
    if not active:
        return (0, 0, 0)
    a, b, c = (active[min(len(active) - 1, int(p * len(active)))] for p in (0.25, 0.5, 0.75))
    return (a, b, c)


def _month_labels(days: Sequence[Day], theme: Theme, pad: int, weeks: int) -> list[str]:
    """A label over each week that starts a new month, dropping one that would crowd the next."""
    last_month, last_at = -1, -10
    labels: dict[int, str] = {}
    for w in range(weeks - 1):
        first = days[max(0, w * 7 - pad)].date
        if first.month == last_month:
            continue
        if w - last_at < 3:
            labels.pop(last_at, None)
        labels[w] = first.strftime("%b")
        last_month, last_at = first.month, w
    return [_text(theme, LEFT + w * STEP, TOP - 6, name) for w, name in labels.items()]


def _legend(theme: Theme, width: int, y: int) -> list[str]:
    """Less, five squares, More, right-aligned under the grid."""
    more_x = width - 30  # "More" in 10px monospace is about 26px wide
    first_square = more_x - 6 - 5 * STEP
    squares = [
        f'<rect x="{first_square + lvl * STEP}" y="{y}" width="{CELL}" height="{CELL}" rx="2" '
        f"{_paint(theme, lvl)}/>"
        for lvl in range(5)
    ]
    return [
        _text(theme, first_square - 30, y + CELL - 2, "Less"),
        *squares,
        _text(theme, more_x, y + CELL - 2, "More"),
    ]


def _paint(theme: Theme, lvl: int) -> str:
    return f'class="l{lvl}"' if theme == "auto" else f'fill="{SCALES[theme][lvl]}"'


def _ink(theme: Theme) -> str:
    return 'class="t"' if theme == "auto" else f'fill="{INK[theme]}"'


def _text(theme: Theme, x: int, y: int, body: str) -> str:
    return f'<text x="{x}" y="{y}" {_ink(theme)} font-family="{FONT}" font-size="10">{body}</text>'
