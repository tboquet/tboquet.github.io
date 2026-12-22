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


def count_by_day(timestamps: Iterable[dt.datetime]) -> Counter[dt.date]:
    """Bucket event timestamps into UTC calendar days."""
    return Counter(ts.astimezone(dt.UTC).date() for ts in timestamps)


def previous_counts(previous: Snapshot | None, source: SourceName) -> dict[dt.date, int]:
    """One source's counts from the last snapshot, used when a fetch fails."""
    if previous is None:
        return {}
    return {d.date: getattr(d, source) for d in previous.days}


def previous_gitlab_part(previous: Snapshot | None, key: str, only_account: bool) -> dict[dt.date, int]:
    """One GitLab account's last counts; an older snapshot's total stands in when there is one account."""
    if previous is None:
        return {}
    if key in previous.gitlab_by_source:
        return dict(previous.gitlab_by_source[key])
    return previous_counts(previous, "gitlab") if only_account else {}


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
    """True when a deploy would show nothing new: same counts and same source statuses."""
    if a is None:
        return False
    return a.days == b.days and _statuses(a) == _statuses(b)


def _statuses(s: Snapshot) -> list[tuple[str, str, str]]:
    return [(r.name, r.account, r.status) for r in s.sources]
