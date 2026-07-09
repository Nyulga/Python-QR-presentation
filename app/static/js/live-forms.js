/* live-forms.js — « sans refresh » par amelioration progressive (CSP-safe).
 *
 * Principe (facon HTMX minimal, sans dependance) :
 *  - un <form data-live> (ou <a data-live>) est intercepte : la requete part en
 *    fetch(), le serveur renvoie UN FRAGMENT HTML (le meme partiel que la page
 *    rend normalement), et on remplace la cible dans le DOM — sans recharger.
 *  - repli integral : si JS absent/erreur, le formulaire fait un POST classique
 *    qui redirige comme avant. Aucune fonctionnalite perdue.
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

  function send(url, options, trigger) {
    var target = resolveTarget(trigger);
    // Defaut « inner » : on remplace le CONTENU de la region (le conteneur
    // [data-live-region] reste stable, donc les cibles suivantes existent encore).
    var mode = trigger.getAttribute("data-live-swap") || "inner";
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
      })
      .catch(function () {
        // Repli : rechargement classique de la page (jamais bloque l'utilisateur).
        busy(target, false);
        if (trigger.tagName === "FORM") trigger.submit();
        else if (trigger.href) window.location.href = trigger.href;
      });
  }

  function onSubmit(event) {
    var form = event.target;
    if (!(form instanceof HTMLFormElement) || !form.hasAttribute("data-live")) return;
    event.preventDefault();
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
