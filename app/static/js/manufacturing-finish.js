/* Fin de fabrication (v2.55.0) — case « tout sélectionner » par tableau.
   Chaque tableau (Fiches à remplir / Entrée en stock) est dans son propre <form> ;
   la case maîtresse ne coche que les lignes de SON formulaire. Utile pour
   l'affectation par lot des champs. CSP-safe (aucun handler inline). */
(function () {
  "use strict";

  function boxesIn(form) {
    return Array.prototype.slice.call(
      form.querySelectorAll('input[name="serial[]"]')
    );
  }

  function syncMaster(form) {
    var master = form.querySelector("[data-mfg-all]");
    if (!master) return;
    var boxes = boxesIn(form);
    var checked = boxes.filter(function (b) { return b.checked; }).length;
    master.checked = boxes.length > 0 && checked === boxes.length;
    master.indeterminate = checked > 0 && checked < boxes.length;
  }

  document.addEventListener("change", function (e) {
    var t = e.target;
    if (!t) return;
    if (t.matches && t.matches("[data-mfg-all]")) {
      var form = t.closest("form");
      if (!form) return;
      boxesIn(form).forEach(function (b) { b.checked = t.checked; });
      return;
    }
    if (t.name === "serial[]") {
      var f = t.closest("form");
      if (f) syncMaster(f);
    }
  });
})();
