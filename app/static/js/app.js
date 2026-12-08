if ("serviceWorker" in navigator) {
  window.addEventListener("load", function () {
    navigator.serviceWorker.register("/sw.js").catch(function () {});
  });
}

function openLoginModal() {
  const modal = document.getElementById("loginModal");
  if (modal) modal.classList.add("active");
}

function closeLoginModal() {
  const modal = document.getElementById("loginModal");
  if (modal) modal.classList.remove("active");
}

function closeLoginModalOnOverlay(event) {
  if (event.target && event.target.id === "loginModal") closeLoginModal();
}

document.addEventListener("keydown", function (event) {
  if (event.key === "Escape") closeLoginModal();
});

function syncProductNewField() {
  const select = document.getElementById("produit_select");
  const field = document.getElementById("newProductField");
  if (!select || !field) return;
  field.classList.toggle("hidden", select.value !== "Creer un nouvel article");
}

function syncProductSubclassFilter() {
  const familySelect = document.querySelector("[data-product-family-filter]");
  const productSelect = document.querySelector("[data-dependent-product-select], [data-toggle-new-product]");
  if (!familySelect || !productSelect) return;
  // Sur la liste produits, les filtres Famille et Sous-ensemble sont independants :
  // selectionner une famille ne masque ni ne reinitialise le sous-ensemble choisi.
  // La dependance ne s'applique qu'au formulaire de creation (data-toggle-new-product).
  if (productSelect.hasAttribute("data-dependent-product-select")) {
    syncProductNewField();
    return;
  }
  const familyId = familySelect.value || "";
  let selectedStillVisible = false;
  Array.from(productSelect.options).forEach(function (option) {
    const optionFamilyId = option.dataset.familyId || "";
    const isSpecial = !option.value || option.value === "Creer un nouvel article";
    const visible = isSpecial || !familyId || optionFamilyId === familyId;
    option.hidden = !visible;
    if (visible && option.selected) selectedStillVisible = true;
  });
  if (!selectedStillVisible) productSelect.value = "";
  syncProductNewField();
}

// Affectation sous-ensemble-first (campagne références) : le sous-ensemble est le
// point d'entree. En le choisissant, on remplit la famille automatiquement et on
// n'affiche que SES references ; choisir une reference affiche sa designation.
function referencesData() {
  const el = document.getElementById("references-data");
  if (!el) return {};
  try { return JSON.parse(el.textContent || "{}"); } catch (e) { return {}; }
}

function syncSubsetEntry() {
  const subset = document.querySelector("[data-subset-entry]");
  if (!subset) return;
  const opt = subset.options[subset.selectedIndex];
  const familyHidden = document.getElementById("product_family_id");
  const familyDisplay = document.querySelector("[data-family-display]");
  if (familyHidden) familyHidden.value = opt ? (opt.dataset.familyId || "") : "";
  if (familyDisplay) familyDisplay.value = opt ? (opt.dataset.familyName || "") : "";
  const refSelect = document.querySelector("[data-reference-select]");
  if (refSelect) {
    const catId = subset.value || "";
    const refs = referencesData()[catId] || [];
    const wanted = refSelect.dataset.selected || "";
    // Reconstruction fiable des <option> (createElement) selon le sous-ensemble.
    refSelect.innerHTML = "";
    const blank = document.createElement("option");
    blank.value = "";
    blank.textContent = "Choisir une référence…";
    refSelect.appendChild(blank);
    refs.forEach(function (r) {
      const o = document.createElement("option");
      o.value = r.id;
      o.textContent = r.code;
      o.dataset.designation = r.designation || "";
      if (String(r.id) === wanted) o.selected = true;
      refSelect.appendChild(o);
    });
    syncReferenceDesignation();
  }
  syncProductNewField();
}

function syncReferenceDesignation() {
  const refSelect = document.querySelector("[data-reference-select]");
  const display = document.querySelector("[data-designation-display]");
  if (!refSelect || !display) return;
  const opt = refSelect.options[refSelect.selectedIndex];
  display.value = opt ? (opt.dataset.designation || "") : "";
}

