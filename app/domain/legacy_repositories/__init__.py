"""Repositories SQL de la base LEGACY (``apsys_qr_legacy``).

Paquet SÉPARÉ de ``app/domain/repositories/`` (base principale) : importer un
repository Legacy ne doit jamais entraîner l'exécution de l'agrégateur de la
base principale. SQL explicite (``text()``) via le moteur dédié
``app/domain/legacy_db.py`` — jamais la base principale (même garde-fou que le
portail client).
"""
