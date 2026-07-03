# Innled QR Mobile Android

Application Android Innled QR connectee a l'API Python FastAPI.

## Version

- `versionName`: `0.9.49`
- `versionCode`: `59`
- Serveur debug par defaut: `http://192.168.0.10:8000/` (placeholder ; fournir l'adresse reelle via `-PAPSYS_INTRANET_API_BASE_URL=http://<nas>:8000/`)

## Variantes disponibles

- `debug` : APK de test connecte au NAS debug, avec champ URL visible.
- `release` : APK release non debuggable, HTTP clair interdit, URL HTTPS fournie au build.
- `ultraDebug` : APK autonome de test visuel/terrain, sans connexion NAS ni login. Il ouvre une session `demo`, affiche les ecrans natifs avec donnees locales et simule les flux production/logistique.
- `intranetRelease` : variante non debug signee avec la cle debug Android locale pour tests NAS HTTP.

Commandes utiles :

La commande recommandee pour repartir d'un build Gradle nettoye est :

```powershell
.\scripts\build-clean-apk.ps1 -Variant intranetRelease -Offline
```

```powershell
.\gradlew.bat assembleDebug
.\gradlew.bat assembleUltraDebug
.\gradlew.bat assembleRelease -PAPSYS_RELEASE_API_BASE_URL=https://votre-domaine.example/
.\gradlew.bat assembleIntranetRelease
```

APKs generes :

- `app/build/outputs/apk/debug/app-debug.apk`
- `app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`
- `app/build/outputs/apk/release/app-release-unsigned.apk`
- `app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`

## Debug intranet

Le build debug autorise le HTTP local vers le NAS APSYS. Le telephone doit etre
connecte au meme reseau local/Wi-Fi que le NAS.

1. Ouvrir ce dossier dans Android Studio.
2. Verifier que le NAS repond sur `http://<adresse-nas>:8000/health` (adresse fournie via `-PAPSYS_INTRANET_API_BASE_URL`).
3. Lancer le build `debug`.
4. Se connecter avec un compte Innled QR.
5. Tester la recherche produit, la saisie produit, le controle qualite et les exports autorises.
6. Tester le scan par lot : scanner, verifier la liste, affecter tout le lot si besoin depuis la page dediee, puis lancer le QC etape 1.
7. Verifier que les numeros inconnus sont ecartes et affiches a l'operateur.
8. Tester le workflow QC : etapes dynamiques, controles bloquants/non bloquants, puis choix du statut final si tout est OK.
9. Tester le rescan QC v2.29.0 : si le serveur renvoie `warn_quality_overwrite=true`, confirmer que le dialogue natif bloque l'ouverture QC tant que l'operateur n'a pas confirme.
10. Verifier que le passage en `Stock` renseigne aussi `Emplacement = Stock` et rend le produit visible en Logistique.
11. Tester le bouton `Scan logistique` : seuls les produits avec `Emplacement = Stock` sont acceptes, charger les champs logistique, puis proposer bundle ou expedition sans bundle.
12. Verifier le nouvel accueil atelier natif : header navy uni, CTA or uni, KPI avec badges pastel, scanner production/logistique, taches terrain et acces Plus.
13. Verifier que l'application ne charge pas le site web Python : elle consomme uniquement les endpoints API mobile.


## Ultra debug autonome

La variante `ultraDebug` est faite pour tester rapidement sur telephone sans NAS :

1. Installer `app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`.
2. L'application demarre directement en session locale `demo`.
3. Tester l'accueil atelier, les listes produits demo, QC demo, logistique demo et l'onglet Plus.
4. Ouvrir le scanner production ou logistique : un lot demo est precharge pour pouvoir tester les boutons meme sans QR reel.
5. Les actions sensibles affichent un resultat simule et ne font aucun appel reseau.

Ce mode ne remplace pas les tests NAS : il sert seulement a valider le rendu, la navigation et les parcours natifs.

## Release

Le build release :

- est `debuggable=false` ;
- interdit le HTTP clair ;
- utilise R8 / shrink resources ;
- desactive les logs reseau OkHttp ;
- ne contient aucun secret de signature.

Configurer l'URL HTTPS de production au build :

```powershell
.\gradlew.bat assembleRelease -PAPSYS_RELEASE_API_BASE_URL=https://votre-domaine.example/
```

Pour generer une APK non debug utilisable sur l'intranet actuel en HTTP :

```powershell
.\gradlew.bat assembleIntranetRelease
```

Cette variante reste `debuggable=false`, elle est signee avec la cle debug
Android locale pour faciliter l'installation atelier, et autorise le HTTP clair vers
l'adresse NAS fournie au build (`-PAPSYS_INTRANET_API_BASE_URL`, placeholder
`http://192.168.0.10:8000/` dans le depot). L'adresse serveur est compilee dans l'APK
et n'est pas modifiable par l'utilisateur en release. ⚠️ Pour un build intranet reel,
substituer aussi l'adresse dans `app/src/intranetRelease/res/xml/network_security_config.xml`
en local (ne jamais versionner l'adresse reelle du NAS).
Pour eviter les crashs terrain lies a R8/obfuscation, la variante intranet
desactive la minification et le shrink resources.
La vraie variante `release` conserve le blocage du HTTP clair.

Ne jamais versionner :

- keystore ;
- mot de passe keystore ;
- fichiers Gradle de signature ;
- `local.properties`.


## Environnement propre et audit architecture

- Procedure reproductible : `docs/ENVIRONNEMENT_APK_PROPRE.md`.
- Audit SOLID : `docs/AUDIT_SOLID_APK_2026-06-30.md`.
- Script de build propre : `scripts/build-clean-apk.ps1`.

Conclusion audit : l'APK est fonctionnel mais `MainActivity.kt` reste un god-file. Les futurs lots doivent extraire les regles pures et builders de payloads avant toute refonte UI massive.

## Endpoints Python utilises

- `POST /api/mobile/login`
- `GET /api/mobile/me`
- `POST /api/mobile/logout`
- `GET /api/mobile/scan/check`
- `GET /api/mobile/resolve-token`
- `POST /api/mobile/scan/save`
- `GET /api/mobile/dashboard`
- `POST /api/mobile/product/save`
- `GET /api/mobile/products`
- `POST /api/mobile/product/trash`
- `GET /api/mobile/product/history`
- `GET /api/mobile/manufacturing`
- `POST /api/mobile/manufacturing/save`
- `POST /api/mobile/manufacturing/stock`
- `GET /api/mobile/logistique/context`
- `POST /api/mobile/bundle/create`
- `POST /api/mobile/ship`
- `GET /api/mobile/bundle/list`
- `GET /api/mobile/quality`
- `POST /api/mobile/quality/save`
- `GET /api/mobile/serials/generate`
- `POST /api/mobile/serials/generate`
- `GET /api/mobile/serials/manage`
- `POST /api/mobile/serials/action`
- `GET /api/mobile/serials/export`
- `GET /api/mobile/serials/export-last`
- `GET /api/mobile/users`
- `POST /api/mobile/users/save`
- `POST /api/mobile/password`

Le login renvoie un `csrf_token`. Les actions POST renvoient ce token dans
`csrf_token` pour que l'application mobile puisse enchainer les actions.
