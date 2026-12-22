import datetime as dt
import json
from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner

from mosaic import cli
from mosaic.accounts import history_key

runner = CliRunner()


def _calendar(req: httpx.Request) -> httpx.Response:
    if req.url.host == "api.github.com":
        days = [{"date": "2026-12-20", "contributionCount": 3}]
        cal = {"contributionCalendar": {"weeks": [{"contributionDays": days}]}}
        return httpx.Response(200, json={"data": {"user": {"contributionsCollection": cal}}})
    return httpx.Response(404)  # private GitLab profile


# Every account below fetched successfully in the previous run.
SYNCED = [
    {"name": "github", "account": "tboquet", "status": "ok", "detail": "fetched"},
    {"name": "gitlab", "account": "gitlab.com/tom.boquet", "status": "ok", "detail": "fetched"},
    {"name": "gitlab", "account": "self-hosted GitLab 2", "status": "ok", "detail": "fetched"},
]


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
                "sources": SYNCED,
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


def _two_gitlabs(req: httpx.Request) -> httpx.Response:
    if req.url.host == "api.github.com":
        return _calendar(req)
    if req.url.host == "git.example.com":
        return httpx.Response(502, text="<html>bad gateway</html>")
    if req.url.path == "/api/v4/user":
        return httpx.Response(200, json={"username": "tom.boquet"})
    if req.url.path == "/api/v4/merge_requests":
        return httpx.Response(200, json=[], headers={"x-next-page": ""})
    inside = req.url.params["after"] < "2026-12-19" < req.url.params["before"]
    events = [{"created_at": "2026-12-19T10:00:00Z"}] * 6 if inside else []
    return httpx.Response(200, json=events, headers={"x-next-page": ""})


def test_failed_account_keeps_its_own_counts_and_stays_anonymous(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "_make_client", lambda: httpx.Client(transport=httpx.MockTransport(_two_gitlabs))
    )
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setenv("GITLAB_TOKEN", "a")
    monkeypatch.setenv("WORK_TOKEN", "b")
    monkeypatch.setenv("MOSAIC_HISTORY_SALT", "s")
    prev = tmp_path / "prev.json"
    prev.write_text(
        json.dumps(
            {
                "generated_at": "2026-12-21T00:00:00Z",
                "start": "2025-12-22",
                "end": "2026-12-21",
                "sources": SYNCED,
                "days": [{"date": "2026-12-19", "github": 0, "gitlab": 8}],
                "gitlab_by_source": {
                    history_key(cli._parse_gitlab("https://gitlab.com|tom.boquet|X"), "s"): {"2026-12-19": 5},
                    history_key(cli._parse_gitlab("https://git.example.com|tom|X"), "s"): {"2026-12-19": 3},
                },
            }
        )
    )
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
        "--gitlab",
        "https://git.example.com|tom|WORK_TOKEN",
    ]
    res = runner.invoke(cli.app, args)
    assert res.exit_code == 0, res.output
    text = out.read_text()
    assert "example.com" not in text
    snap = json.loads(text)
    days = {d["date"]: d for d in snap["days"]}
    assert days["2026-12-19"]["gitlab"] == 9  # 6 fresh + 3 kept for the failed account
    assert [(s["account"], s["status"]) for s in snap["sources"][1:]] == [
        ("gitlab.com/tom.boquet", "ok"),
        ("self-hosted GitLab 2", "stale"),
    ]


def test_non_json_answer_falls_back_instead_of_aborting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def html(req: httpx.Request) -> httpx.Response:
        if req.url.host == "api.github.com":
            return _calendar(req)
        return httpx.Response(200, text="<html>sign in</html>")

    monkeypatch.setattr(cli, "_make_client", lambda: httpx.Client(transport=httpx.MockTransport(html)))
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    monkeypatch.setenv("GITLAB_TOKEN", "a")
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
    assert [s["status"] for s in json.loads(out.read_text())["sources"]] == ["ok", "unavailable"]