// Verrouillage de l'affectation : une fois un numero affecte, sous-ensemble et
// reference sont verrouilles (selects disabled -> non soumis ; des inputs miroir
// portent les valeurs). Cliquer "Modifier l'affectation" demande confirmation
// puis deverrouille : on active les selects et on desactive les miroirs pour que
// les selects redeviennent la source soumise. La modif est tracee cote serveur.
function initAssignmentLock() {
  const lock = document.querySelector("[data-assignment-lock]");
  if (!lock) return;
  const editBtn = lock.querySelector("[data-assignment-edit]");
  if (!editBtn) return;
  editBtn.addEventListener("click", function () {
    const message = editBtn.dataset.confirm || "Modifier l'affectation de ce produit ?";
    if (!window.confirm(message)) return;
    lock.querySelectorAll("[data-assignment-field]").forEach(function (field) {
      field.disabled = false;
    });
    lock.querySelectorAll("[data-assignment-mirror]").forEach(function (mirror) {
      mirror.disabled = true;
    });
    const banner = lock.querySelector("[data-assignment-locked]");
    if (banner) banner.classList.add("hidden");
    lock.dataset.assignmentUnlocked = "1";
    // Le sous-ensemble redevient interactif : on reconstruit les references et on
    // recale famille + designation depuis le choix courant.
    syncSubsetEntry();
  });
}

function syncQualityNewField(select) {
  const target = document.getElementById(select.dataset.newField);
  if (!target) return;
  target.classList.toggle("hidden", select.value !== "Creer un nouvel article");
}

function syncCustomManualField(select) {
  const target = document.getElementById(select.dataset.manualField);
  if (!target) return;
  target.classList.toggle("hidden", select.value !== "__manual__");
}

// Moteur de preview live generique, pilote par data-attributes. Chaque "groupe"
// relie des cases a cocher (data-preview-toggle="<groupe>" data-preview-key=...)
// a des lignes d'apercu (data-preview-row="<groupe>" data-preview-key=...). Une
// case cochee affiche la ligne de meme cle ; sinon elle est masquee. Utilise sur
// les fiches interne, publique et bundle.
function syncPreviewGroup(group) {
  const enabledKeys = new Set();
  document
    .querySelectorAll('[data-preview-toggle="' + group + '"]')
    .forEach(function (input) {
      if (input.checked) enabledKeys.add(input.dataset.previewKey);
    });
  let visibleRows = 0;
  document
    .querySelectorAll('[data-preview-row="' + group + '"]')
    .forEach(function (row) {
      const visible = enabledKeys.has(row.dataset.previewKey);
      row.classList.toggle("hidden", !visible);
      if (visible) visibleRows += 1;
    });
  document
    .querySelectorAll('[data-preview-group="' + group + '"]')
    .forEach(function (container) {
      const empty = container.querySelector("[data-preview-empty]");
      if (empty) empty.classList.toggle("hidden", visibleRows > 0);
    });
}

function initPreviewGroups() {
  const groups = new Set();
  document.querySelectorAll("[data-preview-toggle]").forEach(function (input) {
    groups.add(input.dataset.previewToggle);
    input.addEventListener("change", function () {
      syncPreviewGroup(input.dataset.previewToggle);
    });
  });
  groups.forEach(syncPreviewGroup);
}

