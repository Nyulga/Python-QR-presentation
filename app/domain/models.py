"""Modeles SQLAlchemy alignes sur le schema MySQL Innled QR.

Les tables gardent la compatibilite avec la base historique quand c'est utile,
mais le referentiel des sous-ensembles porte maintenant son nom metier.
"""

from datetime import datetime, timezone

from sqlalchemy import (
    BigInteger,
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
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base declarative commune."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Role(Base):
    """Rôle applicatif : un nom + un ensemble de permissions (RBAC, migration 0021).

    Remplace l'ancien Enum figé (``superadmin``/``admin``/``operateur``) par des
    données modifiables. ``is_system`` protège les 3 rôles historiques : ils ne
    sont ni supprimables ni renommables librement (cf. Lot R3). Le rôle
    ``superadmin`` détient toutes les permissions par construction (aucune ligne
    dans ``role_permissions``) et reste totalement intouchable (anti-verrouillage).
    ``name`` est la clé métier référencée par ``users.role`` (FK) : on conserve le
    nom en clair dans ``users.role`` pour la lisibilité des journaux/audits qui
    stockent ``user_role`` textuellement.
    """

    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255))
    is_system: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class RolePermission(Base):
    """Permission accordée à un rôle (une ligne par permission — RBAC, migration 0021).

    ``permission`` est une clé du registre ``app.domain.permissions`` (capacité
    métier, pas une route). L'unicité ``(role_id, permission)`` empêche les
    doublons. La suppression d'un rôle emporte ses permissions (FK CASCADE). Le
    rôle ``superadmin`` n'a JAMAIS de ligne ici (il est « toutes permissions » par
    code) : ne pas s'appuyer sur cette table pour le superadmin.
    """

    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("role_id", "permission", name="uq_role_permissions_role_permission"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("roles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    permission: Mapped[str] = mapped_column(String(80), nullable=False)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # RBAC (migration 0021) : le rôle n'est plus un Enum figé mais une chaîne libre
    # référençant ``roles.name`` (FK ON UPDATE CASCADE : renommer un rôle propage
    # ici automatiquement). On garde le NOM du rôle (pas un id) pour la lisibilité
    # des journaux/audits. Les 3 rôles système existants restent des valeurs
    # valides (semées par la migration), donc aucun utilisateur ne change de
    # comportement au déploiement.
    role: Mapped[str] = mapped_column(
        String(50),
        ForeignKey("roles.name", onupdate="CASCADE"),
        nullable=False,
        default="operateur",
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


class CommercialReference(Base):
    """Référence COMMERCIALE : catalogue PLAT des identités publiques (v1.2.0).

    Dédoublement du catalogue (décision PO 2026-10-21) : la référence historique
    (``product_references``) devient la référence ARTICLE (interne : QC, scan,
    fin de fab, tableaux, exports, étiquettes) ; chaque article pointe
    OBLIGATOIREMENT vers SA référence commerciale (``Reference.commercial_reference_id``),
    éventuellement partagée par plusieurs articles. Seules les surfaces PUBLIQUES
    (fiche publique/QR, plaque signalétique, packing list, bon de livraison)
    lisent le code/la désignation de la commerciale et sa politique de
    publication/plaque. Catalogue plat : PAS de rattachement sous-ensemble/famille.
    """

    __tablename__ = "commercial_references"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    designation: Mapped[str] = mapped_column(
        String(255), nullable=False, default="", server_default=text("''")
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class Reference(Base):
    """Référence ARTICLE (version) d'un sous-ensemble : un code court + sa désignation claire.

    3e niveau du catalogue produit, sous le sous-ensemble. Un sous-ensemble
    (ex. « Tête ») peut exister en plusieurs versions référencées : chaque
    référence porte un ``code`` court (ex. « TPN52 », la contraction) et une
    ``designation`` textuelle claire (ex. « Tête T4 CCT avec carte HF »), saisie
    par un administrateur et affichée en lecture seule aux opérateurs.

    Le n° de série pointe vers une référence à l'affectation (cf.
    ``Product.reference_id``). ``family_id`` (déductible du sous-ensemble) est
    conservé explicitement au niveau catalogue pour filtrer par produit sans
    jointure. ``code`` est unique dans tout le catalogue. ``is_active`` archive
    une référence (la retire des menus de saisie) sans détruire l'historique des
    produits qui la portent déjà.

    v1.2.0 (références article/commerciales) : chaque référence article pointe
    OBLIGATOIREMENT vers sa référence commerciale (``commercial_reference_id``,
    backfillée par la migration 0026 — copie au même code). Tout l'interne
    continue de lire CE catalogue ; les surfaces publiques lisent la commerciale.
    """

    __tablename__ = "product_references"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sous_ensemble_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("sous_ensemble_produit.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    family_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("product_families.id", ondelete="SET NULL")
    )
    code: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    designation: Mapped[str] = mapped_column(
        String(255), nullable=False, default="", server_default=text("''")
    )
    # v1.2.0 : lien OBLIGATOIRE article → commerciale. RESTRICT : une commerciale
    # liée à au moins un article ne peut pas être supprimée (garde-fou schéma,
    # doublé par ``CommercialReferenceRepository.delete_unused``).
    commercial_reference_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("commercial_references.id", ondelete="RESTRICT"),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("1")
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class ReferenceNameplateSpec(Base):
    """Ligne « Conformité » de la plaque signalétique, propre à une référence (#6).

    Plaque signalétique publique : chaque référence porte ses propres lignes
    (libellé + valeur, ex. « Alimentation » → « 230 V ~ 50 Hz »), éditables et
    ordonnables. Rendues sur la fiche publique via la base miroir. L'identité
    fabricant (Fabricant/Adresse/Tél/Contact) est un réglage GLOBAL (app_settings),
    pas ici ; l'identification (n° série, produit, réf, désignation, statut) vient
    du produit. Ici = uniquement les specs techniques par modèle.
    """

    __tablename__ = "reference_nameplate_specs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reference_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("product_references.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    value: Mapped[str | None] = mapped_column(String(255))
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class ReferencePublicationField(Base):
    """Politique de publication publique d'une référence (gouvernance, lot P1).

    Une ligne = « la référence ``reference_id`` publie la clé ``field_key`` sur
    la surface ``surface`` » (surfaces initiales : ``product_sheet`` — fiche
    publique/QR — et ``bundle``). Règle structurelle voulue : l'ABSENCE de ligne
    = champ interne. Un champ ajouté dans une version future ne devient donc
    JAMAIS public automatiquement — il faut une ligne explicite par référence.

    Socle DORMANT dans ce lot : aucun consommateur (sync miroir, plaque,
    bundles, écrans) ne lit cette table — bascule aux lots P2/P3. Accès via
    ``ReferencePublicationRepository`` (liste blanche serveur, remplacement
    atomique par surface, défauts centralisés).
    """

    __tablename__ = "reference_publication_fields"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reference_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("product_references.id", ondelete="CASCADE"), nullable=False, index=True
    )
    surface: Mapped[str] = mapped_column(String(30), nullable=False)
    field_key: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )

    __table_args__ = (
        UniqueConstraint(
            "reference_id", "surface", "field_key", name="uq_reference_publication_fields_key"
        ),
    )


class CommercialReferenceNameplateSpec(Base):
    """Lignes « Conformité » de plaque signalétique d'une référence COMMERCIALE (v1.2.0).

    Calquée sur ``ReferenceNameplateSpec`` (dont la table RESTE en place, données
    conservées, lecture abandonnée) : la plaque est publique, elle suit donc la
    référence commerciale. ``reference_id`` pointe ``commercial_references.id``
    (même nom de colonne que le satellite article — la table porte la portée).
    """

    __tablename__ = "commercial_reference_nameplate_specs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reference_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("commercial_references.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    label: Mapped[str] = mapped_column(String(80), nullable=False)
    value: Mapped[str | None] = mapped_column(String(255))
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class CommercialReferencePublicationField(Base):
    """Politique de publication publique d'une référence COMMERCIALE (v1.2.0).

    Calquée sur ``ReferencePublicationField`` (dont la table RESTE en place,
    données conservées, lecture abandonnée) : les surfaces publiques
    (``product_sheet``, ``bundle``) suivent désormais la politique de la
    commerciale liée à l'article du produit. Mêmes règles structurelles :
    l'ABSENCE de ligne = champ interne, liste blanche côté serveur.
    ``reference_id`` pointe ``commercial_references.id``.
    """

    __tablename__ = "commercial_reference_publication_fields"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reference_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("commercial_references.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    surface: Mapped[str] = mapped_column(String(30), nullable=False)
    field_key: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )

    __table_args__ = (
        UniqueConstraint(
            "reference_id",
            "surface",
            "field_key",
            name="uq_commercial_reference_publication_fields_key",
        ),
    )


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
    # LOT 4 (anti-énumération) : jeton opaque servant de clé d'accès dans l'URL QR
    # publique, à la place du numéro de série. NULL toléré pour les lignes héritées
    # avant backfill ; rempli à la création (cf. ProductWriteMixin). UNIQUE : un
    # jeton ne désigne qu'un seul produit. Cf. app/domain/services/public_token.py.
    public_token: Mapped[str | None] = mapped_column(String(32), unique=True)
    product_family_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("product_families.id", ondelete="SET NULL")
    )
    sous_ensemble_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sous_ensemble_produit.id", ondelete="SET NULL")
    )
    # v2.31.0 : référence (version) choisie à l'affectation. NULL pour les lignes
    # antérieures ou non encore affectées ; l'obligation de saisie à l'affectation
    # est portée par l'UI/API (lots suivants), pas par le schéma.
    reference_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("product_references.id", ondelete="SET NULL")
    )
    produit: Mapped[str] = mapped_column(String(150), nullable=False)
    statut: Mapped[str] = mapped_column(String(100), nullable=False)
    emplacement: Mapped[str | None] = mapped_column(String(100))
    client: Mapped[str | None] = mapped_column(String(150))
    date_fab: Mapped[str | None] = mapped_column(String(50))
    ordre_fabrication: Mapped[str | None] = mapped_column(String(150))
    # v2.66.0 (#4 facturation) : numéro de commande recopié sur le produit à
    # l'expédition (stampé par ``ProductRepository.ship``). Permet de regrouper /
    # filtrer les produits par commande dans la vue Facturation. NULL tant que le
    # produit n'a pas été expédié avec un n° de commande.
    order_number: Mapped[str | None] = mapped_column(String(150))
    # Statut de facturation INDÉPENDANT du parcours physique (``emplacement``) : un
    # produit peut être « Expédié » ET « Facturé ». Marqué en masse dans la vue
    # Facturation ; n'écrase jamais le statut/emplacement.
    facture: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    date_facturation: Mapped[str | None] = mapped_column(String(50))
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
    # Afficher ce champ (spécifique) dans le PDF de fin de fabrication. Opt-in :
    # masqué par défaut, activé par un toggle dans la config des champs. (migration 0008)
    show_in_manufacturing_sheet: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0")
    )
    entry_stage: Mapped[str] = mapped_column(
        String(30), nullable=False, default="general", server_default=text("'general'")
    )
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    # Portée du champ : NULL = global (commun à tous les sous-ensembles),
    # sinon = champ spécifique à ce sous-ensemble. (v2.17.0)
    category_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("sous_ensemble_produit.id", ondelete="CASCADE"), index=True
    )
    # v2.31.0 : portée RÉFÉRENCE (plus fine que le sous-ensemble). Un champ
    # spécifique à une référence porte AUSSI son category_id (sous-ensemble parent)
    # → les vues globales (category_id IS NULL) restent inchangées, et comme toutes
    # les lignes existantes ont reference_id NULL le comportement historique est
    # préservé. NULL = champ global ou de sous-ensemble.
    reference_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("product_references.id", ondelete="CASCADE"), index=True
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
    # v2.31.0 : portée RÉFÉRENCE (plus fine que le sous-ensemble). NULL = règle de
    # famille/sous-ensemble/produit (comportement historique). Une règle scopée
    # référence porte AUSSI son sous_ensemble_id parent ; le résolveur exclut ces
    # règles du niveau sous-ensemble (reference_id IS NULL) pour éviter les doublons.
    reference_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("product_references.id", ondelete="CASCADE")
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
    # v2.61.0 : procédure de contrôle attachée au point de contrôle. Texte d'aide
    # (info-bulle opérateur) + PDF de procédure uploadé (stocké en base, comme les
    # assets publics). ``procedure_pdf_filename`` sert d'indicateur « a un PDF »
    # sans charger le BLOB.
    help_text: Mapped[str | None] = mapped_column(Text)
    # LONGBLOB sur MariaDB (LargeBinary seul = BLOB 64 Ko, trop petit pour un vrai
    # PDF de procédure → erreur 1406 « Data too long » à l'upload, cf. recette prod).
    procedure_pdf: Mapped[bytes | None] = mapped_column(
        LargeBinary().with_variant(mysql.LONGBLOB(), "mysql")
    )
    procedure_pdf_filename: Mapped[str | None] = mapped_column(String(200))
    procedure_pdf_content_type: Mapped[str | None] = mapped_column(String(100))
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


