"""Pure logic: date windows, merging per-source counts, and change detection."""

import datetime as dt
from collections import Counter
from collections.abc import Iterable, Mapping

from mosaic.models import Day, Snapshot, SourceName

type Counts = Mapping[dt.date, int]

WINDOW_DAYS = 365


def window(today: dt.date) -> tuple[dt.date, dt.date]:
    """Last 365 days ending today, inclusive."""
    return today - dt.timedelta(days=WINDOW_DAYS - 1), today


def date_slices(start: dt.date, end: dt.date, days: int) -> list[tuple[dt.date, dt.date]]:
    """[start, end] cut into consecutive inclusive slices of at most `days` days."""
    out: list[tuple[dt.date, dt.date]] = []
    lo = start
    while lo <= end:
        hi = min(end, lo + dt.timedelta(days=days - 1))
        out.append((lo, hi))
        lo = hi + dt.timedelta(days=1)
    return out


def count_by_day(timestamps: Iterable[dt.datetime]) -> Counter[dt.date]:
    """Bucket event timestamps into UTC calendar days."""
    return Counter(ts.astimezone(dt.UTC).date() for ts in timestamps)


def previous_counts(previous: Snapshot | None, source: SourceName) -> dict[dt.date, int]:
    """One source's counts from the last snapshot, used when a fetch fails."""
    if previous is None:
        return {}
    return {d.date: getattr(d, source) for d in previous.days}


def previous_gitlab_part(
    previous: Snapshot | None, keys: Iterable[str], only_account: bool
) -> dict[dt.date, int]:
    """One GitLab account's last counts, under any of its keys.

    A snapshot with no per-account counts lends its total when there is one account.
    """
    if previous is None:
        return {}
    for key in keys:
        if key in previous.gitlab_by_source:
            return dict(previous.gitlab_by_source[key])
    if only_account and not previous.gitlab_by_source:
        return previous_counts(previous, "gitlab")
    return {}


def previously_synced(previous: Snapshot | None, name: SourceName, account: str) -> bool:
    """True when the last snapshot holds counts this account actually fetched."""
    if previous is None:
        return False
    return any(
        r.name == name and r.account == account and r.status != "unavailable" for r in previous.sources
    )


def gitlab_totals(
    parts: Mapping[str, Counts], previous: Snapshot | None, failed: bool, start: dt.date, end: dt.date
) -> tuple[dict[dt.date, int], dict[str, dict[dt.date, int]]]:
    """GitLab's daily totals and the per-account history to publish with them.

    An older snapshot has only a GitLab total. While any account fails, that total stays as a floor,
    and per-account history starts once every account answers.
    """
    totals = sum_counts(parts.values())
    history = {
        key: nonzero({d: n for d, n in part.items() if start <= d <= end}) for key, part in parts.items()
    }
    if failed and len(parts) > 1 and previous is not None and not previous.gitlab_by_source:
        return with_fallback(totals, previous_counts(previous, "gitlab"), complete=False), {}
    return totals, history


def monthly_totals(days: Iterable[Day]) -> dict[str, tuple[int, int]]:
    """GitHub and GitLab totals per month, keyed YYYY-MM, in date order."""
    months: dict[str, tuple[int, int]] = {}
    for d in days:
        gh, gl = months.get(d.date.strftime("%Y-%m"), (0, 0))
        months[d.date.strftime("%Y-%m")] = (gh + d.github, gl + d.gitlab)
    return months


def nonzero(counts: Counts) -> dict[dt.date, int]:
    return {d: n for d, n in counts.items() if n}


def sum_counts(parts: Iterable[Counts]) -> dict[dt.date, int]:
    total: Counter[dt.date] = Counter()
    for part in parts:
        total.update(part)
    return dict(total)


def with_fallback(fresh: Counts, previous: Counts, complete: bool) -> dict[dt.date, int]:
    """When a fetch failed, keep each day at least at its last known count instead of dropping to zero."""
    if complete:
        return dict(fresh)
    days = set(fresh) | set(previous)
    return {d: max(fresh.get(d, 0), previous.get(d, 0)) for d in days}


def merge(github: Counts, gitlab: Counts, start: dt.date, end: dt.date) -> list[Day]:
    """Dense day list over [start, end], so the page never has to guess missing dates."""
    days: list[Day] = []
    current = start
    while current <= end:
        days.append(Day(date=current, github=github.get(current, 0), gitlab=gitlab.get(current, 0)))
        current += dt.timedelta(days=1)
    return days


def same_days(a: Snapshot | None, b: Snapshot) -> bool:
    """True when nothing needs publishing: same counts, per-account counts and source statuses."""
    if a is None:
        return False
    return a.days == b.days and a.gitlab_by_source == b.gitlab_by_source and _statuses(a) == _statuses(b)


def _statuses(s: Snapshot) -> list[tuple[str, str, str]]:
    return [(r.name, r.account, r.status) for r in s.sources]
