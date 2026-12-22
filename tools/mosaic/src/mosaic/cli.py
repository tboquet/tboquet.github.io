"""`mosaic`: build and inspect the contribution snapshot behind the page's mosaic.

Shell completion: `mosaic --install-completion`.
"""

import datetime as dt
import hashlib
import json
import os
from pathlib import Path
from typing import Annotated, Final
from urllib.parse import urlparse

import httpx
import pydantic
import typer
from rich.console import Console
from rich.table import Table

from mosaic.calendar import (
    merge,
    nonzero,
    previous_counts,
    previous_gitlab_part,
    same_days,
    sum_counts,
    window,
    with_fallback,
)
from mosaic.models import GitLabTarget, Snapshot, SourceReport
from mosaic.sources import (
    SourceUnavailable,
    github_counts,
    gitlab_counts_public,
    gitlab_counts_with_token,
)
from mosaic.svg import render

app = typer.Typer(no_args_is_help=True, help="Joint GitHub + GitLab contribution snapshot.")
console = Console(stderr=True)

HTTP_TIMEOUT_S: Final[float] = 20.0
FETCH_ERRORS: Final = (httpx.HTTPError, SourceUnavailable, pydantic.ValidationError, json.JSONDecodeError)


def _make_client() -> httpx.Client:
    return httpx.Client(timeout=HTTP_TIMEOUT_S, follow_redirects=True)


def _parse_gitlab(spec: str) -> GitLabTarget:
    parts = spec.split("|")
    if len(parts) != 3 or not all(parts):
        raise typer.BadParameter(
            "expected URL|USERNAME|TOKEN_ENV, e.g. https://gitlab.com|tom.boquet|GITLAB_TOKEN"
        )
    return GitLabTarget(base_url=parts[0], username=parts[1], token_env=parts[2])


def _public_label(target: GitLabTarget, index: int) -> str:
    """Public name for an account: gitlab.com is named, a self-hosted instance stays anonymous."""
    if urlparse(target.base_url).hostname == "gitlab.com":
        return f"gitlab.com/{target.username}"
    return f"self-hosted GitLab {index}"


def _history_key(target: GitLabTarget) -> str:
    """Stable, non-identifying key for an account's fallback history, independent of argument order."""
    host = urlparse(target.base_url).hostname or target.base_url
    return hashlib.sha256(f"{host}|{target.username.lower()}".encode()).hexdigest()[:16]


def _failed(name: str, label: str, exc: Exception, has_history: bool) -> SourceReport:
    # Error text can name hosts or URLs, so it goes to the workflow log, not into the public snapshot.
    console.print(f"[yellow]{label}: {exc}[/yellow]")
    if has_history:
        return SourceReport(name=name, account=label, status="stale", detail="fetch failed; last counts kept")
    return SourceReport(name=name, account=label, status="unavailable", detail="fetch failed")


def _load(path: Path | None) -> Snapshot | None:
    if path is None or not path.is_file() or path.stat().st_size == 0:
        return None
    return Snapshot.model_validate_json(path.read_text())


def _complete_gitlab_names(incomplete: str) -> list[str]:
    return [s for s in ("https://gitlab.com|tom.boquet|GITLAB_TOKEN",) if s.startswith(incomplete)]


@app.command()
def fetch(
    out: Annotated[Path, typer.Option(help="Where to write the snapshot JSON.", dir_okay=False)],
    github_user: Annotated[str, typer.Option(help="GitHub login.")] = "tboquet",
    gitlab: Annotated[
        list[str] | None,
        typer.Option(
            help="GitLab account as URL|USERNAME|TOKEN_ENV. Repeat for several instances.",
            autocompletion=_complete_gitlab_names,
        ),
    ] = None,
    previous: Annotated[
        Path | None, typer.Option(help="Last snapshot; its counts are kept for any source that fails.")
    ] = None,
    github_token_env: Annotated[str, typer.Option(help="Env var holding a GitHub token.")] = "GITHUB_TOKEN",
    today: Annotated[
        str | None, typer.Option(help="Override today's date (YYYY-MM-DD), for tests and backfills.")
    ] = None,
) -> None:
    """Fetch the last year of daily counts from every source and write one snapshot."""
    now = dt.datetime.now(dt.UTC)
    start, end = window(dt.date.fromisoformat(today) if today else now.date())
    prev = _load(previous)
    targets = [_parse_gitlab(s) for s in gitlab or []]
    reports: list[SourceReport] = []

    with _make_client() as client:
        gh: dict[dt.date, int] = {}
        gh_ok = False
        token = os.environ.get(github_token_env, "")
        try:
            if not token:
                raise SourceUnavailable(f"{github_token_env} is not set")
            gh = github_counts(client, github_user, token, start, end)
            gh_ok = True
            reports.append(SourceReport(name="github", account=github_user, status="ok", detail="fetched"))
        except FETCH_ERRORS as exc:
            reports.append(_failed("github", github_user, exc, has_history=prev is not None))

        gl_parts: dict[str, dict[dt.date, int]] = {}  # keyed by _history_key
        gl_failed = False
        for index, t in enumerate(targets, start=1):
            label = _public_label(t, index)
            key = _history_key(t)
            last = previous_gitlab_part(prev, key, only_account=len(targets) == 1)
            gl_token = os.environ.get(t.token_env, "")
            try:
                if gl_token:
                    part = gitlab_counts_with_token(client, t.base_url, t.username, gl_token, start, end)
                else:
                    part = gitlab_counts_public(client, t.base_url, t.username, start, end)
                gl_parts[key] = part
                reports.append(SourceReport(name="gitlab", account=label, status="ok", detail="fetched"))
            except FETCH_ERRORS as exc:
                gl_failed = True
                gl_parts[key] = last
                legacy = (
                    prev is not None and not prev.gitlab_by_source and bool(previous_counts(prev, "gitlab"))
                )
                reports.append(_failed("gitlab", label, exc, has_history=bool(last) or legacy))

    github = with_fallback(gh, previous_counts(prev, "github"), complete=gh_ok)
    gitlab_counts = sum_counts(gl_parts.values())
    history = {
        key: nonzero({d: n for d, n in part.items() if start <= d <= end}) for key, part in gl_parts.items()
    }
    if gl_failed and len(targets) > 1 and prev is not None and not prev.gitlab_by_source:
        # Upgrading from a snapshot with only a GitLab total: keep that total as a floor, and start
        # per-account history only once every account has answered.
        gitlab_counts = with_fallback(gitlab_counts, previous_counts(prev, "gitlab"), complete=False)
        history = {}
    snapshot = Snapshot(
        generated_at=now.replace(microsecond=0),
        start=start,
        end=end,
        sources=reports,
        days=merge(github, gitlab_counts, start, end),
        gitlab_by_source=history,
    )
    if not any(r.status == "ok" for r in reports) and prev is None:
        _print_reports(reports)
        console.print("[red]No source answered and there is no previous snapshot; nothing written.[/red]")
        raise typer.Exit(code=1)

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(snapshot.model_dump_json() + "\n")
    _print_reports(reports)
    console.print(
        f"Wrote {out} ({sum(d.github for d in snapshot.days)} GitHub, "
        f"{sum(d.gitlab for d in snapshot.days)} GitLab)."
    )


