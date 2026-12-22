import datetime as dt
import itertools

from mosaic.calendar import (
    count_by_day,
    date_slices,
    merge,
    monthly_totals,
    previous_gitlab_part,
    previously_synced,
    same_days,
    sum_counts,
    window,
    with_fallback,
)
from mosaic.models import Day, Snapshot, SourceReport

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


def _snap_days(days: list[Day], by_source: dict[str, dict[dt.date, int]] | None = None) -> Snapshot:
    return Snapshot(
        generated_at=dt.datetime(2026, 12, 21, tzinfo=dt.UTC),
        start=days[0].date,
        end=days[-1].date,
        sources=[SourceReport(name="gitlab", account="gitlab.com/alice", status="ok", detail="fetched")],
        days=days,
        gitlab_by_source=by_source or {},
    )


def test_a_missing_account_does_not_borrow_another_accounts_counts() -> None:
    days = merge({}, {D(2026, 1, 3): 5}, D(2026, 1, 1), D(2026, 1, 5))
    prev = _snap_days(days, {"gitlab.com/alice": {D(2026, 1, 3): 5}})
    assert previous_gitlab_part(prev, ["gitlab.com/bob"], only_account=True) == {}
    lent = previous_gitlab_part(_snap_days(days), ["gitlab.com/bob"], only_account=True)
    assert {d: n for d, n in lent.items() if n} == {D(2026, 1, 3): 5}


def test_only_fetched_accounts_count_as_synced() -> None:
    prev = _snap_days(merge({}, {}, D(2026, 1, 1), D(2026, 1, 2)))
    assert previously_synced(prev, "gitlab", "gitlab.com/alice")
    assert not previously_synced(prev, "gitlab", "gitlab.com/bob")
    assert not previously_synced(None, "github", "tboquet")


def test_a_per_account_change_counts_as_a_change() -> None:
    days = merge({}, {D(2026, 1, 3): 8}, D(2026, 1, 1), D(2026, 1, 5))
    a = _snap_days(days, {"x": {D(2026, 1, 3): 5}, "y": {D(2026, 1, 3): 3}})
    b = _snap_days(days, {"x": {D(2026, 1, 3): 6}, "y": {D(2026, 1, 3): 2}})
    assert not same_days(a, b)
