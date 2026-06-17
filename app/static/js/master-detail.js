/* ============================================================================
   master-detail.js — bascule présentationnelle « liste à gauche / détail à droite »
   N'ajoute AUCUN champ et ne modifie aucun formulaire : se contente d'afficher
   un seul volet à la fois. Tous les inputs des volets cachés restent dans le DOM
   et sont donc soumis normalement (comportement « enregistrer tout » préservé).

   Contrat HTML :
     <div class="md" data-md>
       <nav class="md-list">
         <button type="button" data-md-go="ID">…</button> …
       </nav>
       <div class="md-detail">
         <section class="md-pane" data-md-pane="ID">…</section> …
       </div>
     </div>
   Le volet par défaut = celui portant [data-md-default], sinon le premier.
   La sélection est mémorisée par page (sessionStorage).
   ============================================================================ */
(function () {
  "use strict";

  function key(container, idx) {
    return "md:" + location.pathname + "#" + idx;
  }

  function activate(container, id, store) {
    var panes = container.querySelectorAll("[data-md-pane]");
    var btns = container.querySelectorAll("[data-md-go]");
    var matched = false;
    panes.forEach(function (p) {
      var on = p.getAttribute("data-md-pane") === id;
      p.hidden = !on;
      p.classList.toggle("on", on);
      if (on) matched = true;
    });
    btns.forEach(function (b) {
      var on = b.getAttribute("data-md-go") === id;
      b.classList.toggle("on", on);
      b.setAttribute("aria-current", on ? "true" : "false");
    });
    if (matched && store != null) {
      try { sessionStorage.setItem(store, id); } catch (e) {}
    }
    return matched;
  }

  function initContainer(container, idx) {
    var panes = container.querySelectorAll("[data-md-pane]");
    if (!panes.length) return;
    var store = key(container, idx);

    // default selection: stored → [data-md-default] → first pane
    var wanted = null;
    try { wanted = sessionStorage.getItem(store); } catch (e) {}
    var def = container.querySelector("[data-md-pane][data-md-default]");
    var first = panes[0];
    var initial =
      (wanted && container.querySelector('[data-md-pane="' + (window.CSS && CSS.escape ? CSS.escape(wanted) : wanted) + '"]') && wanted) ||
      (def && def.getAttribute("data-md-pane")) ||
      first.getAttribute("data-md-pane");
    activate(container, initial, store);

    container.addEventListener("click", function (e) {
      var btn = e.target.closest("[data-md-go]");
      if (!btn || !container.contains(btn)) return;
      e.preventDefault();
      activate(container, btn.getAttribute("data-md-go"), store);
      // amener le détail dans le viewport sur mobile (sans scrollIntoView)
      if (window.matchMedia && window.matchMedia("(max-width: 900px)").matches) {
        var detail = container.querySelector(".md-detail");
        if (detail) {
          var top = detail.getBoundingClientRect().top + window.pageYOffset - 70;
          window.scrollTo({ top: top, behavior: "smooth" });
        }
      }
    });

    // si un input invalide est dans un volet caché à la soumission, on l'affiche
    var form = container.closest("form") || container.querySelector("form");
    container.querySelectorAll("[data-md-pane]").forEach(function (pane) {
      pane.addEventListener("invalid", function (ev) {
        if (pane.hidden) activate(container, pane.getAttribute("data-md-pane"), store);
      }, true);
    });
  }

  function boot() {
    document.querySelectorAll("[data-md]").forEach(initContainer);
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
