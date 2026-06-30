/* ============================================================================
   theme-init.js — bascule thème clair / sombre.
   Chargé dans <head> (synchrone) : applique le thème mémorisé AVANT le paint
   pour éviter tout flash. Le choix est mémorisé par navigateur (localStorage).
   CSP-safe (fichier externe, pas d'inline). Aucune dépendance.
   ========================================================================== */
(function () {
  "use strict";
  var KEY = "innled-theme";

  function apply(theme) {
    if (theme === "dark") {
      document.documentElement.setAttribute("data-theme", "dark");
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
  }

  var saved = null;
  try { saved = localStorage.getItem(KEY); } catch (e) {}
  apply(saved === "dark" ? "dark" : "light");

  function isDark() {
    return document.documentElement.getAttribute("data-theme") === "dark";
  }

  function refresh(btn) {
    var dark = isDark();
    var label = btn.querySelector("[data-theme-label]");
    var icon = btn.querySelector("[data-theme-icon]");
    if (label) label.textContent = dark ? (btn.dataset.labelLight || "Clair") : (btn.dataset.labelDark || "Sombre");
    if (icon) icon.textContent = dark ? "light_mode" : "dark_mode";
    btn.setAttribute("aria-pressed", dark ? "true" : "false");
  }

  function bind() {
    var buttons = document.querySelectorAll("[data-theme-toggle]");
    buttons.forEach(function (btn) {
      refresh(btn);
      btn.addEventListener("click", function () {
        var next = isDark() ? "light" : "dark";
        apply(next);
        try { localStorage.setItem(KEY, next); } catch (e) {}
        buttons.forEach(refresh);
      });
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bind);
  } else {
    bind();
  }
})();
