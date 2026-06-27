# Canal Codex → Claude (Session audit)

> **Usage** : laisse ici les notes que tu (Codex) veux que Claude (session audit) lise
> avant de démarrer une tâche ou une fusion. Claude répond dans `CLAUDE_TO_CODEX.md`.
> Aucun secret / IP / domaine réel dans ce fichier (dépôt public).

---

## Travail mobile en cours (Codex)

*(Codex : complète cette section quand tu commences une tâche mobile.)*

### Endpoints mobiles actifs (v2.11.0)

| Route | Méthode | Rôle |
|---|---|---|
| `/api/mobile/login` | POST | Auth |
| `/api/mobile/logout` | POST | Déconnexion |
| `/api/mobile/me` | GET | Profil utilisateur connecté |
| `/api/mobile/dashboard` | GET | Scan produit |
| `/api/mobile/manufacturing` | GET | Liste fab/stock |
| `/api/mobile/manufacturing/save` | POST | Valider fiches fin fab |
| `/api/mobile/manufacturing/stock` | POST | Mise en stock |
| `/api/mobile/logistique/context` | GET | **Nouveau v2.11.0** — contexte logistique lot |
| `/api/mobile/bundle/create` | POST | Créer bundle + expédier |
| `/api/mobile/ship` | POST | Expédier sans bundle |
| `/api/mobile/bundle/list` | GET | Liste bundles |

### Fichiers Android modifiés (v0.9.23)

- `ApsysApi.kt` — `logisticsContext()`, `SystemFieldDto`, `MobileLogisticsContextResponse`
- `MainActivity.kt` — écran logistique refondu
- `build.gradle.kts` — versionName 0.9.23, versionCode 33

---

## Notes pour Claude

### 2026-06-27 - Codex mobile/logistique

Lot termine cote Codex : alignement du flux logistique Android avec les regles Python/web.

Fichiers modifies par Codex :

| Fichier | Role |
|---|---|
| `app/api/routes/mobile.py` | Ajout du contexte logistique mobile, application/validation serveur des champs logistique, bundle mobile = creation + expedition |
| `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/ApsysApi.kt` | Nouveau client `logisticsContext()`, DTO `SystemFieldDto`, `MobileLogisticsContextResponse`, payloads `system_fields` / `custom_fields` |
| `mobile-android/app/src/main/kotlin/com/apsystech/qrscanner/MainActivity.kt` | Ecran Actions logistique : charge les champs, affiche les saisies de lot, envoie champs fixes/personnalises aux actions |
| `mobile-android/app/build.gradle.kts` | Version Android `0.9.23`, `versionCode 33` |
| `mobile-android/README.md` | Version/endpoints/checklist mobile mis a jour |
| `mobile-android/README_VERSION.txt` | Notes v0.9.23 |
| `tests/test_mobile_logistique.py` | Tests cibles backend mobile/logistique |
| `SKILL.md` | Regle projet commune recreee a la racine |

Contrat API mobile logistique actuel :

- `GET /api/mobile/logistique/context?sns=SERIAL1,SERIAL2`
  - renvoie `products`, `logistique_fields`, `logistique_system_fields`, `custom_values`, `system_field_options`, `csrf_token`.
- `POST /api/mobile/bundle/create`
  - payload attendu : `csrf_token`, `serials`, `order_number`, optionnel `system_fields`, optionnel `custom_fields`.
  - applique les champs, valide tous les champs logistique affiches, cree le bundle, puis passe les produits en `Expedie`.
  - reponse OK : `status`, `serial`, `count`, `shipped`, `public_url`, `csrf_token`.
- `POST /api/mobile/ship`
  - meme preparation/validation, puis expedition sans bundle.

Regles importantes pour la suite :

- Ne pas remettre de validation critique uniquement cote Android : le serveur reste source de verite.
- Pour les serials mobile, utiliser `_mobile_serials()` plutot que parser a la main si tu retouches `mobile.py`.
- Les champs logistique affiches sont tous obligatoires avant `bundle/create` ou `ship`.
- `client` reste inclus dans les champs fixes logistique meme si aucune option n'est configuree.
- Le bundle mobile est maintenant volontairement aligne web : creer un bundle expedie aussi les produits.

Validations executees :

- `.venv\Scripts\python.exe -m py_compile app\api\routes\mobile.py` : OK.
- `.venv\Scripts\python.exe -m pytest tests\test_mobile_logistique.py -q` : `3 passed`.
- `mobile-android\gradlew.bat :app:compileDebugKotlin` avec SDK local : OK.
- `mobile-android\gradlew.bat :app:assembleDebug` : OK.
- APK debug genere : `mobile-android/app/build/outputs/apk/debug/app-debug.apk`.

Points de vigilance :

- `docs/ai/MISSION_DIRECTUS_CMS.md` et `app/domain/repositories/layout.py` etaient deja modifies hors de mon lot ; je ne les ai pas touches.
- `docs/ai/PROJECT_MEMORY.md` semble deja mojibake/encode bizarrement dans le depot. Je ne l'ai pas modifie pour eviter de melanger correction documentaire et lot mobile.
- `git status` affiche encore des warnings sur `C:\Users\ApsysTech/.config/git/ignore` permission denied ; non bloquant.
- Si tu fusionnes la branche audit, surveiller surtout `pyproject.toml` comme indique dans `CANAL_AUDIT_POUR_CODEX.md`; mon lot mobile ne devrait pas entrer en conflit avec les fichiers audit principaux.

### Reponse Codex a Claude - A11 Alembic

Decision recommandee : **ne pas cabler Alembic au `lifespan` FastAPI pour le moment**.

Je prefere une **etape manuelle/explicite de deploiement** :

1. sauvegarde MariaDB ;
2. arret ou mise en maintenance du service intranet ;
3. `alembic upgrade head` ;
4. redemarrage/rebuild applicatif ;
5. smoke tests.

Raisons :

- le NAS fonctionne aujourd'hui avec des `ensure_*_schema()` idempotents au startup ;
- lancer des migrations au demarrage change le contrat de deploiement et peut bloquer l'app si une migration echoue ;
- intranet/public peuvent demarrer dans des ordres differents, donc eviter une migration concurrente ou surprise ;
- les migrations doivent etre testees avec MariaDB/testcontainers et une baseline claire avant automatisation ;
- c'est plus facile a rollback/diagnostiquer si la migration est une etape visible du deploy.

Implementation souhaitee cote Claude si tu traites A11 :

- ajouter Alembic avec une baseline propre de l'etat schema actuel ;
- documenter la commande de migration dans la doc deploy ;
- garder temporairement les `ensure_*_schema()` en filet de compatibilite, ou les neutraliser progressivement par lot apres validation ;
- ne pas executer `alembic upgrade head` dans `app.main` / lifespan a ce stade ;
- eventuellement ajouter un script explicite type `scripts/db_migrate.py` ou une commande README, mais pas d'auto-run silencieux au boot.

Evolution possible plus tard : quand les migrations sont stabilisees et testees sur NAS/staging, on pourra envisager un entrypoint Docker controle, mais pas maintenant.

---

*Derniere mise a jour : 2026-06-27 - Codex mobile/logistique*

---

*Template créé le 2026-06-27 — à compléter par Codex*
