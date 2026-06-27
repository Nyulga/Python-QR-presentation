(function () {
  "use strict";

  const GRID_COLUMNS = 12;
  const MIN_WIDTH = 3;
  const WIDTH_STEP = 1;
  const MIN_HEIGHT = 1;
  const MAX_HEIGHT = 24;
  const HEIGHT_STEP = 1;
  const AUTO_ROW_HEIGHT = 96;

  const bar = document.querySelector("[data-app-customizer]");
  const button = bar ? bar.querySelector("[data-app-customizer-toggle]") : null;
  const status = bar ? bar.querySelector("[data-app-customizer-status]") : null;
  const resetPageButton = bar ? bar.querySelector("[data-customizer-reset-page]") : null;
  const resetTableButton = bar ? bar.querySelector("[data-customizer-reset-table]") : null;
  const canEditText = bar ? bar.dataset.canEditText === "1" : false;
  let csrfToken = (bar ? bar.dataset.csrfToken : "") || document.body.dataset.csrfToken || "";
  let enabled = false;
  let draggedColumnId = "";
  let draggedModuleId = "";

  function setStatus(message, state) {
    if (!status) return;
    status.textContent = message || "";
    status.dataset.state = state || "";
  }

  function jsonPost(url, payload) {
    return fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": csrfToken,
      },
      body: JSON.stringify(Object.assign({ csrf_token: csrfToken }, payload)),
    }).then(async (response) => {
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.error || data.detail || "Sauvegarde impossible.");
      }
      if (data.csrf_token) {
        csrfToken = data.csrf_token;
        if (bar) bar.dataset.csrfToken = csrfToken;
        document.body.dataset.csrfToken = csrfToken;
      }
      return data;
    });
  }

  function boundedInt(value, min, max, fallback) {
    const parsed = Number.parseInt(value, 10);
    if (!Number.isFinite(parsed)) return fallback;
    return Math.max(min, Math.min(max, parsed));
  }

  function cssEscape(value) {
    if (window.CSS && typeof window.CSS.escape === "function") {
      return window.CSS.escape(String(value));
    }
    return String(value).replace(/["\\]/g, "\\$&");
  }

  function currentPageGrid() {
    return document.querySelector("[data-page-layout]");
  }

  function currentColumnTable(tableName) {
    if (tableName) {
      return document.querySelector(`table[data-column-layout-table="${cssEscape(tableName)}"]`);
    }
    return document.querySelector("table[data-column-layout-table]");
  }

  function columnVisibility(panel, columnId) {
    if (!panel || !columnId) return true;
    const input = panel.querySelector(`[data-column-choice-visible="${cssEscape(columnId)}"]`);
    return input ? input.checked || input.disabled : true;
  }

  function updateCustomizerActions() {
    if (resetPageButton) {
      resetPageButton.disabled = !enabled || !currentPageGrid();
    }
    if (resetTableButton) {
      resetTableButton.disabled = !enabled || !currentColumnTable();
    }
  }

  // Édition des libellés (admin/superadmin) : l'engrenage fait apparaître un
  // crayon a cote de chaque libellé ; on n'edite qu'apres avoir clique sur le
  // crayon (plus d'edition « inline » directe de tous les libellés a la fois).
  const editPencils = [];

  function pencilAnchor(label) {
    // Insere le crayon HORS d'un <a>/<button> pour ne pas imbriquer un bouton
    // dans un element interactif (et ne pas declencher la navigation au clic).
    const interactive = label.closest("a, button");
    return interactive && interactive !== label ? interactive : label;
  }

  function showEditPencils(active) {
    if (!active || !canEditText) {
      removeEditPencils();
      return;
    }
    document.querySelectorAll("[data-ui-edit-key]").forEach((label) => {
      if (label._uiPencil) return;
      const pencil = document.createElement("button");
      pencil.type = "button";
      pencil.className = "ui-edit-pencil";
      pencil.title = "Renommer ce libelle";
      pencil.setAttribute("aria-label", "Renommer ce libelle");
      pencil.textContent = "✏️"; // ✏️
      pencil._uiTarget = label;
      label._uiPencil = pencil;
      pencilAnchor(label).after(pencil);
      editPencils.push(pencil);

      // Textes explicatifs (data-ui-help) : oeil de masquage en plus du crayon.
      if (label.hasAttribute("data-ui-help")) {
        const eye = document.createElement("button");
        eye.type = "button";
        eye.className = "ui-hide-eye";
        eye._uiTarget = label;
        eye._refresh = function () {
          const isHidden = label.classList.contains("is-help-hidden");
          eye.textContent = isHidden ? "🙈" : "👁️";
          eye.title = isHidden ? "Reafficher ce texte" : "Masquer ce texte";
          eye.setAttribute("aria-label", eye.title);
        };
        eye._refresh();
        label._uiEye = eye;
        pencil.after(eye);
        editPencils.push(eye);
      }
    });
  }

  function removeEditPencils() {
    while (editPencils.length) {
      const control = editPencils.pop();
      if (control._uiTarget) {
        delete control._uiTarget._uiPencil;
        delete control._uiTarget._uiEye;
      }
      control.remove();
    }
    document.querySelectorAll("[data-ui-edit-key].is-ui-editing").forEach((node) => {
      node.setAttribute("contenteditable", "false");
      node.classList.remove("is-ui-editing");
    });
  }

  function startEditing(label) {
    if (!canEditText || !label) return;
    label.setAttribute("contenteditable", "true");
    label.setAttribute("spellcheck", "false");
    label.classList.add("is-ui-editing");
    label.focus();
    const range = document.createRange();
    range.selectNodeContents(label);
    const selection = window.getSelection();
    if (selection) {
      selection.removeAllRanges();
      selection.addRange(range);
    }
  }

  function stopEditing(label) {
    label.setAttribute("contenteditable", "false");
    label.classList.remove("is-ui-editing");
  }

  function saveText(node) {
    if (!canEditText) return Promise.resolve();
    const key = node.dataset.uiEditKey || "";
    const fallback = node.dataset.uiEditDefault || "";
    const value = (node.textContent || "").trim() || fallback;
    node.textContent = value;
    if (!key) return Promise.resolve();
    node.classList.add("is-saving");
    return jsonPost("/api/ui-text", { key, value })
      .then((data) => {
        node.textContent = data.value || value;
        node.classList.remove("is-save-error");
        setStatus("Enregistre", "ok");
      })
      .catch((error) => {
        node.classList.add("is-save-error");
        setStatus(error.message || "Erreur de sauvegarde", "error");
      })
      .finally(() => node.classList.remove("is-saving"));
  }

  function columnHeaders(table) {
    return Array.from(table.querySelectorAll("thead th[data-column-id]"));
  }

  function moveColumn(table, fromIndex, toIndex) {
    if (fromIndex === toIndex || fromIndex < 0 || toIndex < 0) return;
    table.querySelectorAll("tr").forEach((row) => {
      const cells = Array.from(row.children);
      const cell = cells[fromIndex];
      const target = cells[toIndex];
      if (!cell || !target) return;
      if (fromIndex < toIndex) {
        target.after(cell);
      } else {
        target.before(cell);
      }
    });
  }

  function saveColumnLayout(table) {
    const tableName = table.dataset.columnLayoutTable || "products";
    const panel = document.querySelector(`[data-column-visibility-panel="${cssEscape(tableName)}"]`);
    const seen = new Set();
    const columns = columnHeaders(table).map((header) => ({
      id: header.dataset.columnId,
      visible: columnVisibility(panel, header.dataset.columnId),
    })).filter((column) => {
      if (!column.id || seen.has(column.id)) return false;
      seen.add(column.id);
      return true;
    });
    if (panel) {
      panel.querySelectorAll("[data-column-choice-id]").forEach((input) => {
        const id = input.dataset.columnChoiceId || input.value || "";
        if (!id || seen.has(id)) return;
        const checkbox = panel.querySelector(`[data-column-choice-visible="${cssEscape(id)}"]`);
        columns.push({ id, visible: checkbox ? checkbox.checked || checkbox.disabled : false });
        seen.add(id);
      });
    }
    return jsonPost("/api/table-column-layout", { table: tableName, columns })
      .then(() => setStatus("Colonnes enregistrees", "ok"))
      .catch((error) => {
        setStatus(error.message || "Erreur colonnes", "error");
        throw error;
      });
  }

  function enableColumnDragging(active) {
    document.querySelectorAll("[data-column-layout-table] th[data-column-id]").forEach((header) => {
      header.draggable = active;
      header.classList.toggle("is-column-draggable", active);
    });
  }

  function pageModules(grid) {
    return Array.from(grid.querySelectorAll(":scope > [data-page-module]"));
  }

  function moduleTitle(module) {
    const titleNode = module.querySelector("h1, h2, h3, summary strong, strong");
    const value = titleNode ? (titleNode.textContent || "").trim() : "";
    return value || module.dataset.pageModule || "Module";
  }

  function moduleMeasuredHeight(module) {
    const height = Math.max(module.scrollHeight || 0, module.offsetHeight || 0);
    return boundedInt(Math.ceil(height / AUTO_ROW_HEIGHT), 1, 24, 2);
  }

  function defaultPageLayout(grid) {
    const items = pageModules(grid).map((module, index) => ({
      id: module.dataset.pageModule,
      x: boundedInt(module.dataset.defaultX, 0, 11, (index * 6) % GRID_COLUMNS),
      y: boundedInt(module.dataset.defaultY, 0, 120, Math.floor(index / 2)),
      w: boundedInt(module.dataset.defaultW, MIN_WIDTH, GRID_COLUMNS, 6),
      h: boundedInt(module.dataset.defaultH, 1, 24, 2),
      visible: true,
    }));
    return packPageLayout(items);
  }

  function packPageLayout(items) {
    const packed = [];
    const hidden = [];
    let x = 0;
    let y = 0;

    for (const item of items) {
      if (item.visible === false) {
        hidden.push({
          id: item.id,
          x: boundedInt(item.x, 0, 11, 0),
          y: boundedInt(item.y, 0, 120, 0),
          w: boundedInt(item.w, MIN_WIDTH, GRID_COLUMNS, 6),
          h: boundedInt(item.h, 1, 24, 2),
          visible: false,
        });
        continue;
      }
      const width = boundedInt(item.w, MIN_WIDTH, GRID_COLUMNS, 6);
      if (x + width > GRID_COLUMNS) {
        x = 0;
        y += 1;
      }
      packed.push({
        id: item.id,
        x,
        y,
        w: width,
        h: boundedInt(item.h, 1, 24, 2),
        visible: item.visible !== false,
      });
        x += width;
      if (x >= GRID_COLUMNS) {
        x = 0;
        y += 1;
      }
    }
    return packed.concat(hidden);
  }

  function orderedLayout(layout) {
    return layout
      .slice()
      .sort((left, right) => {
        const leftOrder = boundedInt(left.y, 0, 120, 0) * GRID_COLUMNS + boundedInt(left.x, 0, 11, 0);
        const rightOrder = boundedInt(right.y, 0, 120, 0) * GRID_COLUMNS + boundedInt(right.x, 0, 11, 0);
        if (leftOrder !== rightOrder) return leftOrder - rightOrder;
        return String(left.id).localeCompare(String(right.id));
      });
  }

  function normalizePageLayout(grid, rawLayout) {
    const defaults = new Map(defaultPageLayout(grid).map((item) => [item.id, item]));
    const rawItems = Array.isArray(rawLayout) ? orderedLayout(rawLayout) : [];
    const seen = new Set();
    const cleaned = [];

    for (const item of rawItems) {
      const moduleId = String(item && item.id ? item.id : "");
      const fallback = defaults.get(moduleId);
      if (!fallback || seen.has(moduleId)) continue;
      seen.add(moduleId);
      cleaned.push({
        id: moduleId,
        x: boundedInt(item.x, 0, 11, fallback.x),
        y: boundedInt(item.y, 0, 120, fallback.y),
        w: boundedInt(item.w, MIN_WIDTH, GRID_COLUMNS, fallback.w),
        h: boundedInt(item.h, 1, 24, fallback.h),
        visible: item.visible !== false,
      });
    }

    for (const fallback of defaults.values()) {
      if (!seen.has(fallback.id)) cleaned.push(fallback);
    }
    return packPageLayout(cleaned);
  }

  function ensureHiddenTray(grid) {
    let tray = grid.querySelector(":scope > [data-page-module-tray]");
    if (!tray) {
      tray = document.createElement("div");
      tray.className = "page-module-hidden-tray";
      tray.dataset.pageModuleTray = "true";
      grid.prepend(tray);
    }
    return tray;
  }

  function ensureModuleControls(module) {
    let controls = module.querySelector(":scope > .page-module-controls");
    if (!controls) {
      controls = document.createElement("div");
      controls.className = "page-module-controls";

      const handle = document.createElement("span");
      handle.className = "page-module-drag-handle";
      handle.textContent = "Deplacer";
      controls.appendChild(handle);

      const smaller = document.createElement("button");
      smaller.type = "button";
      smaller.className = "page-module-control-button";
      smaller.dataset.pageModuleWidth = "-1";
      smaller.textContent = "-";
      smaller.title = "Reduire la largeur";
      controls.appendChild(smaller);

      const wider = document.createElement("button");
      wider.type = "button";
      wider.className = "page-module-control-button";
      wider.dataset.pageModuleWidth = "1";
      wider.textContent = "+";
      wider.title = "Elargir le module";
      controls.appendChild(wider);

      const shorter = document.createElement("button");
      shorter.type = "button";
      shorter.className = "page-module-control-button";
      shorter.dataset.pageModuleHeight = "-1";
      shorter.textContent = "H-";
      shorter.title = "Reduire la hauteur";
      controls.appendChild(shorter);

      const taller = document.createElement("button");
      taller.type = "button";
      taller.className = "page-module-control-button";
      taller.dataset.pageModuleHeight = "1";
      taller.textContent = "H+";
      taller.title = "Augmenter la hauteur";
      controls.appendChild(taller);

      const hide = document.createElement("button");
      hide.type = "button";
      hide.className = "page-module-control-button";
      hide.dataset.pageModuleHide = "true";
      hide.textContent = "Masquer";
      hide.title = "Masquer ce module";
      controls.appendChild(hide);

      module.appendChild(controls);
    }
  }

  function renderHiddenTray(grid, layout) {
    const tray = ensureHiddenTray(grid);
    const hidden = layout.filter((item) => item.visible === false);
    tray.replaceChildren();

    if (!hidden.length) {
      const empty = document.createElement("span");
      empty.className = "muted";
      empty.textContent = "Aucun module masque.";
      tray.appendChild(empty);
      return;
    }

    const label = document.createElement("strong");
    label.textContent = "Modules masques";
    tray.appendChild(label);

    for (const item of hidden) {
      const module = grid.querySelector(`[data-page-module="${cssEscape(item.id)}"]`);
      const restore = document.createElement("button");
      restore.type = "button";
      restore.className = "btn secondary compact";
      restore.dataset.pageModuleRestore = item.id;
      restore.textContent = moduleTitle(module || { dataset: { pageModule: item.id }, querySelector: () => null });
      tray.appendChild(restore);
    }
  }

  function applyPageLayout(grid, rawLayout) {
    const layout = normalizePageLayout(grid, rawLayout);
    grid.dataset.currentLayout = JSON.stringify(layout);
    renderHiddenTray(grid, layout);
    const items = new Map(layout.map((item) => [item.id, item]));

    for (const module of pageModules(grid)) {
      ensureModuleControls(module);
      const item = items.get(module.dataset.pageModule);
      if (!item) continue;
      module.dataset.x = String(item.x);
      module.dataset.y = String(item.y);
      module.dataset.w = String(item.w);
      module.dataset.h = String(item.h);
      module.style.gridColumn = `${item.x + 1} / span ${item.w}`;
      module.style.gridRow = `span ${item.h}`;
      module.style.order = String(item.y * GRID_COLUMNS + item.x);
      module.classList.toggle("is-hidden", !item.visible);
    }
  }

  function collectPageLayout(grid) {
    const modules = pageModules(grid)
      .slice()
      .sort((left, right) => {
        const leftOrder = boundedInt(left.dataset.y, 0, 120, 0) * GRID_COLUMNS + boundedInt(left.dataset.x, 0, 11, 0);
        const rightOrder = boundedInt(right.dataset.y, 0, 120, 0) * GRID_COLUMNS + boundedInt(right.dataset.x, 0, 11, 0);
        return leftOrder - rightOrder;
      });

    const layout = modules.map((module) => ({
      id: module.dataset.pageModule,
      x: boundedInt(module.dataset.x, 0, 11, 0),
      y: boundedInt(module.dataset.y, 0, 120, 0),
      w: boundedInt(module.dataset.w, MIN_WIDTH, GRID_COLUMNS, 6),
      h: boundedInt(module.dataset.h, MIN_HEIGHT, MAX_HEIGHT, moduleMeasuredHeight(module)),
      visible: !module.classList.contains("is-hidden"),
    }));
    return packPageLayout(layout);
  }

  function savePageLayout(grid) {
    const page = grid.dataset.pageLayout || "";
    return jsonPost("/api/page-layout", { page, layout: collectPageLayout(grid) })
      .then((data) => {
        applyPageLayout(grid, data.layout || collectPageLayout(grid));
        setStatus("Disposition enregistree", "ok");
      })
      .catch((error) => setStatus(error.message || "Erreur disposition", "error"));
  }

  function resetPageLayout() {
    const grid = currentPageGrid();
    if (!grid) {
      setStatus("Aucune page personnalisable ici", "error");
      return;
    }
    const page = grid.dataset.pageLayout || "";
    jsonPost("/api/page-layout/reset", { page })
      .then((data) => {
        applyPageLayout(grid, data.layout || defaultPageLayout(grid));
        setStatus("Disposition reinitialisee", "ok");
      })
      .catch((error) => setStatus(error.message || "Reset impossible", "error"));
  }

  function resetColumnLayout() {
    const table = currentColumnTable();
    if (!table) {
      setStatus("Aucun tableau personnalisable ici", "error");
      return;
    }
    const tableName = table.dataset.columnLayoutTable || "products";
    jsonPost("/api/table-column-layout/reset", { table: tableName })
      .then(() => {
        setStatus("Colonnes reinitialisees", "ok");
        window.setTimeout(() => window.location.reload(), 350);
      })
      .catch((error) => setStatus(error.message || "Reset colonnes impossible", "error"));
  }

  function moveModule(source, target, event) {
    if (!source || !target || source === target) return;
    const grid = source.closest("[data-page-layout]");
    if (!grid) return;

    const layout = collectPageLayout(grid);
    const sourceItem = layout.find((item) => item.id === source.dataset.pageModule);
    const orderedIds = layout.filter((item) => item.id !== source.dataset.pageModule).map((item) => item.id);
    const targetIndex = orderedIds.indexOf(target.dataset.pageModule);
    if (targetIndex < 0 || !sourceItem) return;

    const rect = target.getBoundingClientRect();
    const horizontalMove = rect.width > rect.height;
    const after = horizontalMove
      ? event.clientX > rect.left + rect.width / 2
      : event.clientY > rect.top + rect.height / 2;
    orderedIds.splice(targetIndex + (after ? 1 : 0), 0, sourceItem.id);

    const byId = new Map(layout.map((item) => [item.id, item]));
    applyPageLayout(grid, packPageLayout(orderedIds.map((id) => byId.get(id)).filter(Boolean)));
  }

  function updateModuleVisibility(module, visible) {
    const grid = module.closest("[data-page-layout]");
    if (!grid) return;
    const layout = collectPageLayout(grid).map((item) => (
      item.id === module.dataset.pageModule ? Object.assign({}, item, { visible }) : item
    ));
    applyPageLayout(grid, layout);
    savePageLayout(grid);
  }

  function updateModuleWidth(module, delta) {
    const grid = module.closest("[data-page-layout]");
    if (!grid) return;
    const current = boundedInt(module.dataset.w, MIN_WIDTH, GRID_COLUMNS, 6);
    module.dataset.w = String(boundedInt(current + delta * WIDTH_STEP, MIN_WIDTH, GRID_COLUMNS, current));
    applyPageLayout(grid, collectPageLayout(grid));
    savePageLayout(grid);
  }

  function updateModuleHeight(module, delta) {
    const grid = module.closest("[data-page-layout]");
    if (!grid) return;
    const current = boundedInt(module.dataset.h, MIN_HEIGHT, MAX_HEIGHT, moduleMeasuredHeight(module));
    module.dataset.h = String(boundedInt(current + delta * HEIGHT_STEP, MIN_HEIGHT, MAX_HEIGHT, current));
    applyPageLayout(grid, collectPageLayout(grid));
    savePageLayout(grid);
  }

  function enablePageLayout(active) {
    document.querySelectorAll("[data-page-layout]").forEach((grid) => {
      grid.classList.toggle("is-page-layout-editing", active);
      ensureHiddenTray(grid);
      pageModules(grid).forEach((module) => {
        ensureModuleControls(module);
        const handle = module.querySelector(":scope .page-module-drag-handle");
        if (handle) handle.draggable = active;
      });
    });
    updateCustomizerActions();
  }

  function initPageLayouts() {
    document.querySelectorAll("[data-page-layout]").forEach((grid) => {
      applyPageLayout(grid, defaultPageLayout(grid));
      const page = grid.dataset.pageLayout || "";
      fetch(`/api/page-layout?page=${encodeURIComponent(page)}`, { credentials: "same-origin" })
        .then((response) => response.ok ? response.json() : null)
        .then((data) => {
          if (data && data.layout) {
            if (data.csrf_token) {
              csrfToken = data.csrf_token;
              if (bar) bar.dataset.csrfToken = csrfToken;
              document.body.dataset.csrfToken = csrfToken;
            }
            applyPageLayout(grid, data.layout);
          }
        })
        .catch(() => applyPageLayout(grid, defaultPageLayout(grid)));
    });
  }

  document.addEventListener("blur", (event) => {
    const node = event.target.closest ? event.target.closest("[data-ui-edit-key].is-ui-editing") : null;
    if (enabled && canEditText && node) {
      saveText(node).finally(() => stopEditing(node));
    }
  }, true);

  document.addEventListener("click", (event) => {
    const pencil = event.target.closest ? event.target.closest(".ui-edit-pencil") : null;
    if (enabled && pencil && pencil._uiTarget) {
      event.preventDefault();
      event.stopPropagation();
      startEditing(pencil._uiTarget);
      return;
    }

    const eye = event.target.closest ? event.target.closest(".ui-hide-eye") : null;
    if (enabled && eye && eye._uiTarget) {
      event.preventDefault();
      event.stopPropagation();
      const label = eye._uiTarget;
      const key = label.dataset.uiEditKey || "";
      if (!key) return;
      jsonPost("/api/ui-text/visibility", { key })
        .then((data) => {
          label.classList.toggle("is-help-hidden", !!data.hidden);
          if (eye._refresh) eye._refresh();
          setStatus(data.hidden ? "Texte masque" : "Texte reaffiche", "ok");
        })
        .catch((error) => setStatus(error.message || "Erreur masquage", "error"));
      return;
    }

    const restoreButton = event.target.closest ? event.target.closest("[data-page-module-restore]") : null;
    if (enabled && restoreButton) {
      event.preventDefault();
      const grid = restoreButton.closest("[data-page-layout]");
      const module = grid ? grid.querySelector(`[data-page-module="${cssEscape(restoreButton.dataset.pageModuleRestore || "")}"]`) : null;
      if (module) updateModuleVisibility(module, true);
      return;
    }

    const hideButton = event.target.closest ? event.target.closest("[data-page-module-hide]") : null;
    if (enabled && hideButton) {
      event.preventDefault();
      const module = hideButton.closest("[data-page-module]");
      if (module) updateModuleVisibility(module, false);
      return;
    }

    const widthButton = event.target.closest ? event.target.closest("[data-page-module-width]") : null;
    if (enabled && widthButton) {
      event.preventDefault();
      const module = widthButton.closest("[data-page-module]");
      const delta = boundedInt(widthButton.dataset.pageModuleWidth, -1, 1, 0);
      if (module && delta) updateModuleWidth(module, delta);
      return;
    }

    const heightButton = event.target.closest ? event.target.closest("[data-page-module-height]") : null;
    if (enabled && heightButton) {
      event.preventDefault();
      const module = heightButton.closest("[data-page-module]");
      const delta = boundedInt(heightButton.dataset.pageModuleHeight, -1, 1, 0);
      if (module && delta) updateModuleHeight(module, delta);
      return;
    }

    // En cours d'edition d'un libellé dans un lien/bouton : on bloque la
    // navigation pour pouvoir saisir le texte.
    const editing = event.target.closest ? event.target.closest("[data-ui-edit-key].is-ui-editing") : null;
    if (enabled && editing && editing.closest("a, button")) {
      event.preventDefault();
      event.stopPropagation();
    }
  }, true);

  document.addEventListener("change", (event) => {
    const columnChoice = event.target.closest ? event.target.closest("[data-column-choice-visible]") : null;
    if (!enabled || !columnChoice) return;
    const panel = columnChoice.closest("[data-column-visibility-panel]");
    const tableName = panel ? panel.dataset.columnVisibilityPanel : "";
    const table = currentColumnTable(tableName);
    if (!table) return;
    saveColumnLayout(table)
      .then(() => {
        setStatus("Colonnes enregistrees, rechargement...", "ok");
        window.setTimeout(() => window.location.reload(), 350);
      })
      .catch(() => {});
  });

  document.addEventListener("keydown", (event) => {
    const node = event.target.closest ? event.target.closest("[data-ui-edit-key].is-ui-editing") : null;
    if (!enabled || !canEditText || !node) return;
    if (event.key === "Enter") {
      event.preventDefault();
      node.blur();
    }
    if (event.key === "Escape") {
      event.preventDefault();
      node.textContent = node.dataset.uiEditDefault || node.textContent || "";
      node.blur();
    }
  });

  document.addEventListener("dragstart", (event) => {
    const moduleHandle = event.target.closest ? event.target.closest(".page-module-drag-handle") : null;
    if (enabled && moduleHandle) {
      const module = moduleHandle.closest("[data-page-module]");
      if (!module || module.classList.contains("is-hidden")) return;
      draggedModuleId = module.dataset.pageModule || "";
      event.dataTransfer.effectAllowed = "move";
      event.dataTransfer.setData("text/plain", draggedModuleId);
      module.classList.add("is-page-module-dragging");
      return;
    }

    const header = event.target.closest ? event.target.closest("th[data-column-id]") : null;
    if (!enabled || !header) return;
    draggedColumnId = header.dataset.columnId || "";
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", draggedColumnId);
    header.classList.add("is-column-dragging");
  });

  document.addEventListener("dragend", () => {
    document.querySelectorAll(".is-column-dragging, .is-column-drop-target").forEach((node) => {
      node.classList.remove("is-column-dragging", "is-column-drop-target");
    });
    document.querySelectorAll(".is-page-module-dragging, .is-page-module-drop-target").forEach((node) => {
      node.classList.remove("is-page-module-dragging", "is-page-module-drop-target");
    });
    draggedColumnId = "";
    draggedModuleId = "";
  });

  document.addEventListener("dragover", (event) => {
    const module = event.target.closest ? event.target.closest("[data-page-module]") : null;
    if (enabled && module && draggedModuleId && !module.classList.contains("is-hidden")) {
      event.preventDefault();
      module.classList.add("is-page-module-drop-target");
      return;
    }

    const header = event.target.closest ? event.target.closest("th[data-column-id]") : null;
    if (!enabled || !header || !draggedColumnId) return;
    event.preventDefault();
    header.classList.add("is-column-drop-target");
  });

  document.addEventListener("dragleave", (event) => {
    const module = event.target.closest ? event.target.closest("[data-page-module]") : null;
    if (module) module.classList.remove("is-page-module-drop-target");

    const header = event.target.closest ? event.target.closest("th[data-column-id]") : null;
    if (header) header.classList.remove("is-column-drop-target");
  });

  document.addEventListener("drop", (event) => {
    const module = event.target.closest ? event.target.closest("[data-page-module]") : null;
    if (enabled && module && draggedModuleId) {
      event.preventDefault();
      const grid = module.closest("[data-page-layout]");
      const source = grid ? grid.querySelector(`[data-page-module="${cssEscape(draggedModuleId)}"]`) : null;
      moveModule(source, module, event);
      if (grid) savePageLayout(grid);
      module.classList.remove("is-page-module-drop-target");
      return;
    }

    const header = event.target.closest ? event.target.closest("th[data-column-id]") : null;
    if (!enabled || !header || !draggedColumnId) return;
    event.preventDefault();
    const table = header.closest("table[data-column-layout-table]");
    if (!table) return;
    const headers = columnHeaders(table);
    const fromIndex = headers.findIndex((item) => item.dataset.columnId === draggedColumnId);
    const toIndex = headers.findIndex((item) => item === header);
    moveColumn(table, fromIndex, toIndex);
    saveColumnLayout(table);
    header.classList.remove("is-column-drop-target");
  });

  if (button && bar) {
    button.addEventListener("click", () => {
      enabled = !enabled;
      document.body.classList.toggle("ui-customize-active", enabled);
      showEditPencils(enabled);
      enableColumnDragging(enabled);
      enablePageLayout(enabled);
      button.textContent = enabled ? bar.dataset.disableLabel : bar.dataset.enableLabel;
      setStatus(enabled ? bar.dataset.activeLabel || "Mode personnalisation actif" : "", enabled ? "active" : "");
      updateCustomizerActions();
    });
  }

  if (resetPageButton) {
    resetPageButton.addEventListener("click", resetPageLayout);
  }

  if (resetTableButton) {
    resetTableButton.addEventListener("click", resetColumnLayout);
  }

  initPageLayouts();
  updateCustomizerActions();
})();
