"""Scénario de démonstration : QUOI créer, sans aucune écriture en base.

Module de données pur : la liste des 50 produits ``DEMO-`` avec l'étape du cycle
de vie qu'ils doivent atteindre, les clients fictifs, les expéditions et les
dossiers SAV. Les autres modules lisent ce plan et l'appliquent.

Répartition (du plus ancien au plus récent) :
  DEMO-00001 à 00029 : expédiés chez 4 clients (3 d'entre eux passeront en SAV) ;
  DEMO-00030 à 00037 : « Produit fabriqué », en stock ;
  DEMO-00038 à 00040 : contrôle OK, fiche de fin de fabrication à remplir ;
  DEMO-00041 à 00042 : « Non conforme » (contrôle électrique KO) ;
  DEMO-00043 à 00046 : affectés, contrôle qualité en cours ;
  DEMO-00047 à 00050 : tout juste générés, non affectés.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

PREFIXE = "DEMO-"
LARGEUR_NUMERO = 5  # DEMO-00001 : 10 caractères, le plafond étiquette
NB_PRODUITS = 50
TAILLE_LOT_OF = 5

# Étapes du cycle de vie, dans l'ordre : une étape implique toutes les précédentes.
GENERE = "genere"
QC_EN_COURS = "qc_en_cours"
NON_CONFORME = "non_conforme"
FICHE = "fiche"
STOCK = "stock"
EXPEDIE = "expedie"

_ETAPES_PAR_PLAGE: tuple[tuple[range, str], ...] = (
    (range(1, 30), EXPEDIE),
    (range(30, 38), STOCK),
    (range(38, 41), FICHE),
    (range(41, 43), NON_CONFORME),
    (range(43, 47), QC_EN_COURS),
    (range(47, 51), GENERE),
)

AFFECTES = frozenset({QC_EN_COURS, NON_CONFORME, FICHE, STOCK, EXPEDIE})
CONTROLES = frozenset({NON_CONFORME, FICHE, STOCK, EXPEDIE})
FABRIQUES = frozenset({STOCK, EXPEDIE})


@dataclass(frozen=True)
class ProduitDemo:
    """Un produit du scénario : numéro, étape cible, lot de fabrication."""

    numero: int
    etape: str
    ordre_fabrication: str
    date_fab: str

    @property
    def serie(self) -> str:
        return serie(self.numero)


@dataclass(frozen=True)
class ClientDemo:
    nom: str
    adresse: str
    email_sav: str
    telephone: str


@dataclass(frozen=True)
class ExpeditionDemo:
    """Une commande expédiée à un client, avec ou sans packing list."""

    commande: str
    client: str
    numeros: tuple[int, ...]
    packing_list: bool


@dataclass(frozen=True)
class DossierSavDemo:
    """Un dossier SAV et le stade qu'il doit atteindre (ouvert, réparation, clôturé)."""

    client: str
    description: str
    contact: str
    stade: str
    pannes: tuple[tuple[int, str], ...]


def serie(numero: int) -> str:
    return f"{PREFIXE}{numero:0{LARGEUR_NUMERO}d}"


def _etape(numero: int) -> str:
    for plage, etape in _ETAPES_PAR_PLAGE:
        if numero in plage:
            return etape
    raise ValueError(f"Numéro hors scénario : {numero}")


def plan_produits(aujourdhui: date) -> list[ProduitDemo]:
    """Les 50 produits, par lots de fabrication de 5 étalés sur ~3 mois."""
    produits: list[ProduitDemo] = []
    for numero in range(1, NB_PRODUITS + 1):
        etape = _etape(numero)
        lot = (numero - 1) // TAILLE_LOT_OF + 1
        if etape == GENERE:
            ordre, date_fab = "", ""
        else:
            ordre = f"OF-DEMO-{lot:03d}"
            date_fab = (aujourdhui - timedelta(days=90 - (lot - 1) * 9)).isoformat()
        produits.append(ProduitDemo(numero, etape, ordre, date_fab))
    return produits


CLIENTS: tuple[ClientDemo, ...] = (
    ClientDemo("DEMO Stade Municipal", "1 allée des Sports, 00000 Démoville",
               "sav@stade-municipal.example", "00 00 00 00 01"),
    ClientDemo("DEMO Arena Nord", "12 rue de l'Arène, 00000 Démoville",
               "sav@arena-nord.example", "00 00 00 00 02"),
    ClientDemo("DEMO Complexe Sportif Est", "5 avenue du Stade, 00000 Démoville",
               "sav@complexe-est.example", "00 00 00 00 03"),
    ClientDemo("DEMO Salle Polyvalente Sud", "8 place du Marché, 00000 Démoville",
               "sav@salle-sud.example", "00 00 00 00 04"),
)

EXPEDITIONS: tuple[ExpeditionDemo, ...] = (
    ExpeditionDemo("CMD-DEMO-001", "DEMO Stade Municipal", tuple(range(1, 11)), True),
    ExpeditionDemo("CMD-DEMO-002", "DEMO Arena Nord", tuple(range(11, 19)), True),
    ExpeditionDemo("CMD-DEMO-003", "DEMO Complexe Sportif Est", tuple(range(19, 25)), False),
    ExpeditionDemo("CMD-DEMO-004", "DEMO Salle Polyvalente Sud", tuple(range(25, 30)), False),
)

STADE_OUVERT = "ouvert"
STADE_REPARATION = "en_reparation"
STADE_CLOTURE = "cloture"

DOSSIERS_SAV: tuple[DossierSavDemo, ...] = (
    DossierSavDemo(
        "DEMO Stade Municipal",
        "[DEMO] Une ligne de pixels reste éteinte depuis le dernier match.",
        "Responsable technique (démo)",
        STADE_OUVERT,
        ((3, "Ligne de pixels éteinte"),),
    ),
    DossierSavDemo(
        "DEMO Arena Nord",
        "[DEMO] Deux têtes redémarrent en boucle après une coupure secteur.",
        "Régisseur (démo)",
        STADE_REPARATION,
        ((12, "Redémarrages en boucle"), (14, "Ne démarre plus après coupure")),
    ),
    DossierSavDemo(
        "DEMO Complexe Sportif Est",
        "[DEMO] Connecteur d'alimentation endommagé au montage.",
        "Service maintenance (démo)",
        STADE_CLOTURE,
        ((20, "Connecteur d'alimentation cassé"),),
    ),
)