def test_upgrade_from_total_only_snapshot_keeps_the_total(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "_make_client", lambda: httpx.Client(transport=httpx.MockTransport(_two_gitlabs))
    )
    for name in ("GITHUB_TOKEN", "GITLAB_TOKEN", "WORK_TOKEN"):
        monkeypatch.setenv(name, "t")
    prev = tmp_path / "prev.json"
    prev.write_text(
        json.dumps(
            {
                "generated_at": "2026-12-21T00:00:00Z",
                "start": "2025-12-22",
                "end": "2026-12-21",
                "sources": SYNCED,
                "days": [
                    {"date": "2026-12-19", "github": 0, "gitlab": 8},
                    {"date": "2026-12-18", "github": 0, "gitlab": 4},
                ],
            }
        )
    )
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
        "--gitlab",
        "https://git.example.com|tom|WORK_TOKEN",
    ]
    assert runner.invoke(cli.app, args).exit_code == 0
    snap = json.loads(out.read_text())
    days = {d["date"]: d["gitlab"] for d in snap["days"]}
    assert days["2026-12-19"] == 8 and days["2026-12-18"] == 4
    assert snap["gitlab_by_source"] == {}
    assert snap["sources"][2]["status"] == "stale"


def test_error_text_with_markup_brackets_still_falls_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("bad thing [/code] happened", request=req)

    monkeypatch.setattr(cli, "_make_client", lambda: httpx.Client(transport=httpx.MockTransport(broken)))
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    prev = tmp_path / "prev.json"
    prev.write_text(
        json.dumps(
            {
                "generated_at": "2026-12-21T00:00:00Z",
                "start": "2025-12-22",
                "end": "2026-12-21",
                "sources": SYNCED,
                "days": [{"date": "2026-12-19", "github": 2, "gitlab": 0}],
            }
        )
    )
    out = tmp_path / "c.json"
    res = runner.invoke(
        cli.app, ["fetch", "--out", str(out), "--today", "2026-12-22", "--previous", str(prev)]
    )
    assert res.exit_code == 0, res.output
    assert json.loads(out.read_text())["sources"][0]["status"] == "stale"


def test_an_unchanged_run_keeps_the_previous_update_time(
    tmp_path: Path, mock_http: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    base = ["fetch", "--today", "2026-12-22"]
    assert runner.invoke(cli.app, [*base, "--out", str(first)]).exit_code == 0
    stamp = json.loads(first.read_text())["generated_at"].replace("Z", "+00:00")
    old = dt.datetime.fromisoformat(stamp) - dt.timedelta(hours=3)
    snap = json.loads(first.read_text())
    snap["generated_at"] = old.isoformat()
    first.write_text(json.dumps(snap))
    assert runner.invoke(cli.app, [*base, "--out", str(second), "--previous", str(first)]).exit_code == 0
    kept = json.loads(second.read_text())["generated_at"].replace("Z", "+00:00")
    assert dt.datetime.fromisoformat(kept) == old


def test_a_failed_account_without_its_own_history_is_not_called_stale(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cli, "_make_client", lambda: httpx.Client(transport=httpx.MockTransport(_two_gitlabs))
    )
    for name, value in (
        ("GITHUB_TOKEN", "t"),
        ("GITLAB_TOKEN", "a"),
        ("WORK_TOKEN", "b"),
        ("MOSAIC_HISTORY_SALT", "s"),
    ):
        monkeypatch.setenv(name, value)
    prev = tmp_path / "prev.json"
    gitlab_com = history_key(cli._parse_gitlab("https://gitlab.com|tom.boquet|X"), "s")
    assert gitlab_com is not None
    prev.write_text(
        json.dumps(
            {
                "generated_at": "2026-12-21T00:00:00Z",
                "start": "2025-12-22",
                "end": "2026-12-21",
                "sources": SYNCED,  # the label "self-hosted GitLab 2" once belonged to another account
                "days": [{"date": "2026-12-19", "github": 0, "gitlab": 5}],
                "gitlab_by_source": {gitlab_com: {"2026-12-19": 5}},
            }
        )
    )
    out = tmp_path / "c.json"
    args = ["fetch", "--out", str(out), "--today", "2026-12-22", "--previous", str(prev)]
    args += [
        "--gitlab",
        "https://gitlab.com|tom.boquet|GITLAB_TOKEN",
        "--gitlab",
        "https://git.example.com|tom|WORK_TOKEN",
    ]
    assert runner.invoke(cli.app, args).exit_code == 0
    assert json.loads(out.read_text())["sources"][2]["status"] == "unavailable"
