"""Modeles SQLAlchemy alignes sur le schema MySQL APSYS / Innled QR.

Les tables gardent la compatibilite avec la base historique quand c'est utile,
mais le referentiel des sous-ensembles porte maintenant son nom metier.
"""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base declarative commune."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(
        Enum("superadmin", "admin", "operateur"), nullable=False, default="operateur"
    )
    session_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class ProductFamily(Base):
    __tablename__ = "product_families"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class Category(Base):
    __tablename__ = "sous_ensemble_produit"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nom: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    family_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("product_families.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime | None] = mapped_column(DateTime)


class AppSetting(Base):
    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    setting_key: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    setting_value: Mapped[str | None] = mapped_column(Text)
    updated_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_by_username: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class UserDashboardLayout(Base):
    __tablename__ = "user_dashboard_layouts"
    __table_args__ = (
        UniqueConstraint("user_id", "page_name", name="uq_user_dashboard_layouts_user_page"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    page_name: Mapped[str] = mapped_column(String(80), nullable=False)
    layout_json: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class Product(Base):
    __tablename__ = "Serial_Number"
    # Audit A18 : index sur emplacement (filtres stock_list/count_stock par
    # emplacement == "Stock"). updated_by n'est PAS indexe : il n'est utilise
    # qu'en LIKE '%...%' (joker en tete) qu'un index B-tree ne peut pas servir.
    __table_args__ = (
        Index("idx_serial_number_emplacement", "emplacement"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    serial: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    product_family_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("product_families.id", ondelete="SET NULL")
    )
    sous_ensemble_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sous_ensemble_produit.id", ondelete="SET NULL")
    )
    produit: Mapped[str] = mapped_column(String(150), nullable=False)
    statut: Mapped[str] = mapped_column(String(100), nullable=False)
    emplacement: Mapped[str | None] = mapped_column(String(100))
    client: Mapped[str | None] = mapped_column(String(150))
    date_fab: Mapped[str | None] = mapped_column(String(50))
    ordre_fabrication: Mapped[str | None] = mapped_column(String(150))
    commentaire: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[str | None] = mapped_column(String(100))
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)


class ProductAlert(Base):
    __tablename__ = "product_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    serial: Mapped[str] = mapped_column(String(100), nullable=False)
    alert_type: Mapped[str] = mapped_column(String(80), nullable=False)
    requested_value: Mapped[str | None] = mapped_column(String(150))
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="open", server_default=text("'open'")
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    created_by_username: Mapped[str | None] = mapped_column(String(100))
    resolved_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)


class ProductCustomField(Base):
    __tablename__ = "product_custom_fields"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    field_key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    field_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="text", server_default=text("'text'")
    )
    field_options: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    show_in_table: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    entry_stage: Mapped[str] = mapped_column(
        String(30), nullable=False, default="general", server_default=text("'general'")
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class ProductCustomFieldValue(Base):
    __tablename__ = "product_custom_field_values"
    __table_args__ = (
        UniqueConstraint(
            "product_id", "field_id",
            name="uq_product_custom_field_values_product_field",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("Serial_Number.id", ondelete="CASCADE"), nullable=False
    )
    field_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("product_custom_fields.id", ondelete="CASCADE"), nullable=False
    )
    value: Mapped[str | None] = mapped_column(Text)
    updated_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class ProductLog(Base):
    __tablename__ = "logs_produits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    serial: Mapped[str] = mapped_column(String(100), nullable=False)
    product_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("Serial_Number.id", ondelete="SET NULL")
    )
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    username: Mapped[str | None] = mapped_column(String(100))
    role: Mapped[str | None] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    ancienne_valeur: Mapped[str | None] = mapped_column(Text)
    nouvelle_valeur: Mapped[str | None] = mapped_column(Text)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class QualityControl(Base):
    __tablename__ = "controles_qualite"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    serial: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    resultat: Mapped[str] = mapped_column(String(20), nullable=False, default="en_attente")
    controle_visuel: Mapped[str] = mapped_column(String(20), nullable=False, default="en_attente")
    controle_fonctionnel: Mapped[str] = mapped_column(
        String(20), nullable=False, default="en_attente"
    )
    controle_etiquette: Mapped[str] = mapped_column(
        String(20), nullable=False, default="en_attente"
    )
    details_json: Mapped[str | None] = mapped_column(Text)
    current_step: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    total_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    completed_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    commentaire: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class QualityControlHistory(Base):
    """Historique des contrôles qualité (audit A27).

    ``controles_qualite`` ne garde qu'une ligne par numéro de série (``serial``
    UNIQUE) : un re-contrôle écrase le précédent. Cette table conserve un
    instantané à chaque enregistrement (``event="saved"``) et avant chaque
    réinitialisation (``event="reset"``), pour ne plus perdre la trace des
    contrôles successifs. Append-only : jamais de mise à jour en place.
    """

    __tablename__ = "controles_qualite_historique"
    __table_args__ = (
        Index("idx_cq_hist_serial", "serial"),
        Index("idx_cq_hist_recorded_at", "recorded_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    serial: Mapped[str] = mapped_column(String(100), nullable=False)
    event: Mapped[str] = mapped_column(String(20), nullable=False, default="saved")
    resultat: Mapped[str] = mapped_column(String(20), nullable=False)
    controle_visuel: Mapped[str] = mapped_column(String(20), nullable=False)
    controle_fonctionnel: Mapped[str] = mapped_column(String(20), nullable=False)
    controle_etiquette: Mapped[str] = mapped_column(String(20), nullable=False)
    details_json: Mapped[str | None] = mapped_column(Text)
    current_step: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    total_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    completed_steps: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    commentaire: Mapped[str | None] = mapped_column(Text)
    updated_by: Mapped[str | None] = mapped_column(String(100))
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class QualityControlRule(Base):
    __tablename__ = "quality_control_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_family_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("product_families.id", ondelete="CASCADE")
    )
    sous_ensemble_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sous_ensemble_produit.id", ondelete="CASCADE")
    )
    product_name: Mapped[str] = mapped_column(String(150), nullable=False)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    step_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default=text("1"))
    step_name: Mapped[str] = mapped_column(String(120), nullable=False, default="Etape 1", server_default=text("'Etape 1'"))
    is_blocking: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class SavRequest(Base):
    __tablename__ = "demandes_sav"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    serial: Mapped[str] = mapped_column(String(100), nullable=False)
    nom: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(190), nullable=False)
    telephone: Mapped[str | None] = mapped_column(String(50))
    probleme: Mapped[str] = mapped_column(Text, nullable=False)
    statut: Mapped[str] = mapped_column(
        Enum("nouvelle", "en_cours", "terminee", "annulee"),
        nullable=False,
        default="nouvelle",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class SerialGeneration(Base):
    __tablename__ = "serial_generations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    created_by_username: Mapped[str | None] = mapped_column(String(100))
    prefix: Mapped[str] = mapped_column(String(100), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    first_serial: Mapped[str | None] = mapped_column(String(100))
    last_serial: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class SerialGenerationItem(Base):
    __tablename__ = "serial_generation_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    generation_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("serial_generations.id", ondelete="CASCADE"), nullable=False
    )
    serial: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class Bundle(Base):
    """Regroupement logistique de produits, avec son propre numero de serie + QR."""

    __tablename__ = "bundles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    serial: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    label: Mapped[str | None] = mapped_column(String(150))
    commentaire: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    created_by_username: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class BundleItem(Base):
    """Produit appartenant a un bundle (lien par numero de serie produit)."""

    __tablename__ = "bundle_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    bundle_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("bundles.id", ondelete="CASCADE"), nullable=False
    )
    product_serial: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class ManufacturingSheet(Base):
    """Fiche de fin de fabrication persistee (snapshot d'un lot valide).

    Cree a la validation (web ou mobile). On ne stocke PAS le PDF : ``rows_json``
    fige l'instantane (colonnes = champs production, lignes = produits valides
    avec famille/sous-ensemble/valeurs), ce qui permet de regenerer un PDF
    fidele a la demande, meme si la configuration des champs change ensuite.
    """

    __tablename__ = "manufacturing_sheets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    serial: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    ordre_fabrication: Mapped[str | None] = mapped_column(String(255))
    date_fab: Mapped[str | None] = mapped_column(String(50))
    product_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_json: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    created_by_username: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class ErrorLog(Base):
    """Journal des bugs applicatifs : exceptions non gerees (intranet + public)."""

    __tablename__ = "error_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str | None] = mapped_column(String(20))
    level: Mapped[str] = mapped_column(String(20), nullable=False, default="ERROR")
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="intranet")
    method: Mapped[str | None] = mapped_column(String(10))
    path: Mapped[str | None] = mapped_column(String(255))
    status_code: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    exc_type: Mapped[str | None] = mapped_column(String(150))
    message: Mapped[str | None] = mapped_column(Text)
    traceback: Mapped[str | None] = mapped_column(Text)
    username: Mapped[str | None] = mapped_column(String(150))
    client_ip: Mapped[str | None] = mapped_column(String(64))
    resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class CmsContent(Base):
    """Contenu editorial du CMS site intranet (page, article, document, bloc)."""

    __tablename__ = "cms_contents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    content_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="page", server_default=text("'page'")
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="draft", server_default=text("'draft'")
    )
    body: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_by: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class CmsMedia(Base):
    """Media de la mediatheque du CMS site intranet (image / document)."""

    __tablename__ = "cms_media"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    filename: Mapped[str] = mapped_column(String(200), nullable=False)
    content_type: Mapped[str] = mapped_column(
        String(120), nullable=False, default="application/octet-stream"
    )
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    content: Mapped[bytes | None] = mapped_column(LargeBinary)
    uploaded_by: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
