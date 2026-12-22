"""Snapshot schema shared by the fetcher and the page (assets/mosaic.js reads the same shape)."""

import datetime as dt
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION: Final[int] = 1

type SourceName = Literal["github", "gitlab"]
type SourceStatus = Literal["ok", "stale", "unavailable"]


class Day(BaseModel):
    model_config = ConfigDict(frozen=True)

    date: dt.date
    github: int = Field(ge=0)
    gitlab: int = Field(ge=0)


class SourceReport(BaseModel):
    """What one account contributed to this snapshot, and whether its counts are fresh."""

    model_config = ConfigDict(frozen=True)

    name: SourceName
    account: str
    status: SourceStatus
    detail: str


class Snapshot(BaseModel):
    """Per-day counts only: no repository, project or event names leave the fetcher."""

    schema_version: int = SCHEMA_VERSION
    generated_at: dt.datetime
    start: dt.date
    end: dt.date
    sources: list[SourceReport]
    days: list[Day]
    # Each GitLab account's own counts (nonzero days only), keyed by its public label, so a failed
    # account can fall back to its own last counts when there are several.
    gitlab_by_source: dict[str, dict[dt.date, int]] = Field(default_factory=dict)


class GitLabTarget(BaseModel):
    """One GitLab instance to read: gitlab.com or a self-hosted one."""

    model_config = ConfigDict(frozen=True)

    base_url: str
    username: str
    token_env: str
