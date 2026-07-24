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

from collections.abc import Callable

from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import InstrumentedAttribute, Session

from app.domain.constants import (
    BUNDLE_SERIAL_PREFIX,
    DELIVERY_NOTE_SERIAL_PREFIX,
    MANUFACTURING_SHEET_SERIAL_PREFIX,
)
from app.domain.models import (
    Bundle,
    DeliveryNote,
    DocumentCounter,
    ManufacturingSheet,
    RmaCase,
)
from app.domain.rma.numbering import (
    extract_number_value,
    format_rma_number,
    rma_counter_key,
    rma_number_prefix,
)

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

# Moteurs sur lesquels la ligne compteur manquante est creee par une
# transaction AUTONOME (connexion dediee), cf. ``_initialize``. Ailleurs
# (SQLite des tests), le motif historique du savepoint suffit : il n'y a pas de
# concurrence reelle a arbitrer.
_AUTONOMOUS_BOOTSTRAP_DIALECTS: frozenset[str] = frozenset({"mysql", "mariadb"})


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
        row = self._lock_counter(counter_key) if self._counter_exists(counter_key) else None
        if row is None:
            # Demarrage a froid : ligne absente. En production la migration 0022
            # seme les trois compteurs, ce chemin ne sert donc qu'aux bases
            # creees par ``Base.metadata.create_all`` (fixtures de test) ou a la
            # toute premiere utilisation. Valeur initiale = max suffixe numerique
            # existant + 1, pour ne jamais reprendre un numero deja attribue.
            row = self._initialize(
                counter_key,
                lambda: self._max_existing_number(model, serial_column, prefix) + 1,
            )
        number = int(row.next_value)
        row.next_value = number + 1
        self.db.flush()
        return f"{prefix}{number:06d}"

    def reserve_next_rma_number(self, year: int) -> str:
        """Reserve et renvoie le prochain numero de dossier SAV de l'annee ``year``.

        Format ``RMA-AAAA-XXXXXX`` (cf. ``app/domain/rma/numbering.py``). Meme
        mecanisme de verrou que ``reserve_next_serial`` — ``SELECT ... FOR
        UPDATE`` sur la ligne compteur, dans la transaction de l'appelant, aucun
        ``commit`` ici — a une difference pres : **une ligne de compteur PAR
        ANNEE** (cle ``rma_2026``, ``rma_2027``...). Le reset annuel exige par la
        decision PO D5 est donc un effet naturel du changement de cle, pas une
        remise a zero programmee : le premier dossier de chaque annee obtient
        ``RMA-AAAA-000001``.

        ``year`` est un PARAMETRE, jamais ``date.today()`` : l'horloge appartient
        a l'appelant (cas d'usage S2), ce qui rend le passage d'annee testable
        sans figer le temps.

        Precondition : ``year`` sur 4 chiffres (sinon ``InvalidRmaNumberError``).
        Effet de bord : ecriture BD (creation/incrementation du compteur) via
        ``flush``. Le registre ``_DOCUMENT_TYPES`` (BL/FAB/BDL) n'est pas
        concerne : ces compteurs restent strictement inchanges.
        """
        counter_key = rma_counter_key(year)
        row = self._lock_counter(counter_key) if self._counter_exists(counter_key) else None
        if row is None:
            # Demarrage a froid : premiere reservation de l'annee. Contrairement
            # aux compteurs BL/FAB/BDL, la migration ne peut RIEN semer ici (les
            # annees futures n'existent pas encore au moment du deploiement) :
            # ce chemin est donc le chemin NORMAL de chaque 1er janvier, pas un
            # cas de repli. Valeur initiale = max des numeros de CETTE annee
            # deja presents + 1 (0 + 1 = 1 sur une annee vierge), pour ne jamais
            # reprendre un numero apres une restauration de la table compteur.
            row = self._initialize(counter_key, lambda: self._max_existing_rma_number(year) + 1)
        number = int(row.next_value)
        row.next_value = number + 1
        self.db.flush()
        return format_rma_number(year, number)

    def _lock_counter(self, counter_key: str) -> DocumentCounter | None:
        """Verrouille (``FOR UPDATE``) et renvoie la ligne compteur, ou ``None``.

        ⚠️ ``with_for_update`` est un no-op sur SQLite : la serialisation reelle
        de deux reservations concurrentes ne peut se prouver que sur MariaDB
        (cf. les tests marques ``concurrency``).
        """
        return self.db.execute(
            select(DocumentCounter)
            .where(DocumentCounter.counter_key == counter_key)
            .with_for_update()
        ).scalar_one_or_none()

    def _counter_exists(self, counter_key: str) -> bool:
        """Lecture NON VERROUILLANTE de l'existence de la ligne compteur.

        ⚠️ L'ordre compte : ce test precede volontairement tout
        ``SELECT ... FOR UPDATE``. Sur InnoDB, un ``FOR UPDATE`` qui ne trouve
        RIEN pose un verrou d'intervalle (gap lock) sur la place vide de la cle —
        verrou tenu jusqu'au commit de l'appelant, qui bloquerait alors toute
        creation de cette ligne, y compris celle faite par la transaction
        autonome de ``_initialize`` (auto-blocage garanti). Une lecture simple,
        elle, ne verrouille rien.
        """
        return (
            self.db.execute(
                select(DocumentCounter.counter_key).where(
                    DocumentCounter.counter_key == counter_key
                )
            ).scalar_one_or_none()
            is not None
        )

    def _initialize(self, counter_key: str, seed_factory: Callable[[], int]) -> DocumentCounter:
        """Cree la ligne compteur initialisee au max existant + 1, puis la relit
        sous verrou. Tolere une creation CONCURRENTE de la meme ligne.

        ``seed_factory`` calcule la valeur initiale : suffixe numerique maximal
        des serials existants pour BL/FAB/BDL, plus grand numero de l'annee pour
        les dossiers SAV. Appele UNE seule fois, avant l'insertion.

        ⚠️ POURQUOI UNE TRANSACTION AUTONOME SUR MARIADB (lot SAV S1) :
        l'implementation d'origine inserait la ligne dans un ``begin_nested()``
        (SAVEPOINT) et rattrapait l'``IntegrityError`` du perdant. Ce motif tient
        tant que le demarrage a froid est RARE — pour BL/FAB/BDL, la migration
        0022 seme les trois lignes, le chemin ne sert donc qu'aux fixtures de
        test. Il ne tient PLUS pour les compteurs annualises du SAV, ou le
        demarrage a froid est le chemin NORMAL de chaque 1er janvier. Mesure sur
        rafale reelle (16 threads, 2 millesimes neufs, MariaDB 11.4) :
          - savepoint + IntegrityError : 7 echecs / 16 (« SAVEPOINT
            sa_savepoint_1 does not exist » — InnoDB avait annule la transaction
            ENTIERE du perdant, savepoint compris) ;
          - ``INSERT IGNORE`` dans la transaction de l'appelant : 3 echecs / 16
            (deadlock 1213 entre verrous d'intention d'insertion et ``FOR
            UPDATE``) ;
          - transaction AUTONOME (ci-dessous) : 0 echec / 16.
        La ligne compteur est donc creee sur une CONNEXION DEDIEE, validee
        immediatement, puis relue sous verrou par l'appelant — qui trouve alors
        une ligne EXISTANTE et retombe sur le chemin chaud, celui que le verrou
        ``FOR UPDATE`` serialise proprement.

        Cela ne contrevient PAS a la regle « aucun commit dans un repository » :
        le commit porte sur une connexion SEPAREE et sur une donnee purement
        technique (l'amorce du compteur, exactement ce que fait la migration
        0022 pour les autres types). La transaction de l'appelant n'est ni
        validee ni modifiee ; si elle echoue ensuite, seule subsiste une ligne
        compteur amorcee — un trou de numerotation, jamais une reutilisation.
        """
        seed = seed_factory()
        if self.db.get_bind().dialect.name in _AUTONOMOUS_BOOTSTRAP_DIALECTS:
            self._bootstrap_counter_row(counter_key, seed)
        else:
            # SQLite (fixtures de test) : pas de concurrence reelle a arbitrer,
            # et une connexion separee y partagerait la base memoire de
            # l'appelant (StaticPool) — donc son commit. On garde strictement le
            # motif historique.
            try:
                with self.db.begin_nested():
                    self.db.add(DocumentCounter(counter_key=counter_key, next_value=seed))
                    self.db.flush()
            except IntegrityError:
                # Une transaction concurrente vient de creer la ligne : le
                # savepoint est annule, on la relit simplement sous verrou.
                pass
        return self.db.execute(
            select(DocumentCounter)
            .where(DocumentCounter.counter_key == counter_key)
            .with_for_update()
        ).scalar_one()

    def _bootstrap_counter_row(self, counter_key: str, seed: int) -> None:
        """Amorce la ligne compteur sur une connexion DEDIEE, validee aussitot.

        ``INSERT IGNORE`` : si une autre transaction autonome vient de creer la
        meme ligne, l'insertion ne fait rien et ne leve pas — la valeur d'amorce
        du gagnant fait foi (les deux calculent le meme ``MAX + 1``).
        """
        engine = self.db.get_bind().engine
        with engine.connect() as connection, connection.begin():
            connection.execute(
                insert(DocumentCounter)
                .prefix_with("IGNORE")
                .values(counter_key=counter_key, next_value=seed)
            )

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

    def _max_existing_rma_number(self, year: int) -> int:
        """Plus grand rang deja attribue parmi les dossiers ``RMA-{year}-...``.

        Meme principe que ``_max_existing_number`` (parse en Python, portable
        SQLite/MariaDB) : on filtre en SQL sur le prefixe de l'annee puis on
        relit chaque numero via la regle du domaine. Une ligne malformee ou
        d'une autre annee est IGNOREE (``extract_number_value`` renvoie
        ``None``) : une donnee aberrante ne doit pas empecher l'ouverture d'un
        nouveau dossier. 0 si l'annee est vierge.
        """
        prefix = rma_number_prefix(year)
        best = 0
        for number in self.db.execute(
            select(RmaCase.rma_number).where(RmaCase.rma_number.like(f"{prefix}%"))
        ).scalars():
            value = extract_number_value(number, year)
            if value is not None:
                best = max(best, value)
        return best
