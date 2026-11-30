---
paths:
  - "**/app/domain/**"
---
# Domain — modèles, règles pures, repositories

- Les libellés métier (statuts, emplacements) vivent dans `app/domain/constants.py` : ce sont des valeurs **stockées en base et comparées en dur par l'APK**. N'en changer une qu'avec un backfill et une release mobile ; réutiliser les ensembles existants (`PUBLIC_MIRROR_STATUSES`…) plutôt qu'en créer un second.
- Une règle métier pure = un module autonome de fonctions sans écriture, qui renvoie un verdict (dataclass ou motif de refus) ; elle reçoit ses données en paramètre au lieu d'interroger la base.
- Repository `app/domain/repositories/<entité>.py` : `__init__(self, db: Session)`, peut `add` et `flush`, **ne commite jamais**. Requêtes SQLAlchemy 2 paramétrées.
- Modèles : `app/domain/models.py`, style déclaratif `Mapped` / `mapped_column`. Tout changement de modèle s'accompagne d'une migration Alembic (règle « migrations »).
- Un domaine n'importe ni `app.web` ni `app.api`.

Anchor: app/domain/shipping_eligibility.py
