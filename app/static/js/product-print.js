/**
 * Vue imprimable des produits — déclenche l'impression navigateur.
 *
 * Externalisé : la CSP `script-src 'self'` interdit le JS inline (onclick).
 * Attache l'appel `window.print()` au bouton « Imprimer » de la barre d'outils.
 */
document.addEventListener("DOMContentLoaded", function () {
  var trigger = document.querySelector("[data-print-trigger]");
  if (trigger) {
    trigger.addEventListener("click", function () {
      window.print();
    });
  }
});
