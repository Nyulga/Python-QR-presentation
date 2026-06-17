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

function initApsysUiBindings() {
  if (document.documentElement.dataset.apsysUiReady === "1") return;
  document.documentElement.dataset.apsysUiReady = "1";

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
  document.addEventListener("DOMContentLoaded", initApsysUiBindings);
} else {
  initApsysUiBindings();
}

(function maybeShowEasterEgg() {
  const eggUrl = "/static/media/t-rex.gif";
  const params = new URLSearchParams(window.location.search);
  const forced = params.get("egg") === "1";
  const probability = 0.018;
  const cooldownMs = 8 * 60 * 60 * 1000;

  if (!forced) {
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const lastShown = Number(window.localStorage.getItem("apsys_easter_egg_last_shown") || "0");
    if (Date.now() - lastShown < cooldownMs) return;
    if (Math.random() > probability) return;
  }

  window.localStorage.setItem("apsys_easter_egg_last_shown", String(Date.now()));

  const egg = document.createElement("button");
  egg.type = "button";
  egg.className = "easter-egg";
  egg.setAttribute("aria-label", "Fermer");
  egg.innerHTML = `<img src="${eggUrl}" alt="">`;
  egg.addEventListener("click", function () {
    egg.remove();
  });
  document.body.appendChild(egg);

  window.setTimeout(function () {
    egg.classList.add("easter-egg-out");
    window.setTimeout(function () {
      egg.remove();
    }, 450);
  }, forced ? 12000 : 7000);
})();
