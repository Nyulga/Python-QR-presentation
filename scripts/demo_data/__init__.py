"""Jeu de données de DÉMONSTRATION (préfixe ``DEMO-``), découpé par domaine.

Point d'entrée : ``scripts/seed_demo_data.py``. Chaque module de ce paquet couvre
un domaine métier et passe par les cas d'usage applicatifs de l'app (ils portent
leur transaction, les journaux et l'historique), exactement comme les écrans :

- ``plan``        : le scénario (produits, clients, expéditions, dossiers SAV) — données pures ;
- ``contexte``    : utilisateur agissant, formulaire simulé, bilan imprimé ;
- ``produits``    : génération des numéros ``DEMO-`` puis affectation à une référence ;
- ``qualite``     : règles QC par référence puis résultats de contrôle ;
- ``fabrication`` : fiches de fin de fabrication puis entrée en stock ;
- ``logistique``  : clients de démonstration puis expéditions / packing lists ;
- ``sav``         : dossiers SAV à différents stades.

Idempotence : chaque étape relit l'état réel du produit (ou du dossier) avant
d'agir et ne fait que ce qui manque. Rien n'est jamais écrit hors du périmètre
de démonstration, à une exception documentée près (``qualite``).
"""
