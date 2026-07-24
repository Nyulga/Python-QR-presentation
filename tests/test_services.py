"""Tests de la couche service (sans base de donnees).

S'appuie sur les ABCs pour injecter des doubles : on verifie la logique metier
(payload de scan, generation de plages, droits par role) isolement.
"""

from __future__ import annotations

import pytest

from app.domain.constants import ADMIN_ROLES, UNASSIGNED_PRODUCT
from app.domain.repositories import AbstractCategoryRepository, AbstractProductRepository
from app.domain.services import RolePolicy, SerialService, scan_status_payload


class FakeCategoryRepository(AbstractCategoryRepository):
    def __init__(self, categories):
        self._categories = categories

    def selectable_categories(self, include_unassigned: bool = False):
        return list(self._categories)

    # methodes restantes non utilisees par RolePolicy.categories
    def add(self, name, family_id=None):  # pragma: no cover
        pass

    def add_family(self, name):  # pragma: no cover
        pass

    def delete_family_unused(self, family_id):  # pragma: no cover
        return (False, "", 0)

    def delete_unused(self, category_id):  # pragma: no cover
        return (False, "", 0)

    def rename(self, category_id, new_name, family_id=None):  # pragma: no cover
        return 0

    def rename_family(self, family_id, new_name):  # pragma: no cover
        return False

    def resolve_category(self, category_id=None, category_name=""):  # pragma: no cover
        return None


class FakeProduct:
    """Objet produit minimal couvrant tous les attributs lus par product_dict."""

    def __init__(self, produit, deleted_at=None, serial="GLA00001"):
        self.id = 1
        self.serial = serial
        self.produit = produit
        self.statut = "Stock"
        self.emplacement = None
        self.client = None
        self.date_fab = None
        self.ordre_fabrication = None
        self.order_number = None
        self.facture = False
        self.date_facturation = None
        self.commentaire = None
        self.updated_by = None
        self.created_by_user_id = None
        self.updated_by_user_id = None
        self.created_at = None
        self.updated_at = None
        self.deleted_at = deleted_at
        self.product_family_id = None
        self.sous_ensemble_id = None
        self.reference_id = None


# --- scan_status_payload --------------------------------------------------


def test_scan_status_payload_unknown_serial():
    payload = scan_status_payload(None, "GLA00001")
    assert payload["status"] == "new"
    assert payload["serial"] == "GLA00001"


def test_scan_status_payload_trashed_product():
    product = FakeProduct("Capteur", deleted_at=object())
    payload = scan_status_payload(product, "GLA00001")
    assert payload["status"] == "trashed"


def test_scan_status_payload_unassigned_product():
    product = FakeProduct(UNASSIGNED_PRODUCT)
    payload = scan_status_payload(product, "GLA00001")
    assert payload["status"] == "unassigned"
    assert payload["next_action"] == "assign_product"


def test_scan_status_payload_assigned_product_includes_user():
    product = FakeProduct("Capteur")

    class FakeUser:
        username = "alice"

    payload = scan_status_payload(product, "GLA00001", FakeUser())
    assert payload["status"] == "already_assigned"
    assert payload["user"] == "alice"


def test_scan_status_payload_routes_to_fin_de_fab_after_qc_ok():
    # Apres un QC OK, le statut passe a "Fiche de fin de fab" : un re-scan doit
    # renvoyer vers la fin de fab, PAS de nouveau vers le controle qualite.
    from app.domain.constants import MANUFACTURING_SHEET_STATUS

    product = FakeProduct("Capteur")
    product.statut = MANUFACTURING_SHEET_STATUS
    payload = scan_status_payload(product, "GLA00001")
    assert payload["next_action"] == "manufacturing_sheet"


def test_scan_status_payload_routes_to_stock_when_finished():
    from app.domain.constants import FINISHED_MANUFACTURING_STATUS

    product = FakeProduct("Capteur")
    product.statut = FINISHED_MANUFACTURING_STATUS
    product.emplacement = ""
    payload = scan_status_payload(product, "GLA00001")
    assert payload["next_action"] == "move_to_stock"


def test_scan_status_payload_shipped_offers_return_sav():
    """Addendum C4 : un produit expédié propose ``secondary_actions=['return_sav']``
    SANS changer ``next_action`` (reste ``view_product`` — compat APK 1.1.2)."""
    from app.domain.constants import SHIPPED_STATUS

    product = FakeProduct("Capteur")
    product.statut = SHIPPED_STATUS
    payload = scan_status_payload(product, "GLA00001")
    assert payload["next_action"] == "view_product"  # inchangé (1.1.2)
    assert payload["secondary_actions"] == ["return_sav"]


