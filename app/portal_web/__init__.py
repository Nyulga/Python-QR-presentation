"""Présentation WEB du portail client (routes ``/client/*`` de l'app publique).

Couche architecturale : PRÉSENTATION du module portail (mission « espace
client »). Vit dans l'application PUBLIQUE uniquement (``app.public_main``
inclut le routeur) — jamais chargé par l'intranet, et réciproquement aucune
route intranet ici.

Contenu :
- ``composition`` : câblage repositories SQL → services applicatifs (portail
  désactivé si ``APSYS_PORTAL_DB_*`` absent) + point d'injection des tests ;
- ``http``        : cookies de session/CSRF (préfixe ``__Host-`` en production,
  arbitrage A1), jeton CSRF lié à la session, empreintes client poivrées ;
- ``routes``      : traduction HTTP ↔ cas d'usage (aucune logique métier ici,
  aucun SQL) — connexion, déconnexion, changement de mot de passe, tableau de
  bord ; la recherche par série arrive au Lot 4.

Règles transverses (spec §8/§11) : aucune route sous ``/api``, aucune dans le
schéma OpenAPI (``include_in_schema=False``), en-têtes ``Cache-Control:
no-store`` / ``X-Robots-Tag: noindex`` posés par ``app.public_main`` sur tout
``/client*``.
"""
