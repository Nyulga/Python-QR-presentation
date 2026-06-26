# Innled QR Mobile Android

Application Android Innled QR connectee a l'API Python FastAPI.

## Version

- `versionName`: `0.9.23`
- `versionCode`: `33`
- Serveur debug par defaut: `http://192.168.0.10:8000/`

## Debug intranet

Le build debug autorise le HTTP local vers le NAS APSYS. Le telephone doit etre
connecte au meme reseau local/Wi-Fi que le NAS.

1. Ouvrir ce dossier dans Android Studio.
2. Verifier que le NAS repond sur `http://192.168.0.10:8000/health`.
3. Lancer le build `debug`.
4. Se connecter avec un compte Innled QR.
5. Tester la recherche produit, la saisie produit, le controle qualite et les exports autorises.
6. Tester le scan par lot : scanner, verifier la liste, affecter tout le lot si besoin depuis la page dediee, puis lancer le QC etape 1.
7. Verifier que les numeros inconnus sont ecartes et affiches a l'operateur.
8. Tester le workflow QC : etapes dynamiques, controles bloquants/non bloquants, puis choix du statut final si tout est OK.
9. Verifier que le passage en `Stock` renseigne aussi `Emplacement = Stock` et rend le produit visible en Logistique.
10. Tester le bouton `Scan logistique` : seuls les produits avec `Emplacement = Stock` sont acceptes, charger les champs logistique, puis proposer bundle ou expedition sans bundle.
11. Verifier le nouveau style Atelier compact : ecran de connexion, menu, scanner, tableau de bord, listes produits et controle qualite.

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

Pour generer une APK non debug utilisable sur le NAS intranet actuel en HTTP :

```powershell
.\gradlew.bat assembleIntranetRelease
```

Cette variante reste `debuggable=false`, elle est signee avec la cle debug
Android locale pour faciliter l'installation atelier, et autorise le HTTP clair vers
`http://192.168.0.10:8000/` pour les tests intranet. L'adresse serveur est
compilee dans l'APK et n'est pas modifiable par l'utilisateur en release.
Pour eviter les crashs terrain lies a R8/obfuscation, la variante intranet
desactive la minification et le shrink resources.
La vraie variante `release` conserve le blocage du HTTP clair.

Ne jamais versionner :

- keystore ;
- mot de passe keystore ;
- fichiers Gradle de signature ;
- `local.properties`.

## Endpoints Python utilises

- `POST /api/mobile/login`
- `GET /api/mobile/me`
- `POST /api/mobile/logout`
- `GET /api/mobile/scan/check`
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
