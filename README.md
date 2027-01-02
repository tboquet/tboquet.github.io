# tboquet.github.io

The personal page of [tboquet](https://github.com/tboquet), served by GitHub Pages at
<https://tboquet.github.io/>. Plain HTML, CSS and two scripts, with no framework. The Pages build
only adds the contribution snapshot and fills a few facts into the HTML.

## The contribution mosaic

The activity section shows one mosaic for GitHub and GitLab together, laid out like GitLab's
profile calendar and coloured with GitHub's five-step green scale. Each square is a day; its shade
is the day's GitHub + GitLab total, by quartile of active days.

Freshness comes from two places:

- **Synced snapshot.** `.github/workflows/pages.yml` runs every 10 minutes. It runs the `mosaic`
  CLI (`tools/mosaic`), which writes `data/contributions.json`, and redeploys only when the counts
  changed. The file holds per-day counts only, so no private repository or project name leaves the
  workflow.
- **Live GitHub.** In the browser, `assets/mosaic.js` also asks a public GitHub contributions API
  for today's counts. It reloads both on page load and every 10 minutes while the tab is visible.

The same run also draws `mosaic.svg`, `mosaic-dark.svg` and `mosaic-auto.svg` at the site root.
`mosaic-auto.svg` switches between GitHub's light and dark greens with the viewer's colour scheme.
A workflow in [tboquet/tboquet](https://github.com/tboquet/tboquet) copies it into that repo every 30
minutes, so the profile README shows the same mosaic from a file of its own.

### Sources and secrets

| What | Where to set it | Needed |
|---|---|---|
| GitHub public contributions | nothing, the workflow token reads them | yes, works out of the box |
| GitHub private contributions | secret `CONTRIBUTIONS_GITHUB_TOKEN`: a fine-grained token with no repository access; the profile must show private contributions | optional |
| gitlab.com (`tom.boquet`) | secret `GITLAB_TOKEN`: a personal access token with `read_api`. The profile is private, so without it GitLab shows zero | yes, for GitLab |
| A self-hosted GitLab | secrets `GITLAB_WORK_URL` and `GITLAB_WORK_TOKEN` (`read_api`), variable `GITLAB_WORK_USER`; secret `MOSAIC_HISTORY_SALT` (any long random string) so a failed fetch keeps that account's last counts | optional |

When a source fails, the snapshot keeps that source's last known counts and marks it `stale`
instead of dropping it to zero; with several GitLab accounts, each falls back to its own counts.
A GitLab token must belong to the configured user, or the account is skipped. A self-hosted GitLab
appears in the public snapshot only as "self-hosted GitLab N". Error details go to the workflow log,
not the snapshot; keep `GITLAB_WORK_URL` a secret so that the log masks it. The last published snapshot lives on the `contributions-data` branch, written
only after a deploy succeeds; its updates also keep GitHub from switching the schedule off after 60
quiet days.

The fetcher also reads the merge requests the user opened, and counts each one once, whether or not
GitLab's events list already has it.

## Analytics

`assets/analytics.js` adds Google Analytics 4 once a measurement ID is set. The ID is the one value
to fill in: `<meta name="ga-measurement-id" content="G-...">` in `index.html`. Only a GA4 ID that
starts with `G-` counts. While it is empty, the script stops at once: no Google script, no cookie
and no footer line.

With an ID, analytics starts with the page and nothing asks the visitor first. A line in the footer
says that the page counts visits with Google Analytics, with a button to turn it off. Turning it off
removes the `_ga` cookies and reloads the page at the same place, so Google's tag does not load
until the visitor turns it back on. The choice is kept in that browser, in every open tab. If the
browser blocks storage, the page does not reload: it stops the cookies and custom events for that
visit only. Advertising storage, Google signals and ad personalization stay off.

What it records:

- **Page views, 90% scrolls and outbound link clicks**, from GA4's enhanced measurement (on by
  default for a web data stream). The menu jumps to sections on the same page; if they show up as
  extra page views, turn off "Page changes based on browser history events" in the stream's
  enhanced measurement settings.
- **`section_view`** with `section_name`, once per section per visit.
- **`nav_click`** with `link_text`, for the menu at the top.
- **`mosaic_explore`**, the first time a visitor hovers or focuses the mosaic.

In Google Analytics, register `section_name` and `link_text` as event-scoped custom dimensions to
see them in reports.

## Search and AI answers

The page is plain HTML, so search engines and AI agents can read it without running scripts. The
build fills in the activity numbers and the footer year from the last sync, which the browser script
otherwise draws, and the date the page content last changed. Google's AI features use the normal Search index: the page must be indexed and eligible for a
snippet, and no special markup is needed. Steps that only the account owner can take:

- **Google Search Console:** add `https://tboquet.github.io/` with the HTML tag method and paste the
  `<meta name="google-site-verification">` line where the comment in `index.html` marks. Then submit
  `sitemap.xml`, request indexing for the home page, and check the generative AI setting and report.
- **Bing Webmaster Tools:** import the site from Search Console. Bing's index feeds Microsoft Copilot
  and some other AI search tools.
- **Links from tboquet's profiles:** the website field on the GitHub and LinkedIn profiles, and this
  repository's description and website, should point to `https://tboquet.github.io/`.
- **AI traffic in Analytics:** in GA4, add a custom channel group with an "AI assistants" channel
  above Referral, whose session source partially matches the regex
  `chatgpt\.com|chat\.openai\.com|perplexity\.ai|claude\.ai|gemini\.google\.com|copilot\.microsoft\.com`.
  Linking Search Console to GA4 also adds its Generative AI report, on clicks from Google's AI
  features.

## Working on it

```bash
make serve      # preview at http://localhost:8000
make check      # ruff, mypy and pytest for the fetcher; syntax check for the page script
make snapshot   # rebuild data/contributions.json locally (GITHUB_TOKEN required, GITLAB_TOKEN optional)
```

The CLI is Typer: `uv run --project tools/mosaic mosaic --help`, and
`mosaic --install-completion` for shell completion.

Design notes and the research behind them are in [DESIGN.md](DESIGN.md).