@app.command()
def changed(
    current: Annotated[Path, typer.Argument(help="Snapshot just written.", exists=True, dir_okay=False)],
    previous: Annotated[Path | None, typer.Argument(help="Snapshot currently deployed.")] = None,
) -> None:
    """Print `true` when counts or source statuses differ from the previous snapshot, else `false`."""
    cur = _load(current)
    if cur is None:
        raise typer.BadParameter(f"{current} is empty")
    typer.echo("false" if same_days(_load(previous), cur) else "true")


@app.command()
def show(
    path: Annotated[Path, typer.Argument(help="Snapshot to summarize.", exists=True, dir_okay=False)],
) -> None:
    """Summarize a snapshot: per-source status and totals."""
    snap = _load(path)
    if snap is None:
        raise typer.BadParameter(f"{path} is empty")
    _print_reports(snap.sources)
    table = Table("window", "GitHub", "GitLab", "active days")
    table.add_row(
        f"{snap.start} → {snap.end}",
        str(sum(d.github for d in snap.days)),
        str(sum(d.gitlab for d in snap.days)),
        str(sum(1 for d in snap.days if d.github or d.gitlab)),
    )
    Console().print(table)


@app.command()
def svg(
    snapshot: Annotated[Path, typer.Argument(help="Snapshot to draw.", exists=True, dir_okay=False)],
    out_dir: Annotated[
        Path,
        typer.Option(help="Directory for mosaic.svg, mosaic-dark.svg, mosaic-auto.svg.", file_okay=False),
    ],
) -> None:
    """Draw the mosaic as light, dark and theme-neutral SVGs (the profile README uses the last)."""
    snap = _load(snapshot)
    if snap is None:
        raise typer.BadParameter(f"{snapshot} is empty")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "mosaic.svg").write_text(render(snap.days, "light"))
    (out_dir / "mosaic-dark.svg").write_text(render(snap.days, "dark"))
    (out_dir / "mosaic-auto.svg").write_text(render(snap.days, "auto"))
    console.print(f"Wrote mosaic.svg, mosaic-dark.svg and mosaic-auto.svg to {out_dir}.")


@app.command()
def coverage(
    path: Annotated[Path, typer.Argument(help="Snapshot to inspect.", exists=True, dir_okay=False)],
    github_actions: Annotated[
        bool, typer.Option(help="Also print GitHub Actions notice annotations.")
    ] = False,
) -> None:
    """Per-month totals and first and last active day for each source, to spot gaps in the year."""
    snap = _load(path)
    if snap is None:
        raise typer.BadParameter(f"{path} is empty")
    table = Table("month", "GitHub", "GitLab")
    months: dict[str, list[int]] = {}
    for d in snap.days:
        row = months.setdefault(d.date.strftime("%Y-%m"), [0, 0])
        row[0] += d.github
        row[1] += d.gitlab
    for month, (gh, gl) in months.items():
        table.add_row(month, str(gh), str(gl))
    Console().print(table)
    for source in ("github", "gitlab"):
        active = [d.date for d in snap.days if getattr(d, source)]
        span = f"{active[0]} to {active[-1]}, {len(active)} active days" if active else "no activity"
        typer.echo(f"{source}: {span}")
        if github_actions:
            per_month = ", ".join(f"{m[2:]}={v[0 if source == 'github' else 1]}" for m, v in months.items())
            typer.echo(f"::notice title={source} coverage::{span}. {per_month}")


def _print_reports(reports: list[SourceReport]) -> None:
    table = Table("source", "account", "status", "detail")
    colors = {"ok": "green", "stale": "yellow", "unavailable": "red"}
    for r in reports:
        table.add_row(r.name, r.account, f"[{colors[r.status]}]{r.status}[/]", r.detail)
    console.print(table)


if __name__ == "__main__":
    app()
