"""Network edges: read contribution counts from GitHub and GitLab."""

import datetime as dt
from typing import Final

import httpx
from pydantic import BaseModel, RootModel

from mosaic.calendar import count_by_day

GITHUB_GRAPHQL: Final[str] = "https://api.github.com/graphql"
GITLAB_PAGE_SIZE: Final[int] = 100
GITLAB_MAX_PAGES: Final[int] = 200
# GitLab stops paging deep offsets on large lists, so a year is read in short slices instead of
# one long list; each slice stays far below that depth.
GITLAB_SLICE_DAYS: Final[int] = 14

_CALENDAR_QUERY: Final[str] = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""


class SourceUnavailable(Exception):
    """The source answered, but has nothing we can read (no account, private profile, no token)."""


# GitHub GraphQL response, validated at the boundary.
class _GhDay(BaseModel):
    date: dt.date
    contributionCount: int


class _GhWeek(BaseModel):
    contributionDays: list[_GhDay]


class _GhCalendar(BaseModel):
    weeks: list[_GhWeek]


class _GhCollection(BaseModel):
    contributionCalendar: _GhCalendar


class _GhUser(BaseModel):
    contributionsCollection: _GhCollection


class _GhData(BaseModel):
    user: _GhUser | None


class _GhResponse(BaseModel):
    data: _GhData | None = None
    errors: list[dict[str, object]] | None = None


class _GlEvent(BaseModel):
    created_at: dt.datetime


class _GlEvents(RootModel[list[_GlEvent]]):
    pass


class _GlCalendar(RootModel[dict[dt.date, int]]):
    pass


class _GlUser(BaseModel):
    username: str


class _GlMergeRequest(BaseModel):
    created_at: dt.datetime


class _GlMergeRequests(RootModel[list[_GlMergeRequest]]):
    pass


def github_counts(
    client: httpx.Client, login: str, token: str, start: dt.date, end: dt.date
) -> dict[dt.date, int]:
    """Daily counts from the profile calendar: public, plus private when the token may see them."""
    variables = {
        "login": login,
        "from": dt.datetime.combine(start, dt.time.min, dt.UTC).isoformat(),
        "to": dt.datetime.combine(end, dt.time.max, dt.UTC).isoformat(),
    }
    res = client.post(
        GITHUB_GRAPHQL,
        json={"query": _CALENDAR_QUERY, "variables": variables},
        headers={"Authorization": f"Bearer {token}"},
    )
    res.raise_for_status()
    body = _GhResponse.model_validate(res.json())
    if body.errors or body.data is None or body.data.user is None:
        raise SourceUnavailable(f"GitHub returned no calendar for {login}: {body.errors}")
    weeks = body.data.user.contributionsCollection.contributionCalendar.weeks
    return {d.date: d.contributionCount for w in weeks for d in w.contributionDays if start <= d.date <= end}


def date_slices(start: dt.date, end: dt.date, days: int) -> list[tuple[dt.date, dt.date]]:
    """[start, end] cut into consecutive inclusive slices of at most `days` days."""
    out: list[tuple[dt.date, dt.date]] = []
    lo = start
    while lo <= end:
        hi = min(end, lo + dt.timedelta(days=days - 1))
        out.append((lo, hi))
        lo = hi + dt.timedelta(days=1)
    return out


def _gitlab_pages(client: httpx.Client, url: str, params: dict[str, str | int], token: str) -> list[object]:
    """Every page of a GitLab list endpoint; refuses to return a partial list."""
    items: list[object] = []
    page = "1"
    for _ in range(GITLAB_MAX_PAGES):
        res = client.get(
            url,
            params={**params, "per_page": GITLAB_PAGE_SIZE, "page": page},
            headers={"PRIVATE-TOKEN": token},
        )
        res.raise_for_status()
        body = res.json()
        if not isinstance(body, list):
            raise SourceUnavailable(f"{url} did not return a list")
        items.extend(body)
        page = res.headers.get("x-next-page", "")
        if not page:
            return items
    raise SourceUnavailable(f"{url}: over {GITLAB_MAX_PAGES} pages, counts incomplete")


def gitlab_counts_with_token(
    client: httpx.Client, base_url: str, username: str, token: str, start: dt.date, end: dt.date
) -> dict[dt.date, int]:
    """The token owner's own activity, private projects included. Only counts per day are kept.

    GitLab's events API leaves out merge request events, so opened merge requests are added from
    the merge requests API. Merges and approvals by the user are still not counted.
    """
    api = f"{base_url.rstrip('/')}/api/v4"
    me = client.get(f"{api}/user", headers={"PRIVATE-TOKEN": token})
    me.raise_for_status()
    owner = _GlUser.model_validate(me.json()).username
    if owner.lower() != username.lower():
        raise SourceUnavailable("the token belongs to a different GitLab account")

    stamps: list[dt.datetime] = []
    for lo, hi in date_slices(start, end, GITLAB_SLICE_DAYS):
        # `after` and `before` are exclusive day bounds in the events API.
        bounds: dict[str, str | int] = {
            "after": (lo - dt.timedelta(days=1)).isoformat(),
            "before": (hi + dt.timedelta(days=1)).isoformat(),
        }
        events = _GlEvents.model_validate(_gitlab_pages(client, f"{api}/events", bounds, token)).root
        stamps.extend(e.created_at for e in events)
        mrs = _GlMergeRequests.model_validate(
            _gitlab_pages(
                client,
                f"{api}/merge_requests",
                {
                    "scope": "created_by_me",
                    "state": "all",
                    "created_after": f"{lo.isoformat()}T00:00:00Z",
                    "created_before": f"{(hi + dt.timedelta(days=1)).isoformat()}T00:00:00Z",
                },
                token,
            )
        ).root
        stamps.extend(m.created_at for m in mrs)
    return {day: n for day, n in count_by_day(stamps).items() if start <= day <= end}


def gitlab_counts_public(
    client: httpx.Client, base_url: str, username: str, start: dt.date, end: dt.date
) -> dict[dt.date, int]:
    """The public profile calendar. A private profile answers 404."""
    res = client.get(f"{base_url.rstrip('/')}/users/{username}/calendar.json")
    if res.status_code == httpx.codes.NOT_FOUND:
        raise SourceUnavailable(f"{base_url} profile {username} is private or missing; set a token")
    res.raise_for_status()
    calendar = _GlCalendar.model_validate(res.json()).root
    return {day: n for day, n in calendar.items() if start <= day <= end}
