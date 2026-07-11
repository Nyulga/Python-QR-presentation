"""Repositories SQL du portail client (base ``apsys_qr_portal`` dédiée).

Couche : infrastructure. Paquet DÉLIBÉRÉMENT séparé de
``app/domain/repositories/`` (pas nesté dedans) : ce dernier ré-exporte tous
les repositories de la base PRINCIPALE dans son ``__init__.py`` — Python
exécute ce fichier d'agrégation dès qu'un SEUL de ses sous-modules est importé
(même via un chemin complet ciblé), ce qui aurait couplé l'application
PUBLIQUE (qui importe des repositories portail) à la base principale par effet
de bord, en violation directe de l'isolation F3 de la mission « espace client »
(garde-fou : ``tests/test_portal_isolation.py``). Ce paquet-ci n'agrège rien :
chaque module s'importe indépendamment.
"""
