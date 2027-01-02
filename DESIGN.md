# Design notes

The page leads with the name, one sentence on the work, and three figures. A recruiter skimming for
ten seconds gets role, scale and results; a search engine gets the same in plain HTML.

## Principles

**Aesthetics, recursive design, simplicity**, in tboquet's words. Applied as:

- **One type family.** Inter for text and Inter Display for the name, self-hosted as Latin subsets
  (about 75 KB together), with a monospace for labels and dates. No icons.
- **One grid.** Every section uses the same two columns: a label on the left, content on the right.
  It collapses to one column on phones.
- **One image, made of the work.** The contribution mosaic is the only picture. The corner mark and
  the favicon are redrawn from its last seven weeks on every refresh: the page's logo is its own
  data, which is the recursive part.
- **GitHub's greens, GitLab's layout.** The mosaic uses GitHub's contribution colours so it sits
  well next to GitHub's own calendar, with GitLab's month and weekday labels. Elsewhere the greens
  mark only the small square on section labels, the same square beside a menu link on hover or
  focus, and the highlight in the principles line.
- **Restraint in motion.** Only a hover on a day and the menu's square move, and both stop under
  reduced motion.

## What the research said

- Awwwards' typography honors are mostly type-led sites, and several are typefaces themselves
  (PP Neue Montreal, Exat, TikTok Sans). Type does the structure; colour and motion stay small.
  Source: [Awwwards typography winners](https://www.awwwards.com/inspiration_search/winner_category_typography/?page=1).
- The popular GitHub Pages portfolio lists are mostly templates with cards, icons and skill bars
  ([awesome-github-pages-portfolios](https://github.com/guilyx/awesome-github-pages-portfolios)).
  This page avoids that pattern on purpose: it reads like a sheet of paper, not a dashboard.
- Art institutions in the exhibition list (LUMA Arles, The Renaissance Society) present work as a
  list of titles, places and dates. The Art section follows that format.

## Search and recruiters

- Server-rendered HTML: every word is in `index.html`, nothing waits for the script.
- `<title>`, description, canonical URL, Open Graph and Twitter cards, and a share image
  (`assets/og.png`).
- JSON-LD `ProfilePage` with a `Person`: job title, employer, location, schools, and
  `sameAs` links to GitHub, GitLab and LinkedIn, so search engines join the profiles into one
  person.
- `robots.txt` lets every crawler in, AI crawlers included, and points to `sitemap.xml`. The build
  writes the page's last content change into the sitemap and the JSON-LD `dateModified`.
- The build also writes the activity numbers and footer year into the HTML, so crawlers and AI
  agents that don't run scripts read the figures from the last sync.
- `llms.txt` is a short plain summary with links, for AI tools that look for one. Google Search
  ignores it; it neither helps nor hurts there. It repeats facts from `index.html` by hand, so
  update it when those facts change.
- Light and dark themes follow the system; a print stylesheet hides the mosaic so the page prints as
  a one-page summary.
- Analytics stays out of the way: no banner or question, only one line in the footer's monospace
  that says Google Analytics counts visits, with a button to turn it off.