class Client(Base):
    """Fiche client : registre unique des clients (v2.63.0).

    Chaque client porte son propre contact SAV (``email_sav``). Le champ
    ``client`` des fiches produit référence ce registre (menu déroulant) ; la
    fiche publique route le bouton SAV vers l'``email_sav`` du client
    correspondant (mailto pré-rempli). Remplace l'ancien couple
    Distributeur/ClientDistributeur.
    """

    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nom: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)
    adresse: Mapped[str | None] = mapped_column(String(255))
    email_sav: Mapped[str | None] = mapped_column(String(190))
    telephone: Mapped[str | None] = mapped_column(String(50))
    site_url: Mapped[str | None] = mapped_column(String(255))
    actif: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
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


class DocumentCounter(Base):
    """Compteur monotone par type de document metier (numeros BL / FAB / BDL).

    Durcissement C1 : remplace la generation ``COUNT(*)+1`` des trois
    repositories de documents (bons de livraison, fiches de fin de fabrication,
    bundles), qui reutilisait un numero apres suppression du dernier document et
    ne resistait pas a la concurrence. Une ligne par type de document
    (``counter_key``) ; ``next_value`` = prochain entier a attribuer. La
    reservation se fait par ``SELECT ... FOR UPDATE`` sur la ligne du compteur,
    dans la transaction de la couche application (cf.
    ``DocumentCounterRepository``) : deux creations concurrentes sont serialisees,
    aucun numero n'est jamais reutilise (un trou apres rollback est acceptable,
    une reutilisation ne l'est jamais).
    """

    __tablename__ = "document_counters"

    counter_key: Mapped[str] = mapped_column(String(50), primary_key=True)
    next_value: Mapped[int] = mapped_column(BigInteger, nullable=False)