// Informations spécifiques (refonte harmonisée v2.35.0) : cartes de champs avec
// interrupteur actif/inactif, révélation « Configurer », et sélecteur segmenté
// « Remplie en » (2 étapes). Tout pilote des inputs cachés soumis par le formulaire.
function initInformationsSpecifiques() {
  document.querySelectorAll("[data-isp-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const on = !btn.classList.contains("is-on");
      btn.classList.toggle("is-on", on);
      const card = btn.closest("[data-isp-field]");
      if (card) {
        card.classList.toggle("is-off", !on);
        const hidden = card.querySelector("[data-isp-active]");
        if (hidden) hidden.value = on ? "1" : "0";
      }
    });
  });
  document.querySelectorAll("[data-isp-config]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const card = btn.closest("[data-isp-field]");
      const edit = card ? card.querySelector("[data-isp-edit]") : null;
      if (edit) edit.hidden = !edit.hidden;
    });
  });
  // Bascule « afficher dans le PDF de fin de fabrication » (champ spécifique).
  document.querySelectorAll("[data-isp-sheet-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const on = !btn.classList.contains("is-on");
      btn.classList.toggle("is-on", on);
      const row = btn.closest(".isp-sheetrow");
      const hidden = row ? row.querySelector("[data-isp-sheet]") : null;
      if (hidden) hidden.value = on ? "1" : "0";
    });
  });
  document.querySelectorAll("[data-isp-seg]").forEach(function (seg) {
    seg.querySelectorAll(".isp-seg__opt").forEach(function (opt) {
      opt.addEventListener("click", function () {
        seg.querySelectorAll(".isp-seg__opt").forEach(function (o) {
          o.classList.remove("is-on");
        });
        opt.classList.add("is-on");
        const hidden = seg.parentNode.querySelector("[data-isp-seg-input]");
        if (hidden) hidden.value = opt.getAttribute("data-isp-seg-val");
      });
    });
  });

  // Références en cartes (Lot B) : déplier, recherche, filtre désactivées.
  document.querySelectorAll("[data-isp-ref-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const card = btn.closest("[data-isp-ref]");
      const body = card ? card.querySelector("[data-isp-ref-body]") : null;
      if (body) body.hidden = !body.hidden;
    });
  });
  const refSearch = document.querySelector("[data-isp-refsearch]");
  const refCountOut = document.querySelector("[data-isp-refcount]");
  const refFilterBtn = document.querySelector("[data-isp-reffilter]");
  let ispHideInactive = false;
  function ispApplyRefFilter() {
    const q = (refSearch ? refSearch.value : "").trim().toLowerCase();
    let shown = 0;
    document.querySelectorAll("[data-isp-ref]").forEach(function (card) {
      const matchText = !q || (card.getAttribute("data-search") || "").indexOf(q) !== -1;
      const active = card.getAttribute("data-active") === "1";
      const visible = matchText && (!ispHideInactive || active);
      card.style.display = visible ? "" : "none";
      if (visible) shown += 1;
    });
    if (refCountOut) refCountOut.textContent = shown;
  }
  if (refSearch) refSearch.addEventListener("input", ispApplyRefFilter);
  if (refFilterBtn) {
    refFilterBtn.addEventListener("click", function () {
      ispHideInactive = !ispHideInactive;
      const n = refFilterBtn.getAttribute("data-count") || "0";
      refFilterBtn.textContent =
        (ispHideInactive ? "Afficher les désactivées" : "Masquer les désactivées") + " (" + n + ")";
      ispApplyRefFilter();
    });
  }

  // Éditeur de valeurs : « + valeur » ajoute une ligne éditable côté client (aucun
  // rechargement) ; c'est le bouton « Enregistrer » qui écrit tout en un seul POST.
  function ispAddOption(input) {
    const val = (input.value || "").trim();
    const base = input.getAttribute("data-isp-optbase");
    if (!val || !base) return;
    const opts = input.closest(".isp-opts");
    const list = opts ? opts.querySelector(".isp-optlist") : null;
    if (!list) return;
    const row = document.createElement("div");
    row.className = "reference-row isp-optrow";
    const field = document.createElement("input");
    field.className = "isp-optinput";
    field.name = base + "[]";
    field.value = val;
    field.maxLength = 80;
    const del = document.createElement("button");
    del.type = "button";
    del.className = "isp-pill-x";
    del.setAttribute("aria-label", "Supprimer");
    del.textContent = "×";
    del.addEventListener("click", function () {
      row.remove();
    });
    row.appendChild(field);
    row.appendChild(del);
    list.appendChild(row);
    input.value = "";
    input.focus();
  }
  document.querySelectorAll("[data-isp-optadd]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const wrap = btn.closest(".isp-optadd");
      const input = wrap ? wrap.querySelector("[data-isp-optbase]") : null;
      if (input) ispAddOption(input);
    });
  });
  document.querySelectorAll("[data-isp-optbase]").forEach(function (input) {
    input.addEventListener("keydown", function (e) {
      if (e.key === "Enter") {
        e.preventDefault();
        ispAddOption(input);
      }
    });
  });

  // Volet « Ajouter une information » repliable, indépendant par sous-ensemble /
  // référence : plié par défaut, le « + » à gauche déplie/replie.
  document.querySelectorAll("[data-isp-addtoggle]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const wrap = btn.closest(".isp-addwrap");
      const body = wrap ? wrap.querySelector("[data-isp-addbody]") : null;
      if (body) {
        body.hidden = !body.hidden;
        btn.classList.toggle("is-open", !body.hidden);
      }
    });
  });

  // Plaque signalétique (#6) — lignes « Conformité » par référence : ajout/retrait
  // côté client (aucun rechargement), même principe que l'éditeur de valeurs
  // Réf/Désignation ; c'est « Enregistrer les specs plaque » qui écrit tout en un POST.
  document.querySelectorAll("[data-nameplate-add]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const form = btn.closest("[data-nameplate-form]");
      const list = form ? form.querySelector("[data-nameplate-rows]") : null;
      if (!list) return;
      // Noms de champs + placeholders configurables par le formulaire (réutilisé
      // pour l'identité globale ET les specs par référence).
      const labelName = form.getAttribute("data-label-name") || "spec_label[]";
      const valueName = form.getAttribute("data-value-name") || "spec_value[]";
      const labelPh = form.getAttribute("data-label-ph") || "Libellé (ex : Alimentation)";
      const valuePh = form.getAttribute("data-value-ph") || "Valeur (ex : 230 V ~ 50 Hz)";
      const row = document.createElement("div");
      row.className = "isp-optrow";
      row.setAttribute("data-nameplate-row", "");
      const label = document.createElement("input");
      label.className = "isp-optinput";
      label.name = labelName;
      label.maxLength = 80;
      label.placeholder = labelPh;
      label.style.maxWidth = "180px";
      const value = document.createElement("input");
      value.className = "isp-optinput";
      value.name = valueName;
      value.maxLength = 255;
      value.placeholder = valuePh;
      const del = document.createElement("button");
      del.type = "button";
      del.className = "isp-pill-x";
      del.setAttribute("data-nameplate-remove", "");
      del.setAttribute("aria-label", "Supprimer");
      del.textContent = "×";
      row.appendChild(label);
      row.appendChild(value);
      row.appendChild(del);
      list.appendChild(row);
      label.focus();
    });
  });
  document.addEventListener("click", function (e) {
    if (e.target && e.target.matches && e.target.matches("[data-nameplate-remove]")) {
      const row = e.target.closest("[data-nameplate-row]");
      if (row) row.remove();
    }
  });
}

