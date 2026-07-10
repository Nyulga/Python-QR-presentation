// Bouton « Copier rapport développeur » (journal des bugs, Lot 4).
// Récupère le rapport Markdown déjà rédigé (endpoint GET .../report.md, en
// lecture seule) et le copie dans le presse-papiers. Aucune écriture serveur.
document.addEventListener("DOMContentLoaded", function () {
  document.querySelectorAll("[data-copy-report-url]").forEach(function (btn) {
    var original = btn.textContent;
    btn.addEventListener("click", function () {
      var url = btn.dataset.copyReportUrl;
      fetch(url, { credentials: "same-origin" })
        .then(function (resp) {
          if (!resp.ok) throw new Error("http " + resp.status);
          return resp.text();
        })
        .then(function (text) {
          return navigator.clipboard.writeText(text);
        })
        .then(function () {
          btn.textContent = "Copié !";
          setTimeout(function () { btn.textContent = original; }, 2000);
        })
        .catch(function () {
          btn.textContent = "Échec de la copie";
          setTimeout(function () { btn.textContent = original; }, 2000);
        });
    });
  });
});
