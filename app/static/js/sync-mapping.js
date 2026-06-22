/* ============================================================================
   sync-mapping.js — Compteur live "X / Y champs" du mapping Sync SQL
   ----------------------------------------------------------------------------
   Patron Observer : chaque bascule de colonne notifie sa table miroir, qui
   recalcule le nombre de colonnes repliquees (cles verrouillees incluses).
   Sans effet sur les pages sans [data-mirror-table].
   ========================================================================== */
(function () {
  "use strict";

  var tables = document.querySelectorAll("[data-mirror-table]");
  if (!tables.length) return;

  function refresh(table) {
    var cols = table.querySelectorAll(".mirror-col");
    var active = 0;
    cols.forEach(function (col) {
      var checked = col.querySelector(".toggle-input:checked");
      if (col.classList.contains("is-locked") || checked) active += 1;
    });
    var badge = table.querySelector("[data-mirror-count]");
    if (badge) badge.textContent = active + " / " + cols.length + " champs";
  }

  tables.forEach(function (table) {
    refresh(table);
    table.addEventListener("change", function (event) {
      if (event.target.classList.contains("toggle-input")) refresh(table);
    });
  });
})();
