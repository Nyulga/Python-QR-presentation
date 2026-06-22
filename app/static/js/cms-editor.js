/* ============================================================================
   cms-editor.js — Editeur enrichi leger du CMS intranet (sans dependance)
   ----------------------------------------------------------------------------
   La barre d'outils applique un formatage (execCommand natif) a une zone
   contenteditable ; son HTML est synchronise en continu dans un input cache,
   soumis avec le formulaire. Patron Observer : la frappe notifie l'input.
   ========================================================================== */
(function () {
  "use strict";

  var editors = document.querySelectorAll("[data-rt-editor]");
  if (!editors.length) return;

  editors.forEach(function (editor) {
    var area = editor.querySelector("[data-rt-area]");
    var input = editor.querySelector("[data-rt-input]");
    var toolbar = editor.querySelector("[data-rt-toolbar]");
    if (!area || !input) return;

    function sync() { input.value = area.innerHTML; }
    sync();

    area.addEventListener("input", sync);
    area.addEventListener("blur", sync);

    if (toolbar) {
      toolbar.addEventListener("click", function (event) {
        var button = event.target.closest("[data-rt-cmd]");
        if (!button) return;
        event.preventDefault();
        var command = button.getAttribute("data-rt-cmd");
        var arg = button.getAttribute("data-rt-arg") || null;
        area.focus();
        if (command === "createLink") {
          var url = window.prompt("Adresse du lien (https://...)");
          if (url) document.execCommand("createLink", false, url);
        } else {
          document.execCommand(command, false, arg);
        }
        sync();
      });
    }

    // Filet de securite : synchroniser une derniere fois a la soumission.
    var form = editor.closest("form");
    if (form) form.addEventListener("submit", sync);
  });
})();