class IdempotencyKey(Base):
    """Clé d'idempotence des endpoints batch mutants de l'API mobile 1.2 (C4).

    Décision figée avec Codex (MISSION_PARTAGEE_MOBILE_1_2_CLAUDE_CODEX.md) :
    en-tête ``Idempotency-Key`` (UUID v4), **scope (utilisateur, endpoint)**,
    rétention 7 jours. Une même clé rejouée avec le MÊME corps renvoie la réponse
    d'origine (``response_json`` + ``status_code`` stockés, pas re-calculés) ; un
    corps DIFFÉRENT → 409 ``idempotency_payload_mismatch`` ; une clé expirée →
    409 ``idempotency_key_expired`` (jamais de ré-exécution silencieuse). La ligne
    d'idempotence est écrite dans la MÊME transaction que l'opération (atomicité :
    soit les deux persistent, soit aucun). L'unicité ``(scope_user_id, endpoint,
    idempotency_key)`` sérialise deux rejeux concurrents (le perdant relit et
    rejoue la réponse du gagnant). Purge best-effort des lignes ``expires_at`` <
    maintenant (cf. ``IdempotencyRepository.purge_expired``).
    """

    __tablename__ = "idempotency_keys"
    __table_args__ = (
        UniqueConstraint(
            "scope_user_id", "endpoint", "idempotency_key", name="uq_idempotency_scope_key"
        ),
        Index("ix_idempotency_expires_at", "expires_at"),
    )

    # BIGINT sur MariaDB (volume potentiel), INTEGER sur SQLite : seul un INTEGER
    # PRIMARY KEY est auto-incrémenté par SQLite (les fixtures de test créent le
    # schéma via ``create_all``, pas via la migration 0023).
    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True
    )
    scope_user_id: Mapped[int] = mapped_column(Integer, nullable=False)
    endpoint: Mapped[str] = mapped_column(String(100), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(64), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    response_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class Bundle(Base):
    """Regroupement logistique de produits, avec son propre numero de serie + QR."""

    __tablename__ = "bundles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    serial: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    # LOT 4b (anti-énumération) : jeton opaque servant de clé d'accès dans l'URL QR
    # publique du bundle, à la place du numéro BDL. Même principe que Product. Cf.
    # app/domain/services/public_token.py.
    public_token: Mapped[str | None] = mapped_column(String(32), unique=True)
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


class DeliveryNote(Base):
    """Bon de livraison persisté (snapshot d'une expédition).

    Créé à l'expédition (web ou mobile) depuis la Logistique. Même principe que
    ``ManufacturingSheet`` : on ne stocke PAS le PDF mais un snapshot JSON
    (``rows_json`` = colonnes « logistique » + une ligne par produit expédié,
    avec le bundle d'origine s'il y a lieu), régénérable en PDF. Pas de page
    publique/QR (document interne). ``order_number`` = numéro de commande.
    """

    __tablename__ = "delivery_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    serial: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    order_number: Mapped[str | None] = mapped_column(String(255))
    product_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bundle_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rows_json: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    created_by_username: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class DeliveryNotePhoto(Base):
    """Photo d'emballage d'un bon de livraison (#9).

    Prise à l'expédition (app mobile) pour documenter le colis. Rattachée au bon
    de livraison (traçabilité INTERNE uniquement — jamais publiée sur le miroir).
    Le contenu binaire est stocké en base (même choix que le PDF de procédure QC),
    ce qui évite tout volume disque et fonctionne en conteneur read-only.
    """

    __tablename__ = "delivery_note_photos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    delivery_note_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("delivery_notes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # LONGBLOB sur MariaDB (LargeBinary seul = BLOB 64 Ko, trop petit pour une photo).
    image: Mapped[bytes] = mapped_column(
        LargeBinary().with_variant(mysql.LONGBLOB(), "mysql"), nullable=False
    )
    content_type: Mapped[str | None] = mapped_column(String(100))
    filename: Mapped[str | None] = mapped_column(String(200))
    uploaded_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    uploaded_by_username: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class ErrorLog(Base):
    """Journal des bugs applicatifs : exceptions non gerees (intranet + public).

    Depuis la migration 0013 (campagne observabilite), la table porte aussi le
    socle des Lots 2-4 : regroupement par empreinte (``fingerprint`` /
    ``occurrence_count``), contexte enrichi redige (``environment``,
    ``app_version``, ``user_agent``, etc.) et workflow de resolution
    (``status`` remplace progressivement ``resolved``, conserve pour
    compatibilite et garde en phase avec ``status``).
    """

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

    # --- Classement (Lot 1) ---
    severity: Mapped[str] = mapped_column(
        String(20), nullable=False, default="error", server_default=text("'error'"), index=True
    )
    category: Mapped[str] = mapped_column(
        String(30), nullable=False, default="unknown", server_default=text("'unknown'"), index=True
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="open", server_default=text("'open'"), index=True
    )

    # --- Regroupement (Lot 2) ---
    # ``fingerprint`` indexe : recherche du groupe actif d'une empreinte a chaque
    # exception (chemin chaud du handler). ``occurrence_count`` est le total
    # cumule d'apparitions (peut depasser le nombre de lignes conservees dans
    # ``error_log_occurrences`` apres purge des occurrences anciennes).
    fingerprint: Mapped[str | None] = mapped_column(String(64), index=True)
    occurrence_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default=text("1")
    )
    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime)

    # --- Contexte enrichi (socle Lot 3) ---
    environment: Mapped[str | None] = mapped_column(String(30))
    app_version: Mapped[str | None] = mapped_column(String(30))
    commit_sha: Mapped[str | None] = mapped_column(String(64))
    route_name: Mapped[str | None] = mapped_column(String(150))
    query_string_redacted: Mapped[str | None] = mapped_column(Text)
    request_body_redacted: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    user_role: Mapped[str | None] = mapped_column(String(20))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    referer: Mapped[str | None] = mapped_column(String(255))

    # --- Workflow de resolution (socle Lot 4) ---
    resolved_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    resolved_by_username: Mapped[str | None] = mapped_column(String(150))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)
    resolution_comment: Mapped[str | None] = mapped_column(Text)
    fixed_in_version: Mapped[str | None] = mapped_column(String(30))
    linked_github_issue: Mapped[str | None] = mapped_column(String(255))
    linked_github_pr: Mapped[str | None] = mapped_column(String(255))
    linked_commit_sha: Mapped[str | None] = mapped_column(String(64))
    ignored_reason: Mapped[str | None] = mapped_column(Text)
    duplicate_of_error_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("error_logs.id", ondelete="SET NULL")
    )


