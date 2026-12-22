"""Pure rendering of a snapshot as a static SVG calendar, for the GitHub profile README.

The layout follows GitLab's contribution calendar (month labels on top, Mon/Wed/Fri on the left,
a Less-to-More legend) and the colours follow GitHub's green scale, so the image sits well next
to GitHub's own calendar on the profile.
"""

from collections.abc import Sequence
from typing import Final, Literal

from mosaic.models import Day

type Theme = Literal["light", "dark", "auto"]

CELL: Final[int] = 11
GAP: Final[int] = 3
LEFT: Final[int] = 30  # weekday label column
TOP: Final[int] = 18  # month label row
LEGEND_H: Final[int] = 24
FONT: Final[str] = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

# GitHub's contribution scale, empty day first; the same values as assets/site.css.
SCALES: Final[dict[str, tuple[str, ...]]] = {
    "light": ("#ebedf0", "#9be9a8", "#40c463", "#30a14e", "#216e39"),
    "dark": ("#161b22", "#0e4429", "#006d32", "#26a641", "#39d353"),
}
INK: Final[dict[str, str]] = {"light": "#57606a", "dark": "#8b949e"}

# The "auto" image switches with the viewer's colour scheme. tboquet/tboquet's checker accepts
# exactly this stylesheet and nothing else, so change both together.
AUTO_STYLE: Final[str] = (
    ".l0{fill:#ebedf0}.l1{fill:#9be9a8}.l2{fill:#40c463}.l3{fill:#30a14e}.l4{fill:#216e39}.t{fill:#57606a}"
    "@media (prefers-color-scheme: dark){"
    ".l0{fill:#161b22}.l1{fill:#0e4429}.l2{fill:#006d32}.l3{fill:#26a641}.l4{fill:#39d353}.t{fill:#8b949e}}"
)


def _cuts(totals: Sequence[int]) -> tuple[int, int, int]:
    """Quartile cut points of active days, as on the page, so one huge day doesn't wash out the year."""
    active = sorted(n for n in totals if n > 0)
    if not active:
        return (0, 0, 0)
    a, b, c = (active[min(len(active) - 1, int(p * len(active)))] for p in (0.25, 0.5, 0.75))
    return (a, b, c)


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


def _paint(theme: Theme, lvl: int) -> str:
    return f'class="l{lvl}"' if theme == "auto" else f'fill="{SCALES[theme][lvl]}"'


def _ink(theme: Theme) -> str:
    return 'class="t"' if theme == "auto" else f'fill="{INK[theme]}"'


def _text(theme: Theme, x: int, y: int, body: str) -> str:
    return f'<text x="{x}" y="{y}" {_ink(theme)} font-family="{FONT}" font-size="10">{body}</text>'


def render(days: Sequence[Day], theme: Theme) -> str:
    """Weeks run left to right, Sunday on top; colour is the day's GitHub + GitLab total."""
    cuts = _cuts([d.github + d.gitlab for d in days])
    pad = (days[0].date.weekday() + 1) % 7 if days else 0  # Sunday-first rows
    weeks = (pad + len(days) + 6) // 7
    step = CELL + GAP
    width = LEFT + weeks * step - GAP
    grid_bottom = TOP + 7 * step - GAP
    height = grid_bottom + LEGEND_H
    parts: list[str] = []

    # Month labels over the first week that starts in a new month, skipping one that would crowd.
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
    parts.extend(_text(theme, LEFT + w * step, TOP - 6, name) for w, name in labels.items())

    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        parts.append(_text(theme, 0, TOP + row * step + CELL - 2, name))

    for i, d in enumerate(days):
        slot = pad + i
        x = LEFT + (slot // 7) * step
        y = TOP + (slot % 7) * step
        lvl = level(d.github + d.gitlab, cuts)
        title = f"{d.date.isoformat()}: {d.github} GitHub, {d.gitlab} GitLab"
        parts.append(
            f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" {_paint(theme, lvl)}>'
            f"<title>{title}</title></rect>"
        )

    # Legend, right-aligned under the grid: Less, five squares, More.
    legend_y = grid_bottom + 10
    more_x = width - 30  # "More" in a 10px monospace is about 26px wide
    first_square = more_x - 6 - 5 * step
    parts.append(_text(theme, first_square - 30, legend_y + CELL - 2, "Less"))
    for lvl in range(5):
        parts.append(
            f'<rect x="{first_square + lvl * step}" y="{legend_y}" width="{CELL}" height="{CELL}" rx="2" '
            f"{_paint(theme, lvl)}/>"
        )
    parts.append(_text(theme, more_x, legend_y + CELL - 2, "More"))

    total = sum(d.github + d.gitlab for d in days)
    caption = f"{total:,} contributions in the last year · GitHub and GitLab"
    style = f"<style>{AUTO_STYLE}</style>" if theme == "auto" else ""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{caption}">'
        f"<title>{caption}</title>{style}" + "".join(parts) + "</svg>\n"
    )
