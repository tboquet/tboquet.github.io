import json
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from mosaic import cli

runner = CliRunner()


def _calendar(req: httpx.Request) -> httpx.Response:
    if req.url.host == "api.github.com":
        days = [{"date": "2026-12-20", "contributionCount": 3}]
        cal = {"contributionCalendar": {"weeks": [{"contributionDays": days}]}}
        return httpx.Response(200, json={"data": {"user": {"contributionsCollection": cal}}})
    return httpx.Response(404)  # private GitLab profile


@pytest.fixture
def mock_http(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "_make_client", lambda: httpx.Client(transport=httpx.MockTransport(_calendar)))


def test_fetch_writes_snapshot_and_reports_private_gitlab(
    tmp_path: Path, mock_http: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.delenv("GITLAB_TOKEN", raising=False)
    out = tmp_path / "c.json"
    res = runner.invoke(
        cli.app,
        [
            "fetch",
            "--out",
            str(out),
            "--today",
            "2026-12-22",
            "--gitlab",
            "https://gitlab.com|tom.boquet|GITLAB_TOKEN",
        ],
    )
    assert res.exit_code == 0, res.output
    snap = json.loads(out.read_text())
    assert len(snap["days"]) == 365
    assert snap["days"][-3] == {"date": "2026-12-20", "github": 3, "gitlab": 0}
    assert [s["status"] for s in snap["sources"]] == ["ok", "unavailable"]


def test_failed_source_keeps_previous_counts(
    tmp_path: Path, mock_http: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    prev = tmp_path / "prev.json"
    prev.write_text(
        json.dumps(
            {
                "generated_at": "2026-12-21T00:00:00Z",
                "start": "2025-12-22",
                "end": "2026-12-21",
                "sources": [],
                "days": [{"date": "2026-12-19", "github": 0, "gitlab": 7}],
            }
        )
    )
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    out = tmp_path / "c.json"
    args = [
        "fetch",
        "--out",
        str(out),
        "--today",
        "2026-12-22",
        "--previous",
        str(prev),
        "--gitlab",
        "https://gitlab.com|tom.boquet|GITLAB_TOKEN",
    ]
    assert runner.invoke(cli.app, args).exit_code == 0
    days = {d["date"]: d for d in json.loads(out.read_text())["days"]}
    assert days["2026-12-19"]["gitlab"] == 7
    assert days["2026-12-20"]["github"] == 3

    assert runner.invoke(cli.app, ["changed", str(out), str(out)]).output.strip() == "false"
    assert runner.invoke(cli.app, ["changed", str(out), str(prev)]).output.strip() == "true"
    assert runner.invoke(cli.app, ["show", str(out)]).exit_code == 0


def test_fetch_fails_when_nothing_answers_and_no_history(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    res = runner.invoke(cli.app, ["fetch", "--out", str(tmp_path / "c.json")])
    assert res.exit_code == 1
    assert not (tmp_path / "c.json").exists()


def test_bad_gitlab_spec_is_rejected(tmp_path: Path) -> None:
    res = runner.invoke(cli.app, ["fetch", "--out", str(tmp_path / "c.json"), "--gitlab", "gitlab.com"])
    assert res.exit_code != 0
