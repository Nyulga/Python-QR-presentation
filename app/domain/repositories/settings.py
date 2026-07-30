"""Repository des parametres applicatifs (facade KV + accessors generaux).

AppSettingRepository fournit l'acces cle/valeur generique (get/set) et agrege par
heritage les concerns specialises (1 responsabilite par fichier) :
- app_setting_ui_text.py        : libelles d'interface (cascade + cache)
- app_setting_mirror_sync.py    : parametres de synchronisation miroir
- app_setting_public_sheet.py   : parametres de la fiche publique
- app_setting_product_fields.py : configuration des champs produit
API publique inchangee : tout reste accessible via ``AppSettingRepository(db)``.
"""

from __future__ import annotations


from sqlalchemy import func, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import Session

from app.domain.constants import (
    PACKING_LIST_CODE_FORMAT_SETTING,
    normalize_packing_list_code_format,
)
from app.domain.models import (
    AppSetting,
    User,
)

from app.domain.repositories.app_setting_ui_text import AppUiTextMixin
from app.domain.repositories.app_setting_mirror_sync import MirrorSyncSettingsMixin
from app.domain.repositories.app_setting_public_sheet import PublicSheetSettingsMixin
from app.domain.repositories.app_setting_product_fields import ProductFieldConfigMixin


class AppSettingRepository(
    AppUiTextMixin,
    MirrorSyncSettingsMixin,
    PublicSheetSettingsMixin,
    ProductFieldConfigMixin,
):
    """Parametres editables depuis l'administration (voir mixins par concern)."""

    HOME_WELCOME_MESSAGE = "home_welcome_message"

    PUBLIC_BASE_URL = "public_base_url_override"

    # R-2 (lot G) : remontee de ``settings.public_sav_enabled`` dans les Reglages.
    # Suffixe ``_override`` comme PUBLIC_BASE_URL : le nom dit que la valeur
    # PRIME sur celle de l'environnement une fois ecrite.
    PUBLIC_SAV_ENABLED = "public_sav_enabled_override"

    DEFAULT_HOME_MESSAGE = "Bienvenue sur l'intranet Innled. Connecte-toi pour suivre les produits du jour."

    # LOT 4 (anti-énumération) : le lien QR public encode désormais le jeton
    # opaque (`/p/{public_token}`) et non plus le numéro de série. Cf.
    # app/domain/services/public_token.py.
    DEFAULT_QR_URL_TEMPLATE = "{mirror_base_url}/p/{public_token}"

    MAX_SETTING_LENGTH = 20000

    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, key: str, default: str = "") -> str:
        row = self.db.scalar(select(AppSetting).where(AppSetting.setting_key == key).limit(1))
        if row is None or not row.setting_value:
            return default
        return row.setting_value

    def home_welcome_message(self) -> str:
        return self.get(self.HOME_WELCOME_MESSAGE, self.DEFAULT_HOME_MESSAGE)

    def qr_url_template(self) -> str:
        return self.DEFAULT_QR_URL_TEMPLATE

    def public_base_url(self, env_fallback: str = "") -> str:
        """URL publique des fiches/QR : override saisi en base si present, sinon .env."""
        stored = str(self.get(self.PUBLIC_BASE_URL, "") or "").strip().rstrip("/")
        return stored or str(env_fallback or "").strip().rstrip("/")

    def set_public_base_url(self, value: str, user: User) -> None:
        self.set(self.PUBLIC_BASE_URL, str(value or "").strip().rstrip("/"), user)

    def public_sav_enabled(self, env_fallback: bool = False) -> bool:
        """Le formulaire public ``/sav`` est-il accessible SANS connexion ? (R-2)

        Meme regle que ``public_base_url`` ci-dessus, et elle est ECRITE parce que
        deux sources de verite sans regle est un defaut en soi :

          **la valeur en base GAGNE des qu'elle a ete ecrite une fois** ; la
          variable d'environnement (``APSYS_PUBLIC_SAV_ENABLED``) ne sert que de
          valeur INITIALE, tant qu'aucun enregistrement des Reglages n'a eu lieu.

        Tri-etat volontaire : le reglage absent (ou vide) veut dire « jamais
        renseigne » et non « decoche ». Sans cela, il serait impossible de
        distinguer une installation neuve — qui doit suivre son ``.env`` — d'une
        installation ou le responsable a deliberement decoche la case.

        ⚠️ Cet interrupteur ne gouverne PAS la copie vers le miroir : celle-ci
        depend de ``rma_public_enabled`` (cf. ``mirror_sync_settings``). Les deux
        sont distincts, cf. section 10 de docs/SAV_RMA.md.
        """

        stored = str(self.get(self.PUBLIC_SAV_ENABLED, "") or "").strip()
        if not stored:
            return bool(env_fallback)
        return stored == "1"

    def set_public_sav_enabled(self, value: bool, user: User) -> None:
        """Ecrit l'interrupteur en base. A partir de cet appel, l'environnement
        n'est plus consulte pour cette surface (cf. ``public_sav_enabled``)."""

        self.set(self.PUBLIC_SAV_ENABLED, "1" if value else "0", user)

    def packing_list_code_format(self) -> str:
        """Format du code machine de la packing list (``qr``/``code128``/``none``).

        Rendu NORMALISE : réglage absent ou valeur inconnue (base éditée à la
        main) → le défaut, jamais une exception.
        """

        return normalize_packing_list_code_format(self.get(PACKING_LIST_CODE_FORMAT_SETTING, ""))

    def set_packing_list_code_format(self, value: str, user: User) -> None:
        """Enregistre le format demandé, en refusant silencieusement l'inconnu.

        La normalisation à l'écriture garde la base propre ; celle de la lecture
        reste le filet de sécurité (base éditée hors application).
        """

        self.set(
            PACKING_LIST_CODE_FORMAT_SETTING,
            normalize_packing_list_code_format(value),
            user,
        )

    def set(self, key: str, value: str, user: User | None) -> None:
        clean_value = value.strip()[: self.MAX_SETTING_LENGTH]
        stmt = mysql_insert(AppSetting).values(
            setting_key=key,
            setting_value=clean_value,
            updated_by_user_id=user.id if user else None,
            updated_by_username=user.username if user else None,
            updated_at=func.now(),
        )
        stmt = stmt.on_duplicate_key_update(
            setting_value=stmt.inserted.setting_value,
            updated_by_user_id=stmt.inserted.updated_by_user_id,
            updated_by_username=stmt.inserted.updated_by_username,
            updated_at=func.now(),
        )
        self.db.execute(stmt)
