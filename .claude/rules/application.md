---
paths:
  - "**/app/application/**"
---
# Application — cas d'usage, un par action métier

- Un module par cas d'usage dans `app/application/<domaine>/`, nommé par un verbe français (`enregistrer_controles.py`, `valider_fiches.py`). La variante mobile porte le suffixe `_mobile` et **partage la règle métier** avec la version web : une règle posée à un seul endroit (domaine), appelée par les deux.
- Signature : `fn(db: Session, user: User, form_ou_items, ...)`. La route a déjà vérifié CSRF et permission ; ici, aucun objet HTTP.
- Renvoyer un `@dataclass Resultat<Action>` (compteurs, erreurs, séries en attention), jamais une réponse HTTP.
- Le cas d'usage possède la transaction : `db.flush()` entre les étapes, un seul commit à la fin ; pour du code neuf, `with transaction(db):` (`app/core/uow.py`).
- Chaque changement de statut est journalisé : `ProductLogger(db).log(user, serial, "status_changed", avant, après)` avec des instantanés `product_dict(...)`.
- En-tête de docstring : « Couche : application. Module métier : … Effets de bord : … ».

Anchor: app/application/qualite/enregistrer_controles.py
