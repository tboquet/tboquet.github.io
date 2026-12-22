// Joint GitHub + GitLab contribution mosaic.
// Loads the synced snapshot (data/contributions.json, rebuilt by a scheduled GitHub Action),
// overlays live GitHub counts when the public API answers, and refreshes every ten minutes.
(() => {
  "use strict";

  const SNAPSHOT_URL = "/data/contributions.json";
  const LIVE_GITHUB_URL = "https://github-contributions-api.jogruber.de/v4/tboquet?y=last";
  const REFRESH_MS = 10 * 60 * 1000;
  const LIVE_TIMEOUT_MS = 6000;
  const DAY_MS = 86400000;

  const $ = (sel) => document.querySelector(sel);
  const grid = $("[data-grid]");
  const months = $("[data-months]");
  const readout = $("[data-readout]");
  const nf = new Intl.NumberFormat("en-US");
  const dayFmt = new Intl.DateTimeFormat("en-US", { weekday: "short", month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
  const monthFmt = new Intl.DateTimeFormat("en-US", { month: "short", timeZone: "UTC" });

  let lastLoad = 0;
  let current = null;
  let lastSnapshot = null; // reused when a later refresh of the snapshot fails

  const isoDay = (ms) => new Date(ms).toISOString().slice(0, 10);
  const parseDay = (s) => Date.parse(s + "T00:00:00Z");

  async function getJSON(url, timeoutMs) {
    const ctrl = new AbortController();
    const t = timeoutMs ? setTimeout(() => ctrl.abort(), timeoutMs) : null;
    try {
      const res = await fetch(url, { cache: "no-cache", signal: ctrl.signal });
      if (!res.ok) throw new Error(url + " answered " + res.status);
      return await res.json();
    } finally {
      if (t) clearTimeout(t);
    }
  }

  // Pure: merge the snapshot with live GitHub counts into one dense window ending today (UTC).
  function buildWindow(snapshot, live, todayMs) {
    const byDate = new Map();
    for (const d of (snapshot && snapshot.days) || []) {
      byDate.set(d.date, { github: d.github | 0, gitlab: d.gitlab | 0 });
    }
    for (const d of (live && live.contributions) || []) {
      const row = byDate.get(d.date) || { github: 0, gitlab: 0 };
      row.github = Math.max(row.github, d.count | 0); // live is fresher; never lower a synced count
      byDate.set(d.date, row);
    }
    const endMs = todayMs;
    const startMs = endMs - 364 * DAY_MS;
    const days = [];
    for (let ms = startMs; ms <= endMs; ms += DAY_MS) {
      const date = isoDay(ms);
      const row = byDate.get(date) || { github: 0, gitlab: 0 };
      days.push({ date, ms, github: row.github, gitlab: row.gitlab, total: row.github + row.gitlab });
    }
    return days;
  }

  // Pure: intensity buckets from quartiles of active days, so one huge day doesn't wash out the year.
  function levels(days) {
    const active = days.map((d) => d.total).filter((n) => n > 0).sort((a, b) => a - b);
    const q = (p) => active.length ? active[Math.min(active.length - 1, Math.floor(p * active.length))] : 0;
    const cuts = [q(0.25), q(0.5), q(0.75)];
    return (n) => (n <= 0 ? 0 : n <= cuts[0] ? 0.32 : n <= cuts[1] ? 0.52 : n <= cuts[2] ? 0.74 : 1);
  }

  function summarize(days) {
    let github = 0, gitlab = 0, run = 0, best = 0, busiest = null;
    for (const d of days) {
      github += d.github; gitlab += d.gitlab;
      run = d.total > 0 ? run + 1 : 0;
      best = Math.max(best, run);
      if (d.total > 0 && (!busiest || d.total > busiest.total)) busiest = d;
    }
    return { github, gitlab, total: github + gitlab, streak: best, busiest };
  }

  function describe(d) {
    const parts = [];
    if (d.github) parts.push(nf.format(d.github) + " on GitHub");
    if (d.gitlab) parts.push(nf.format(d.gitlab) + " on GitLab");
    return dayFmt.format(new Date(d.ms)) + ": " + (parts.length ? parts.join(", ") : "no contributions");
  }

  function palette() {
    const css = getComputedStyle(document.documentElement);
    return { gh: hexToRgb(css.getPropertyValue("--gh")), gl: hexToRgb(css.getPropertyValue("--gl")), empty: hexToRgb(css.getPropertyValue("--empty")) };
  }
  const colorOf = (d, level, pal) => d.total === 0 ? pal.empty : mixRgb(pal.empty, mixRgb(pal.gh, pal.gl, d.gitlab / d.total), level(d.total));
  const rgb = (c) => "rgb(" + c.join(",") + ")";

  function render(days) {
    const level = levels(days);
    const pal = palette();
    const pad = new Date(days[0].ms).getUTCDay(); // columns start on Sunday
    const weeks = Math.ceil((pad + days.length) / 7);
    document.documentElement.style.setProperty("--weeks", String(weeks));

    const frag = document.createDocumentFragment();
    for (let i = 0; i < pad; i++) {
      const p = document.createElement("i");
      p.className = "is-pad";
      frag.appendChild(p);
    }
    days.forEach((d, idx) => {
      const c = document.createElement("i");
      c.dataset.idx = String(idx);
      c.tabIndex = -1;
      c.title = describe(d);
      c.style.backgroundColor = rgb(colorOf(d, level, pal));
      frag.appendChild(c);
    });
    grid.replaceChildren(frag);

    // Month labels sit over the first week that starts in that month.
    const labels = new Array(weeks).fill("");
    let lastMonth = -1, lastAt = -10;
    for (let w = 0; w < weeks - 1; w++) {
      const d = days[Math.max(0, w * 7 - pad)];
      const m = new Date(d.ms).getUTCMonth();
      if (m === lastMonth) continue;
      if (w - lastAt < 3) labels[lastAt] = ""; // a month that only grazes the window loses its label
      labels[w] = monthFmt.format(new Date(d.ms));
      lastMonth = m;
      lastAt = w;
    }
    const mfrag = document.createDocumentFragment();
    for (const text of labels) {
      const span = document.createElement("span");
      span.textContent = text;
      mfrag.appendChild(span);
    }
    months.replaceChildren(mfrag);

    // On narrow screens the year scrolls sideways; start on the most recent weeks.
    const frame = grid.parentElement;
    if (frame && frame.scrollWidth > frame.clientWidth) frame.scrollLeft = frame.scrollWidth;

    const s = summarize(days);
    $("[data-total]").textContent = nf.format(s.total);
    $('[data-stat="github"]').textContent = nf.format(s.github);
    $('[data-stat="gitlab"]').textContent = nf.format(s.gitlab);
    $('[data-stat="streak"]').textContent = s.streak + (s.streak === 1 ? " day" : " days");
    $('[data-stat="busiest"]').textContent = s.busiest
      ? new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "UTC" }).format(new Date(s.busiest.ms)) + " · " + nf.format(s.busiest.total)
      : "–";
    grid.setAttribute("aria-label",
      "Daily contributions over the last year: " + nf.format(s.total) + " in total, " +
      nf.format(s.github) + " on GitHub and " + nf.format(s.gitlab) + " on GitLab.");
    paintMark(days, level, pal);
  }

  // Recursive design: the logo and the favicon are the last seven weeks of this same mosaic.
  function hexToRgb(hex) {
    const h = hex.trim().replace("#", "");
    const n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  const mixRgb = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));

  function paintMark(days, level, pal) {
    const tail = days.slice(-49);
    const mark = $(".mark__grid");
    const icon = document.createElement("canvas");
    icon.width = icon.height = 32;
    const ictx = icon.getContext("2d");
    ictx.fillStyle = rgb(pal.empty);
    ictx.fillRect(0, 0, 32, 32);
    const mctx = mark && mark.getContext("2d");
    tail.forEach((d, i) => {
      const col = Math.floor(i / 7), row = i % 7;
      const fill = rgb(colorOf(d, level, pal));
      if (mctx) { mctx.fillStyle = fill; mctx.fillRect(col, row, 1, 1); }
      ictx.fillStyle = fill;
      ictx.fillRect(2 + col * 4, 2 + row * 4, 3, 3);
    });
    let link = document.querySelector('link[rel="icon"][data-live]');
    if (!link) {
      link = document.createElement("link");
      link.rel = "icon";
      link.dataset.live = "";
      document.head.appendChild(link);
    }
    link.href = icon.toDataURL("image/png");
  }

  function freshness(snapshot, liveOk) {
    const el = $("[data-updated]");
    const synced = snapshot && (snapshot.sources || []).some((s) => s.status !== "unavailable");
    const at = synced ? Date.parse(snapshot.generated_at) : null;
    const ago = at ? Math.max(0, Math.round((Date.now() - at) / 60000)) : null;
    const label = ago === null ? "" : ago < 1 ? "Synced just now." : ago < 120 ? "Synced " + ago + " min ago." : "Synced " + Math.round(ago / 60) + " h ago.";
    el.textContent = liveOk ? ("GitHub live. " + label).trim() : label;
  }

  async function load() {
    lastLoad = Date.now();
    const [snap, live] = await Promise.allSettled([getJSON(SNAPSHOT_URL), getJSON(LIVE_GITHUB_URL, LIVE_TIMEOUT_MS)]);
    if (snap.status === "fulfilled") lastSnapshot = snap.value;
    const snapshot = lastSnapshot;
    const liveData = live.status === "fulfilled" ? live.value : null;
    if (!snapshot && !liveData) {
      if (!current) readout.textContent = "Activity is unavailable right now.";
      return;
    }
    const now = new Date();
    const todayMs = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
    current = buildWindow(snapshot, liveData, todayMs);
    render(current);
    freshness(snapshot, Boolean(liveData));
  }

  // Readout on hover, focus and tap; arrow keys move between days.
  let active = null;
  function show(cell) {
    if (!cell || !cell.dataset.idx || !current) return;
    if (active) active.classList.remove("is-active");
    active = cell;
    cell.classList.add("is-active");
    readout.textContent = describe(current[Number(cell.dataset.idx)]);
  }
  grid.addEventListener("pointerover", (e) => show(e.target.closest("i")));
  grid.addEventListener("click", (e) => show(e.target.closest("i")));
  grid.tabIndex = 0;
  grid.addEventListener("focus", () => { if (!active && current) show(grid.querySelector(`i[data-idx="${current.length - 1}"]`)); });
  grid.addEventListener("keydown", (e) => {
    if (!active || !current) return;
    const step = { ArrowUp: -1, ArrowDown: 1, ArrowLeft: -7, ArrowRight: 7 }[e.key];
    if (!step) return;
    e.preventDefault();
    const next = Math.min(current.length - 1, Math.max(0, Number(active.dataset.idx) + step));
    show(grid.querySelector(`i[data-idx="${next}"]`));
  });

  const year = $("[data-year]");
  if (year) year.textContent = String(new Date().getFullYear());

  // Redraw with the other palette when the system switches between light and dark.
  if (window.matchMedia) {
    window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { if (current) render(current); });
  }

  load();
  setInterval(() => { if (document.visibilityState === "visible") load(); }, REFRESH_MS);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && Date.now() - lastLoad > REFRESH_MS) load();
  });
})();
