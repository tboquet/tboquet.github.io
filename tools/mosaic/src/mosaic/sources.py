"""Network edges: read contribution counts from GitHub and GitLab."""

import datetime as dt
from typing import Final

import httpx
from pydantic import BaseModel, RootModel

from mosaic.calendar import count_by_day

GITHUB_GRAPHQL: Final[str] = "https://api.github.com/graphql"
GITLAB_PAGE_SIZE: Final[int] = 100
GITLAB_MAX_PAGES: Final[int] = 200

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


def gitlab_counts_with_token(
    client: httpx.Client, base_url: str, token: str, start: dt.date, end: dt.date
) -> dict[dt.date, int]:
    """The token owner's own events, private projects included. Only counts per day are kept."""
    stamps: list[dt.datetime] = []
    page = "1"
    after = (start - dt.timedelta(days=1)).isoformat()
    for _ in range(GITLAB_MAX_PAGES):
        res = client.get(
            f"{base_url.rstrip('/')}/api/v4/events",
            params={"after": after, "per_page": GITLAB_PAGE_SIZE, "page": page},
            headers={"PRIVATE-TOKEN": token},
        )
        res.raise_for_status()
        stamps.extend(e.created_at for e in _GlEvents.model_validate(res.json()).root)
        page = res.headers.get("x-next-page", "")
        if not page:
            break
    else:
        raise SourceUnavailable(f"{base_url}: over {GITLAB_MAX_PAGES} pages of events, counts incomplete")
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
