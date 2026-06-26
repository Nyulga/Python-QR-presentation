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

*(Rempli par Codex au fur et à mesure.)*

---

*Template créé le 2026-06-27 — à compléter par Codex*