class ErrorLogOccurrence(Base):
    """Occurrence individuelle d'un bug groupe (table ``error_log_occurrences``).

    Depuis le Lot 2 de la campagne observabilite, ``error_logs`` porte le bug
    *groupe* (une ligne par empreinte active) et cette table conserve **chaque
    apparition reelle** rattachee a son groupe. Cela evite de noyer l'interface
    sous des lignes identiques tout en gardant l'historique detaille (premiere
    et derniere apparition consultables, contexte propre a chaque occurrence).

    Retention : les occurrences detaillees sont purgees plus vite que les bugs
    groupes (cf. ``APSYS_ERROR_OCCURRENCE_RETENTION_DAYS``), donc
    ``ErrorLog.occurrence_count`` (total cumule) peut etre superieur au nombre
    de lignes restantes ici.

    Toutes les valeurs textuelles sont deja redactees a l'ecriture (cf.
    ``app/core/logging.py``) : cette table ne doit jamais contenir de secret.
    """

    __tablename__ = "error_log_occurrences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Rattachement au bug groupe. CASCADE : supprimer un groupe supprime ses
    # occurrences (l'inverse n'est pas vrai : la purge des occurrences laisse le
    # groupe). Indexe pour lister rapidement les occurrences d'un bug.
    error_log_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("error_logs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    request_id: Mapped[str | None] = mapped_column(String(20))
    method: Mapped[str | None] = mapped_column(String(10))
    path: Mapped[str | None] = mapped_column(String(255))
    status_code: Mapped[int | None] = mapped_column(Integer)
    message: Mapped[str | None] = mapped_column(Text)
    traceback: Mapped[str | None] = mapped_column(Text)
    username: Mapped[str | None] = mapped_column(String(150))
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    user_role: Mapped[str | None] = mapped_column(String(20))
    client_ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    referer: Mapped[str | None] = mapped_column(String(255))
    query_string_redacted: Mapped[str | None] = mapped_column(Text)
    request_body_redacted: Mapped[str | None] = mapped_column(Text)
    # Indexe pour la purge par anciennete (retention des occurrences).
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=utc_now,
        server_default=text("CURRENT_TIMESTAMP"),
        index=True,
    )


