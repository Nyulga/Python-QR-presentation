"""Repositories MySQL.

Chaque repository encapsule les requetes d'une table ou d'un agregat. Les
routes ne manipulent pas le SQL directement, ce qui facilite les controles de
securite et les futurs endpoints Android.

Ce paquet re-exporte toutes les classes publiques pour preserver les imports
historiques ``from app.domain.repositories import ...``.
"""

from app.domain.repositories.document_counter import DocumentCounterRepository
from app.domain.repositories.bundle import BundleRepository
from app.domain.repositories.base import (
    AbstractCategoryRepository,
    AbstractProductAlertRepository,
    AbstractProductFieldRepository,
    AbstractProductLogger,
    AbstractProductRepository,
    AbstractUserRepository,
    _bounded_int,
)
from app.domain.repositories.category import CategoryRepository
from app.domain.repositories.client import ClientRepository
from app.domain.repositories.delivery_note import DeliveryNoteRepository
from app.domain.repositories.commercial_reference import CommercialReferenceRepository
from app.domain.repositories.commercial_reference_publication import (
    CommercialReferencePublicationRepository,
)
from app.domain.repositories.nameplate import NameplateRepository
from app.domain.repositories.reference import ReferenceRepository
from app.domain.repositories.reference_publication import (
    DEFAULT_REFERENCE_PUBLICATION,
    ReferencePublicationRepository,
)
from app.domain.repositories.role import RoleRepository
from app.domain.repositories.error_log import ErrorLogRepository
from app.domain.repositories.idempotency import IdempotencyRepository
from app.domain.repositories.security_event import SecurityEventRepository
from app.domain.repositories.user_bug_report import UserBugReportRepository
from app.domain.repositories.layout import (
    PageModuleLayoutRepository,
    TableColumnLayoutRepository,
)
from app.domain.repositories.logger import ProductLogger
from app.domain.repositories.manufacturing_sheet import ManufacturingSheetRepository
from app.domain.repositories.shortcuts import (
    UserQuickViewRepository,
    UserShortcutRepository,
)
from app.domain.repositories.product import ProductRepository
from app.domain.repositories.product_mapper import product_dict
from app.domain.repositories.product_field import ProductFieldRepository
from app.domain.repositories.product_alert import ProductAlertRepository
from app.domain.repositories.quality import (
    QualityControlRepository,
    QualityControlRuleRepository,
    quality_control_dict,
)
from app.domain.repositories.rma import RmaRepository
from app.domain.repositories.sav import SavRepository
from app.domain.repositories.serial import SerialGenerationRepository
from app.domain.repositories.settings import AppSettingRepository
from app.domain.repositories.user import UserRepository, user_dict

__all__ = [
    "AbstractCategoryRepository",
    "BundleRepository",
    "AbstractProductAlertRepository",
    "AbstractProductFieldRepository",
    "AbstractProductLogger",
    "AbstractProductRepository",
    "AbstractUserRepository",
    "AppSettingRepository",
    "CategoryRepository",
    "ClientRepository",
    "CommercialReferencePublicationRepository",
    "CommercialReferenceRepository",
    "DeliveryNoteRepository",
    "DocumentCounterRepository",
    "ErrorLogRepository",
    "IdempotencyRepository",
    "ManufacturingSheetRepository",
    "PageModuleLayoutRepository",
    "ProductAlertRepository",
    "ProductFieldRepository",
    "ProductLogger",
    "ProductRepository",
    "QualityControlRepository",
    "QualityControlRuleRepository",
    "NameplateRepository",
    "DEFAULT_REFERENCE_PUBLICATION",
    "ReferencePublicationRepository",
    "ReferenceRepository",
    "RmaRepository",
    "RoleRepository",
    "SavRepository",
    "SecurityEventRepository",
    "SerialGenerationRepository",
    "TableColumnLayoutRepository",
    "UserBugReportRepository",
    "UserQuickViewRepository",
    "UserRepository",
    "UserShortcutRepository",
    "_bounded_int",
    "product_dict",
    "quality_control_dict",
    "user_dict",
]
