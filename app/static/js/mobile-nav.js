/* ============================================================================
   mobile-nav.js — Pilotage du tiroir de navigation mobile
   ----------------------------------------------------------------------------
   Patron Observer (leger) : un etat unique "tiroir ouvert/ferme" notifie les
   elements concernes (cadre, backdrop, hamburger, body). Aucune dependance.
   Ouverture : hamburger. Fermeture : voile, clic sur un item de nav, ou Echap.
   ========================================================================== */
(function () {
  "use strict";

  var frame = document.querySelector(".app-frame");
  if (!frame) return;

  var openers = document.querySelectorAll("[data-drawer-open]");
  var closers = document.querySelectorAll("[data-drawer-close]");
  var sidebar = document.getElementById("appSidebar");

  // Source unique d'etat -> notifie toutes les vues concernees (Observer).
  function setOpen(open) {
    frame.classList.toggle("drawer-open", open);
    document.body.classList.toggle("drawer-locked", open);
    openers.forEach(function (btn) {
      btn.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  function isOpen() {
    return frame.classList.contains("drawer-open");
  }

  openers.forEach(function (btn) {
    btn.addEventListener("click", function () { setOpen(!isOpen()); });
  });
  closers.forEach(function (btn) {
    btn.addEventListener("click", function () { setOpen(false); });
  });

  // Fermeture au clic sur un item de navigation (parcours mobile).
  if (sidebar) {
    sidebar.addEventListener("click", function (event) {
      if (event.target.closest(".nav-item")) setOpen(false);
    });
  }

  // Fermeture a la touche Echap.
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && isOpen()) setOpen(false);
  });
})();
