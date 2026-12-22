import datetime as dt
import itertools

from mosaic.calendar import (
    count_by_day,
    date_slices,
    merge,
    monthly_totals,
    same_days,
    sum_counts,
    window,
    with_fallback,
)
from mosaic.models import Snapshot, SourceReport

D = dt.date


def test_window_is_365_days_inclusive() -> None:
    start, end = window(D(2026, 12, 22))
    assert end == D(2026, 12, 22)
    assert (end - start).days == 364


def test_count_by_day_buckets_in_utc() -> None:
    tz = dt.timezone(dt.timedelta(hours=-5))
    stamps = [
        dt.datetime(2026, 1, 1, 22, 0, tzinfo=tz),  # 03:00 UTC on Jan 2
        dt.datetime(2026, 1, 2, 1, 0, tzinfo=dt.UTC),
        dt.datetime(2026, 1, 1, 12, 0, tzinfo=dt.UTC),
    ]
    assert count_by_day(stamps) == {D(2026, 1, 2): 2, D(2026, 1, 1): 1}


def test_merge_is_dense_and_keeps_sources_apart() -> None:
    days = merge({D(2026, 1, 2): 3}, {D(2026, 1, 3): 4}, D(2026, 1, 1), D(2026, 1, 3))
    assert [(d.date.day, d.github, d.gitlab) for d in days] == [(1, 0, 0), (2, 3, 0), (3, 0, 4)]


def test_fallback_keeps_last_known_counts_only_when_incomplete() -> None:
    prev = {D(2026, 1, 1): 5, D(2026, 1, 2): 1}
    fresh = {D(2026, 1, 2): 3}
    assert with_fallback(fresh, prev, complete=True) == fresh
    assert with_fallback(fresh, prev, complete=False) == {D(2026, 1, 1): 5, D(2026, 1, 2): 3}


def test_sum_counts_adds_instances() -> None:
    assert sum_counts([{D(2026, 1, 1): 1}, {D(2026, 1, 1): 2, D(2026, 1, 2): 1}]) == {
        D(2026, 1, 1): 3,
        D(2026, 1, 2): 1,
    }


def _snap(n: int) -> Snapshot:
    now = dt.datetime(2026, 1, 2, tzinfo=dt.UTC)
    return Snapshot(
        generated_at=now,
        start=D(2026, 1, 1),
        end=D(2026, 1, 1),
        sources=[],
        days=merge({D(2026, 1, 1): n}, {}, D(2026, 1, 1), D(2026, 1, 1)),
    )


def test_same_days_ignores_generation_time_but_not_source_status() -> None:
    assert same_days(_snap(1), _snap(1))
    assert not same_days(_snap(1), _snap(2))
    assert not same_days(None, _snap(1))
    stale = _snap(1).model_copy(
        update={"sources": [SourceReport(name="gitlab", account="a", status="stale", detail="")]}
    )
    assert not same_days(_snap(1), stale)


def test_date_slices_cover_the_window_without_gaps() -> None:
    slices = date_slices(D(2025, 12, 23), D(2026, 12, 22), 14)
    assert slices[0][0] == D(2025, 12, 23) and slices[-1][1] == D(2026, 12, 22)
    for (_, hi), (lo, _) in itertools.pairwise(slices):
        assert (lo - hi).days == 1
    assert sum((hi - lo).days + 1 for lo, hi in slices) == 365


def test_monthly_totals_sum_each_source_per_month() -> None:
    days = merge({D(2026, 1, 3): 2}, {D(2026, 1, 9): 5, D(2026, 2, 1): 1}, D(2026, 1, 1), D(2026, 2, 2))
    assert monthly_totals(days) == {"2026-01": (2, 5), "2026-02": (0, 1)}
