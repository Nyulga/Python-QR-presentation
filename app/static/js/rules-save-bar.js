/* ============================================================================
   rules-save-bar.js — barre de sauvegarde sticky des 4 pages « Regles ».
   Detecte les modifications, soumet le bon formulaire, avertit avant de quitter
   avec des changements non enregistres.

   v2.1.2 : extrait du script INLINE de partials/rules_save_bar.html. La CSP de
   l'app (`script-src 'self'`, voir app/core/middleware.py) bloque tout script
   inline -> on l'externalise pour rester conforme (comme tout le JS du projet).
   Guard DOMContentLoaded ajoute pour fonctionner quel que soit l'ordre de chargement.
   ============================================================================ */
(function () {
  "use strict";

  function init() {
    var bar = document.getElementById("rules-save-bar");
    if (!bar) return;
    var trigger = document.getElementById("rules-save-trigger");
    var lastForm = null;

    function markDirty() {
      bar.classList.add("is-dirty");
      bar.removeAttribute("aria-hidden");
    }

    document.querySelectorAll("form").forEach(function (f) {
      f.addEventListener("change", function () { lastForm = f; markDirty(); });
      f.addEventListener("input",  function () { lastForm = f; markDirty(); });
      f.addEventListener("submit", function () { bar.classList.remove("is-dirty"); });
    });

    if (trigger) {
      trigger.addEventListener("click", function () {
        var activePane = document.querySelector(".md-pane.on, .md-pane:not([hidden])");
        var targetForm = (activePane && activePane.closest("form")) || lastForm
                      || document.querySelector("form");
        if (!targetForm) return;
        var btn = targetForm.querySelector('button[type="submit"]:not([formaction])')
               || targetForm.querySelector('button[type="submit"]');
        if (btn) btn.click(); else targetForm.submit();
      });
    }

    window.addEventListener("beforeunload", function (e) {
      if (bar.classList.contains("is-dirty")) {
        e.preventDefault();
        e.returnValue = "";
      }
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
