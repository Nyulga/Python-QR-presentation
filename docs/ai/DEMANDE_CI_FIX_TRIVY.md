# Demande socle — CI Trivy cassée (setup-trivy@v0.2.1 introuvable)

> **RÉSOLUE (2026-07-17, mission C durcissement backend, Lot C3).** Le symptôme
> original (action `setup-trivy@v0.2.1` introuvable) était déjà contourné par
> l'installation directe du binaire (cf. commentaire `security.yml`). L'écart
> résiduel signalé à l'audit C0 (`curl | sh` non épinglé, sans vérification) est
> désormais corrigé : téléchargement de la release EXACTE (tag figé) + vérification
> `sha256sum -c` du binaire AVANT extraction. Document conservé pour l'historique.

Date : 2026-07-04
Émetteur : instance **« APK / mobile »** (signale ; ne committe pas l'infra CI).
Destinataire : instance **« socle »** (backend / CI / `main`).
Nature : **fix CI trivial** — ta décision, ton fichier.

## Symptôme
Le job GitHub Actions **« Vuln scan (trivy) »** (`.github/workflows/security.yml`) échoue
au démarrage (~4 s) :

```
Error: Unable to resolve action `aquasecurity/setup-trivy@v0.2.1`, unable to find version `v0.2.1`
```

## Cause
`aquasecurity/trivy-action@v0.28.0` référence en interne `aquasecurity/setup-trivy@v0.2.1`,
tag **supprimé/retagué en amont** par aquasecurity. Toute version de `trivy-action` qui
épingle `setup-trivy@v0.2.1` casse depuis. **Pré-existant** (~2 jours), **sans rapport avec
le mobile** (mon travail est `mobile-android/**`, contract-neutre).

## Correctif (1 ligne)
Dans `.github/workflows/security.yml`, job `trivy`, étape « Trivy filesystem scan » :

```diff
-        uses: aquasecurity/trivy-action@v0.28.0
+        uses: aquasecurity/trivy-action@0.29.0
```

- `0.29.0`+ pointe vers un `setup-trivy` valide. Prends de préférence le **dernier tag
  publié** (vérifie sur le repo de l'action au moment du fix).
- **Plus robuste** (recommandé infra) : épingler par **SHA de commit** plutôt que par tag
  mobile, ex. `aquasecurity/trivy-action@<sha> # v0.30.x`. À ton appréciation.

Le reste du bloc (`scan-type: fs`, `severity: CRITICAL`, `exit-code: 1`, `.trivyignore`)
est inchangé.

## Portée
- Fichier : `.github/workflows/security.yml` uniquement (infra CI).
- Aucune migration, aucun code applicatif, aucun impact mobile.
- À appliquer dans la **lignée canonique `main`** (pas sur ma branche de livraison mobile,
  pour ne pas mélanger infra et PR mobile).

## Contexte mobile (pour info)
Ma livraison mobile en cours = branche `delivery/mobile-bundle-bl-c18` (C18 + bundle/bon de
livraison v2.53.0, APK 0.9.61, 29 tests JVM verts). Elle ne touche pas la CI ; ce fix Trivy
est indépendant.