class SecurityEvent(Base):
    """Evenement de securite (Lot 5) : tentative refusee, distincte des bugs applicatifs.

    Ne melange pas les vraies exceptions (``ErrorLog``) avec les tentatives
    suspectes ou refusees (CSRF invalide, role insuffisant, rate-limit,
    reseau non autorise...). Alimentee en best-effort par
    ``app.core.logging.record_security_event`` depuis l'intranet uniquement
    (le service public n'ecrit jamais dans la base principale, F3).
    """

    __tablename__ = "security_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(
        String(20), nullable=False, default="warning", server_default=text("'warning'"), index=True
    )
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="intranet")
    method: Mapped[str | None] = mapped_column(String(10))
    path: Mapped[str | None] = mapped_column(String(255))
    username: Mapped[str | None] = mapped_column(String(150))
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    client_ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    message: Mapped[str | None] = mapped_column(Text)
    metadata_json_redacted: Mapped[str | None] = mapped_column(Text)
    resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=utc_now,
        server_default=text("CURRENT_TIMESTAMP"),
        index=True,
    )


class UserBugReport(Base):
    """Signalement libre d'un utilisateur connecté (Lot 6).

    Permet à n'importe quel utilisateur connecté (pas seulement superadmin) de
    remonter un problème non technique, sans passer par un message oral
    approximatif : ce qu'il faisait, attendait, a obtenu, la page concernée et
    le ``request_id`` courant (relie le signalement à une trace serveur).
    Champs libres déjà rédigés avant écriture (un utilisateur peut coller un
    mot de passe par erreur). Statut volontairement simple (2 valeurs) : ce
    n'est pas le workflow riche des bugs applicatifs.
    """

    __tablename__ = "user_bug_reports"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    username: Mapped[str | None] = mapped_column(String(150))
    page: Mapped[str | None] = mapped_column(String(255))
    request_id: Mapped[str | None] = mapped_column(String(20))
    what_was_doing: Mapped[str | None] = mapped_column(Text)
    what_was_expected: Mapped[str | None] = mapped_column(Text)
    what_was_obtained: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="open", server_default=text("'open'"), index=True
    )
    linked_error_log_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("error_logs.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=utc_now,
        server_default=text("CURRENT_TIMESTAMP"),
        index=True,
    )


