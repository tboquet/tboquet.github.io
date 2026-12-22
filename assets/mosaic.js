// Joint GitHub + GitLab contribution mosaic.
// Loads the synced snapshot (data/contributions.json, rebuilt by a scheduled GitHub Action),
// overlays live GitHub counts when the public API answers, and refreshes every ten minutes.
(() => {
  "use strict";

  const SNAPSHOT_URL = "/data/contributions.json";
  const LIVE_GITHUB_URL = "https://github-contributions-api.jogruber.de/v4/tboquet?y=last";
  const REFRESH_MS = 10 * 60 * 1000;
  const LIVE_TIMEOUT_MS = 6000;
  const SNAPSHOT_TIMEOUT_MS = 8000;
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
  // Each source keeps its last good answer, so one failed refresh never blanks the other's counts.
  let lastSnapshot = null;
  let lastLive = null;
  let liveAt = 0;

  // Safari 13 has no replaceChildren.
  function setChildren(el, frag) {
    while (el.firstChild) el.removeChild(el.firstChild);
    el.appendChild(frag);
  }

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

  // Pure: 0 for an empty day, then 1 to 4 by quartile, so one huge day doesn't wash out the year.
  function levels(days) {
    const active = days.map((d) => d.total).filter((n) => n > 0).sort((a, b) => a - b);
    const q = (p) => active.length ? active[Math.min(active.length - 1, Math.floor(p * active.length))] : 0;
    const cuts = [q(0.25), q(0.5), q(0.75)];
    return (n) => (n <= 0 ? 0 : n <= cuts[0] ? 1 : n <= cuts[1] ? 2 : n <= cuts[2] ? 3 : 4);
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
    return [0, 1, 2, 3, 4].map((i) => hexToRgb(css.getPropertyValue("--l" + i)));
  }
  const colorOf = (d, level, pal) => pal[level(d.total)];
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
      c.className = "l" + level(d.total);
      frag.appendChild(c);
    });
    setChildren(grid, frag);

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
    setChildren(months, mfrag);

    // On narrow screens the year scrolls sideways; start on the most recent weeks.
    const frame = grid.closest(".mosaic__frame");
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

  function paintMark(days, level, pal) {
    const tail = days.slice(-49);
    const mark = $(".mark__grid");
    const icon = document.createElement("canvas");
    icon.width = icon.height = 32;
    const ictx = icon.getContext("2d");
    ictx.fillStyle = rgb(pal[0]);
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
    const sources = (snapshot && snapshot.sources) || [];
    const synced = sources.some((s) => s.status !== "unavailable");
    // generated_at is when the counts last changed and were published, not every check.
    const at = synced ? Date.parse(snapshot.generated_at) : null;
    const ago = at ? Math.max(0, Math.round((Date.now() - at) / 60000)) : null;
    const parts = [];
    if (liveOk) parts.push("GitHub live.");
    if (ago !== null) parts.push(ago < 1 ? "Updated just now." : ago < 120 ? "Updated " + ago + " min ago." : "Updated " + Math.round(ago / 60) + " h ago.");
    const stale = [...new Set(sources.filter((s) => s.status === "stale").map((s) => s.name === "github" ? "GitHub" : "GitLab"))];
    if (stale.length) parts.push(stale.join(" and ") + " counts are from an earlier sync.");
    el.textContent = parts.join(" ");
  }

  async function load() {
    lastLoad = Date.now();
    const [snap, live] = await Promise.allSettled([
      getJSON(SNAPSHOT_URL, SNAPSHOT_TIMEOUT_MS),
      getJSON(LIVE_GITHUB_URL, LIVE_TIMEOUT_MS),
    ]);
    if (snap.status === "fulfilled") lastSnapshot = snap.value;
    if (live.status === "fulfilled") { lastLive = live.value; liveAt = Date.now(); }
    // An old live answer must not hold up counts that a newer sync of GitHub corrected downward.
    const synced = lastSnapshot && Date.parse(lastSnapshot.generated_at) > liveAt &&
      (lastSnapshot.sources || []).some((s) => s.name === "github" && s.status === "ok");
    if (live.status !== "fulfilled" && synced) lastLive = null;
    if (!lastSnapshot && !lastLive) {
      if (!current) readout.textContent = "Activity is unavailable right now.";
      return;
    }
    const now = new Date();
    const todayMs = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate());
    current = buildWindow(lastSnapshot, lastLive, todayMs);
    render(current);
    restoreActive();
    freshness(lastSnapshot, live.status === "fulfilled");
  }

  // The selected day is kept by date, so it survives refreshes, theme redraws and the window
  // moving forward at midnight.
  let activeDate = null;
  const cellAt = (idx) => grid.querySelector(`i[data-idx="${idx}"]`);
  const indexOfDate = (date) => (current ? current.findIndex((d) => d.date === date) : -1);
  function show(idx, scroll) {
    if (!current || idx < 0 || idx >= current.length) return;
    const prev = grid.querySelector("i.is-active");
    if (prev) prev.classList.remove("is-active");
    activeDate = current[idx].date;
    const cell = cellAt(idx);
    if (!cell) return;
    cell.classList.add("is-active");
    readout.textContent = describe(current[idx]);
    if (scroll) cell.scrollIntoView({ block: "nearest", inline: "nearest" });
  }
  function restoreActive() {
    const idx = activeDate ? indexOfDate(activeDate) : -1;
    if (idx >= 0) show(idx, document.activeElement === grid);
    else if (activeDate) { activeDate = null; readout.textContent = "Hover or tap a day."; }
    if (!activeDate && document.activeElement === grid) show(current.length - 1, true);
  }
  const idxOf = (target) => {
    const cell = target && target.closest ? target.closest("i[data-idx]") : null;
    return cell ? Number(cell.dataset.idx) : -1;
  };
  grid.addEventListener("pointerover", (e) => show(idxOf(e.target), false));
  grid.addEventListener("click", (e) => show(idxOf(e.target), false));
  grid.tabIndex = 0;
  grid.addEventListener("focus", () => { if (!activeDate && current) show(current.length - 1, true); });
  grid.addEventListener("keydown", (e) => {
    if (!current) return;
    const step = { ArrowUp: -1, ArrowDown: 1, ArrowLeft: -7, ArrowRight: 7 }[e.key];
    if (!step) return;
    e.preventDefault();
    const at = activeDate ? indexOfDate(activeDate) : -1;
    const from = at < 0 ? current.length - 1 : at;
    show(Math.min(current.length - 1, Math.max(0, from + step)), true);
  });

  const year = $("[data-year]");
  if (year) year.textContent = String(new Date().getFullYear());

  // The corner mark and favicon are canvases: redraw them when light and dark switch.
  if (window.matchMedia) {
    const scheme = window.matchMedia("(prefers-color-scheme: dark)");
    const redraw = () => { if (current) { render(current); restoreActive(); } };
    if (scheme.addEventListener) scheme.addEventListener("change", redraw);
    else if (scheme.addListener) scheme.addListener(redraw); // Safari 13 and older webviews
  }

  load();
  setInterval(() => { if (document.visibilityState === "visible") load(); }, REFRESH_MS);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && Date.now() - lastLoad > REFRESH_MS) load();
  });
})();