// Verrou anti double soumission des formulaires POST classiques (ticket #99).
// Écouteur `submit` sur le document, en BOUILLONNEMENT : il passe après les
// confirmations `form[data-confirm]` (écouteur sur le formulaire) et après
// live-forms.js (capture) ; un envoi annulé ou intercepté arrive donc
// `defaultPrevented` et n'est jamais verrouillé. Les boutons sont désactivés au
// tick suivant : désactivé pendant le `submit`, le bouton utilisé (submitter)
// n'enverrait plus sa paire name/value. Les formulaires GET ne sont pas verrouillés.
// Convention partagée avec live-forms.js : `data-envoi-en-cours` sur le
// formulaire, `data-verrou-desactive` sur chaque bouton désactivé par le verrou.
function boutonsDeSoumission(form) {
  return Array.prototype.filter.call(form.elements, function (el) {
    return (el.type === "submit" || el.type === "image") && !el.disabled;
  });
}

function deverrouillerFormulaire(form) {
  form.removeAttribute("data-envoi-en-cours");
  form.removeAttribute("aria-busy");
  Array.prototype.forEach.call(form.elements, function (el) {
    if (el.hasAttribute("data-verrou-desactive")) {
      el.disabled = false;
      el.removeAttribute("data-verrou-desactive");
    }
  });
}

function initVerrouSoumission() {
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!(form instanceof HTMLFormElement)) return;
    if (form.hasAttribute("data-live")) return; // géré par live-forms.js
    var methode = (form.getAttribute("method") || "get").toLowerCase();
    var submitter = event.submitter;
    if (submitter && submitter.hasAttribute("formmethod")) {
      methode = submitter.getAttribute("formmethod").toLowerCase();
    }
    if (methode !== "post") return;
    if (form.hasAttribute("data-envoi-en-cours")) {
      // Envoi déjà parti : second clic ou seconde validation ignorés.
      event.preventDefault();
      return;
    }
    if (event.defaultPrevented) return; // confirmation annulée, autre interception
    form.setAttribute("data-envoi-en-cours", "1");
    form.setAttribute("aria-busy", "true");
    window.setTimeout(function () {
      if (!form.hasAttribute("data-envoi-en-cours")) return;
      boutonsDeSoumission(form).forEach(function (bouton) {
        bouton.disabled = true;
        bouton.setAttribute("data-verrou-desactive", "1");
      });
    }, 0);
  });

  // Retour « Précédent » : une page restaurée depuis le bfcache garde ses
  // formulaires verrouillés ; on les rend de nouveau utilisables.
  window.addEventListener("pageshow", function (event) {
    if (!event.persisted) return;
    document.querySelectorAll("form[data-envoi-en-cours]").forEach(deverrouillerFormulaire);
  });
}

