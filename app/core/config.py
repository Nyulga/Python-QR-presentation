"""Configuration centralisee et typée.

Le module lit les variables APSYS_* puis expose un objet Settings immuable.
Les secrets restent hors du code source, ce qui permet de deplacer le site
entre developpement, intranet de test et production interne.
"""

from functools import lru_cache
from typing import Annotated, Any
from urllib.parse import quote_plus

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

CsvList = Annotated[list[str], NoDecode]


def _split_csv(value: Any) -> list[str]:
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [item.strip() for item in str(value).split(",") if item.strip()]


class Settings(BaseSettings):
    """Parametres applicatifs exposes via l'environnement."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="APSYS_",
        case_sensitive=False,
        extra="ignore",
    )

    env: str = "development"
    # SHA du commit deploye (rempli par le CI/CD via APSYS_COMMIT_SHA) : trace
    # dans le journal des bugs pour relier une erreur a une version precise.
    commit_sha: str = ""
    app_name: str = "Innled QR Intranet"
    app_base_url: str = "http://127.0.0.1:8000"
    public_base_url: str | None = None
    timezone: str = "Europe/Paris"
    secret_key: str = Field(min_length=32)

    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_name: str = "apsys_qr"
    db_user: str = "apsys_qr"
    db_pass: str = ""
    db_pool_size: int = 5
    db_max_overflow: int = 5
    db_pool_timeout_seconds: int = 30
    db_pool_recycle_seconds: int = 1800
    db_connect_timeout_seconds: int = 10
    mirror_db_host: str = ""
    mirror_db_port: int = 3306
    mirror_db_name: str = ""
    mirror_db_user: str = ""
    mirror_db_pass: str = ""
    mirror_public_base_url: str = ""
    # A24 : intervalle de la synchronisation miroir automatique (heures). Défaut 24h.
    mirror_sync_interval_hours: float = 24.0
    # Watchdog sauvegardes (incident NAS 2026-07-22 : dumps du service
    # apsys-backup en « Permission denied » silencieux depuis l'activation).
    # L'intranet monte le volume `app-backups` sur /app/backups : si le dump
    # principal le plus récent (main-*.sql.gz) y dépasse cet âge, un événement
    # système catégorie `backup` est journalisé (Journal des bugs). 26 h =
    # cycle quotidien + marge. 0 (ou négatif) = watchdog désactivé.
    backup_watchdog_max_age_hours: float = 26.0
    # Répertoire des dumps vu par l'app. Relatif au répertoire de travail
    # (/app dans le conteneur → /app/backups, mountpoint du volume). Hors
    # conteneur (dev/tests), le répertoire est absent → watchdog silencieux.
    backup_dir: str = "backups"
    # ------------------------------------------------------------------
    # Portail client (mission « espace client ») : base MariaDB DÉDIÉE
    # apsys_qr_portal (comptes, sessions, droits d'accès, audit portail),
    # séparée de la base principale ET du miroir. Convention identique au
    # miroir : variables absentes = portail DÉSACTIVÉ (aucune route /client
    # active, démarrage normal). Le compte SQL diffère par conteneur :
    # apsys_portal_public (app publique, moindre privilège),
    # apsys_portal_admin (intranet), apsys_portal_migrator (service
    # portal-migrate seul). Cf. docs/database/SQL_PRIVILEGES_MODEL.md.
    # ------------------------------------------------------------------
    portal_db_host: str = ""
    portal_db_port: int = 3306
    portal_db_name: str = ""
    portal_db_user: str = ""
    portal_db_pass: str = ""
    # Réglages HTTP du portail client (spec §10.2/§11). Défauts = valeurs de la
    # spec ; surchargables par env pour la recette. Limiteurs EN MÉMOIRE :
    # valides uniquement en mono-worker (déploiement public actuel) — ne pas
    # augmenter les workers sans backend partagé (Redis).
    portal_login_ip_attempts: int = 5
    portal_login_ip_window_seconds: int = 15 * 60
    portal_login_user_attempts: int = 5
    portal_login_user_window_seconds: int = 15 * 60
    # Verrouillage temporaire du COMPTE (posé en base après échecs répétés).
    portal_lockout_seconds: int = 15 * 60
    portal_password_change_attempts: int = 5
    portal_password_change_window_seconds: int = 60 * 60
    portal_search_session_attempts: int = 20
    portal_search_session_window_seconds: int = 10 * 60
    portal_search_ip_attempts: int = 40
    portal_search_ip_window_seconds: int = 10 * 60
    # Affichage de fiche (GET /client/assets/{id}, durcissement C7 point 2) :
    # borne PAR SESSION, généreuse (chaque recherche légitime débouche sur UNE
    # vue, mais navigation arrière/rechargement doivent rester libres) — sert
    # uniquement à borner la croissance du journal d'audit sous martèlement,
    # pas à gêner un usage normal.
    portal_asset_view_session_attempts: int = 60
    portal_asset_view_session_window_seconds: int = 10 * 60
    # Listes catalogue (GET /client/products, GET /client/delivery-notes,
    # Lot 4) : pagination/tri/filtre en GET — refus AVANT tout accès base,
    # même redirection générique que les autres refus de débit (§11).
    portal_catalog_list_session_attempts: int = 60
    portal_catalog_list_session_window_seconds: int = 10 * 60
    portal_catalog_list_ip_attempts: int = 120
    portal_catalog_list_ip_window_seconds: int = 10 * 60
    # Détail d'un bon de livraison (GET /client/delivery-notes/{serial}) : le
    # n° de BL est PUBLIABLE en URL (contrairement à une série produit) mais
    # le droit est REVÉRIFIÉ à chaque affichage, même patron que la fiche.
    portal_delivery_note_detail_session_attempts: int = 60
    portal_delivery_note_detail_session_window_seconds: int = 10 * 60
    portal_delivery_note_detail_ip_attempts: int = 120
    portal_delivery_note_detail_ip_window_seconds: int = 10 * 60
    portal_session_inactivity_seconds: int = 30 * 60
    portal_session_absolute_seconds: int = 8 * 60 * 60
    # ------------------------------------------------------------------
    # Canal d'entrée SAV du portail client (mission SAV/RMA, lot S8).
    # Un client AUTHENTIFIÉ dépose une demande sur un produit de SON
    # entreprise ; l'intranet la relève et la recopie dans ``demandes_sav``.
    # ⛔ Décision PO D9 : le dépôt ne crée JAMAIS de dossier ni de numéro RMA.
    #
    # ``portal_sav_enabled`` est l'interrupteur demandé par le PO (brief §8) :
    # le lot est livré FONCTIONNEL (défaut True) ; poser
    # ``APSYS_PORTAL_SAV_ENABLED=false`` éteint le canal — les routes
    # ``/client/sav`` répondent alors 404, comme si la fonctionnalité n'était
    # pas déployée, sans toucher au reste du portail.
    # ------------------------------------------------------------------
    portal_sav_enabled: bool = True
    # Photos (décision PO P-1) : plusieurs par demande, plafonds ci-dessous.
    # 8 Mo est aligné sur ``rma_attachment_max_bytes`` (une photo de dossier
    # SAV) : ce sont les mêmes images, elles finiront dans la même table.
    portal_sav_max_photos: int = 4
    portal_sav_photo_max_bytes: int = 8 * 1024 * 1024
    # ⚠️ Plafond de corps HTTP DÉDIÉ à ``POST /client/sav`` : le plafond global
    # de l'app publique (``public_max_request_body_bytes``, 1 Mo) est calibré
    # « aucun upload » et couperait 4 photos de 8 Mo en 413. Marge de 10 % pour
    # l'enrobage multipart (frontières, en-têtes, champs texte).
    # Le reverse proxy NAS doit poser un ``client_max_body_size`` au moins égal
    # (cf. docs/PROD_CHECKLIST.md §10.1) — sinon le refus vient de lui, en amont.
    portal_sav_max_request_body_bytes: int = 37 * 1024 * 1024
    # Quota par COMPTE sur 24 h glissantes (compté en base : survit au
    # redémarrage du conteneur), doublé d'un rate-limit en mémoire par session
    # et par IP (même patron que les autres surfaces du portail).
    portal_sav_daily_quota_per_account: int = 5
    portal_sav_session_attempts: int = 5
    portal_sav_session_window_seconds: int = 10 * 60
    portal_sav_ip_attempts: int = 10
    portal_sav_ip_window_seconds: int = 10 * 60
    # Relève intranet : taille du lot traité par passage et période de la boucle
    # de fond. 0 (ou négatif) sur l'intervalle = boucle de fond DÉSACTIVÉE (la
    # relève à l'ouverture de l'écran ``/sav/demandes`` reste active).
    portal_sav_intake_batch_size: int = 50
    portal_sav_intake_interval_minutes: float = 5.0
    # ------------------------------------------------------------------
    # Base LEGACY (mission « import/export », Lot 4B) : base MariaDB DÉDIÉE
    # apsys_qr_legacy hébergeant l'HISTORIQUE des anciens numéros de série
    # (fichiers Excel importés), séparée de la principale, du miroir et du
    # portail. Aucune FK/jointure inter-bases. Convention identique au portail :
    # variables absentes = fonctionnalité Legacy DÉSACTIVÉE (l'intranet démarre
    # normalement, les écrans Legacy affichent un état neutre). Le compte SQL
    # diffère par conteneur : apsys_legacy_app (intranet) et
    # apsys_legacy_migrator (service legacy-migrate seul, DDL).
    # ------------------------------------------------------------------
    legacy_db_host: str = ""
    legacy_db_port: int = 3306
    legacy_db_name: str = ""
    legacy_db_user: str = ""
    legacy_db_pass: str = ""
    # Limites d'import Legacy (fichiers Excel volumineux, multi-feuilles) — cf.
    # ANNEXE_FICHIERS_LEGACY_REELS.md. Dédiées : `csv_max_bytes` est calibré pour
    # de petits CSV, un classeur de 40 feuilles pèse bien plus. Les « lignes
    # fantômes » (plage utilisée Excel gonflée à ~1M) sont bornées par un arrêt
    # après N lignes vides consécutives + un plafond dur par feuille.
    legacy_upload_max_bytes: int = 30 * 1024 * 1024
    legacy_max_rows_per_sheet: int = 200_000
    legacy_empty_row_run: int = 100
    # Durée de vie d'un fichier uploadé en attente de validation (flux 2 temps :
    # analyse -> sélection des feuilles -> validation). Purge best-effort.
    legacy_staging_ttl_minutes: int = 60

    # ------------------------------------------------------------------
    # Module SAV / RMA (mission SAV, lot S2 — validation des pièces jointes).
    # Les pièces jointes d'un dossier SAV (photos, documents) sont stockées EN
    # BASE (LONGBLOB), comme les photos de bon de livraison : ces plafonds
    # bornent la taille des dumps de sauvegarde et le poids d'un dossier. Le cas
    # d'usage ``add_attachment`` refuse tout dépassement AVANT stockage.
    # Surchargeables via ``.env`` (``APSYS_RMA_ATTACHMENT_MAX_BYTES``, etc.).
    # ------------------------------------------------------------------
    # Plafond d'une PHOTO (8 Mo) : aligné sur ``DeliveryNoteRepository.
    # MAX_PHOTO_BYTES`` — une photo de smartphone tient largement dessous.
    rma_attachment_max_bytes: int = 8 * 1024 * 1024
    # Plafond d'un DOCUMENT PDF (20 Mo), distinct des photos : aligné sur
    # ``QualityControlRuleRepository.MAX_PROCEDURE_PDF_BYTES`` (un rapport SAV
    # scanné pèse plus qu'une photo).
    rma_document_max_bytes: int = 20 * 1024 * 1024
    # Quota de pièces jointes par dossier (30) : aligné sur ``MAX_PHOTOS_PER_NOTE``
    # ; borne la croissance de la base et un éventuel abus d'upload.
    rma_max_attachments_per_case: int = 30

    allowed_hosts: CsvList = Field(default_factory=lambda: ["localhost", "127.0.0.1"])
    allowed_networks: CsvList = Field(
        default_factory=lambda: [
            "127.0.0.1/32",
            "::1/128",
        ]
    )
    cors_origins: CsvList = Field(default_factory=list)
    secure_cookies: bool = False
    enable_hsts: bool = False
    csv_max_bytes: int = 1_048_576
    # Durcissement C2 — plafonds de corps HTTP (middleware ``BodyLimitMiddleware``).
    # `max_request_body_bytes` : plafond GLOBAL de l'app intranet. Doit dépasser le
    # plus gros upload légitime (vidéo de montage d'asset public = 80 Mo, cf.
    # `PublicAssetManager.PUBLIC_ASSETS`) — 100 Mo laisse la marge du multipart.
    # `public_max_request_body_bytes` : app publique (aucun upload : QR, formulaire
    # SAV, portail) → plafond bas. `login_max_body_bytes` : borne dédiée basse pour
    # `/api/mobile/login` (accessible AVANT authentification, corps JSON minuscule).
    # Le reverse proxy NAS doit poser un `client_max_body_size` cohérent (cf.
    # docs/PROD_CHECKLIST.md §10.1).
    max_request_body_bytes: int = 100 * 1024 * 1024
    public_max_request_body_bytes: int = 1 * 1024 * 1024
    login_max_body_bytes: int = 64 * 1024
    # Durcissement C4 — contrat API mobile 1.2.
    # `mobile_products_page_size` : taille de page de la pagination curseur de
    # `/api/mobile/products` (décision figée Codex = 50, bornée serveur).
    # `idempotency_retention_days` : durée de vie d'une clé d'idempotence
    # (décision figée = 7 jours ; au-delà → 409 `idempotency_key_expired`, jamais
    # de ré-exécution silencieuse — une commande plus vieille passe en
    # réconciliation manuelle). Cf. docs/api/MOBILE_API_1_2.md.
    mobile_products_page_size: int = 50
    idempotency_retention_days: int = 7
    session_max_age_seconds: int = 8 * 60 * 60
    login_attempts_per_window: int = 5
    login_window_seconds: int = 5 * 60
    # Limite globale par IP (bloque le spray multi-comptes depuis une même source).
    login_ip_attempts_per_window: int = 20
    sav_attempts_per_window: int = 5
    sav_window_seconds: int = 10 * 60
    public_api_attempts_per_window: int = 120
    public_api_window_seconds: int = 60
    # ------------------------------------------------------------------
    # Recherche publique par n° de série SEUL (refonte accès public v1.31.0).
    # Un client sans compte ni QR consulte sa fiche en tapant sa série : celle-ci
    # est résolue au miroir en jeton opaque, la page publique normale (``/p/``)
    # est servie par redirection. L'existence d'une fiche PUBLIÉE est, par
    # décision PO, une information publique — l'énumération du catalogue publié
    # est un risque accepté, borné par le rate-limit sévère dédié ci-dessous
    # (~10 tentatives/min/IP, distinct du plafond de lecture QR ``public_api_*``).
    # Débranchable sans refactor via le flag ci-dessous (exigence PO). Le
    # code de vérification (ancien lot R1/R2) et son ``pepper`` sont SUPPRIMÉS.
    # ------------------------------------------------------------------
    public_serial_lookup_enabled: bool = True
    public_serial_lookup_attempts_per_window: int = 10
    public_serial_lookup_window_seconds: int = 60
    # Sécurité par défaut (audit prod) : si le .env omet ces variables, l'application
    # DOIT rester fermée. Login obligatoire et surfaces publiques désactivées tant
    # qu'on ne les active pas explicitement (vitrine publique voulue). Les anciens
    # défauts ouverts exposaient serial/produit/statut à un appelant anonyme dès que
    # le .env était incomplet — cf. note APSYS_REQUIRE_AUTHENTICATION dans .env.example.
    require_authentication: bool = True
    public_qr_enabled: bool = False
    public_sav_enabled: bool = False

    # ------------------------------------------------------------------
    # Hub d'intégrations externes (TopBox, Avery, transporteurs, ERP/CRM…)
    # SOCLE DORMANT : aucun connecteur réel dans cette release. Tout est
    # désactivé par défaut ; tant que integrations_enabled=False, aucun
    # appel DNS/HTTP, aucun secret, aucun worker et aucun webhook n'est
    # requis ni déclenché. Les modes restent des chaînes brutes ici (le
    # cœur technique ne dépend pas du module app.integrations) ; ils sont
    # validés contre IntegrationMode par app/integrations/bootstrap.py au
    # point d'usage. Voir docs/integrations/architecture.md.
    # ------------------------------------------------------------------
    integrations_enabled: bool = False
    integration_worker_enabled: bool = False
    integration_gateway_enabled: bool = False
    topbox_enabled: bool = False
    topbox_mode: str = "disabled"
    avery_enabled: bool = False
    avery_mode: str = "disabled"

    # Journalisation / capture des bugs (voir app/core/logging.py).
    log_level: str = "INFO"
    log_dir: str = "/app/logs"
    log_to_file: bool = True
    log_request_access: bool = True
    log_sql: bool = False  # echo SQL : tres verbeux et peut tracer des valeurs => opt-in
    log_retention_max_rows: int = 5000
    # Retention par anciennete du journal des bugs (Lot 2). Les bugs groupes sont
    # gardes plus longtemps que les occurrences detaillees. 0 = desactive.
    error_log_retention_days: int = 90
    error_occurrence_retention_days: int = 30
    # Retention des evenements de securite (Lot 5) : conserves plus longtemps
    # que les bugs (audit) puisqu'ils tracent des tentatives potentiellement
    # malveillantes plutot que des defauts applicatifs.
    security_event_retention_days: int = 180

    @field_validator("allowed_hosts", "allowed_networks", "cors_origins", mode="before")
    @classmethod
    def parse_csv_list(cls, value: Any) -> list[str]:
        return _split_csv(value)

    @property
    def database_url(self) -> str:
        user = quote_plus(self.db_user)
        password = quote_plus(self.db_pass)
        host = self.db_host
        database = quote_plus(self.db_name)
        return f"mysql+pymysql://{user}:{password}@{host}:{self.db_port}/{database}?charset=utf8mb4"

    @property
    def mirror_database_url(self) -> str:
        if not (self.mirror_db_host and self.mirror_db_name and self.mirror_db_user):
            return ""
        user = quote_plus(self.mirror_db_user)
        password = quote_plus(self.mirror_db_pass)
        database = quote_plus(self.mirror_db_name)
        return (
            f"mysql+pymysql://{user}:{password}@{self.mirror_db_host}:"
            f"{self.mirror_db_port}/{database}?charset=utf8mb4"
        )

    @property
    def portal_database_url(self) -> str:
        """URL SQLAlchemy de la base portail client ; vide = portail désactivé."""
        if not (self.portal_db_host and self.portal_db_name and self.portal_db_user):
            return ""
        user = quote_plus(self.portal_db_user)
        password = quote_plus(self.portal_db_pass)
        database = quote_plus(self.portal_db_name)
        return (
            f"mysql+pymysql://{user}:{password}@{self.portal_db_host}:"
            f"{self.portal_db_port}/{database}?charset=utf8mb4"
        )

    @property
    def legacy_database_url(self) -> str:
        """URL SQLAlchemy de la base Legacy ; vide = fonctionnalité Legacy désactivée."""
        if not (self.legacy_db_host and self.legacy_db_name and self.legacy_db_user):
            return ""
        user = quote_plus(self.legacy_db_user)
        password = quote_plus(self.legacy_db_pass)
        database = quote_plus(self.legacy_db_name)
        return (
            f"mysql+pymysql://{user}:{password}@{self.legacy_db_host}:"
            f"{self.legacy_db_port}/{database}?charset=utf8mb4"
        )

    @property
    def mirror_database_is_external(self) -> bool:
        host = self.mirror_db_host.strip().lower()
        return bool(host and host not in {"db", "localhost", "127.0.0.1", "::1"})

    @property
    def mirror_base_url(self) -> str:
        return self.mirror_public_base_url.strip().rstrip("/")

    @property
    def is_production(self) -> bool:
        return self.env.lower() == "production"

    @property
    def app_is_https(self) -> bool:
        """HTTPS de la surface INTRANET (``APSYS_APP_BASE_URL``) — indépendant du public."""
        return self.app_base_url.lower().startswith("https://")

    @property
    def public_is_https(self) -> bool:
        """HTTPS de la surface PUBLIQUE (``APSYS_PUBLIC_BASE_URL``) ; ``False`` si absente."""
        public_url = self.public_base_url
        return public_url is not None and public_url.lower().startswith("https://")

    @property
    def base_url(self) -> str:
        """URL de base pour la GÉNÉRATION DE LIENS PUBLICS (QR/jetons), pas pour un
        contrôle de sécurité — usages légitimes recensés (audit durcissement
        P1-1) : ``serial.py`` (API + web), ``mirror_sync.py`` (qr_url miroir),
        ``settings.py`` (aperçu Sync SQL). Ne PAS l'utiliser pour un choix
        cookie/HSTS/validateur : préférer ``app_is_https``/``public_is_https``.
        """
        return self.public_base_url or self.app_base_url

    @property
    def is_https(self) -> bool:
        """Déprécié pour les décisions de sécurité (ambigu intranet/public) — ne
        subsiste que pour cohérence avec ``base_url`` ci-dessus. Utiliser
        ``app_is_https``/``public_is_https`` pour cookies/HSTS/validation."""
        return self.base_url.lower().startswith("https://")


@lru_cache
def get_settings() -> Settings:
    """Retourne la configuration chargee une seule fois par processus."""

    return Settings()
