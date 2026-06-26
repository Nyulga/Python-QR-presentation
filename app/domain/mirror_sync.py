"""Synchronisation controlee vers une base SQL miroir.

La base miroir sert a exposer uniquement des donnees choisies par un
superadmin. Les tables cibles sont prefixees `mirror_` et ne contiennent ni
mots de passe, ni sessions, ni logs internes complets.
"""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import quote

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import normalize_serial
from app.domain.repositories import AppSettingRepository


def sniff_asset_content_type(content: bytes) -> str | None:
    """Devine le vrai type MIME d'un fichier d'après ses *magic bytes*.

    Le ``Content-Type`` annoncé par le client HTTP n'est pas fiable : n'importe qui
    peut déclarer ``image/jpeg`` pour un fichier HTML/exécutable. On inspecte donc
    les premiers octets réels du contenu. Couvre les types autorisés pour les assets
    publics (cf. ``MirrorSyncService.PUBLIC_ASSETS`` : images, PDF, vidéos).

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


class MirrorSyncService:
    """Copie par lots avec liste blanche stricte de jeux de donnees."""

    PUBLIC_FIELDS: dict[str, dict[str, Any]] = {
        "serial": {
            "label": "Numero de serie",
            "source": "Serial_Number.serial",
            "sample": "AA0001",
            "required": True,
        },
        "product_family": {
            "label": "Produit",
            "source": "product_families.name",
            "sample": "Muza",
        },
        "sous_ensemble": {
            "label": "Sous-ensemble",
            "source": "sous_ensemble_produit.nom",
            "sample": "Caisson Muza",
        },
        "statut": {
            "label": "Statut",
            "source": "Serial_Number.statut",
            "sample": "Stock",
        },
        "client": {
            "label": "Client",
            "source": "Serial_Number.client",
            "sample": "Client exemple",
        },
        "date_fab": {
            "label": "Date fabrication",
            "source": "Serial_Number.date_fab",
            "sample": "2026-06-05",
        },
        "commentaire": {
            "label": "Commentaire interne",
            "source": "Serial_Number.commentaire",
            "sample": "Commentaire masque par defaut",
            "sensitive": True,
        },
        "created_at": {
            "label": "Cree le",
            "source": "Serial_Number.created_at",
            "sample": "2026-06-05 08:30",
        },
        "updated_at": {
            "label": "Mis a jour le",
            "source": "Serial_Number.updated_at",
            "sample": "2026-06-05 09:15",
        },
        "quality_resultat": {
            "label": "Resultat controle qualite",
            "source": "controles_qualite.resultat",
            "sample": "Controle OK",
        },
        "quality_progress": {
            "label": "Avancement controle qualite",
            "source": "controles_qualite.completed_steps / total_steps",
            "sample": "3 / 3 etapes",
        },
        "quality_updated_at": {
            "label": "Date controle qualite",
            "source": "controles_qualite.updated_at",
            "sample": "2026-06-05 09:20",
        },
    }
    PUBLIC_BUNDLE_FIELDS: dict[str, dict[str, Any]] = {
        "product_serial": {
            "label": "Numero de serie",
            "source": "bundle_items.product_serial",
            "required": True,
        },
        "product_family": {
            "label": "Produit",
            "source": "product_families.name",
        },
        "sous_ensemble": {
            "label": "Sous-ensemble",
            "source": "sous_ensemble_produit.nom / Serial_Number.produit",
        },
        "ordre_fabrication": {
            "label": "Ordre de fabrication",
            "source": "Serial_Number.ordre_fabrication",
        },
        "statut": {
            "label": "Statut",
            "source": "Serial_Number.statut",
        },
        "emplacement": {
            "label": "Emplacement",
            "source": "Serial_Number.emplacement",
        },
        "client": {
            "label": "Client",
            "source": "Serial_Number.client",
        },
        "date_fab": {
            "label": "Date fabrication",
            "source": "Serial_Number.date_fab",
        },
        "quality_resultat": {
            "label": "Resultat QC",
            "source": "controles_qualite.resultat",
        },
        "quality_progress": {
            "label": "Avancement QC",
            "source": "controles_qualite.completed_steps / total_steps",
        },
        "quality_updated_at": {
            "label": "Date QC",
            "source": "controles_qualite.updated_at",
        },
        "commentaire": {
            "label": "Commentaire interne",
            "source": "Serial_Number.commentaire",
            "sensitive": True,
        },
    }

    LEGACY_MIRROR_TABLES = (
        "mirror_product_custom_field_values",
        "mirror_product_custom_fields",
        "mirror_quality_summary",
        "mirror_serial_numbers",
        "mirror_sous_ensemble_produit",
        "mirror_product_families",
    )

    DATASETS: dict[str, dict[str, str]] = {
        "public_product_sheet": {
            "label": "Fiche publique produit",
            "description": "Copie uniquement les champs publics selectionnes.",
        },
    }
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

    def __init__(self, source_db: Session, settings: Settings) -> None:
        self.source_db = source_db
        self.settings = settings

    @classmethod
    def clean_datasets(cls, datasets: list[str]) -> list[str]:
        clean: list[str] = []
        for value in datasets:
            dataset = str(value or "").strip()
            if dataset in cls.DATASETS and dataset not in clean:
                clean.append(dataset)
        return clean

    @classmethod
    def clean_public_fields(cls, fields: list[str]) -> list[str]:
        clean: list[str] = []
        for value in fields:
            field = str(value or "").strip()
            if field in cls.PUBLIC_FIELDS and field not in clean:
                clean.append(field)
        if "serial" not in clean:
            clean.insert(0, "serial")
        return clean

    @classmethod
    def clean_public_bundle_fields(cls, fields: list[str]) -> list[str]:
        clean: list[str] = []
        for value in fields:
            field = str(value or "").strip()
            if field in cls.PUBLIC_BUNDLE_FIELDS and field not in clean:
                clean.append(field)
        if "product_serial" not in clean:
            clean.insert(0, "product_serial")
        return clean

    def clean_custom_field_ids(self, custom_field_ids: list[int]) -> list[int]:
        allowed = {
            int(row["id"])
            for row in self._rows(
                """
                SELECT id
                FROM product_custom_fields
                WHERE is_active = 1
                """
            )
        }
        clean: list[int] = []
        for value in custom_field_ids:
            try:
                field_id = int(value)
            except (TypeError, ValueError):
                field_id = 0
            if field_id in allowed and field_id not in clean:
                clean.append(field_id)
        return clean

    def run_configured(self) -> dict[str, Any]:
        config = AppSettingRepository(self.source_db).mirror_sync_settings()
        if not config.get("enabled"):
            return {"status": "skipped", "message": "Synchronisation miroir desactivee.", "counts": {}}
        return self.run(["public_product_sheet"])

    def run(self, datasets: list[str]) -> dict[str, Any]:
        selected = self.clean_datasets(datasets)
        if not selected:
            return {"status": "error", "message": "Aucun jeu de donnees autorise selectionne.", "counts": {}}
        if not self.settings.mirror_database_url:
            return {
                "status": "error",
                "message": "Base miroir non configuree dans les variables .env.",
                "counts": {},
            }

        engine = self._target_engine()
        counts: dict[str, int] = {}
        try:
            with engine.begin() as target:
                self._clear_legacy_tables(target)
                if "public_product_sheet" in selected:
                    counts["mirror_public_product_sheets"] = self._sync_public_product_sheets(target)
                    counts["mirror_public_bundles"] = self._sync_public_bundles(target)
        except SQLAlchemyError as exc:
            return {
                "status": "error",
                "message": f"Synchronisation impossible: {exc.__class__.__name__}",
                "counts": counts,
            }
        finally:
            engine.dispose()

        return {
            "status": "ok",
            "message": "Synchronisation miroir terminee.",
            "counts": counts,
        }

    def _target_engine(self):
        return create_engine(
            self.settings.mirror_database_url,
            pool_pre_ping=True,
            future=True,
            connect_args={"connect_timeout": max(3, int(self.settings.db_connect_timeout_seconds or 10))},
        )

    def _rows(self, sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        return [dict(row) for row in self.source_db.execute(text(sql), params or {}).mappings().all()]

    @staticmethod
    def _serial_key(serial: Any) -> str:
        return normalize_serial(serial)

    def _bundle_product_rows(self, serials: list[str]) -> dict[str, dict[str, Any]]:
        serial_keys = list(dict.fromkeys(self._serial_key(serial) for serial in serials if serial))
        if not serial_keys:
            return {}

        products = {
            self._serial_key(row.get("serial")): row
            for row in self._lookup_bundle_products(serial_keys, include_deleted=False)
        }
        missing_keys = [serial for serial in serial_keys if serial not in products]
        if missing_keys:
            products.update(
                {
                    self._serial_key(row.get("serial")): row
                    for row in self._lookup_bundle_products(missing_keys, include_deleted=True)
                }
            )
        return products

    def _lookup_bundle_products(
        self, serial_keys: list[str], *, include_deleted: bool
    ) -> list[dict[str, Any]]:
        if not serial_keys:
            return []
        params = {f"serial_{index}": serial for index, serial in enumerate(serial_keys)}
        placeholders = ", ".join(f":serial_{index}" for index in range(len(serial_keys)))
        deleted_filter = "" if include_deleted else "AND p.deleted_at IS NULL"
        return self._rows(
            f"""
            SELECT
              p.serial,
              p.product_family_id,
              f.name AS product_family,
              p.produit AS product_name,
              COALESCE(c.nom, p.produit) AS sous_ensemble,
              p.statut,
              p.emplacement,
              p.client,
              p.date_fab,
              p.ordre_fabrication,
              p.commentaire,
              q.resultat AS quality_resultat,
              q.completed_steps,
              q.total_steps,
              q.updated_at AS quality_updated_at
            FROM Serial_Number p
            LEFT JOIN product_families f ON f.id = p.product_family_id
            LEFT JOIN sous_ensemble_produit c ON c.id = p.sous_ensemble_id
            LEFT JOIN controles_qualite q
              ON UPPER(TRIM(q.serial)) = UPPER(TRIM(p.serial))
            WHERE UPPER(TRIM(p.serial)) IN ({placeholders})
              {deleted_filter}
            ORDER BY p.id
            """,
            params,
        )

    @staticmethod
    def _replace_rows(target, table_name: str, columns: list[str], rows: list[dict[str, Any]]) -> int:
        target.execute(text(f"DELETE FROM {table_name}"))
        if not rows:
            return 0
        names = ", ".join(columns)
        values = ", ".join(f":{column}" for column in columns)
        target.execute(text(f"INSERT INTO {table_name} ({names}) VALUES ({values})"), rows)
        return len(rows)

    @staticmethod
    def _build_serial_url(
        serial: str,
        base_url: str,
        template: str,
        *,
        mirror_base_url: str = "",
    ) -> str:
        clean_serial = normalize_serial(serial)
        clean_base_url = str(base_url or "").rstrip("/")
        clean_mirror_base_url = str(mirror_base_url or "").rstrip("/")
        clean_template = (template or "{mirror_base_url}/product?sn={serial_url}").strip()
        values = {
            "base_url": clean_base_url,
            "mirror_base_url": clean_mirror_base_url,
            "serial": clean_serial,
            "serial_url": quote(clean_serial),
        }
        try:
            return clean_template.format_map(values)
        except (KeyError, ValueError):
            return "{mirror_base_url}/product?sn={serial_url}".format_map(values)

    def _clear_legacy_tables(self, target) -> None:
        for table_name in self.LEGACY_MIRROR_TABLES:
            exists = target.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM information_schema.tables
                    WHERE table_schema = DATABASE()
                      AND table_name = :table_name
                    """
                ),
                {"table_name": table_name},
            ).scalar()
            if int(exists or 0):
                target.execute(text(f"DELETE FROM {table_name}"))

    def _sync_public_bundles(self, target) -> int:
        app_settings = AppSettingRepository(self.source_db)
        public_settings = app_settings.public_product_sheet_settings()
        bundle_fields = self.clean_public_bundle_fields(public_settings.get("bundle_fields", []))
        show_order_number = bool(public_settings.get("bundle_show_order_number", True))
        visible_fields = [
            {
                "key": field,
                "label": self.PUBLIC_BUNDLE_FIELDS[field]["label"],
                "source": self.PUBLIC_BUNDLE_FIELDS[field]["source"],
                "sensitive": bool(self.PUBLIC_BUNDLE_FIELDS[field].get("sensitive")),
            }
            for field in bundle_fields
        ]
        target.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS mirror_public_bundles (
                  id INT NOT NULL PRIMARY KEY,
                  serial VARCHAR(100) NOT NULL,
                  label VARCHAR(150) NULL,
                  payload_json LONGTEXT NULL,
                  synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                  UNIQUE KEY uq_mirror_public_bundles_serial (serial)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
        )
        bundles = self._rows("SELECT id, serial, label FROM bundles ORDER BY id")
        rows: list[dict[str, Any]] = []
        for bundle in bundles:
            bundle_items = self._rows(
                """
                SELECT product_serial
                FROM bundle_items
                WHERE bundle_id = :bundle_id
                ORDER BY id
                """,
                {"bundle_id": int(bundle["id"])},
            )
            product_serials = [str(item.get("product_serial") or "").strip() for item in bundle_items]
            products_by_serial = self._bundle_product_rows(product_serials)
            items = []
            for bundle_item in bundle_items:
                product_serial = str(bundle_item.get("product_serial") or "").strip()
                product_values = products_by_serial.get(self._serial_key(product_serial), {})
                items.append({"product_serial": product_serial, **product_values})
            family_ids = sorted(
                {int(item["product_family_id"]) for item in items if item.get("product_family_id")}
            )
            public_items: list[dict[str, Any]] = []
            for item in items:
                quality_progress = ""
                if item.get("completed_steps") is not None and item.get("total_steps") is not None:
                    quality_progress = (
                        f"{int(item.get('completed_steps') or 0)} / "
                        f"{int(item.get('total_steps') or 0)} etapes"
                    )
                item_values = {
                    "product_serial": item.get("product_serial") or "",
                    "product_family": item.get("product_family") or item.get("product_name") or "",
                    "sous_ensemble": item.get("sous_ensemble") or item.get("product_name") or "",
                    "ordre_fabrication": item.get("ordre_fabrication") or "",
                    "statut": item.get("statut") or "",
                    "emplacement": item.get("emplacement") or "",
                    "client": item.get("client") or "",
                    "date_fab": str(item.get("date_fab") or ""),
                    "quality_resultat": item.get("quality_resultat") or "",
                    "quality_progress": quality_progress,
                    "quality_updated_at": str(item.get("quality_updated_at") or ""),
                    "commentaire": item.get("commentaire") or "",
                }
                public_items.append({
                    key: str(item_values.get(key) or "")
                    for key in bundle_fields
                })

            payload = {
                "serial": bundle["serial"],
                "label": (bundle.get("label") or "") if show_order_number else "",
                "family_ids": family_ids,
                "visible_fields": visible_fields,
                "items": public_items,
            }
            rows.append(
                {
                    "id": int(bundle["id"]),
                    "serial": bundle["serial"],
                    "label": (bundle.get("label") or None) if show_order_number else None,
                    "payload_json": json.dumps(payload, ensure_ascii=False),
                }
            )
        return self._replace_rows(
            target, "mirror_public_bundles", ["id", "serial", "label", "payload_json"], rows
        )

    def _sync_public_product_sheets(self, target) -> int:
        target.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS mirror_public_product_sheets (
                  id INT NOT NULL PRIMARY KEY,
                  serial VARCHAR(100) NOT NULL,
                  product_family_id INT NULL,
                  qr_url TEXT NULL,
                  product_family VARCHAR(120) NULL,
                  sous_ensemble VARCHAR(150) NULL,
                  statut VARCHAR(100) NULL,
                  client VARCHAR(150) NULL,
                  date_fab VARCHAR(50) NULL,
                  commentaire TEXT NULL,
                  created_at DATETIME NULL,
                  updated_at DATETIME NULL,
                  quality_resultat VARCHAR(20) NULL,
                  quality_progress VARCHAR(50) NULL,
                  quality_updated_at DATETIME NULL,
                  custom_values_json LONGTEXT NULL,
                  payload_json LONGTEXT NULL,
                  visible_fields_json LONGTEXT NOT NULL,
                  synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                  UNIQUE KEY uq_mirror_public_product_sheets_serial (serial),
                  KEY idx_mirror_public_product_sheets_statut (statut)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
        )
        self._ensure_public_product_sheet_columns(target)
        app_settings = AppSettingRepository(self.source_db)
        public_settings = app_settings.public_product_sheet_settings()
        selected_fields = self.clean_public_fields(public_settings.get("fields", []))
        selected_custom_ids = self.clean_custom_field_ids(public_settings.get("custom_field_ids", []))
        visible_field_descriptors = self._visible_field_descriptors(selected_fields, selected_custom_ids)
        visible_fields_json = json.dumps(visible_field_descriptors, ensure_ascii=False)
        qr_template = app_settings.qr_url_template()
        rows = self._rows(
            """
            SELECT
              p.id,
              p.serial,
              p.product_family_id,
              f.name AS product_family,
              COALESCE(c.nom, p.produit) AS sous_ensemble,
              p.statut,
              p.client,
              p.date_fab,
              p.commentaire,
              p.created_at,
              p.updated_at,
              q.resultat AS quality_resultat,
              q.completed_steps,
              q.total_steps,
              q.updated_at AS quality_updated_at
            FROM Serial_Number p
            LEFT JOIN product_families f ON f.id = p.product_family_id
            LEFT JOIN sous_ensemble_produit c ON c.id = p.sous_ensemble_id
            LEFT JOIN controles_qualite q ON q.serial = p.serial
            WHERE p.deleted_at IS NULL
            ORDER BY p.id
            """
        )
        # CMS site public : exclure les numeros masques de la publication.
        hidden_serials = {
            normalize_serial(value).upper()
            for value in app_settings.cms_public_hidden_serials()
        }
        if hidden_serials:
            rows = [
                row for row in rows
                if normalize_serial(row.get("serial")).upper() not in hidden_serials
            ]
        custom_values = self._custom_values_for_public_sheet(selected_custom_ids)
        mirror_rows: list[dict[str, Any]] = []
        for row in rows:
            quality_progress = ""
            if row.get("total_steps"):
                quality_progress = f"{int(row.get('completed_steps') or 0)} / {int(row.get('total_steps') or 0)} etapes"
            payload: list[dict[str, Any]] = []
            clean_row: dict[str, Any] = {
                "id": row["id"],
                "serial": row["serial"],
                "product_family_id": row.get("product_family_id"),
                "qr_url": self._build_serial_url(
                    str(row.get("serial") or ""),
                    self.settings.base_url,
                    qr_template,
                    mirror_base_url=app_settings.public_base_url(self.settings.mirror_base_url),
                ),
                "product_family": None,
                "sous_ensemble": None,
                "statut": None,
                "client": None,
                "date_fab": None,
                "commentaire": None,
                "created_at": None,
                "updated_at": None,
                "quality_resultat": None,
                "quality_progress": None,
                "quality_updated_at": None,
            }
            value_by_field = {
                "serial": row.get("serial"),
                "product_family": row.get("product_family"),
                "sous_ensemble": row.get("sous_ensemble"),
                "statut": row.get("statut"),
                "client": row.get("client"),
                "date_fab": row.get("date_fab"),
                "commentaire": row.get("commentaire"),
                "created_at": row.get("created_at"),
                "updated_at": row.get("updated_at"),
                "quality_resultat": row.get("quality_resultat"),
                "quality_progress": quality_progress,
                "quality_updated_at": row.get("quality_updated_at"),
            }
            for field in selected_fields:
                if field in clean_row:
                    clean_row[field] = value_by_field.get(field)
                payload.append(
                    {
                        "key": field,
                        "label": self.PUBLIC_FIELDS[field]["label"],
                        "value": self._public_value(value_by_field.get(field)),
                        "source": self.PUBLIC_FIELDS[field]["source"],
                    }
                )
            custom_payload = custom_values.get(int(row["id"]), [])
            payload.extend(custom_payload)
            clean_row["custom_values_json"] = json.dumps(custom_payload, ensure_ascii=False)
            clean_row["payload_json"] = json.dumps(payload, ensure_ascii=False)
            clean_row["visible_fields_json"] = visible_fields_json
            mirror_rows.append(clean_row)

        return self._replace_rows(
            target,
            "mirror_public_product_sheets",
            [
                "id",
                "serial",
                "product_family_id",
                "qr_url",
                "product_family",
                "sous_ensemble",
                "statut",
                "client",
                "date_fab",
                "commentaire",
                "created_at",
                "updated_at",
                "quality_resultat",
                "quality_progress",
                "quality_updated_at",
                "custom_values_json",
                "payload_json",
                "visible_fields_json",
            ],
            mirror_rows,
        )

    @staticmethod
    def _ensure_public_product_sheet_columns(target) -> None:
        """Ajoute les colonnes miroir apparues apres la creation initiale."""

        product_family_id_exists = int(
            target.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM information_schema.columns
                    WHERE table_schema = DATABASE()
                      AND table_name = 'mirror_public_product_sheets'
                      AND column_name = 'product_family_id'
                    """
                )
            ).scalar()
            or 0
        )
        if not product_family_id_exists:
            target.execute(
                text(
                    """
                    ALTER TABLE mirror_public_product_sheets
                    ADD COLUMN product_family_id INT NULL AFTER serial
                    """
                )
            )

    @classmethod
    def default_public_asset_statuses(cls) -> dict[str, dict[str, Any]]:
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

    def public_asset_statuses(self, product_family_id: int | None = None) -> dict[str, dict[str, Any]]:
        statuses = self.default_public_asset_statuses()
        if not self.settings.mirror_database_url:
            return statuses
        clean_family_id = max(0, int(product_family_id or 0))
        engine = self._target_engine()
        try:
            with engine.begin() as target:
                self._ensure_public_assets_table(target)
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

    def save_public_assets(
        self,
        asset_updates: dict[str, dict[str, Any]],
        product_family_id: int | None = None,
    ) -> tuple[bool, str]:
        if not self.settings.mirror_database_url:
            return False, "Base miroir non configuree dans les variables .env."
        clean_family_id = max(0, int(product_family_id or 0))
        engine = self._target_engine()
        try:
            with engine.begin() as target:
                self._ensure_public_assets_table(target)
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
                        ok, message = self._validate_public_asset_file(key, file_payload)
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

    def _validate_public_asset_file(self, key: str, file_payload: dict[str, Any]) -> tuple[bool, str]:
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
    def _ensure_public_assets_table(target) -> None:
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
        MirrorSyncService._add_column_if_missing(
            target,
            "mirror_public_family_assets",
            "mail_subject_template",
            "mail_subject_template TEXT NULL AFTER external_url",
        )
        MirrorSyncService._add_column_if_missing(
            target,
            "mirror_public_family_assets",
            "mail_body_header_template",
            "mail_body_header_template TEXT NULL AFTER mail_subject_template",
        )

    def _visible_field_descriptors(self, fields: list[str], custom_field_ids: list[int]) -> list[dict[str, Any]]:
        descriptors = [
            {
                "key": field,
                "label": self.PUBLIC_FIELDS[field]["label"],
                "source": self.PUBLIC_FIELDS[field]["source"],
                "sensitive": bool(self.PUBLIC_FIELDS[field].get("sensitive")),
            }
            for field in fields
        ]
        if custom_field_ids:
            for row in self._rows(
                """
                SELECT id, field_key, label
                FROM product_custom_fields
                WHERE is_active = 1
                ORDER BY sort_order, id
                """
            ):
                if int(row["id"]) in custom_field_ids:
                    descriptors.append(
                        {
                            "key": f"custom_{row['id']}",
                            "label": row["label"],
                            "source": f"product_custom_field_values.field_id={row['id']}",
                            "sensitive": False,
                        }
                    )
        return descriptors

    def _custom_values_for_public_sheet(self, custom_field_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
        if not custom_field_ids:
            return {}
        ids = ", ".join(str(int(value)) for value in custom_field_ids)
        rows = self._rows(
            f"""
            SELECT
              v.product_id,
              v.field_id,
              f.label AS field_label,
              v.value
            FROM product_custom_field_values v
            JOIN product_custom_fields f ON f.id = v.field_id
            JOIN Serial_Number p ON p.id = v.product_id
            WHERE v.field_id IN ({ids})
              AND f.is_active = 1
              AND p.deleted_at IS NULL
            ORDER BY p.id, f.sort_order, f.id
            """
        )
        values: dict[int, list[dict[str, Any]]] = {}
        for row in rows:
            values.setdefault(int(row["product_id"]), []).append(
                {
                    "key": f"custom_{row['field_id']}",
                    "label": row["field_label"],
                    "value": self._public_value(row.get("value")),
                    "source": f"product_custom_field_values.field_id={row['field_id']}",
                }
            )
        return values

    @staticmethod
    def _public_value(value: Any) -> str:
        if value is None:
            return ""
        return str(value)

    def _sync_product_catalog(self, target) -> dict[str, int]:
        target.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS mirror_product_families (
                  id INT NOT NULL PRIMARY KEY,
                  name VARCHAR(120) NOT NULL,
                  created_at DATETIME NULL,
                  synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
        )
        target.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS mirror_sous_ensemble_produit (
                  id INT NOT NULL PRIMARY KEY,
                  nom VARCHAR(150) NOT NULL,
                  family_id INT NULL,
                  family_name VARCHAR(120) NULL,
                  created_at DATETIME NULL,
                  synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
        )
        family_rows = self._rows("SELECT id, name, created_at FROM product_families ORDER BY id")
        subset_rows = self._rows(
            """
            SELECT c.id, c.nom, c.family_id, f.name AS family_name, c.created_at
            FROM sous_ensemble_produit c
            LEFT JOIN product_families f ON f.id = c.family_id
            ORDER BY c.id
            """
        )
        return {
            "mirror_product_families": self._replace_rows(
                target, "mirror_product_families", ["id", "name", "created_at"], family_rows
            ),
            "mirror_sous_ensemble_produit": self._replace_rows(
                target,
                "mirror_sous_ensemble_produit",
                ["id", "nom", "family_id", "family_name", "created_at"],
                subset_rows,
            ),
        }

    def _sync_serial_numbers(self, target) -> int:
        target.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS mirror_serial_numbers (
                  id INT NOT NULL PRIMARY KEY,
                  serial VARCHAR(100) NOT NULL,
                  product_family_id INT NULL,
                  product_family VARCHAR(120) NULL,
                  sous_ensemble_id INT NULL,
                  sous_ensemble VARCHAR(150) NULL,
                  statut VARCHAR(100) NULL,
                  client VARCHAR(150) NULL,
                  date_fab VARCHAR(50) NULL,
                  created_at DATETIME NULL,
                  updated_at DATETIME NULL,
                  synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                  UNIQUE KEY uq_mirror_serial_numbers_serial (serial),
                  KEY idx_mirror_serial_numbers_status (statut)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
        )
        rows = self._rows(
            """
            SELECT
              p.id,
              p.serial,
              p.product_family_id,
              f.name AS product_family,
              p.sous_ensemble_id,
              COALESCE(c.nom, p.produit) AS sous_ensemble,
              p.statut,
              p.client,
              p.date_fab,
              p.created_at,
              p.updated_at
            FROM Serial_Number p
            LEFT JOIN product_families f ON f.id = p.product_family_id
            LEFT JOIN sous_ensemble_produit c ON c.id = p.sous_ensemble_id
            WHERE p.deleted_at IS NULL
            ORDER BY p.id
            """
        )
        return self._replace_rows(
            target,
            "mirror_serial_numbers",
            [
                "id",
                "serial",
                "product_family_id",
                "product_family",
                "sous_ensemble_id",
                "sous_ensemble",
                "statut",
                "client",
                "date_fab",
                "created_at",
                "updated_at",
            ],
            rows,
        )

    def _sync_quality_summary(self, target) -> int:
        target.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS mirror_quality_summary (
                  serial VARCHAR(100) NOT NULL PRIMARY KEY,
                  resultat VARCHAR(20) NOT NULL,
                  current_step INT NOT NULL,
                  total_steps INT NOT NULL,
                  completed_steps INT NOT NULL,
                  updated_by VARCHAR(100) NULL,
                  updated_at DATETIME NULL,
                  synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                  KEY idx_mirror_quality_summary_resultat (resultat)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
        )
        rows = self._rows(
            """
            SELECT serial, resultat, current_step, total_steps, completed_steps, updated_by, updated_at
            FROM controles_qualite
            ORDER BY serial
            """
        )
        return self._replace_rows(
            target,
            "mirror_quality_summary",
            ["serial", "resultat", "current_step", "total_steps", "completed_steps", "updated_by", "updated_at"],
            rows,
        )

    def _sync_product_attributes(self, target) -> dict[str, int]:
        target.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS mirror_product_custom_fields (
                  id INT NOT NULL PRIMARY KEY,
                  field_key VARCHAR(80) NOT NULL,
                  label VARCHAR(100) NOT NULL,
                  field_type VARCHAR(20) NOT NULL,
                  field_options TEXT NULL,
                  is_active TINYINT(1) NOT NULL,
                  show_in_table TINYINT(1) NOT NULL,
                  sort_order INT NOT NULL,
                  synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
        )
        target.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS mirror_product_custom_field_values (
                  product_id INT NOT NULL,
                  serial VARCHAR(100) NOT NULL,
                  field_id INT NOT NULL,
                  field_label VARCHAR(100) NOT NULL,
                  value TEXT NULL,
                  updated_at DATETIME NULL,
                  synced_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                  PRIMARY KEY (product_id, field_id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
        )
        fields = self._rows(
            """
            SELECT id, field_key, label, field_type, field_options, is_active, show_in_table, sort_order
            FROM product_custom_fields
            ORDER BY sort_order, id
            """
        )
        values = self._rows(
            """
            SELECT
              v.product_id,
              p.serial,
              v.field_id,
              f.label AS field_label,
              v.value,
              v.updated_at
            FROM product_custom_field_values v
            JOIN Serial_Number p ON p.id = v.product_id
            JOIN product_custom_fields f ON f.id = v.field_id
            WHERE p.deleted_at IS NULL
            ORDER BY p.id, f.sort_order, f.id
            """
        )
        return {
            "mirror_product_custom_fields": self._replace_rows(
                target,
                "mirror_product_custom_fields",
                ["id", "field_key", "label", "field_type", "field_options", "is_active", "show_in_table", "sort_order"],
                fields,
            ),
            "mirror_product_custom_field_values": self._replace_rows(
                target,
                "mirror_product_custom_field_values",
                ["product_id", "serial", "field_id", "field_label", "value", "updated_at"],
                values,
            ),
        }
