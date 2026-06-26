"""Constantes metier partagees."""

import unicodedata

UNASSIGNED_PRODUCT = "Numéro de série non affecté"
UNASSIGNED_STATUS = "Non affecte"
FINISHED_MANUFACTURING_STATUS = "Fin de fabrication"
MANUFACTURING_SHEET_STATUS = "Fiche fin fabrication"
QUALITY_IN_PROGRESS_STATUS = "Controle qualite"
NON_CONFORMING_STATUS = "Non conforme"
STOCK_STATUS = "Stock"
MISSING_ARTICLE_CHOICE = "Article non cree"
MISSING_ARTICLE_SENTINEL = "__missing_article__"

# Prefixe du numero de serie d'une fiche de fin de fabrication persistee.
MANUFACTURING_SHEET_SERIAL_PREFIX = "FAB"

ADMIN_ROLES = ("superadmin", "admin")
SCAN_ROLES = ("superadmin", "admin", "operateur")

ADMIN_STATUSES = (
    UNASSIGNED_STATUS,
    MANUFACTURING_SHEET_STATUS,
    FINISHED_MANUFACTURING_STATUS,
    QUALITY_IN_PROGRESS_STATUS,
    NON_CONFORMING_STATUS,
    STOCK_STATUS,
    "Vendu",
    "Installé",
    "SAV",
    "Réparé",
    "Réformé",
)
OPERATOR_STATUSES = (
    UNASSIGNED_STATUS,
    MANUFACTURING_SHEET_STATUS,
    FINISHED_MANUFACTURING_STATUS,
    QUALITY_IN_PROGRESS_STATUS,
    NON_CONFORMING_STATUS,
    STOCK_STATUS,
    "Contrôle OK",
    "À vérifier",
    "SAV",
    "Réparé",
)

QUALITY_PENDING = "en_attente"
QUALITY_OK = "ok"
QUALITY_KO = "ko"

QUALITY_RESULT_LABELS = {
    QUALITY_PENDING: "A controler",
    QUALITY_OK: "Controle OK",
    QUALITY_KO: "Non conforme",
}


def normalized_choice(value: object) -> str:
    raw = str(value or "").strip().lower()
    return "".join(
        char
        for char in unicodedata.normalize("NFKD", raw)
        if not unicodedata.combining(char)
    )


def is_missing_article_choice(value: object) -> bool:
    normalized = normalized_choice(value)
    return (
        normalized == MISSING_ARTICLE_SENTINEL
        or normalized.startswith("article non cr")
        or normalized.startswith("sous-ensemble non cr")
    )