# ---------------------------------------------------------------------------
# Module SAV / RMA (mission SAV, lot S1 — migration 0024).
#
# Cinq tables préfixées ``rma_``, TOUTES nouvelles : aucune table existante
# n'est modifiée par ce lot (les FK partent d'ici vers ``clients``, ``users``,
# ``Serial_Number``, ``bundles``, ``demandes_sav``). Le vocabulaire des valeurs
# stockées (statuts, priorités, origines, résolutions, types d'événements,
# visibilités) est figé dans ``app/domain/rma/constants.py`` : ces colonnes sont
# des VARCHAR, jamais des ENUM SQL, pour qu'ajouter une valeur reste une
# évolution de CODE et non une migration de SCHÉMA (leçon ``demandes_sav``,
# dont le statut est un ENUM figé).
# ---------------------------------------------------------------------------


class RmaCase(Base):
    """Dossier SAV (« RMA ») : l'agrégat racine du module SAV.

    Un dossier appartient à UN client, porte un numéro serveur immuable
    (``RMA-AAAA-XXXXXX``, réservé par
    ``DocumentCounterRepository.reserve_next_rma_number`` — reset annuel,
    décision PO D5) et regroupe 1..N produits (``rma_items``), son journal
    (``rma_events``), ses commentaires et ses pièces jointes.

    Choix de conception :
      - ``client_name`` est un SNAPSHOT du nom au moment de la création : le
        registre clients peut être renommé, le dossier doit rester lisible tel
        qu'il a été ouvert. La FK ``client_id`` reste la référence vivante, en
        ``ON DELETE RESTRICT`` : on ne supprime pas un client qui a un
        historique SAV.
      - ``status`` suit la machine à états de ``app/domain/rma/state_machine.py``
        et ne doit JAMAIS être écrit directement par une route : les cas d'usage
        (S2) passent par ``assert_transition``.
      - ``rma_number`` est IMMUABLE : aucune méthode de mise à jour ne l'accepte
        (invariant du lot, testé).
      - ``public_token`` est NULLABLE bien qu'il soit posé dès la création : la
        révocation / régénération (S4) doit pouvoir laisser un dossier
        temporairement sans lien public valide.
      - ``demande_sav_id`` relie le dossier à la demande du formulaire public
        dont il est issu (décision PO D2 : le formulaire ``/sav`` et la table
        ``demandes_sav`` sont CONSERVÉS comme canal d'entrée client). La colonne
        existe dès maintenant pour éviter une seconde migration ; le cas d'usage
        de conversion arrive en S2.

    Index (fiche mission §20) : ``status``, ``client_id``, ``assignee_user_id``,
    ``opened_at`` — les quatre axes de la liste filtrable du lot S3.
    """

    __tablename__ = "rma_cases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # UNIQUE : MariaDB adosse un index B-tree à la contrainte, donc la recherche
    # par numéro (route de détail, scan d'étiquette) est servie sans index
    # supplémentaire.
    rma_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    # NOT NULL assumé : un dossier SAV sans client n'a pas de sens métier (même
    # au statut « Brouillon », le client est le premier champ saisi). Si S2
    # devait autoriser un brouillon anonyme, ce serait une décision explicite
    # ET une migration — pas un contournement silencieux.
    client_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("clients.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    client_name: Mapped[str] = mapped_column(String(150), nullable=False)
    # Interlocuteur DU DOSSIER (nom, téléphone ou e-mail, saisie libre) —
    # distinct du contact GÉNÉRAL de la fiche client (``clients.email_sav``).
    contact: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(10), nullable=False)
    origin: Mapped[str] = mapped_column(String(20), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    assignee_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # Dénormalisé comme partout ailleurs dans ce dépôt : le dossier reste
    # lisible même après suppression du compte (la FK passe alors à NULL).
    assignee_username: Mapped[str | None] = mapped_column(String(100))
    opened_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    # Obligatoire pour passer à CLOSED (règle portée par la machine à états),
    # effacée à la réouverture — les deux au niveau du cas d'usage (S2).
    resolution: Mapped[str | None] = mapped_column(String(30))
    public_token: Mapped[str | None] = mapped_column(String(32), unique=True)
    demande_sav_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("demandes_sav.id", ondelete="SET NULL")
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    created_by_username: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class RmaItem(Base):
    """Produit (ou pièce) pris en charge dans un dossier SAV.

    Un dossier peut porter plusieurs produits ; chacun a son propre défaut
    déclaré, son diagnostic, son intervention et ses dates. La RÉCEPTION est
    ainsi doublement tracée (décision PO D8) : statut au niveau du DOSSIER,
    dates / état esthétique / accessoires au niveau de CHAQUE produit.

    Rattachement du produit — deux colonnes volontairement nullables :
      - ``product_id`` : FK vers la fiche produit quand elle existe ;
      - ``serial_normalized`` : numéro de série normalisé (trim + majuscules,
        comme partout dans le dépôt — cf. ``app.core.security.normalize_serial``),
        recopié pour rester lisible même si la fiche disparaît (FK SET NULL).
    Un produit SANS numéro de série (pièce détachée, retour non identifié) laisse
    les deux à NULL ; à l'inverse, un item du catalogue doit désigner au moins
    l'un des deux. Cette contrainte est APPLICATIVE (cas d'usage S2), pas SQL :
    elle dépend du contexte de saisie, et un CHECK figerait ici un compromis que
    l'UI doit pouvoir arbitrer.

    ``UNIQUE(rma_case_id, serial_normalized)`` : un même numéro de série ne peut
    pas être ajouté DEUX FOIS au même dossier. ⚠️ MariaDB (comme SQLite) autorise
    plusieurs lignes NULL dans un index UNIQUE composite : plusieurs items sans
    série coexistent donc sans conflit dans un même dossier — comportement voulu,
    verrouillé par un test sur les DEUX moteurs.

    ``previous_product_status`` mémorise le statut de la fiche produit AVANT son
    passage en « SAV » (statut produit existant réutilisé, décision PO D4), afin
    de le restaurer à la clôture — sauf si le produit est encore engagé dans un
    AUTRE dossier actif (cadrage §3.6). Écriture et restauration : cas d'usage S2.
    """

    __tablename__ = "rma_items"
    __table_args__ = (
        UniqueConstraint("rma_case_id", "serial_normalized", name="uq_rma_items_case_serial"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rma_case_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("rma_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("Serial_Number.id", ondelete="SET NULL")
    )
    serial_normalized: Mapped[str | None] = mapped_column(String(100), index=True)
    bundle_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("bundles.id", ondelete="SET NULL")
    )
    declared_fault: Mapped[str | None] = mapped_column(Text)
    diagnosis: Mapped[str | None] = mapped_column(Text)
    action_taken: Mapped[str | None] = mapped_column(Text)
    result: Mapped[str | None] = mapped_column(String(200))
    cosmetic_state: Mapped[str | None] = mapped_column(String(200))
    accessories: Mapped[str | None] = mapped_column(Text)
    received_at: Mapped[datetime | None] = mapped_column(DateTime)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime)
    technician_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    technician_username: Mapped[str | None] = mapped_column(String(100))
    previous_product_status: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class RmaEvent(Base):
    """Journal d'un dossier SAV — table **APPEND-ONLY**.

    Une ligne par fait métier (``event_type`` ∈
    ``app.domain.rma.constants.EVENT_TYPES``). INVARIANT DU MODULE : cette table
    ne connaît ni mise à jour ni suppression. Le repository n'expose donc QUE
    ``add_event`` et des lectures — aucune méthode d'update/delete ne doit y être
    ajoutée par un lot ultérieur (même patron que ``portal_audit_logs`` et
    ``controles_qualite_historique``). Corriger un événement erroné, c'est en
    écrire un nouveau.

    ``old_values`` / ``new_values`` / ``event_metadata`` sont des documents JSON
    sérialisés en TEXT (pas de type JSON natif : le dépôt vise MariaDB en prod ET
    SQLite en test). Ils ne doivent JAMAIS contenir de secret ni de donnée
    personnelle superflue — la rédaction reste à la charge de l'appelant (S2).

    ``username`` et ``role`` sont dénormalisés à l'écriture : un journal doit
    rester interprétable après suppression du compte ou changement de rôle.
    """

    __tablename__ = "rma_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rma_case_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("rma_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rma_item_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("rma_items.id", ondelete="SET NULL")
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    username: Mapped[str | None] = mapped_column(String(100))
    role: Mapped[str | None] = mapped_column(String(50))
    description: Mapped[str | None] = mapped_column(String(500))
    old_values: Mapped[str | None] = mapped_column(Text)
    new_values: Mapped[str | None] = mapped_column(Text)
    # ``metadata`` est un nom RÉSERVÉ par SQLAlchemy Declarative (attribut de
    # ``Base``) : la colonne s'appelle donc ``event_metadata``, côté modèle
    # comme côté base, pour qu'il n'y ait pas deux noms à retenir.
    event_metadata: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )


