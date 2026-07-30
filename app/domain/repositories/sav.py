"""Repository des demandes SAV."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import Session

from app.domain.models import (
    SavRequest,
)

class SavRepository:
    """Demandes SAV creees depuis la fiche publique."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, data: dict[str, Any]) -> None:
        self.db.execute(
            mysql_insert(SavRequest).values(
                serial=data["serial"],
                nom=data["nom"],
                email=data["email"],
                telephone=data.get("telephone") or None,
                probleme=data["probleme"],
                statut="nouvelle",
            )
        )

    # ------------------------------------------------------------------
    # Lecture / mutation ponctuelle (lot S2 — conversion demande -> dossier RMA)
    # Aucun ``commit`` ici (transaction portee par le cas d'usage).
    # ------------------------------------------------------------------
    def get(self, demande_id: int) -> SavRequest | None:
        """Demande SAV par identifiant, ou ``None``."""
        return self.db.get(SavRequest, demande_id)

    def get_for_update(self, demande_id: int) -> SavRequest | None:
        """Demande SAV VERROUILLÉE en base (``SELECT … FOR UPDATE``), ou ``None``.

        Garde anti-double-conversion (lot S8) : deux conversions concurrentes de
        la MÊME demande se sérialisent sur ce verrou de ligne, la seconde
        constate alors le dossier déjà créé et refuse — au lieu de produire un
        second dossier RMA pour la même demande.

        ⚠️ SQLite (tests unitaires) IGNORE ``FOR UPDATE`` : la preuve de
        sérialisation se fait sur MariaDB réelle (test marqué ``concurrency``).

        ``populate_existing`` : si la demande traînait déjà dans l'identity map
        (chargée plus tôt dans la même requête), l'ORM renverrait l'objet
        mémorisé SANS rafraîchir ses attributs — le verrou serait bien pris, mais
        les valeurs lues seraient périmées. Défense en profondeur : la garde
        elle-même ne s'appuie pas sur ces attributs (cf. ``convert_demande_to_case``).
        """
        return self.db.scalar(
            select(SavRequest)
            .where(SavRequest.id == demande_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    # ------------------------------------------------------------------
    # Relève de la boîte aux lettres PORTAIL (lot S8)
    # ------------------------------------------------------------------
    def find_collected_from_portal(
        self, *, serial: str, email: str, created_at: datetime
    ) -> SavRequest | None:
        """Ligne déjà créée par la relève pour CETTE demande portail, ou ``None``.

        ⚠️ Clé d'idempotence de la relève, et son unique raison d'être : deux
        bases, donc pas de transaction distribuée. Si le processus meurt entre
        l'écriture ici et le marquage ``collected`` côté portail, la relève est
        rejouée — elle doit alors RETROUVER sa ligne au lieu d'en créer une
        seconde.

        La clé est ``(serial, email, created_at)`` parce que la base principale
        n'a AUCUNE colonne libre pour porter la référence portail et qu'aucune
        migration hors chaîne portail n'est autorisée dans ce lot :
        ``created_at`` est recopié TEL QUEL depuis ``portal_sav_requests
        .submitted_at`` (horloge applicative, UTC naïf), ce qui rend le triplet
        déterministe. Limite ASSUMÉE et déclarée : deux demandes du même
        contact, sur le même produit, à la même SECONDE (``DATETIME`` sans
        fraction) seraient confondues — un cas que le quota par compte et le
        rate-limit rendent inatteignable en pratique.
        """
        return self.db.scalar(
            select(SavRequest)
            .where(
                SavRequest.serial == serial,
                SavRequest.email == email,
                SavRequest.created_at == created_at,
            )
            .limit(1)
        )

    def create_from_portal(
        self,
        *,
        serial: str,
        nom: str,
        email: str,
        telephone: str | None,
        probleme: str,
        created_at: datetime,
    ) -> SavRequest:
        """Crée la ligne ``demandes_sav`` d'une demande portail relevée.

        Distincte de ``create`` : l'horodatage est IMPOSÉ (celui du dépôt côté
        portail, pas celui de la relève — sinon la demande semblerait arrivée
        au moment où l'intranet a regardé sa boîte, et la clé d'idempotence
        ci-dessus ne tiendrait pas), et l'objet créé est retourné pour que
        l'appelant dispose de son identifiant. Statut ``nouvelle`` : une demande
        relevée n'est pas convertie — c'est toute la décision D9.

        ``flush`` seulement : la transaction appartient au cas d'usage.
        """
        demande = SavRequest(
            serial=serial,
            nom=nom,
            email=email,
            telephone=telephone or None,
            probleme=probleme,
            statut="nouvelle",
            created_at=created_at,
        )
        self.db.add(demande)
        self.db.flush()
        return demande

    # ------------------------------------------------------------------
    # Lecture — liste paginee/filtrable (lot S3b, patron ``error_log``)
    # ------------------------------------------------------------------
    def _filtered(self, *, statut: str = ""):
        """``SELECT`` filtre commun a ``count`` et ``list_recent``.

        Un ``statut`` vide = « tous » (option par defaut du select HTML). Le
        controle du vocabulaire (ENUM ``nouvelle``/``en_cours``/``terminee``/
        ``annulee``) appartient a l'appelant : ce repository applique ce qu'on
        lui donne.
        """
        stmt = select(SavRequest)
        if statut:
            stmt = stmt.where(SavRequest.statut == statut)
        return stmt

    def count(self, *, statut: str = "") -> int:
        """Nombre de demandes correspondant au filtre (pagination). Lecture seule."""
        stmt = self._filtered(statut=statut).order_by(None)
        return int(self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)

    def list_recent(
        self, limit: int = 50, offset: int = 0, *, statut: str = ""
    ) -> list[SavRequest]:
        """Page de demandes, de la plus recente a la plus ancienne. Lecture seule.

        ``limit`` est borne a [1, 200] et ``offset`` a >= 0 : une URL forgee ne
        peut ni demander une page geante ni un decalage negatif.
        """
        stmt = (
            self._filtered(statut=statut)
            .order_by(SavRequest.created_at.desc(), SavRequest.id.desc())
            .limit(max(1, min(int(limit or 50), 200)))
            .offset(max(0, int(offset or 0)))
        )
        return list(self.db.execute(stmt).scalars())

    def set_status(self, demande_id: int, statut: str) -> bool:
        """Change le statut d'une demande (``nouvelle`` -> ``en_cours`` a la
        conversion). Retourne ``False`` si la demande n'existe pas.

        La valeur ``statut`` doit appartenir au vocabulaire de la colonne ENUM
        (``nouvelle``/``en_cours``/``terminee``/``annulee``) : le controle du
        vocabulaire est fait par le cas d'usage appelant.
        """
        demande = self.db.get(SavRequest, demande_id)
        if demande is None:
            return False
        demande.statut = statut
        self.db.flush()
        return True
