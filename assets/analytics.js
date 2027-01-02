// Google Analytics 4, loaded only after the visitor allows it.
// The measurement ID lives in one place: <meta name="ga-measurement-id"> in index.html.
// While it is empty, this script does nothing: no Google script, no cookie, no notice.
(() => {
  "use strict";

  const meta = document.querySelector('meta[name="ga-measurement-id"]');
  const ID = meta ? meta.content.trim() : "";
  if (!/^G-[A-Z0-9]+$/.test(ID)) return;

  const KEY = "analytics-consent"; // "granted" or "denied", kept in this browser only
  let choice = null;
  try { choice = localStorage.getItem(KEY); } catch { /* storage blocked */ }
  const remember = (v) => { choice = v; try { localStorage.setItem(KEY, v); } catch { /* private mode */ } };

  window.dataLayer = window.dataLayer || [];
  function gtag() { window.dataLayer.push(arguments); }
  // Basic consent mode: everything denied until the visitor chooses, and no Google script before.
  gtag("consent", "default", {
    ad_storage: "denied",
    ad_user_data: "denied",
    ad_personalization: "denied",
    analytics_storage: "denied",
  });

  let loaded = false;
  function load() {
    window["ga-disable-" + ID] = false;
    gtag("consent", "update", { analytics_storage: "granted" }); // advertising stays denied
    if (loaded) return;
    loaded = true;
    gtag("js", new Date());
    gtag("config", ID, { allow_google_signals: false, allow_ad_personalization_signals: false });
    const s = document.createElement("script");
    s.async = true;
    s.src = "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(ID);
    document.head.appendChild(s);
    track();
  }

  function stop() {
    window["ga-disable-" + ID] = true;
    gtag("consent", "update", { analytics_storage: "denied" });
    // Remove the cookies Google Analytics set on this site.
    const host = location.hostname;
    document.cookie.split(";").map((c) => c.split("=")[0].trim())
      .filter((n) => n === "_ga" || n.startsWith("_ga_"))
      .forEach((n) => {
        for (const d of ["", "; domain=" + host, "; domain=." + host]) {
          document.cookie = n + "=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/" + d;
        }
      });
  }

  // Page views and outbound link clicks come from GA4's enhanced measurement.
  // These add which sections people reach, the menu links they use and whether they explore the mosaic.
  let tracking = false;
  function track() {
    if (tracking) return;
    tracking = true;
    const seen = new Set();
    if ("IntersectionObserver" in window) {
      // A section counts once it stays on screen for a second, so a jump from the menu
      // does not count every section it scrolls past.
      const timers = new Map();
      const io = new IntersectionObserver((entries) => {
        for (const e of entries) {
          const el = e.target;
          // On screen means a third of the section, or a third of the screen for tall sections.
          const onScreen = e.isIntersecting && (e.intersectionRatio >= 0.35 ||
            (e.rootBounds && e.intersectionRect.height >= 0.35 * e.rootBounds.height));
          if (!onScreen) { clearTimeout(timers.get(el)); timers.delete(el); continue; }
          if (timers.has(el)) continue;
          timers.set(el, setTimeout(() => {
            const name = el.id || el.className.split(" ")[0] || "section";
            if (!seen.has(name)) { seen.add(name); gtag("event", "section_view", { section_name: name }); }
            io.unobserve(el);
          }, 1000));
        }
      }, { threshold: [0, 0.1, 0.2, 0.35, 0.5, 0.75, 1] });
      document.querySelectorAll("main > section").forEach((s) => io.observe(s));
    }
    document.querySelectorAll(".top nav a").forEach((a) => {
      a.addEventListener("click", () => gtag("event", "nav_click", { link_text: a.textContent.trim() }));
    });
    const grid = document.querySelector("[data-grid]");
    if (grid) {
      const once = () => {
        gtag("event", "mosaic_explore");
        grid.removeEventListener("pointerover", once);
        grid.removeEventListener("focusin", once);
      };
      grid.addEventListener("pointerover", once);
      grid.addEventListener("focusin", once);
    }
  }

  // The notice: one short line in the footer's type, at the bottom of the screen.
  let bar = null;
  function ask(focus) {
    if (bar) { show(focus); return; }
    bar = document.createElement("div");
    bar.className = "consent";
    bar.setAttribute("role", "region");
    bar.setAttribute("aria-label", "Analytics choice");
    // The question goes into a polite live region after the bar is in the page, so screen readers
    // announce it without taking focus away from the page on arrival.
    bar.innerHTML =
      '<p aria-live="polite" data-question></p>' +
      '<p class="consent__actions"><button type="button" data-allow>Allow</button> <button type="button" data-deny>No thanks</button></p>';
    bar.querySelector("[data-allow]").addEventListener("click", () => { remember("granted"); hide(); load(); setLabel(); });
    bar.querySelector("[data-deny]").addEventListener("click", () => { remember("denied"); hide(); stop(); setLabel(); });
    document.body.appendChild(bar);
    show(focus);
    setTimeout(() => {
      bar.querySelector("[data-question]").textContent =
        "May I count your visit with Google Analytics? It sets cookies and tells Google, outside Quebec, which parts of this page you see and which links you follow. Nothing is sent unless you allow it.";
      if (!bar.hidden) document.body.style.paddingBottom = bar.offsetHeight + "px"; // the text sets the height
    }, 100);
  }
  // Keep the end of the page clear of the bar while it shows.
  function show(focus) {
    bar.hidden = false;
    document.body.style.paddingBottom = bar.offsetHeight + "px";
    if (focus) bar.querySelector("[data-allow]").focus();
  }
  function hide() {
    const hadFocus = bar.contains(document.activeElement);
    bar.hidden = true;
    document.body.style.paddingBottom = "";
    if (hadFocus && label) label.focus({ preventScroll: true });
  }

  // A footer link to change the choice later, as easy as giving it.
  let label = null;
  function setLabel() {
    if (!label) return;
    label.textContent = choice === "granted" ? "Analytics: on. Change" : "Analytics: off. Change";
  }
  const foot = document.querySelector(".foot");
  if (foot) {
    const p = document.createElement("p");
    label = document.createElement("button");
    label.type = "button";
    label.className = "foot__link";
    label.addEventListener("click", () => ask(true));
    p.appendChild(label);
    foot.appendChild(p);
  }

  setLabel();
  if (choice === "granted") load();
  else if (choice !== "denied") ask(false);

  // A choice made in another tab applies here too, so turning analytics off stops it everywhere.
  window.addEventListener("storage", (e) => {
    if (e.key !== KEY) return;
    choice = e.newValue;
    if (bar && !bar.hidden) hide();
    if (choice === "granted") load();
    else stop();
    setLabel();
  });
})();
