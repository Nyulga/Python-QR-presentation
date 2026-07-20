# ---------------------------------------------------------------------------
# Etage commun. L'easter egg (app/static_internal/) y est present : il sert a
# l'image intranet et est retire de l'image publique a l'etage "public".
#
# Image de base EPINGLEE PAR DIGEST (durcissement C3, supply-chain) : un tag
# mobile ("3.12-slim") peut changer de contenu a chaque republication ; le
# digest fige l'image EXACTE. Digest recupere le 2026-07-17 depuis l'API
# publique Docker Hub (https://hub.docker.com/v2/repositories/library/python/
# tags/3.12-slim/, champ "digest" — verifie par 2 requetes independantes) et
# correspondait alors a "python:3.12-slim" (Python 3.12.13, Debian trixie).
# ⚠️ Une erreur de digest fait ECHOUER le build (Docker verifie la somme
# cryptographique au pull) — jamais un pull silencieux d'une mauvaise image.
# Mise a jour : `docker manifest inspect python:3.12-slim` (ou l'API ci-dessus)
# depuis un poste avec acces reseau complet, puis remplacer la valeur ici.
# ---------------------------------------------------------------------------
FROM python:3.12-slim@sha256:57cd7c3a7a273101a6485ba99423ee568157882804b1124b4dd04266317710de AS base

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
# uv (gestionnaire de paquets) : jamais de telechargement de Python au build
# (l'image de base fournit deja le bon interpreteur) ; mode copie plutot que
# hardlink (plus robuste entre les couches Docker que le lien par defaut).
ENV UV_PYTHON_DOWNLOADS=never
ENV UV_LINK_MODE=copy

# Police Liberation Sans (metriquement identique a Arial, libre) pour que les
# planches d'etiquettes L6008 reproduisent la typographie du gabarit de
# reference. Sans ce paquet, le rendu retombe automatiquement sur Helvetica.
RUN apt-get update \
  && apt-get install -y --no-install-recommends fonts-liberation \
  && rm -rf /var/lib/apt/lists/*

# uv epingle a une version EXACTE (durcissement C3 : reproductibilite du build
# lui-meme, pas seulement des dependances applicatives qu'il installe).
RUN pip install --no-cache-dir -U pip && pip install --no-cache-dir "uv==0.5.9"

WORKDIR /app
# alembic.ini + alembic/ + scripts/ sont copiés car ils servent au service de
# migration dédié (`migrate` / `mirror-migrate` du docker-compose), lancé
# EXPLICITEMENT. L'application elle-même n'exécute jamais de migration.
# uv.lock copié AVANT le reste : `uv sync --frozen` échoue (ne met JAMAIS le
# lock à jour tout seul) si `pyproject.toml`/`uv.lock` divergent — la même
# invocation que la CI (durcissement C3, reproductibilité identique dev/CI/prod).
COPY pyproject.toml uv.lock README.md alembic.ini ./
COPY app ./app
COPY database ./database
COPY scripts ./scripts
COPY alembic ./alembic
# Pas de --extra dev : `[project.optional-dependencies].dev` (pytest/ruff/
# bandit/testcontainers) n'est jamais installé dans l'image de production.
RUN uv sync --frozen --no-cache
# Le venv créé par uv sync (``/app/.venv``) devient l'interpréteur par défaut —
# la commande de démarrage (``uvicorn ...``) reste inchangée, PATH résout
# désormais vers le venv synchronisé plutôt que l'installation globale pip.
ENV PATH="/app/.venv/bin:${PATH}"
RUN addgroup --system apsys \
  && adduser --system --ingroup apsys apsys \
  && mkdir -p /app/backups \
  && chown -R apsys:apsys /app

# Port unique de l'application (intranet sur 8000, miroir public sur 8081 via son
# propre compose). Le 8080 historique n'etait mappe nulle part (port fantome).
EXPOSE 8000

# ---------------------------------------------------------------------------
# Image PUBLIQUE : on supprime PHYSIQUEMENT les assets internes de l'easter egg
# avant de figer l'image. Meme en connaissant une ancienne URL, le public
# obtient un 404 (le repertoire n'existe pas et n'est de toute facon pas monte
# par app.public_main). Construire avec: target=public.
# ---------------------------------------------------------------------------
FROM base AS public
RUN rm -rf /app/app/static_internal
USER apsys
# A08 : RateLimiter en memoire (threading.RLock) — ne PAS augmenter --workers sans migrer vers Redis.
# F5 : --proxy-headers fait confiance a X-Forwarded-For UNIQUEMENT depuis les IP de
# FORWARDED_ALLOW_IPS (env, defaut 127.0.0.1) → le rate limiter voit l'IP REELLE du
# visiteur, pas celle du proxy. NE JAMAIS mettre FORWARDED_ALLOW_IPS=* (spoofing).
CMD ["uvicorn", "app.public_main:app", "--host", "0.0.0.0", "--port", "8081", "--workers", "1", "--timeout-keep-alive", "10", "--proxy-headers"]

# ---------------------------------------------------------------------------
# Image INTRANET (cible par defaut : c'est le dernier etage, donc `build: .`
# sans target produit l'intranet, comportement historique inchange).
# ---------------------------------------------------------------------------
FROM base AS intranet
USER apsys
# L'application NE migre PLUS au démarrage : elle suppose une base déjà migrée
# (service `migrate` lancé explicitement, cf. docker-compose.yml). Aucun
# entrypoint de migration ici.
# A08 : RateLimiter en memoire (threading.RLock) — ne PAS augmenter --workers sans migrer vers Redis.
# F5 : --proxy-headers → la liste blanche reseau (PrivateNetworkMiddleware) filtre le
# vrai client et non le proxy, derriere un reverse proxy de confiance
# (FORWARDED_ALLOW_IPS, defaut 127.0.0.1). Jamais FORWARDED_ALLOW_IPS=* .
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--timeout-keep-alive", "10", "--proxy-headers"]
