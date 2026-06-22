# Securite

## Controles en place

- Mode authentifie v1.0 via `APSYS_REQUIRE_AUTHENTICATION`.
- Acces QR public configurable via `APSYS_PUBLIC_QR_ENABLED`.
- Acces SAV public configurable via `APSYS_PUBLIC_SAV_ENABLED`.
- Acces intranet par `APSYS_ALLOWED_NETWORKS`, avec localhost seul par defaut.
- `TrustedHostMiddleware` via `APSYS_ALLOWED_HOSTS`.
- Sessions signees `apsys_session`, `HttpOnly`, `SameSite=Lax`.
- Cookie `Secure` uniquement si `APSYS_SECURE_COOKIES=true` et URL HTTPS.
- HSTS uniquement si `APSYS_ENABLE_HSTS=true`, `APSYS_ENV=production` et HTTPS.
- Rotation logique de session apres login et changement de mot de passe.
- Revocation simple via `users.session_version`.
- CSRF sur les formulaires et endpoints mobiles d'ecriture.
- Argon2id pour les nouveaux mots de passe, compatibilite lecture des anciens hash bcrypt `$2y$`.
- SQLAlchemy avec requetes parametrees.
- Exports Excel `.xls` proteges par `safe_csv_cell`.
- Rate-limit connexion et SAV en memoire, avec nettoyage borne des cles.
- Headers : CSP, `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, `Permissions-Policy`.

## Reseaux autorises

Developpement local :

```env
APSYS_ALLOWED_NETWORKS=127.0.0.1/32,::1/128
```

Intranet :

```env
APSYS_ALLOWED_NETWORKS=127.0.0.1/32,::1/128,192.168.1.0/24
```

Production : configurer uniquement les vrais reseaux autorises. Ne pas utiliser
`0.0.0.0/0` ou `::/0`.

Mode NAS strict :

```env
APSYS_REQUIRE_AUTHENTICATION=true
APSYS_PUBLIC_QR_ENABLED=false
APSYS_PUBLIC_SAV_ENABLED=false
```

Si un reverse proxy est ajoute, ne faire confiance a `X-Forwarded-For` que
depuis un proxy explicitement controle. Le middleware actuel utilise l'IP client
vue par ASGI.

## Rate-limit

Le rate-limit actuel est local au processus Python. Il nettoie les cles
anciennes pour eviter une croissance memoire infinie, mais il reste adapte a un
seul worker :

```powershell
uvicorn app.main:app --workers 1
```

Pour plusieurs workers ou plusieurs serveurs, remplacer le stockage memoire par
Redis en gardant l'interface `RateLimiter`. Ne pas activer plusieurs workers
sur le NAS tant que cette etape n'est pas faite.

## Performance NAS

Le pool MariaDB est configure par `.env` :

```env
APSYS_DB_POOL_SIZE=5
APSYS_DB_MAX_OVERFLOW=5
APSYS_DB_POOL_TIMEOUT_SECONDS=30
APSYS_DB_POOL_RECYCLE_SECONDS=1800
APSYS_DB_CONNECT_TIMEOUT_SECONDS=10
```

Les statistiques principales et les libelles personnalisables utilisent des
requetes reduites ou un cache court. Les textes personnalises ne stockent jamais
de HTML ou JavaScript utilisateur : ils sont affiches comme du texte.

## CSP

Les scripts inline des templates ont ete deplaces vers `/static/js/app.js`.
La CSP n'autorise plus `unsafe-inline` dans `script-src` ni dans `style-src`.
Si une nouvelle interaction front est ajoutee, utiliser des attributs `data-*`
et des listeners JavaScript plutot que `onclick`, `onsubmit` ou `<script>` dans
les templates.

## Secrets

Ne versionner aucun `.env`, keystore Android, fichier de signature, cle privee
ou mot de passe. Le premier admin doit etre cree avec :

```powershell
python scripts/create_admin.py --username admin
```
