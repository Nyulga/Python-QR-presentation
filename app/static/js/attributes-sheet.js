/* attributes-sheet.js — Personnalisation fiche produit interne (v2.2.0)
 *
 * Pilote la liste à bascule « Informations standard » :
 *   • bascule afficher/masquer un champ ajouté (synchronise l'input caché
 *     `field_active_<id>` + l'aperçu de droite) ;
 *   • dépliage des éditeurs (« Configurer » / « Ajouter un champ ») ;
 *   • réordonnancement par glisser-déposer (renumérote `field_order_<id>`).
 *
 * Externalisé (la CSP `script-src 'self'` interdit le JS inline). Aucune
 * dépendance : vanilla JS, compatible navigateurs récents.
 */
(function () {
  "use strict";

  function ready(fn) {
    if (document.readyState !== "loading") {
      fn();
    } else {
      document.addEventListener("DOMContentLoaded", fn);
    }
  }

  ready(function () {
    var root = document.querySelector("[data-fi-root]");
    if (!root) {
      return;
    }
    var preview = root.querySelector("[data-fi-preview]");

    /* ── Aperçu : masque/affiche la ligne correspondant à un champ ── */
    function syncPreview(row, on) {
      if (!preview || !row) {
        return;
      }
      var id = row.getAttribute("data-field-id");
      if (!id) {
        return;
      }
      var prow = preview.querySelector('.fi-prow[data-field-id="' + id + '"]');
      if (prow) {
        prow.classList.toggle("is-hidden", !on);
      }
    }

    /* ── Bascules afficher/masquer (champs ajoutés uniquement) ── */
    root.querySelectorAll("[data-fi-toggle]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        if (btn.classList.contains("is-locked")) {
          return;
        }
        var row = btn.closest("[data-field-id]");
        var on = !btn.classList.contains("on");
        btn.classList.toggle("on", on);
        btn.setAttribute("aria-pressed", on ? "true" : "false");
        if (row) {
          row.classList.toggle("is-off", !on);
          var hidden = row.querySelector("[data-fi-active]");
          if (hidden) {
            hidden.value = on ? "1" : "0";
          }
          syncPreview(row, on);
        }
      });
    });

    /* ── Dépliage des éditeurs (« Configurer » / « Ajouter ») ── */
    root.querySelectorAll("[data-fi-disclosure]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var targetId = btn.getAttribute("data-fi-disclosure");
        var target = null;
        if (targetId) {
          target = document.getElementById(targetId);
        }
        if (!target) {
          var host = btn.closest(".fi-row");
          if (host) {
            target = host.querySelector("[data-fi-edit]");
          }
        }
        if (!target) {
          return;
        }
        var willOpen = target.hasAttribute("hidden");
        if (willOpen) {
          target.removeAttribute("hidden");
        } else {
          target.setAttribute("hidden", "");
        }
        btn.setAttribute("aria-expanded", willOpen ? "true" : "false");
      });
    });

    /* ── Glisser-déposer : réordonne les champs ajoutés ──
       Plusieurs listes possibles (bloc global + un bloc par sous-ensemble) :
       chaque liste gère son propre tri indépendamment. */
    root.querySelectorAll("[data-fi-sortable]").forEach(function (list) {
      var dragging = null;

      function renumber() {
        var index = 0;
        list.querySelectorAll("[data-fi-draggable]").forEach(function (row) {
          var order = row.querySelector("[data-fi-order]");
          if (order) {
            order.value = index;
          }
          index += 1;
        });
      }

      function afterElement(y) {
        var rows = Array.prototype.slice.call(
          list.querySelectorAll("[data-fi-draggable]:not(.is-dragging)")
        );
        var closest = { offset: Number.NEGATIVE_INFINITY, element: null };
        rows.forEach(function (child) {
          var box = child.getBoundingClientRect();
          var offset = y - box.top - box.height / 2;
          if (offset < 0 && offset > closest.offset) {
            closest = { offset: offset, element: child };
          }
        });
        return closest.element;
      }

      list.querySelectorAll("[data-fi-draggable]").forEach(function (row) {
        row.addEventListener("dragstart", function (event) {
          dragging = row;
          row.classList.add("is-dragging");
          if (event.dataTransfer) {
            event.dataTransfer.effectAllowed = "move";
          }
        });
        row.addEventListener("dragend", function () {
          if (dragging) {
            dragging.classList.remove("is-dragging");
          }
          dragging = null;
          renumber();
        });
      });

      list.addEventListener("dragover", function (event) {
        if (!dragging) {
          return;
        }
        event.preventDefault();
        var after = afterElement(event.clientY);
        if (after === null || after === undefined) {
          list.appendChild(dragging);
        } else {
          list.insertBefore(dragging, after);
        }
      });
    });
  });
})();
