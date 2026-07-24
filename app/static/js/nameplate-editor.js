/* nameplate-editor.js — éditeur de gabarit de plaque signalétique (#6), CSP-safe.
 *
 * La plaque publique est 100% personnalisable : liste de SECTIONS (titre) →
 * LIGNES. Chaque ligne = libellé + type de valeur :
 *   - text  : texte fixe (input) ;
 *   - field : champ produit (menu déroulant) ;
 *   - specs : specs de la référence (déployées à l'affichage, pas de valeur ici).
 *
 * Ajout/retrait de sections et de lignes côté client (aucun rechargement). À la
 * soumission, le DOM est sérialisé en JSON dans le champ caché data-np-json ;
 * le serveur ne lit que ce JSON (les inputs de l'éditeur n'ont pas de `name`).
 */
(function () {
  "use strict";

  var form = document.querySelector("[data-np-form]");
  if (!form) return;

  var sectionTpl = form.querySelector("[data-np-section-template]");
  var rowTpl = form.querySelector("[data-np-row-template]");

  function firstFragmentChild(tpl) {
    // <template> : cloner son contenu et récupérer le 1er élément.
    var frag = tpl.content.cloneNode(true);
    return frag.firstElementChild;
  }

  // Affiche la bonne saisie de valeur selon le type choisi (text/field/specs).
  function syncRowKind(row) {
    var kind = (row.querySelector("[data-np-row-kind]") || {}).value || "text";
    var text = row.querySelector("[data-np-row-text]");
    var field = row.querySelector("[data-np-row-field]");
    var hint = row.querySelector("[data-np-row-specshint]");
    if (text) text.hidden = kind !== "text";
    if (field) field.hidden = kind !== "field";
    if (hint) hint.hidden = kind !== "specs";
  }

  form.addEventListener("change", function (e) {
    var t = e.target;
    if (t && t.matches && t.matches("[data-np-row-kind]")) {
      var row = t.closest("[data-np-row]");
      if (row) syncRowKind(row);
    }
  });

  form.addEventListener("click", function (e) {
    var t = e.target;
    if (!t || !t.closest) return;
    // + ligne
    var addRow = t.closest("[data-np-row-add]");
    if (addRow) {
      var list = addRow.closest("[data-np-section]").querySelector("[data-np-rows]");
      var newRow = firstFragmentChild(rowTpl);
      list.appendChild(newRow);
      syncRowKind(newRow);
      var lbl = newRow.querySelector("[data-np-row-label]");
      if (lbl) lbl.focus();
      return;
    }
    // retirer ligne
    if (t.matches("[data-np-row-remove]")) {
      var r = t.closest("[data-np-row]");
      if (r) r.remove();
      return;
    }
    // + section
    if (t.closest("[data-np-section-add]")) {
      var sections = form.querySelector("[data-np-sections]");
      var newSec = firstFragmentChild(sectionTpl);
      sections.appendChild(newSec);
      var title = newSec.querySelector("[data-np-section-title]");
      if (title) title.focus();
      return;
    }
    // retirer section
    if (t.closest("[data-np-section-remove]")) {
      var sec = t.closest("[data-np-section]");
      if (sec) sec.remove();
    }
  });

  // Sérialisation du DOM → JSON avant l'envoi.
  form.addEventListener("submit", function () {
    var sections = [];
    form.querySelectorAll("[data-np-sections] > [data-np-section]").forEach(function (sec) {
      var title = (sec.querySelector("[data-np-section-title]") || {}).value || "";
      var rows = [];
      sec.querySelectorAll("[data-np-rows] > [data-np-row]").forEach(function (row) {
        var label = (row.querySelector("[data-np-row-label]") || {}).value || "";
        var kind = (row.querySelector("[data-np-row-kind]") || {}).value || "text";
        var value = "";
        if (kind === "text") value = (row.querySelector("[data-np-row-text]") || {}).value || "";
        else if (kind === "field") value = (row.querySelector("[data-np-row-field]") || {}).value || "";
        // Flag « affichage obligatoire » (D3) : la case n'existe que pour un
        // habilité. Absente → false ; le serveur reste l'autorité (il gèle la
        // structure obligatoire pour un utilisateur non habilité).
        var mandCb = row.querySelector("[data-np-row-mandatory]");
        var mandatory = mandCb ? !!mandCb.checked : false;
        rows.push({ label: label.trim(), kind: kind, value: value, mandatory: mandatory });
      });
      sections.push({ title: title.trim(), rows: rows });
    });
    var hidden = form.querySelector("[data-np-json]");
    if (hidden) hidden.value = JSON.stringify(sections);
  });

  // Initialise l'affichage des lignes existantes.
  form.querySelectorAll("[data-np-row]").forEach(syncRowKind);
})();
