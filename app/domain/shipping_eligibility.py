"""Éligibilité à l'expédition : UN critère, tous les canaux (LOT H / D-4).

Avant ce lot, la décision « ce produit peut-il sortir de l'entreprise ? » n'était
prise qu'à l'AFFICHAGE : ``count_stock`` / ``stock_list`` filtraient la liste du
stock individuel (emplacement « Stock », statut ≠ « Non conforme » depuis v2.29.1,
non regroupé depuis v1.41.0) et ``stock_bundles`` filtrait celle des bundles. Les
routes d'expédition, elles, faisaient confiance à ce qui leur revenait : elles
dépliaient les bundles en numéros de série et appelaient ``ship`` sans rien
re-contrôler. Toute règle posée sur la liste était donc contournable par un simple
POST — page laissée ouverte, sélection devenue obsolète, canal futur, script.

Ce module est la **garde de dernier rang**, franchie par tous les canaux
d'expédition. Elle ne remplace pas les filtres de liste (qui restent la bonne
ergonomie : on ne propose pas ce qu'on refusera) — elle les rend opposables.

Le critère est celui du stock individuel, moins la clause « non regroupé » qui n'a
par construction pas de sens ici : produit **actif**, **emplacement « Stock »**,
statut **≠ « Non conforme »**. Deux verdicts, et un seul refuse :

- produit **déjà expédié** ⇒ ÉCARTÉ SANS BRUIT. Ce n'est pas une anomalie : un
  bundle partiellement expédié reste expédiable pour le reste, et ré-expédier ce
  qui est parti n'a aucun sens. C'est d'ailleurs ce que la docstring des deux
  routes annonçait déjà (« dépliés en leurs produits expédiables, statut ≠
  Expédié ») sans que le code ne le fasse ;
- tout le reste (introuvable, en corbeille, non conforme, hors stock) ⇒ **REFUS
  DU LOT ENTIER**, avec les numéros et les motifs. On ne trie pas en silence : un
  colis dont une pièce ne doit pas sortir ne part pas, et l'opérateur doit savoir
  laquelle. C'est la contrepartie de D-3 (un bundle contenant un produit non
  conforme disparaît de la liste) : ici on explique pourquoi.

Aucune écriture, aucune transaction : lecture pure. L'appelant traduit le refus
dans SON format (message sur redirection web, ``status=error`` mobile) — aucun
format d'erreur nouveau n'est introduit, le contrat de l'APK 1.2.1 est intact.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.constants import NON_CONFORMING_STATUS, SHIPPED_STATUS, STOCK_LOCATION
from app.domain.models import Product

MOTIF_INTROUVABLE = "produit introuvable"
MOTIF_CORBEILLE = "produit en corbeille"
MOTIF_NON_CONFORME = "produit non conforme"


@dataclass
class PreparationExpedition:
    """Ce qui part, ce qu'on écarte, ce qui bloque — pour les deux canaux.

    ``all_serials`` : les produits à expédier, dans l'ordre historique (produits
    libres cochés d'abord, puis les produits dépliés des bundles). ``serial_bundle``
    : produit → bundle d'origine, pour l'instantané du bon de livraison (premier
    bundle gagnant, comme avant). ``already_shipped`` : écartés sans bruit.
    ``blocked`` : ``(numéro, motif, bundle d'origine ou "")``.
    """

    all_serials: list[str] = field(default_factory=list)
    serial_bundle: dict[str, str] = field(default_factory=dict)
    already_shipped: list[str] = field(default_factory=list)
    blocked: list[tuple[str, str, str]] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.blocked

    def message(self) -> str:
        """Message de refus — le MÊME texte sur le canal web et sur l'API mobile."""
        details = ", ".join(
            f"{serial} ({motif}{f', bundle {bundle}' if bundle else ''})"
            for serial, motif, bundle in self.blocked[:10]
        )
        reste = len(self.blocked) - 10
        suffixe = f" et {reste} autre(s)" if reste > 0 else ""
        return (
            "Expedition refusee : produit(s) non expediable(s) — "
            f"{details}{suffixe}. Regularise-le(s) ou retire-le(s) de la selection "
            "(pour un bundle : du bundle) avant d'expedier."
        )


def motif_de_refus(row: Product | None) -> str | None:
    """Motif de refus d'un produit, ou ``None`` s'il est expédiable. Fonction PURE.

    Ne traite PAS le cas « déjà expédié » : ce n'est pas un refus (cf. en-tête du
    module), et le distinguer ici obligerait l'appelant à comparer des motifs.
    """
    if row is None:
        return MOTIF_INTROUVABLE
    if row.deleted_at is not None:
        return MOTIF_CORBEILLE
    statut = str(row.statut or "").strip()
    if statut == NON_CONFORMING_STATUS:
        return MOTIF_NON_CONFORME
    if str(row.emplacement or "").strip() != STOCK_LOCATION:
        return f"produit hors stock (statut « {statut} », emplacement « {row.emplacement or ''} »)"
    return None


def preparer_expedition(
    db: Session,
    loose_serials: list[str],
    bundle_serials: list[str] | None = None,
) -> PreparationExpedition:
    """Déplie les bundles, re-contrôle CHAQUE produit, et rend le verdict.

    Point de passage unique des trois routes d'expédition (``/logistique/ship``,
    ``/logistique/delivery-note/create``, ``/api/mobile/ship``) : même critère,
    même verdict, une seule implémentation — c'est précisément ce qui manquait.
    ``loose_serials`` et ``bundle_serials`` sont supposés déjà normalisés par la
    route (``normalize_serial``).
    """
    # Import local : ``app.domain.repositories`` importe paresseusement des
    # services de ce package — un import au niveau module rouvrirait le cycle.
    from app.domain.repositories import BundleRepository

    preparation = PreparationExpedition()
    origine: list[tuple[str, str]] = []  # (numéro, bundle d'origine ou "")
    vus: set[str] = set()
    for serial in loose_serials:
        if serial and serial not in vus:
            vus.add(serial)
            origine.append((serial, ""))
    bundles = BundleRepository(db)
    for bundle_serial in bundle_serials or []:
        for serial in bundles.product_serials(bundle_serial):
            if not serial or serial in vus:
                continue
            vus.add(serial)
            origine.append((serial, bundle_serial))
    if not origine:
        return preparation

    rows = {
        str(row.serial or "").strip(): row
        for row in db.scalars(
            select(Product).where(func.trim(Product.serial).in_(sorted(vus)))
        ).all()
    }
    for serial, bundle_serial in origine:
        row = rows.get(serial)
        if (
            row is not None
            and row.deleted_at is None
            and str(row.statut or "").strip() == SHIPPED_STATUS
        ):
            preparation.already_shipped.append(serial)
            continue
        motif = motif_de_refus(row)
        if motif:
            preparation.blocked.append((serial, motif, bundle_serial))
            continue
        preparation.all_serials.append(serial)
        if bundle_serial:
            preparation.serial_bundle[serial] = bundle_serial
    if preparation.blocked:
        # Refus = refus DU LOT. On vide ce qui partirait, pour qu'un appelant qui
        # oublierait de tester ``ok`` n'expédie pas une moitié de colis en silence :
        # la structure elle-même rend l'expédition partielle impossible.
        preparation.all_serials = []
        preparation.serial_bundle = {}
    return preparation
