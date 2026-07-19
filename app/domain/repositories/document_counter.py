"""Reservation transactionnelle des numeros de documents metier.

Role du fichier : service commun de numerotation des documents (bons de
livraison, fiches de fin de fabrication, bundles).
Couche : infrastructure (repository — detail SQL, verrou de ligne).
Module metier : logistique / fabrication.

Durcissement C1 : remplace les trois generateurs ``COUNT(*)+1`` clones dans
``delivery_note.py`` / ``manufacturing_sheet.py`` / ``bundle.py``. Ces
generateurs (a) reutilisaient un numero apres suppression du dernier document
(le COUNT redescend) et (b) ne resistaient pas a la concurrence (deux
transactions lisant le meme COUNT produisaient un doublon ou une 500).

Principe : un compteur persistant (table ``document_counters``, une ligne par
type de document) verrouille par ``SELECT ... FOR UPDATE`` puis incremente,
DANS LA MEME transaction que la creation du document. La transaction est
possedee par la couche application (aucun ``commit`` ici, seulement des
``flush``) : le verrou est donc tenu jusqu'au ``commit`` applicatif, ce qui
serialise deux creations concurrentes. Un trou de numerotation apres rollback
est acceptable ; une REUTILISATION de numero ne l'est jamais.

Effets de bord : ecritures BD (creation/incrementation de la ligne compteur),
via ``flush`` uniquement — jamais de ``commit``.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.domain.constants import (
    BUNDLE_SERIAL_PREFIX,
    DELIVERY_NOTE_SERIAL_PREFIX,
    MANUFACTURING_SHEET_SERIAL_PREFIX,
)
from app.domain.models import Bundle, DeliveryNote, DocumentCounter, ManufacturingSheet

# Registre des types de documents numerotes : ``counter_key`` →
# (modele, colonne serial, prefixe). Le ``counter_key`` est la cle stable
# stockee en base (independante du prefixe d'affichage), ce qui permet de faire
# evoluer un prefixe sans casser la continuite du compteur.
_DOCUMENT_TYPES: dict[str, tuple[type, InstrumentedAttribute[str], str]] = {
    "delivery_note": (DeliveryNote, DeliveryNote.serial, DELIVERY_NOTE_SERIAL_PREFIX),
    "manufacturing_sheet": (
        ManufacturingSheet,
        ManufacturingSheet.serial,
        MANUFACTURING_SHEET_SERIAL_PREFIX,
    ),
    "bundle": (Bundle, Bundle.serial, BUNDLE_SERIAL_PREFIX),
}


class DocumentCounterRepository:
    """Attribue le prochain numero d'un document metier, sans reutilisation.

    Ne valide jamais la transaction (SKILL §10 : le ``commit`` appartient a la
    couche application). Le verrou pose par ``with_for_update`` est donc tenu
    jusqu'au ``commit`` de l'appelant.
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def reserve_next_serial(self, counter_key: str) -> str:
        """Reserve et renvoie le prochain numero de serie du type ``counter_key``.

        Format ``{prefixe}{n:06d}`` (au-dela de 999999 le format s'elargit
        naturellement, sans troncature). Verrouille la ligne du compteur
        (``SELECT ... FOR UPDATE``), lit ``next_value``, l'incremente et flush —
        le tout dans la transaction courante de l'appelant.

        Precondition : ``counter_key`` connu du registre ``_DOCUMENT_TYPES``.
        Effet de bord : ecriture BD (incrementation du compteur) via ``flush``.
        """
        model, serial_column, prefix = _DOCUMENT_TYPES[counter_key]
        row = self.db.execute(
            select(DocumentCounter)
            .where(DocumentCounter.counter_key == counter_key)
            .with_for_update()
        ).scalar_one_or_none()
        if row is None:
            # Demarrage a froid : ligne absente. En production la migration 0022
            # seme les trois compteurs, ce chemin ne sert donc qu'aux bases
            # creees par ``Base.metadata.create_all`` (fixtures de test) ou a la
            # toute premiere utilisation. Valeur initiale = max suffixe numerique
            # existant + 1, pour ne jamais reprendre un numero deja attribue.
            row = self._initialize(counter_key, model, serial_column, prefix)
        number = int(row.next_value)
        row.next_value = number + 1
        self.db.flush()
        return f"{prefix}{number:06d}"

    def _initialize(
        self,
        counter_key: str,
        model: type,
        serial_column: InstrumentedAttribute[str],
        prefix: str,
    ) -> DocumentCounter:
        """Cree la ligne compteur initialisee au max existant + 1, puis la relit
        sous verrou. Tolere une creation concurrente (``IntegrityError``)."""
        seed = self._max_existing_number(model, serial_column, prefix) + 1
        try:
            with self.db.begin_nested():
                self.db.add(DocumentCounter(counter_key=counter_key, next_value=seed))
                self.db.flush()
        except IntegrityError:
            # Une transaction concurrente vient de creer la ligne : le savepoint
            # est annule, on la relit simplement sous verrou ci-dessous.
            pass
        return self.db.execute(
            select(DocumentCounter)
            .where(DocumentCounter.counter_key == counter_key)
            .with_for_update()
        ).scalar_one()

    def _max_existing_number(
        self, model: type, serial_column: InstrumentedAttribute[str], prefix: str
    ) -> int:
        """Plus grand suffixe numerique des serials ``{prefix}NNNNNN`` existants.

        Parse en Python (portable SQLite/MariaDB) : lit les serials commencant
        par ``prefix``, garde le plus grand suffixe purement numerique. 0 si
        aucun. Sert uniquement au demarrage a froid (cf. ``_initialize``)."""
        prefix_len = len(prefix)
        best = 0
        for serial in self.db.execute(
            select(serial_column).where(serial_column.like(f"{prefix}%"))
        ).scalars():
            suffix = str(serial or "")[prefix_len:]
            if suffix.isdigit():
                best = max(best, int(suffix))
        return best
