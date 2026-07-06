/* Rail logistique (v2.4.0) — sélection en direct + indicateur de complétude.
   Le rail liste les produits cochés et signale ce qu'il reste à remplir.
   La validation BLOQUANTE complète (tous les champs affichés) reste faite
   côté serveur ; ici on guide l'utilisateur (sélection + numéro de commande).

   NB : les cases et le numéro de commande sont rattachés au formulaire via
   l'attribut form="logiForm" mais ne sont pas des descendants DOM du <form>.
   On interroge donc le document, pas le <form>. */
(function () {
  "use strict";
  if (!document.querySelector("[data-logi-form]")) return;

  var selsum = document.querySelector("[data-logi-selsum]");
  var ready = document.querySelector("[data-logi-ready]");
  var order = document.getElementById("logiOrder");
  var selectAll = document.querySelector("[data-logi-all]");

  function boxes() {
    return Array.prototype.slice.call(
      document.querySelectorAll('input[name="serial[]"]')
    );
  }
  function selected() {
    return boxes().filter(function (b) { return b.checked; });
  }
  function selectedBundles() {
    return Array.prototype.slice.call(
      document.querySelectorAll('input[name="bundle_serial[]"]')
    ).filter(function (b) { return b.checked; });
  }

  // Champs spécifiques affichés EN LIVE (v2.56.0) : union des ids taggés sur les
  // produits/bundles cochés → on montre les conteneurs correspondants.
  // v2.57.0 : produits LIBRES de réf différentes dont ≥1 a des champs spécifiques
  // → sélection ambiguë : on affiche un message et on BLOQUE l'expédition (les
  // bundles ne sont PAS concernés : un bundle affiche toujours l'union de ses champs).
  function renderSpecFields(loose, bundles) {
    var refs = {};
    var looseHasFields = false;
    loose.forEach(function (b) {
      var r = b.getAttribute("data-ref");
      if (r) refs[r] = true;
      if ((b.getAttribute("data-spec-fields") || "").trim()) looseHasFields = true;
    });
    var warn = Object.keys(refs).length >= 2 && looseHasFields;

    var warnEl = document.querySelector("[data-spec-warning]");
    var group = document.querySelector("[data-spec-group]");
    var fields = document.querySelectorAll("[data-spec-field]");

    if (warn) {
      if (warnEl) warnEl.hidden = false;
      if (group) group.hidden = true;
      Array.prototype.forEach.call(fields, function (el) { el.hidden = true; });
    } else {
      if (warnEl) warnEl.hidden = true;
      var wanted = {};
      loose.concat(bundles).forEach(function (b) {
        var raw = b.getAttribute("data-spec-fields");
        if (!raw) return;
        raw.split(",").forEach(function (x) { x = x.trim(); if (x) wanted[x] = true; });
      });
      var any = false;
      Array.prototype.forEach.call(fields, function (el) {
        var on = wanted[el.getAttribute("data-spec-field")] === true;
        el.hidden = !on;
        if (on) any = true;
      });
      if (group) group.hidden = !any;
    }
    // Blocage de l'expédition tant que la sélection reste ambiguë.
    var submit = document.querySelector("[data-logi-submit]");
    if (submit) submit.disabled = warn;
    return warn;
  }

  function render() {
    var sel = selected();
    var selBundles = selectedBundles();
    var bundleN = selBundles.length;
    // Comptage combiné produits + bundles pour le compteur et l'indicateur.
    var n = sel.length + bundleN;
    renderSpecFields(sel, selBundles);

    if (selsum) {
      if (!n) {
        selsum.innerHTML = '<p class="logi-sel-empty">Aucun produit sélectionné</p>';
      } else {
        selsum.innerHTML = sel.map(function (b) {
          var s = b.value;
          return '<span class="logi-sel-tag">' + s +
            '<button type="button" data-logi-unsel="' + s + '" aria-label="Retirer ' + s + '">&times;</button></span>';
        }).join("");
      }
    }

    var hasOrder = order && order.value.trim() !== "";
    if (ready) {
      var miss = [];
      if (!n) miss.push("au moins un produit ou bundle");
      if (!hasOrder) miss.push("le numéro de commande");
      if (miss.length) {
        ready.className = "logi-ready logi-ready-no";
        ready.textContent = "À compléter : " + miss.join(", ") +
          ". Tous les champs affichés sont aussi requis (vérifiés à la validation).";
      } else {
        ready.className = "logi-ready logi-ready-yes";
        var label = bundleN ? "élément" : "produit";
        ready.textContent = n + " " + label + (n > 1 ? "s" : "") +
          " prêt" + (n > 1 ? "s" : "") + " — les champs sont vérifiés à la validation.";
      }
    }

    var counters = document.querySelectorAll("[data-logi-count]");
    Array.prototype.forEach.call(counters, function (el) { el.textContent = n; });

    if (selectAll) {
      var all = boxes();
      selectAll.checked = all.length > 0 && sel.length === all.length;
      selectAll.indeterminate = sel.length > 0 && sel.length < all.length;
    }
  }

  document.addEventListener("change", function (e) {
    var t = e.target;
    if (!t) return;
    if (t.name === "serial[]" || t.name === "bundle_serial[]") { render(); return; }
    if (selectAll && t === selectAll) {
      boxes().forEach(function (b) { b.checked = selectAll.checked; });
      render();
    }
  });
  // Bascule Stock individuel / Stock bundle (v2.54.0) : montre un panneau, masque
  // l'autre. Les cases restent dans le DOM → la sélection persiste d'un onglet à
  // l'autre et alimente le même bon de livraison.
  var tabs = Array.prototype.slice.call(document.querySelectorAll("[data-logi-tab]"));
  function showPanel(which) {
    Array.prototype.forEach.call(
      document.querySelectorAll("[data-logi-panel]"),
      function (p) { p.hidden = p.getAttribute("data-logi-panel") !== which; }
    );
    tabs.forEach(function (b) {
      var on = b.getAttribute("data-logi-tab") === which;
      b.classList.toggle("is-active", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
    });
  }
  tabs.forEach(function (b) {
    b.addEventListener("click", function () { showPanel(b.getAttribute("data-logi-tab")); });
  });

  if (order) order.addEventListener("input", render);
  document.addEventListener("click", function (e) {
    var btn = e.target.closest("[data-logi-unsel]");
    if (!btn) return;
    var value = btn.getAttribute("data-logi-unsel");
    boxes().forEach(function (b) { if (b.value === value) b.checked = false; });
    render();
  });

  render();
})();
