"""Fills the page's activity numbers, footer year and modified dates at build time.

The page's script draws the same numbers in the browser, from the same snapshot plus live GitHub
counts. Writing the snapshot's numbers into the HTML lets search engines, AI crawlers and agents that
read the page without running scripts see them too.
"""

import datetime as dt
import re
from typing import Final

from pydantic import BaseModel, ConfigDict

from mosaic.models import Day

NO_DAY: Final[str] = "\u2013"  # the en dash the page shows when there is no busiest day


def stamp_html(html: str, days: list[Day], modified: dt.date, year: int) -> str:
    """Fill the activity numbers, the footer year and the JSON-LD dateModified."""
    s = summarize(days)
    html = _sub(r"(<span data-total>)[^<]*(</span>)", f"{s.total:,}", html)
    html = _sub(r'(<dd data-stat="github">)[^<]*(</dd>)', f"{s.github:,}", html)
    html = _sub(r'(<dd data-stat="gitlab">)[^<]*(</dd>)', f"{s.gitlab:,}", html)
    html = _sub(
        r'(<dd data-stat="streak">)[^<]*(</dd>)', f"{s.streak} day" + ("" if s.streak == 1 else "s"), html
    )
    html = _sub(r'(<dd data-stat="busiest">)[^<]*(</dd>)', _busiest(s.busiest), html)
    html = _sub(r"(<span data-year>)[^<]*(</span>)", str(year), html)
    return _sub(r'("dateModified": ")[^"]*(")', modified.isoformat(), html)


def stamp_sitemap(xml: str, modified: dt.date) -> str:
    return _sub(r"(<lastmod>)[^<]*(</lastmod>)", modified.isoformat(), xml)


class Summary(BaseModel):
    model_config = ConfigDict(frozen=True)

    github: int
    gitlab: int
    streak: int
    busiest: Day | None

    @property
    def total(self) -> int:
        return self.github + self.gitlab


def summarize(days: list[Day]) -> Summary:
    """Same rules as summarize() in assets/mosaic.js."""
    github = gitlab = run = best = 0
    busiest: Day | None = None
    for d in days:
        total = d.github + d.gitlab
        github += d.github
        gitlab += d.gitlab
        run = run + 1 if total > 0 else 0
        best = max(best, run)
        if total > 0 and (busiest is None or total > busiest.github + busiest.gitlab):
            busiest = d
    return Summary(github=github, gitlab=gitlab, streak=best, busiest=busiest)


def _busiest(day: Day | None) -> str:
    if day is None:
        return NO_DAY
    return f"{day.date:%b} {day.date.day} · {day.github + day.gitlab:,}"


def _sub(pattern: str, value: str, text: str) -> str:
    """Replace the text between a marker's two groups; a missing marker fails the build."""
    new, count = re.subn(pattern, lambda m: m.group(1) + value + m.group(2), text)
    if count != 1:
        raise ValueError(f"expected one match for {pattern!r}, found {count}")
    return new
