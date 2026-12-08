/* live-forms.js — « sans refresh » par amelioration progressive (CSP-safe).
 *
 * Principe (facon HTMX minimal, sans dependance) :
 *  - un <form data-live> (ou <a data-live>) est intercepte : la requete part en
 *    fetch(), le serveur renvoie UN FRAGMENT HTML (le meme partiel que la page
 *    rend normalement), et on remplace la cible dans le DOM — sans recharger.
 *  - repli integral : si JS absent, le formulaire fait un POST classique qui
 *    redirige comme avant. Echec reseau/HTTP d'un formulaire : message d'echec,
 *    JAMAIS de resoumission automatique (ticket #99).
 *
 * Conventions cote HTML :
 *  data-live                     -> active l'interception (sur <form> ou <a>)
 *  data-live-target="#id|sel"    -> element a remplacer (defaut : #id du form/lien)
 *  data-live-swap="outer|inner"  -> remplace l'element (defaut) ou son contenu
 *  data-live-submit (sur input)  -> auto-soumet le formulaire parent au change
 *  data-live-indicator           -> re-active pendant la requete (aria-busy)
 *
 * Cote serveur : detecter l'en-tete « X-Live-Fragment: 1 » (ajoute ici) et
 * renvoyer le partiel au lieu d'une redirection.
 */
(function () {
  "use strict";

  var FRAGMENT_HEADER = "X-Live-Fragment";

  function resolveTarget(el) {
    var sel = el.getAttribute("data-live-target");
    if (sel) return document.querySelector(sel);
    // Defaut : conteneur portant l'id du formulaire/lien, sinon son parent direct.
    if (el.id) {
      var byId = document.getElementById(el.id + "-target") || document.getElementById(el.id);
      if (byId && byId !== el) return byId;
    }
    return el.closest("[data-live-region]") || el.parentElement;
  }

  function swap(target, html, mode) {
    var tpl = document.createElement("template");
    tpl.innerHTML = html.trim();
    var incoming = tpl.content;
    if (mode === "inner") {
      target.innerHTML = "";
      target.appendChild(incoming);
    } else {
      var first = incoming.firstElementChild;
      target.replaceWith(incoming);
      target = first;
    }
    // Signale aux autres modules (apercu, toggles…) de se re-brancher.
    document.dispatchEvent(new CustomEvent("live:updated", { detail: { target: target } }));
    return target;
  }

  function busy(el, on) {
    if (!el) return;
    if (on) el.setAttribute("aria-busy", "true");
    else el.removeAttribute("aria-busy");
  }

  // Verrou d'envoi (ticket #99) : meme convention que app.js —
  // `data-envoi-en-cours` sur le formulaire, `data-verrou-desactive` sur chaque
  // bouton desactive (app.js les reactive aussi au retour « Precedent »).
  var MESSAGE_ECHEC = "L'envoi a échoué. Vérifiez la connexion puis réessayez.";

  function verrouiller(form) {
    form.setAttribute("data-envoi-en-cours", "1");
    Array.prototype.forEach.call(form.elements, function (el) {
      if ((el.type === "submit" || el.type === "image") && !el.disabled) {
        el.disabled = true;
        el.setAttribute("data-verrou-desactive", "1");
      }
    });
  }

  function deverrouiller(form) {
    form.removeAttribute("data-envoi-en-cours");
    Array.prototype.forEach.call(form.elements, function (el) {
      if (el.hasAttribute("data-verrou-desactive")) {
        el.disabled = false;
        el.removeAttribute("data-verrou-desactive");
      }
    });
  }

  function retirerMessageEchec(target) {
    if (!target) return;
    target.querySelectorAll("[data-live-echec]").forEach(function (el) {
      el.remove();
    });
  }

  function afficherMessageEchec(target, trigger) {
    var alerte = document.createElement("div");
    alerte.className = "ds-alert ds-alert-error";
    alerte.setAttribute("role", "alert");
    alerte.setAttribute("data-live-echec", "");
    alerte.textContent = MESSAGE_ECHEC;
    if (target) {
      retirerMessageEchec(target);
      target.insertBefore(alerte, target.firstChild);
    } else if (trigger.parentNode) {
      trigger.parentNode.insertBefore(alerte, trigger);
    }
  }

  function send(url, options, trigger) {
    var target = resolveTarget(trigger);
    var estFormulaire = trigger.tagName === "FORM";
    // Defaut « inner » : on remplace le CONTENU de la region (le conteneur
    // [data-live-region] reste stable, donc les cibles suivantes existent encore).
    var mode = trigger.getAttribute("data-live-swap") || "inner";
    if (estFormulaire) retirerMessageEchec(target);
    busy(target, true);
    options.headers = options.headers || {};
    options.headers[FRAGMENT_HEADER] = "1";
    options.credentials = "same-origin";
    fetch(url, options)
      .then(function (resp) {
        // Redirection cote serveur (ex. session expiree) : on suit en dur.
        if (resp.redirected && resp.url) {
          window.location.href = resp.url;
          return null;
        }
        if (!resp.ok) throw new Error("HTTP " + resp.status);
        return resp.text();
      })
      .then(function (html) {
        if (html == null) return;
        if (target) swap(target, html, mode);
        // Formulaire hors de la region remplacee : il survit, on le libere.
        if (estFormulaire && trigger.isConnected) deverrouiller(trigger);
      })
      .catch(function () {
        busy(target, false);
        if (estFormulaire) {
          // Jamais de resoumission automatique (risque de double ecriture) :
          // message d'echec, et le formulaire redevient utilisable.
          afficherMessageEchec(target, trigger);
          deverrouiller(trigger);
        } else if (trigger.href) {
          // Lien GET : repli par navigation classique (sans effet de bord).
          window.location.href = trigger.href;
        }
      });
  }

  function onSubmit(event) {
    var form = event.target;
    if (!(form instanceof HTMLFormElement) || !form.hasAttribute("data-live")) return;
    event.preventDefault();
    // Envoi deja en cours : second clic ou seconde validation ignores.
    if (form.hasAttribute("data-envoi-en-cours")) return;
    var method = (form.getAttribute("method") || "post").toUpperCase();
    var action = form.getAttribute("action") || window.location.href;
    var submitter = event.submitter;
    var data = new FormData(form);
    // Bouton de soumission avec name/value (ex. formaction delete) : inclure sa paire.
    if (submitter && submitter.name) data.append(submitter.name, submitter.value || "");
    if (submitter && submitter.hasAttribute("formaction")) {
      action = submitter.getAttribute("formaction");
    }
    if (method === "GET") {
      var qs = new URLSearchParams(data).toString();
      send(action + (action.indexOf("?") >= 0 ? "&" : "?") + qs, { method: "GET" }, form);
    } else {
      // Verrou apres lecture du submitter (sa paire est deja dans `data`).
      verrouiller(form);
      send(action, { method: method, body: data }, form);
    }
  }

  function onClick(event) {
    var link = event.target.closest("a[data-live]");
    if (!link) return;
    event.preventDefault();
    send(link.href, { method: "GET" }, link);
  }

  function onChange(event) {
    var input = event.target;
    if (!(input instanceof HTMLElement) || !input.hasAttribute("data-live-submit")) return;
    var form = input.form || input.closest("form");
    if (form) {
      if (typeof form.requestSubmit === "function") form.requestSubmit();
      else form.dispatchEvent(new Event("submit", { cancelable: true, bubbles: true }));
    }
  }

  document.addEventListener("submit", onSubmit, true);
  document.addEventListener("click", onClick);
  document.addEventListener("change", onChange);
})();
