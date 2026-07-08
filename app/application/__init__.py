"""Couche APPLICATION — cas d'usage métier (use-cases).

Rôle du fichier / de la couche :
    Orchestre les opérations métier de l'intranet APSYS QR en coordonnant le
    domaine (repositories, services) et en portant la **transaction**. C'est ici,
    et NON dans les routes (présentation), que vit le ``commit()`` / ``rollback()``
    (SKILL §10 : un contrôleur ne gère pas la transaction).

Règles structurantes :
    - 1 fichier = 1 cas d'usage au nom métier explicite (SKILL §14).
    - Un cas d'usage reçoit la ``Session`` SQLAlchemy (injectée par la route) et
      décide seul de valider ou d'annuler la transaction. Les repositories, eux,
      ne committent jamais (SKILL §15) : ils lisent / écrivent, le use-case tranche.
    - Atomicité : un cas d'usage = une transaction.

Couche architecturale : application (dépendances : Presentation → Application → Domain).
Ne contient NI logique de présentation (HTTP, templates, redirections) NI SQL
direct : elle s'appuie sur le domaine (``app/domain``).

Le paquet suit — en plus simple — le pattern déjà présent dans ``app/integrations``
(Clean Architecture légère) : pas d'interface générique ni de ``BaseService``,
seulement des fonctions de cas d'usage directes.
"""