class RmaComment(Base):
    """Commentaire d'un dossier SAV, interne ou visible par le client.

    ``visibility`` ∈ {``internal``, ``customer``}. INVARIANT DE LA MISSION : un
    commentaire ``internal`` n'est JAMAIS exposé au client — ni sur la page
    publique par token (S5), ni dans une projection miroir. Le filtrage est de la
    responsabilité des lectures publiques ; le stockage, lui, ne fait aucune
    distinction.

    Suppression LOGIQUE uniquement (décision PO D7) : ``deleted_at`` est
    horodaté, la ligne reste en base — un fil de discussion SAV est une pièce du
    dossier, pas un brouillon.
    """

    __tablename__ = "rma_comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rma_case_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("rma_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    author_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    author_username: Mapped[str | None] = mapped_column(String(100))
    content: Mapped[str | None] = mapped_column(Text)
    visibility: Mapped[str] = mapped_column(String(10), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)


class RmaAttachment(Base):
    """Pièce jointe d'un dossier SAV (photo ou document), stockée EN BASE.

    Même choix que ``DeliveryNotePhoto`` et que le PDF de procédure QC : le
    contenu binaire vit dans la base, pas sur le disque. Le conteneur applicatif
    est read-only, aucun chemin de fichier n'est donc manipulable (pas de
    traversée de répertoire possible par construction) et la sauvegarde
    quotidienne couvre les pièces jointes sans dispositif supplémentaire.

    ⚠️ PIÈGE CONNU : ``LargeBinary`` seul se traduit par un BLOB MariaDB limité à
    **64 Ko** — largement insuffisant pour une photo. La variante ``LONGBLOB`` est
    donc EXPLICITE (cf. migration 0020, qui a dû corriger exactement ce défaut sur
    le PDF de procédure QC). Un test stocke puis relit > 64 Ko sur MariaDB réelle
    pour verrouiller ce point.

    Ce lot stocke le contenu BRUT : vérification des magic bytes, quotas et types
    autorisés sont explicitement REPORTÉS en S2 (aucune surface d'upload n'existe
    avant). Suppression LOGIQUE (``deleted_at``, décision PO D7).
    """

    __tablename__ = "rma_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rma_case_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("rma_cases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rma_item_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("rma_items.id", ondelete="SET NULL")
    )
    content: Mapped[bytes] = mapped_column(
        LargeBinary().with_variant(mysql.LONGBLOB(), "mysql"), nullable=False
    )
    content_type: Mapped[str | None] = mapped_column(String(100))
    filename: Mapped[str | None] = mapped_column(String(200))
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    visibility: Mapped[str] = mapped_column(String(10), nullable=False)
    uploaded_by_user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="SET NULL")
    )
    uploaded_by_username: Mapped[str | None] = mapped_column(String(100))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, default=utc_now, server_default=text("CURRENT_TIMESTAMP")
    )