// Éditeur de plan QC — ajout « en direct » d'un contrôle ou d'une étape, côté
// client (même principe que l'éditeur de valeurs Réf/Désignation) : la ligne
// apparaît immédiatement, AUCUN rechargement ; c'est « Enregistrer le plan » qui
// écrit tout en un seul POST (champs nc_*). Repli sans JS : les boutons restent
// des submit (comportement serveur d'origine, add_ctrl_*/add_step_*). Ne
// s'exécute que sur l'écran Règles QC (sélecteur [data-qc-plan]).
function initQcPlanEditor() {
  var form = document.querySelector("[data-qc-plan]");
  if (!form) return;
  var seq = 0;

  function makeNewControl(stepOrder, stepName, ctrlOrder, label, blocking) {
    seq += 1;
    var id = "n" + Date.now().toString(36) + seq;
    var card = document.createElement("div");
    card.className = "qc-newctrl";
    function hidden(name, value) {
      var h = document.createElement("input");
      h.type = "hidden";
      h.name = name;
      h.value = value;
      card.appendChild(h);
    }
    hidden("nc_ids[]", id);
    hidden("nc_step_order_" + id, String(stepOrder));
    hidden("nc_step_name_" + id, stepName || "");
    hidden("nc_order_" + id, String(ctrlOrder || 0));

    var text = document.createElement("input");
    text.className = "isp-optinput";
    text.name = "nc_label_" + id;
    text.value = label || "";
    text.maxLength = 120;
    card.appendChild(text);

    var sw = document.createElement("label");
    sw.className = "qc-switch-wrap";
    var swSpan = document.createElement("span");
    swSpan.className = "qc-switch";
    var cb = document.createElement("input");
    cb.type = "checkbox";
    cb.name = "nc_blocking_" + id;
    cb.value = "1";
    if (blocking) cb.checked = true;
    var slider = document.createElement("span");
    slider.className = "qc-slider";
    swSpan.appendChild(cb);
    swSpan.appendChild(slider);
    sw.appendChild(swSpan);
    sw.appendChild(document.createTextNode(" Bloquant"));
    card.appendChild(sw);

    var badge = document.createElement("span");
    badge.className = "isp-badge isp-badge--fab";
    badge.textContent = "Nouveau";
    card.appendChild(badge);

    var del = document.createElement("button");
    del.type = "button";
    del.className = "isp-pill-x";
    del.setAttribute("aria-label", "Retirer");
    del.textContent = "×";
    del.addEventListener("click", function () {
      card.remove();
    });
    card.appendChild(del);
    return card;
  }

  document.querySelectorAll("[data-qc-add-ctrl]").forEach(function (btn) {
    btn.addEventListener("click", function (e) {
      var wrap = btn.closest("[data-qc-addctrl]");
      if (!wrap) return; // repli : submit natif
      e.preventDefault();
      var labelInput = wrap.querySelector("[data-qc-ctrl-label]");
      var blockingInput = wrap.querySelector("[data-qc-ctrl-blocking]");
      var label = labelInput ? labelInput.value.trim() : "";
      if (!label) {
        if (labelInput) labelInput.focus();
        return;
      }
      var stepOrder = wrap.getAttribute("data-step-order") || "1";
      var stepName = wrap.getAttribute("data-step-name") || "";
      var section = btn.closest(".qcx-step");
      var count = section ? section.querySelectorAll(".qc-ctrl-card, .qc-newctrl").length : 0;
      var card = makeNewControl(
        stepOrder, stepName, count + 1, label, blockingInput ? blockingInput.checked : true
      );
      var addWrap = btn.closest(".qcx-add");
      if (addWrap && addWrap.parentNode) addWrap.parentNode.insertBefore(card, addWrap);
      if (labelInput) {
        labelInput.value = "";
        labelInput.focus();
      }
      if (blockingInput) blockingInput.checked = true;
    });
  });

  document.querySelectorAll("[data-qc-add-step]").forEach(function (btn) {
    btn.addEventListener("click", function (e) {
      var wrap = btn.closest("[data-qc-addstep]");
      if (!wrap) return; // repli : submit natif
      e.preventDefault();
      var orderInput = wrap.querySelector("[data-qc-step-order]");
      var nameInput = wrap.querySelector("[data-qc-step-name]");
      var labelInput = wrap.querySelector("[data-qc-step-label]");
      var blockingInput = wrap.querySelector("[data-qc-step-blocking]");
      var label = labelInput ? labelInput.value.trim() : "";
      var name = nameInput ? nameInput.value.trim() : "";
      if (!name) {
        if (nameInput) nameInput.focus();
        return;
      }
      if (!label) {
        if (labelInput) labelInput.focus();
        return;
      }
      var order = orderInput ? orderInput.value || "1" : "1";

      var section = document.createElement("section");
      section.className = "qcx-step qc-newstep";
      var head = document.createElement("header");
      head.className = "qcx-step__head";
      var num = document.createElement("span");
      num.className = "qcx-step__num";
      num.textContent = order;
      var titles = document.createElement("div");
      titles.className = "qcx-step__titles";
      var h3 = document.createElement("h3");
      h3.textContent = name;
      var p = document.createElement("p");
      p.textContent = "Ordre d'exécution : " + order + " · nouvelle étape (à enregistrer).";
      titles.appendChild(h3);
      titles.appendChild(p);
      var pill = document.createElement("span");
      pill.className = "qcx-pill";
      pill.textContent = "nouveau";
      head.appendChild(num);
      head.appendChild(titles);
      head.appendChild(pill);
      section.appendChild(head);
      section.appendChild(
        makeNewControl(order, name, 1, label, blockingInput ? blockingInput.checked : true)
      );

      var stepDetails = btn.closest(".qcx-add-step") || wrap;
      if (stepDetails.parentNode) stepDetails.parentNode.insertBefore(section, stepDetails);

      if (labelInput) labelInput.value = "";
      if (nameInput) nameInput.value = "";
      if (orderInput) orderInput.value = String((parseInt(order, 10) || 1) + 1);
      if (blockingInput) blockingInput.checked = true;
      if (nameInput) nameInput.focus();
    });
  });
}

