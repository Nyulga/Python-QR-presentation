"""Hub d'intégrations externes — SOCLE DORMANT (préparation).

Module métier « intégrations » (TopBox, Avery, transporteurs, ERP/CRM…).
Aucun connecteur réel n'existe dans cette release : le module n'est branché
sur aucun flux applicatif et ne déclenche aucune activité réseau.

Voir ``app/integrations/README.md`` (règles du module) et ``bootstrap.py``
(sélection d'adapters). Ne rien activer ni brancher sans mission dédiée.

Ce ``__init__`` reste volontairement vide de tout import : le socle ne doit
rien charger tant qu'un cas d'usage réel ne l'exige pas.
"""
