import datetime as dt
from collections.abc import Mapping, Sequence

import httpx
import pytest

from mosaic.sources import (
    SourceUnavailable,
    github_counts,
    gitlab_counts_public,
    gitlab_counts_with_token,
)

D = dt.date
START, END = D(2026, 1, 1), D(2026, 1, 31)


def _client(handler: httpx.MockTransport) -> httpx.Client:
    return httpx.Client(transport=handler)


def test_github_counts_reads_the_calendar_and_clips_the_window() -> None:
    def handle(req: httpx.Request) -> httpx.Response:
        assert req.headers["Authorization"] == "Bearer t"
        days = [
            {"date": "2025-12-31", "contributionCount": 9},
            {"date": "2026-01-05", "contributionCount": 2},
        ]
        week = {"contributionDays": days}
        cal = {"contributionCalendar": {"weeks": [week]}}
        return httpx.Response(200, json={"data": {"user": {"contributionsCollection": cal}}})

    assert github_counts(_client(httpx.MockTransport(handle)), "tboquet", "t", START, END) == {
        D(2026, 1, 5): 2
    }


def test_github_unknown_user_is_unavailable() -> None:
    def handle(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": {"user": None}, "errors": [{"message": "not found"}]})

    with pytest.raises(SourceUnavailable):
        github_counts(_client(httpx.MockTransport(handle)), "nobody", "t", START, END)


def _gitlab(
    events_pages: Mapping[str, tuple[Sequence[Mapping[str, object]], str]],
    mrs: Sequence[Mapping[str, object]],
    owner: str = "tom.boquet",
) -> httpx.Client:
    def handle(req: httpx.Request) -> httpx.Response:
        assert req.headers["PRIVATE-TOKEN"] == "secret"
        if req.url.path == "/api/v4/user":
            return httpx.Response(200, json={"username": owner})
        if req.url.path == "/api/v4/merge_requests":
            assert req.url.params["scope"] == "created_by_me"
            first = req.url.params["created_after"].startswith("2026-01-01")
            return httpx.Response(200, json=mrs if first else [], headers={"x-next-page": ""})
        if req.url.params["after"] != "2025-12-31":
            return httpx.Response(200, json=[], headers={"x-next-page": ""})  # later slices: empty
        assert req.url.params["before"] == "2026-01-15"
        events, nxt = events_pages[req.url.params["page"]]
        return httpx.Response(200, json=events, headers={"x-next-page": nxt})

    return _client(httpx.MockTransport(handle))


def test_gitlab_token_paginates_and_adds_opened_merge_requests() -> None:
    pages = {
        "1": ([{"created_at": "2026-01-03T10:00:00.000Z"}, {"created_at": "2026-01-03T11:00:00Z"}], "2"),
        "2": ([{"created_at": "2026-01-04T00:30:00+00:00"}], ""),
    }
    client = _gitlab(pages, [{"id": 7, "created_at": "2026-01-04T09:00:00Z"}])
    got = gitlab_counts_with_token(client, "https://gitlab.com/", "tom.boquet", "secret", START, END)
    assert got == {D(2026, 1, 3): 2, D(2026, 1, 4): 2}


def test_gitlab_merge_request_already_in_events_counts_once() -> None:
    opened = {
        "created_at": "2026-01-04T09:00:00Z",
        "action_name": "opened",
        "target_type": "MergeRequest",
        "target_id": 7,
    }
    client = _gitlab(
        {"1": ([opened], "")},
        [{"id": 7, "created_at": "2026-01-04T09:00:00Z"}, {"id": 8, "created_at": "2026-01-05T09:00:00Z"}],
    )
    got = gitlab_counts_with_token(client, "https://gitlab.com", "tom.boquet", "secret", START, END)
    assert got == {D(2026, 1, 4): 1, D(2026, 1, 5): 1}


def test_gitlab_token_of_another_account_is_refused() -> None:
    client = _gitlab({"1": ([], "")}, [], owner="someone-else")
    with pytest.raises(SourceUnavailable, match="different GitLab account"):
        gitlab_counts_with_token(client, "https://gitlab.com", "tom.boquet", "secret", START, END)


def test_gitlab_private_profile_is_unavailable() -> None:
    transport = httpx.MockTransport(lambda req: httpx.Response(404))
    with pytest.raises(SourceUnavailable):
        gitlab_counts_public(_client(transport), "https://gitlab.com", "tom.boquet", START, END)


def test_gitlab_public_calendar() -> None:
    transport = httpx.MockTransport(lambda req: httpx.Response(200, json={"2026-01-02": 4, "2024-01-01": 1}))
    got = gitlab_counts_public(_client(transport), "https://gitlab.com", "someone", START, END)
    assert got == {D(2026, 1, 2): 4}


def test_gitlab_page_cap_is_unavailable_not_partial(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("mosaic.sources.GITLAB_MAX_PAGES", 2)

    def handle(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/v4/user":
            return httpx.Response(200, json={"username": "tom.boquet"})
        nxt = str(int(req.url.params["page"]) + 1)
        event = [{"created_at": "2026-01-03T10:00:00Z"}]
        return httpx.Response(200, json=event, headers={"x-next-page": nxt})

    with pytest.raises(SourceUnavailable):
        gitlab_counts_with_token(
            _client(httpx.MockTransport(handle)), "https://gitlab.com", "tom.boquet", "t", START, END
        )