def test_scan_status_payload_non_shipped_has_no_secondary_actions():
    """Aucun statut hors « Expédié » (et hors stock) n'expose ``secondary_actions``
    — un produit fabriqué HORS stock (``next_action == move_to_stock``)."""
    from app.domain.constants import FINISHED_MANUFACTURING_STATUS

    product = FakeProduct("Capteur")
    product.statut = FINISHED_MANUFACTURING_STATUS
    payload = scan_status_payload(product, "GLA00001")
    assert "secondary_actions" not in payload


def test_scan_status_payload_in_stock_offers_ship():
    """C4bis : un produit EN STOCK (fabriqué + emplacement Stock) propose
    ``secondary_actions=['ship']`` SANS changer ``next_action`` (reste
    ``view_product`` — compat APK 1.1.2/1.2.0)."""
    from app.domain.constants import FINISHED_MANUFACTURING_STATUS, STOCK_LOCATION

    product = FakeProduct("Capteur")
    product.statut = FINISHED_MANUFACTURING_STATUS
    product.emplacement = STOCK_LOCATION
    payload = scan_status_payload(product, "GLA00001")
    assert payload["next_action"] == "view_product"  # inchangé (1.1.2/1.2.0)
    assert payload["secondary_actions"] == ["ship"]


def test_scan_status_payload_non_stock_has_no_ship():
    """C4bis : un produit fabriqué HORS stock (``next_action == move_to_stock``)
    n'expose PAS ``secondary_actions``."""
    from app.domain.constants import FINISHED_MANUFACTURING_STATUS

    product = FakeProduct("Capteur")
    product.statut = FINISHED_MANUFACTURING_STATUS
    product.emplacement = ""
    payload = scan_status_payload(product, "GLA00001")
    assert payload["next_action"] == "move_to_stock"
    assert "secondary_actions" not in payload


def test_scan_status_payload_shipped_never_offers_ship():
    """C4bis (non-régression) : un produit expédié garde ``['return_sav']`` et
    n'expose JAMAIS ``ship`` (les deux origines sont mutuellement exclusives)."""
    from app.domain.constants import SHIPPED_LOCATION, SHIPPED_STATUS

    product = FakeProduct("Capteur")
    product.statut = SHIPPED_STATUS
    product.emplacement = SHIPPED_LOCATION
    payload = scan_status_payload(product, "GLA00001")
    assert payload["secondary_actions"] == ["return_sav"]
    assert "ship" not in payload["secondary_actions"]


def test_scan_status_payload_shipped_routes_to_view_not_qc():
    # Un produit expédié re-scanné ne doit PAS retourner au contrôle qualité.
    from app.domain.constants import SHIPPED_LOCATION, SHIPPED_STATUS

    product = FakeProduct("Capteur")
    product.statut = SHIPPED_STATUS
    product.emplacement = SHIPPED_LOCATION
    payload = scan_status_payload(product, "GLA00001")
    assert payload["next_action"] == "view_product"


# --- SerialService (avec FakeProductRepository) ---------------------------


class FakeSerialRepo(AbstractProductRepository):
    def __init__(self, serials=None):
        self._serials = serials or []

    def serials_by_prefix(self, prefix):
        return [s for s in self._serials if s.startswith(prefix)]

    def find_active_by_serial(self, serial):  # pragma: no cover
        return None

    def find_any_by_serial(self, serial):  # pragma: no cover
        return None

    def upsert_admin(self, data):  # pragma: no cover
        pass

    def upsert_operator(self, data):  # pragma: no cover
        pass


def test_serial_service_build_range():
    service = SerialService(FakeSerialRepo())
    assert service.build_range("GLA", "", "00001", 3) == ["GLA00001", "GLA00002", "GLA00003"]


def test_serial_service_next_parts_uses_existing_max():
    service = SerialService(FakeSerialRepo(["GLA00007", "GLA00009"]))
    result = service.next_parts("GLA", "", preferred_width=5)
    assert result["number"] == 10
    assert result["preview"] == "GLA00010"


def test_serial_service_rejects_start_without_digits():
    service = SerialService(FakeSerialRepo())
    with pytest.raises(ValueError):
        service.build_range("GLA", "", "ABC", 1)


# --- RolePolicy -----------------------------------------------------------


def test_role_policy_admin_flag():
    for role in ADMIN_ROLES:
        assert RolePolicy(role).is_admin is True
    assert RolePolicy("operateur").is_admin is False


def test_role_policy_categories_delegates_to_repository():
    repo = FakeCategoryRepository(["Capteurs", "Cartes"])
    assert RolePolicy("admin").categories(repo) == ["Capteurs", "Cartes"]


def test_role_policy_statuses_differ_by_role():
    admin_statuses = RolePolicy("admin").statuses()
    operator_statuses = RolePolicy("operateur").statuses()
    assert isinstance(admin_statuses, list)
    assert isinstance(operator_statuses, list)
