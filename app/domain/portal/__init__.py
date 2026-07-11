"""Domaine du PORTAIL client (mission « espace client »).

Couche architecturale : DOMAINE PUR — règles métier, entités, ports.
Ce paquet ne dépend d'AUCUN framework : ni FastAPI/Starlette, ni SQLAlchemy,
ni HTTP, ni base de données (stdlib uniquement). Un garde-fou CI le vérifie
(``tests/test_portal_architecture.py``).

Contenu :
- ``entities``  : entités et objets-résultats (dataclasses gelées) ;
- ``rules``     : règles pures (normalisation, tokens, empreintes, constantes) ;
- ``errors``    : exceptions métier du portail ;
- ``ports``     : contrats des repositories (Protocol) — implémentés dans
  ``app/domain/portal_repositories/portal_*.py``, consommés par
  ``app/application/portal/``.

Référence : docs/ai/missions/MISSION_ESPACE_CLIENT_PORTAIL.md.
"""
