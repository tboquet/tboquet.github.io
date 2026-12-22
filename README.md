# tboquet.github.io

The personal page of [tboquet](https://github.com/tboquet), served by GitHub Pages at
<https://tboquet.github.io/>. Plain HTML, CSS and one script; no framework or build step.

## The contribution mosaic

The activity section shows one mosaic for GitHub and GitLab together. Each square is a day: its
strength is the day's total, and its hue shows the mix, blue for GitHub and orange for GitLab.

Freshness comes from two places:

- **Synced snapshot.** `.github/workflows/pages.yml` runs every 10 minutes. It runs the `mosaic`
  CLI (`tools/mosaic`), which writes `data/contributions.json`, and redeploys only when the counts
  changed. The file holds per-day counts only, so no private repository or project name leaves the
  workflow.
- **Live GitHub.** In the browser, `assets/mosaic.js` also asks a public GitHub contributions API
  for today's counts. It reloads both on page load and every 10 minutes while the tab is visible.

The same run also draws `mosaic.svg`, `mosaic-dark.svg` and `mosaic-auto.svg` at the site root.
`mosaic-auto.svg` uses opacity instead of a page colour, so it reads on light and dark GitHub themes.
A workflow in [tboquet/tboquet](https://github.com/tboquet/tboquet) copies it into that repo every 30
minutes, so the profile README shows the same mosaic from a file of its own.

### Sources and secrets

| What | Where to set it | Needed |
|---|---|---|
| GitHub public contributions | nothing, the workflow token reads them | yes, works out of the box |
| GitHub private contributions | secret `CONTRIBUTIONS_GITHUB_TOKEN`: a fine-grained token with no repository access; the profile must show private contributions | optional |
| gitlab.com (`tom.boquet`) | secret `GITLAB_TOKEN`: a personal access token with `read_api`. The profile is private, so without it GitLab shows zero | yes, for GitLab |
| A self-hosted GitLab | variables `GITLAB_WORK_URL` and `GITLAB_WORK_USER`, secret `GITLAB_WORK_TOKEN` (`read_api`) | optional |

When a source fails, the snapshot keeps that source's last known counts and marks it `stale`
instead of dropping it to zero; with several GitLab accounts, each falls back to its own counts.
A GitLab token must belong to the configured user, or the account is skipped. A self-hosted GitLab
appears in the public snapshot only as "self-hosted GitLab N", and error details go to the workflow
log, not the snapshot.

GitLab's events API leaves out merge request events, so the fetcher adds the merge requests the
user opened. Merges and approvals are still not counted, so GitLab totals run a little low. The last published snapshot lives on the `contributions-data` branch, written only after a
deploy succeeds; its updates also keep GitHub from switching the schedule off after 60 quiet days.

### One-time setup

In **Settings → Pages**, set **Source** to **GitHub Actions**. Until then GitHub serves `master`
as-is: the page works, with live GitHub counts and the seed snapshot.

## Working on it

```bash
make serve      # preview at http://localhost:8000
make check      # ruff, mypy and pytest for the fetcher; syntax check for the page script
make snapshot   # rebuild data/contributions.json locally (GITHUB_TOKEN required, GITLAB_TOKEN optional)
```

The CLI is Typer: `uv run --project tools/mosaic mosaic --help`, and
`mosaic --install-completion` for shell completion.

Design notes and the research behind them are in [DESIGN.md](DESIGN.md).
