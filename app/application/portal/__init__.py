"""Cas d'usage du PORTAIL client (mission « espace client »).

Couche architecturale : APPLICATION. Chaque service porte UNE responsabilité
(SRP, spec §14) et ne dépend QUE des ports du domaine
(``app/domain/portal/ports.py``) et de primitives pures — jamais de FastAPI ni
de SQLAlchemy, jamais des objets requête/réponse HTTP, jamais de la fabrique
de session de la base principale (garde-fou : ``tests/test_portal_architecture.py``,
qui scanne les SOURCES — d'où l'absence volontaire des identifiants exacts ici).

Services :
- ``authentication``  : connexion + changement de mot de passe client ;
- ``sessions``        : cycle de vie des sessions serveur (création,
  validation, rotation, révocation, purge) ;
- ``asset_access``    : recherche par série et autorisation d'accès aux fiches
  (+ attribution/révocation côté admin) ;
- ``administration``  : gestion des entreprises et des comptes (superadmin) ;
- ``audit``           : journalisation portail (best-effort, ne casse jamais
  le flux appelant).

Le câblage concret (moteur SQL, réglages, HTTP) arrive aux Lots 3-5.
"""
