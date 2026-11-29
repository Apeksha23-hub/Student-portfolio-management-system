// Portfolio page helpers: scroll-reveal animation and the light/dark toggle.
(function () {
  // --- Light/dark theme -------------------------------------------------
  // Themes that support it read html[data-theme="dark"|"light"]. The choice
  // is remembered in localStorage; default follows the OS setting.
  var root = document.documentElement;
  var stored = null;
  try { stored = localStorage.getItem("pf-theme"); } catch (e) { /* private mode */ }
  var prefersDark = window.matchMedia &&
    window.matchMedia("(prefers-color-scheme: dark)").matches;
  root.setAttribute("data-theme", stored || (prefersDark ? "dark" : "light"));

  document.addEventListener("click", function (event) {
    var btn = event.target.closest(".pf-theme-toggle");
    if (!btn) return;
    var next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    try { localStorage.setItem("pf-theme", next); } catch (e) { /* ignore */ }
  });

  // --- Fade-in on scroll -------------------------------------------------
  var items = document.querySelectorAll(".reveal");
  if (!("IntersectionObserver" in window)) {
    items.forEach(function (el) { el.classList.add("is-visible"); });
    return;
  }
  var observer = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (entry.isIntersecting) {
        entry.target.classList.add("is-visible");
        observer.unobserve(entry.target);
      }
    });
  }, { threshold: 0.12 });
  items.forEach(function (el) { observer.observe(el); });
})();
