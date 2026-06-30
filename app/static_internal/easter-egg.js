// Easter egg T-Rex — INTRANET UNIQUEMENT.
// Ce fichier est servi via le montage /internal-static, present seulement sur
// l'application intranet (app/main.py) et physiquement absent de l'image
// publique (cf. Dockerfile, etage "public"). L'application publique n'a aucun
// moyen de le charger : toute URL connue renvoie 404.
(function maybeShowEasterEgg() {
  const eggUrl = "/internal-static/media/t-rex.gif";
  const params = new URLSearchParams(window.location.search);
  const forced = params.get("egg") === "1";
  const probability = 0.018;
  const cooldownMs = 8 * 60 * 60 * 1000;

  if (!forced) {
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;

    const lastShown = Number(window.localStorage.getItem("innled_easter_egg_last_shown") || "0");
    if (Date.now() - lastShown < cooldownMs) return;
    if (Math.random() > probability) return;
  }

  window.localStorage.setItem("innled_easter_egg_last_shown", String(Date.now()));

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
