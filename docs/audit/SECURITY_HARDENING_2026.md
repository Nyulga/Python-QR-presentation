# Suivi de durcissement sécurité — 2026

Audit externe reçu le 2026-06-26. Objectif : appliquer **toutes les corrections avant déploiement NAS**.
L'app publique est déjà exposée à Internet → lots 3 et 4 traités en priorité après les P0.

## Ordre d'exécution

| Lot | Priorité | Sujet | Branche | Statut |
|-----|----------|-------|---------|--------|
| 3 | P1 urgent | Rate-limit composite login | `hardening/lot3-login-ratelimit` | ✅ PR en cours |
| 1 | P0 | Isolation secrets par service | `hardening/lot1-secrets` | à faire |
| 2 | P0 | Sauvegardes complètes | `hardening/lot2-backups` | à faire |
| 4 | P1 urgent | QR opaque tokens + Codex APK | `hardening/lot4-qr-opaque` | à faire |
| 7 | P2 | Docker hardening + logout POST + CSRF | `hardening/lot7-docker-csrf` | à faire |
| 6 | P2 | CI sécurité (gitleaks, pip-audit…) | `hardening/lot6-ci-security` | à faire |
| 5 | P1 | Script déploiement + ops docs | `hardening/lot5-deploy-script` | à faire |
| 8 | — | Revue finale + rapport | `hardening/lot8-final` | à faire |

---

## LOT 3 — Rate-limit login composite

**Branche :** `hardening/lot3-login-ratelimit`
**Version cible :** v2.25.0

### Problème identifié (audit §8)

Les routes `/login` (web) et `/api/mobile/login` limitaient uniquement la clé `IP+username`.
Un attaquant depuis une IP fixe pouvait sprayer N comptes différents sans jamais déclencher
la limite (credential stuffing).

### Solution retenue

`LoginRateGuard` (`app/core/login_rate_guard.py`) compose deux `RateLimiter` indépendants :

- **Limite globale IP** (`login_ip_attempts_per_window`, défaut 20 / fenêtre) — bloque le spray
- **Limite IP+user** (`login_attempts_per_window`, défaut 5 / fenêtre) — protège chaque compte

Les deux compteurs avancent sans court-circuit (évite que la limite IP masque la limite user).

### Fichiers modifiés

| Fichier | Changement |
|---------|-----------|
| `app/core/login_rate_guard.py` | Nouveau — `LoginRateGuard` (SRP/OCP) |
| `app/core/config.py` | `login_ip_attempts_per_window: int = 20` |
| `app/api/routes/auth.py` | `RateLimiter` → `LoginRateGuard` |
| `app/web/routes/auth.py` | `RateLimiter` → `LoginRateGuard` |
| `tests/test_login_rate_guard.py` | Tests unitaires guard composite |
| `tests/test_login_ratelimit.py` | Tests d'intégration web + mobile |

### Variables d'environnement ajoutées

```dotenv
# Limite globale par IP sur le login (spray multi-comptes).
# Par défaut 20 tentatives par fenêtre (même fenêtre que LOGIN_WINDOW_SECONDS).
APSYS_LOGIN_IP_ATTEMPTS_PER_WINDOW=20
```

### Limites connues

- Rate-limit en mémoire mono-process : ne pas activer plusieurs workers uvicorn sans Redis.
  L'architecture mono-conteneur actuelle (1 worker) n'est pas affectée.

---

## LOT 1 — Isolation secrets par service *(à planifier)*

**Problème :** `apsys-qr` voit `MYSQL_ROOT_PASSWORD` via `env_file: .env` dans docker-compose.
**Solution prévue :** Découper `.env` → `.env.{app,db,migrate,archive,backup,public,compose}`,
recâbler docker-compose.yml pour que chaque service ne reçoive que ses variables.

---

## LOT 2 — Sauvegardes complètes *(à planifier)*

**Problème :** Le backup ne dumpe que `$MYSQL_DATABASE` (ni archive, ni miroir).
**Solution prévue :** Ajouter dumps archive + miroir, manifest SHA-256, compte dédié,
procédure de restore testée.

---

## LOT 4 — QR opaque tokens *(à planifier, coordination Codex APK)*

**Problème :** Les URLs QR contiennent le numéro de série en clair → énumération triviale.
**Solution prévue :** Tokens opaques (UUID stocké en DB) côté serveur + adaptation APK Android.
**Coordination :** Claude pilote la partie serveur ; Codex reçoit un `CLAUDE_TO_CODEX.md` pour l'APK.