function initInnledUiBindings() {
  if (document.documentElement.dataset.innledUiReady === "1") return;
  document.documentElement.dataset.innledUiReady = "1";

  document.querySelectorAll("[data-open-login-modal]").forEach(function (button) {
    button.addEventListener("click", openLoginModal);
  });

  document.querySelectorAll("[data-go-back]").forEach(function (button) {
    button.addEventListener("click", function () {
      if (window.history.length > 1) {
        window.history.back();
      } else {
        window.location.href = "/";
      }
    });
  });

  document.querySelectorAll("[data-close-login-modal]").forEach(function (button) {
    button.addEventListener("click", closeLoginModal);
  });

  document.querySelectorAll("[data-login-modal-overlay]").forEach(function (overlay) {
    overlay.addEventListener("click", closeLoginModalOnOverlay);
  });

  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.dataset.confirm || "Confirmer cette action ?")) {
        event.preventDefault();
      }
    });
  });

  document.querySelectorAll("button[data-confirm]").forEach(function (button) {
    button.addEventListener("click", function (event) {
      if (!window.confirm(button.dataset.confirm || "Confirmer cette action ?")) {
        event.preventDefault();
      }
    });
  });

  document.querySelectorAll("[data-remove-reference-row]").forEach(function (button) {
    button.addEventListener("click", function () {
      const row = button.closest(".reference-row");
      if (row) row.remove();
    });
  });

  const productSelect = document.querySelector("[data-toggle-new-product]");
  if (productSelect) {
    productSelect.addEventListener("change", syncProductNewField);
    syncProductNewField();
  }

  const subsetEntry = document.querySelector("[data-subset-entry]");
  if (subsetEntry) {
    subsetEntry.addEventListener("change", syncSubsetEntry);
    syncSubsetEntry();
  }
  const referenceSelect = document.querySelector("[data-reference-select]");
  if (referenceSelect) {
    referenceSelect.addEventListener("change", syncReferenceDesignation);
    syncReferenceDesignation();
  }
  initAssignmentLock();
  initVerrouSoumission();
  initInformationsSpecifiques();
  initQcPlanEditor();

  document.querySelectorAll("[data-product-family-filter]").forEach(function (familySelect) {
    familySelect.addEventListener("change", syncProductSubclassFilter);
  });
  syncProductSubclassFilter();

  document.querySelectorAll(".quality-product-select").forEach(function (select) {
    select.addEventListener("change", function () { syncQualityNewField(select); });
    syncQualityNewField(select);
  });

  document.querySelectorAll("[data-custom-choice]").forEach(function (select) {
    select.addEventListener("change", function () { syncCustomManualField(select); });
    syncCustomManualField(select);
  });

  initPreviewGroups();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initInnledUiBindings);
} else {
  initInnledUiBindings();
}
