"""Gestion des assets publics par famille de produits (audit A04).

Extrait de ``MirrorSyncService`` : tout ce qui concerne les éléments publics
attachés à une famille (photo, document technique, vidéo de montage, bouton
contact SAV). Ces données vivent **uniquement** dans la base miroir, table
``mirror_public_family_assets`` — ce module ne touche **jamais** la base
intranet source.

Responsabilité unique :
- décrire les types d'assets autorisés (``PUBLIC_ASSETS``) ;
- valider un fichier uploadé (taille, type déclaré ET *magic bytes* réels) ;
- lire / écrire les assets dans la base miroir.

``MirrorSyncService`` (synchronisation des données) ne dépend plus de cette
logique : seule la construction du moteur miroir (``build_mirror_engine``) est
partagée.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings


def build_mirror_engine(settings: Settings):
    """Construit le moteur SQLAlchemy vers la base miroir.

    Helper partagé entre ``MirrorSyncService`` (écriture des données) et
    ``PublicAssetManager`` (assets publics) : tous deux ciblent la même base
    miroir avec les mêmes paramètres de connexion.
    """
    return create_engine(
        settings.mirror_database_url,
        pool_pre_ping=True,
        future=True,
        connect_args={"connect_timeout": max(3, int(settings.db_connect_timeout_seconds or 10))},
    )


def sniff_asset_content_type(content: bytes) -> str | None:
    """Devine le vrai type MIME d'un fichier d'après ses *magic bytes*.

    Le ``Content-Type`` annoncé par le client HTTP n'est pas fiable : n'importe qui
    peut déclarer ``image/jpeg`` pour un fichier HTML/exécutable. On inspecte donc
    les premiers octets réels du contenu. Couvre les types autorisés pour les assets
    publics (cf. ``PublicAssetManager.PUBLIC_ASSETS`` : images, PDF, vidéos).

    Renvoie le MIME détecté, ou ``None`` si la signature est inconnue.
    """
    if not content:
        return None
    header = bytes(content[:16])
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if header.startswith(b"GIF87a") or header.startswith(b"GIF89a"):
        return "image/gif"
    # WebP : conteneur RIFF avec la marque "WEBP" à l'octet 8.
    if header.startswith(b"RIFF") and header[8:12] == b"WEBP":
        return "image/webp"
    if header.startswith(b"%PDF-"):
        return "application/pdf"
    # MP4 / ISO-BMFF : la boîte "ftyp" se trouve aux octets 4-8.
    if header[4:8] == b"ftyp":
        return "video/mp4"
    # WebM / Matroska : en-tête EBML.
    if header.startswith(b"\x1aE\xdf\xa3"):
        return "video/webm"
    return None


class PublicAssetManager:
    """Lecture / écriture des assets publics d'une famille dans la base miroir."""

    PUBLIC_ASSETS: dict[str, dict[str, Any]] = {
        "photo": {
            "label": "Photo produit",
            "default_title": "Photo produit",
            "kind": "image",
            "allowed_content_types": {"image/jpeg", "image/png", "image/webp", "image/gif"},
            "max_bytes": 5 * 1024 * 1024,
        },
        "technical_document": {
            "label": "Document technique",
            "default_title": "Document technique",
            "kind": "document",
            "allowed_content_types": {"application/pdf"},
            "max_bytes": 20 * 1024 * 1024,
        },
        "assembly_video": {
            "label": "Video de montage",
            "default_title": "Video de montage",
            "kind": "video",
            "allowed_content_types": {"video/mp4", "video/webm"},
            "max_bytes": 80 * 1024 * 1024,
        },
        "sav_contact": {
            "label": "Bouton contact SAV",
            "default_title": "Contacter le SAV",
            "kind": "link",
            "allowed_content_types": set(),
            "max_bytes": 0,
        },
    }
    DEFAULT_SAV_MAIL_SUBJECT = "Demande SAV - {serial}"
    DEFAULT_SAV_MAIL_HEADER = (
        "Bonjour,\n\n"
        "Je souhaite contacter le SAV concernant le produit suivant :"
    )

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    @classmethod
    def default_statuses(cls) -> dict[str, dict[str, Any]]:
        return {
            key: {
                "asset_key": key,
                "label": config["label"],
                "kind": config["kind"],
                "enabled": False,
                "title": config["default_title"],
                "filename": "",
                "content_type": "",
                "external_url": "",
                "mail_subject_template": cls.DEFAULT_SAV_MAIL_SUBJECT if key == "sav_contact" else "",
                "mail_body_header_template": cls.DEFAULT_SAV_MAIL_HEADER if key == "sav_contact" else "",
                "has_file": False,
                "updated_at": "",
                "max_bytes": config["max_bytes"],
            }
            for key, config in cls.PUBLIC_ASSETS.items()
        }

    def statuses(self, product_family_id: int | None = None) -> dict[str, dict[str, Any]]:
        statuses = self.default_statuses()
        if not self.settings.mirror_database_url:
            return statuses
        clean_family_id = max(0, int(product_family_id or 0))
        engine = build_mirror_engine(self.settings)
        try:
            with engine.begin() as target:
                self._ensure_table(target)
                rows = target.execute(
                    text(
                        """
                        SELECT asset_key, enabled, title, filename, content_type,
                               OCTET_LENGTH(content) AS content_size, external_url,
                               mail_subject_template, mail_body_header_template,
                               updated_at
                        FROM mirror_public_family_assets
                        WHERE product_family_id = :product_family_id
                        """
                    ),
                    {"product_family_id": clean_family_id},
                ).mappings().all()
        except SQLAlchemyError:
            rows = []
        finally:
            engine.dispose()
        for row in rows:
            key = str(row.get("asset_key") or "")
            if key not in statuses:
                continue
            statuses[key].update(
                {
                    "enabled": bool(row.get("enabled")),
                    "title": row.get("title") or statuses[key]["title"],
                    "filename": row.get("filename") or "",
                    "content_type": row.get("content_type") or "",
                    "external_url": row.get("external_url") or "",
                    "mail_subject_template": row.get("mail_subject_template")
                    or statuses[key]["mail_subject_template"],
                    "mail_body_header_template": row.get("mail_body_header_template")
                    or statuses[key]["mail_body_header_template"],
                    "has_file": int(row.get("content_size") or 0) > 0,
                    "updated_at": row.get("updated_at") or "",
                }
            )
        return statuses

    def save(
        self,
        asset_updates: dict[str, dict[str, Any]],
        product_family_id: int | None = None,
    ) -> tuple[bool, str]:
        if not self.settings.mirror_database_url:
            return False, "Base miroir non configuree dans les variables .env."
        clean_family_id = max(0, int(product_family_id or 0))
        engine = build_mirror_engine(self.settings)
        try:
            with engine.begin() as target:
                self._ensure_table(target)
                for key, values in asset_updates.items():
                    if key not in self.PUBLIC_ASSETS:
                        continue
                    config = self.PUBLIC_ASSETS[key]
                    title = str(values.get("title") or config["default_title"]).strip()[:120]
                    enabled = 1 if values.get("enabled") else 0
                    external_url = str(values.get("external_url") or "").strip()[:1000]
                    mail_subject_template = str(
                        values.get("mail_subject_template")
                        or self.DEFAULT_SAV_MAIL_SUBJECT
                    ).strip()[:300]
                    mail_body_header_template = str(
                        values.get("mail_body_header_template")
                        or self.DEFAULT_SAV_MAIL_HEADER
                    ).strip()[:1000]
                    file_payload = values.get("file") if isinstance(values.get("file"), dict) else None
                    filename = None
                    content_type = None
                    content = None
                    if file_payload and file_payload.get("content"):
                        ok, message = self._validate_file(key, file_payload)
                        if not ok:
                            return False, message
                        filename = self._safe_filename(str(file_payload.get("filename") or "asset"))
                        content_type = str(file_payload.get("content_type") or "application/octet-stream")[:100]
                        content = file_payload["content"]
                    if key == "sav_contact":
                        external_url = self._clean_sav_mail_url(external_url)
                        if enabled and not external_url:
                            return False, "Adresse email SAV invalide."
                    elif config["kind"] != "link":
                        external_url = ""
                    target.execute(
                        text(
                            """
                            INSERT INTO mirror_public_family_assets (
                              product_family_id, asset_key, enabled, title, filename, content_type, content,
                              external_url, mail_subject_template, mail_body_header_template
                            )
                            VALUES (
                              :product_family_id, :asset_key, :enabled, :title, :filename, :content_type, :content,
                              :external_url, :mail_subject_template, :mail_body_header_template
                            )
                            ON DUPLICATE KEY UPDATE
                              enabled = VALUES(enabled),
                              title = VALUES(title),
                              filename = COALESCE(VALUES(filename), filename),
                              content_type = COALESCE(VALUES(content_type), content_type),
                              content = COALESCE(VALUES(content), content),
                              external_url = VALUES(external_url),
                              mail_subject_template = VALUES(mail_subject_template),
                              mail_body_header_template = VALUES(mail_body_header_template),
                              updated_at = CURRENT_TIMESTAMP
                            """
                        ),
                        {
                            "product_family_id": clean_family_id,
                            "asset_key": key,
                            "enabled": enabled,
                            "title": title,
                            "filename": filename,
                            "content_type": content_type,
                            "content": content,
                            "external_url": external_url,
                            "mail_subject_template": mail_subject_template,
                            "mail_body_header_template": mail_body_header_template,
                        },
                    )
        except SQLAlchemyError as exc:
            return False, f"Enregistrement des elements publics impossible: {exc.__class__.__name__}"
        finally:
            engine.dispose()
        return True, "Elements publics de la fiche enregistres."

    @staticmethod
    def _safe_filename(filename: str) -> str:
        clean = filename.split("/")[-1].split("\\")[-1].strip()
        clean = re.sub(r"[^A-Za-z0-9._-]+", "-", clean)
        return (clean or "asset")[:160]

    def _validate_file(self, key: str, file_payload: dict[str, Any]) -> tuple[bool, str]:
        config = self.PUBLIC_ASSETS[key]
        content = file_payload.get("content") or b""
        content_type = str(file_payload.get("content_type") or "").split(";")[0].strip().lower()
        allowed = config["allowed_content_types"]
        if content_type not in allowed:
            return False, f"Type de fichier refuse pour {config['label']}."
        if len(content) > int(config["max_bytes"]):
            max_mb = max(1, int(config["max_bytes"]) // (1024 * 1024))
            return False, f"Fichier trop volumineux pour {config['label']} ({max_mb} Mo max)."
        # Sécurité (audit A01) : le Content-Type déclaré est falsifiable. On vérifie
        # que les *magic bytes* réels du fichier correspondent bien au type annoncé
        # ET autorisé, pour empêcher d'uploader p.ex. un HTML déguisé en image qui
        # serait ensuite servi côté public.
        if allowed:
            sniffed = sniff_asset_content_type(content)
            if sniffed is None or sniffed not in allowed or sniffed != content_type:
                return False, (
                    f"Contenu du fichier incoherent avec son type pour {config['label']} "
                    "(signature invalide)."
                )
        return True, ""

    @staticmethod
    def _clean_sav_mail_url(raw_url: str) -> str:
        clean = str(raw_url or "").strip()
        if not clean:
            return ""
        if clean.lower().startswith("mailto:"):
            clean = clean[7:].split("?", 1)[0].strip()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", clean):
            return ""
        return f"mailto:{clean}"

    @staticmethod
    def _add_column_if_missing(target, table_name: str, column_name: str, definition: str) -> None:
        exists = int(
            target.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM information_schema.columns
                    WHERE table_schema = DATABASE()
                      AND table_name = :table_name
                      AND column_name = :column_name
                    """
                ),
                {"table_name": table_name, "column_name": column_name},
            ).scalar()
            or 0
        )
        if not exists:
            target.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {definition}"))

    @staticmethod
    def _ensure_table(target) -> None:
        target.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS mirror_public_family_assets (
                  product_family_id INT NOT NULL DEFAULT 0,
                  asset_key VARCHAR(80) NOT NULL,
                  enabled TINYINT(1) NOT NULL DEFAULT 0,
                  title VARCHAR(120) NOT NULL,
                  filename VARCHAR(180) NULL,
                  content_type VARCHAR(100) NULL,
                  content LONGBLOB NULL,
                  external_url TEXT NULL,
                  mail_subject_template TEXT NULL,
                  mail_body_header_template TEXT NULL,
                  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                    ON UPDATE CURRENT_TIMESTAMP,
                  PRIMARY KEY (product_family_id, asset_key),
                  KEY idx_mirror_public_family_assets_family (product_family_id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
        )
        PublicAssetManager._add_column_if_missing(
            target,
            "mirror_public_family_assets",
            "mail_subject_template",
            "mail_subject_template TEXT NULL AFTER external_url",
        )
        PublicAssetManager._add_column_if_missing(
            target,
            "mirror_public_family_assets",
            "mail_body_header_template",
            "mail_body_header_template TEXT NULL AFTER mail_subject_template",
        )
