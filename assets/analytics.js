// Google Analytics 4 for this page.
// The measurement ID lives in one place: <meta name="ga-measurement-id"> in index.html.
// While it is empty, this script does nothing: no Google script, no cookie, no footer line.
// With an ID, analytics starts with the page. A footer line says so and lets a visitor turn it off.
(() => {
  "use strict";

  const meta = document.querySelector('meta[name="ga-measurement-id"]');
  const ID = meta ? meta.content.trim() : "";
  if (!/^G-[A-Z0-9]+$/.test(ID)) return;

  const KEY = "analytics"; // "off" once the visitor turns it off, kept in this browser only
  let off = false;
  try { off = localStorage.getItem(KEY) === "off"; } catch { /* storage blocked */ }
  let kept = true; // false when the browser would not keep the choice past this visit
  const remember = (v) => {
    try { if (v) localStorage.setItem(KEY, "off"); else localStorage.removeItem(KEY); kept = true; } catch { kept = false; }
  };

  window.dataLayer = window.dataLayer || [];
  function gtag() { window.dataLayer.push(arguments); }
  // Advertising storage, ad data and personalization stay off in every case.
  gtag("consent", "default", {
    ad_storage: "denied",
    ad_user_data: "denied",
    ad_personalization: "denied",
    analytics_storage: off ? "denied" : "granted",
  });

  let loaded = false;
  function start() {
    window["ga-disable-" + ID] = false;
    gtag("consent", "update", { analytics_storage: "granted" });
    if (!loaded) {
      loaded = true;
      gtag("js", new Date());
      gtag("config", ID, { allow_google_signals: false, allow_ad_personalization_signals: false });
      const s = document.createElement("script");
      s.async = true;
      s.src = "https://www.googletagmanager.com/gtag/js?id=" + encodeURIComponent(ID);
      document.head.appendChild(s);
    }
    track();
  }

  // Google documents its off switch as something set before the tag starts, so turning analytics
  // off also reloads the page: the new view never loads Google's tag.
  const PLACE = "analytics-scroll";
  function stop(reload, clicked) {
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
    // Reload only when the browser keeps the choice; otherwise the reload would start analytics again.
    if (reload && loaded && kept) {
      try { sessionStorage.setItem(PLACE, window.scrollY + (clicked ? "|focus" : "")); } catch { /* storage blocked */ }
      location.reload();
    }
  }

  // Page views and outbound link clicks come from GA4's enhanced measurement.
  // These add which sections people reach, the menu links they use and whether they explore the mosaic.
  // Custom events stop as soon as analytics is turned off, not only once Google's flag is read.
  const send = (name, params) => { if (off) return false; gtag("event", name, params); return true; };
  let tracking = false;
  let rescan = () => {};
  function track() {
    // Turned back on: look again at the sections already on screen, so they still count.
    if (tracking) { rescan(); return; }
    tracking = true;
    const seen = new Set();
    if ("IntersectionObserver" in window) {
      // A section counts once it stays on screen for a second, so a jump from the menu
      // does not count every section it scrolls past.
      const timers = new Map();
      const counted = new Set();
      const io = new IntersectionObserver((entries) => {
        for (const e of entries) {
          const el = e.target;
          // On screen means a third of the section, or a third of the screen for tall sections.
          const onScreen = e.isIntersecting && (e.intersectionRatio >= 0.35 ||
            (e.rootBounds && e.intersectionRect.height >= 0.35 * e.rootBounds.height));
          if (!onScreen) { clearTimeout(timers.get(el)); timers.delete(el); continue; }
          if (timers.has(el)) continue;
          timers.set(el, setTimeout(() => {
            timers.delete(el);
            if (off) return; // count it later if analytics is turned back on
            const name = el.id || el.className.split(" ")[0] || "section";
            if (!seen.has(name)) { seen.add(name); send("section_view", { section_name: name }); }
            counted.add(el);
            io.unobserve(el);
          }, 1000));
        }
      }, { threshold: [0, 0.1, 0.2, 0.35, 0.5, 0.75, 1] });
      const sections = Array.from(document.querySelectorAll("main > section"));
      sections.forEach((s) => io.observe(s));
      // Observing a section again reports whether it is on screen now.
      rescan = () => sections.filter((s) => !counted.has(s)).forEach((s) => { io.unobserve(s); io.observe(s); });
    }
    document.querySelectorAll(".top nav a").forEach((a) => {
      a.addEventListener("click", () => send("nav_click", { link_text: a.textContent.trim() }));
    });
    const grid = document.querySelector("[data-grid]");
    if (grid) {
      const once = () => {
        if (!send("mosaic_explore")) return;
        grid.removeEventListener("pointerover", once);
        grid.removeEventListener("focusin", once);
      };
      grid.addEventListener("pointerover", once);
      grid.addEventListener("focusin", once);
    }
  }

  // One quiet footer line that says the page uses Google Analytics, with a switch to turn it off.
  let text = null;
  let toggle = null;
  function setLine() {
    if (!text) return;
    text.textContent = off ? (kept ? "Google Analytics is off in this browser. " : "Google Analytics is off for this visit. ") : "This page counts visits with Google Analytics. ";
    toggle.textContent = off ? "Turn it on" : "Turn it off";
  }
  function apply(nextOff, clicked) {
    off = nextOff;
    setLine();
    if (off) stop(true, clicked); else start();
  }
  const foot = document.querySelector(".foot");
  if (foot) {
    const p = document.createElement("p");
    p.className = "foot__analytics";
    text = document.createElement("span");
    text.id = "analytics-state";
    toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "foot__link";
    toggle.setAttribute("aria-describedby", "analytics-state");
    toggle.addEventListener("click", () => { remember(!off); apply(!off, true); });
    p.append(text, toggle);
    foot.appendChild(p);
  }

  setLine();
  if (!off) start();

  // After the reload that turning it off causes, go back to where the visitor was.
  try {
    const saved = sessionStorage.getItem(PLACE);
    if (saved !== null) {
      sessionStorage.removeItem(PLACE);
      const [y, focus] = saved.split("|");
      window.addEventListener("load", () => {
        window.scrollTo(0, Number(y) || 0);
        // Only the tab where the visitor pressed the button gets focus back.
        if (focus && toggle) toggle.focus({ preventScroll: true });
      }, { once: true });
    }
  } catch { /* storage blocked */ }

  // Turning it off in one tab stops it in the others too.
  window.addEventListener("storage", (e) => {
    if (e.key === KEY) apply(e.newValue === "off");
  });
  // A page brought back from the back/forward cache missed those events, so read the choice again.
  window.addEventListener("pageshow", (e) => {
    if (!e.persisted) return;
    let now = off;
    try { now = localStorage.getItem(KEY) === "off"; } catch { return; }
    if (now !== off) apply(now);
  });
})();
