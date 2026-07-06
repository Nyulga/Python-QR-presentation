# Module `app/integrations` — Hub d'intégrations externes (SOCLE DORMANT)

## Rôle du module

Préparer proprement les futures intégrations d'APSYS QR avec des services
externes (TopBox, Avery, transporteurs, ERP/CRM, outils atelier…), sans rien
activer. Ce module est le seul endroit du dépôt où du code « fournisseur
externe » aura le droit de vivre.

## Statut actuel : préparation inactive

- **Aucun connecteur réel** (ni TopBox, ni Avery, ni transporteur).
- **Aucune activité réseau** : pas d'appel HTTP, pas de résolution DNS,
  pas de bibliothèque HTTP importée, pas de webhook, pas de worker.
- **Aucun secret requis** : aucune clé API, aucune URL fournisseur.
- **Branché nulle part** : `app/main.py` et les flux existants (OF, QC,
  stock, bundle, expédition, mobile, miroir public) ne référencent pas ce
  module. Tout est désactivé par défaut (`APSYS_INTEGRATIONS_ENABLED=false`).

## Règle d'or

**Interdiction d'ajouter une API réelle, un client HTTP ou un secret dans ce
module sans mission dédiée validée par le PO.** L'activation d'un fournisseur
suivra toujours la progression `dry_run` → `sandbox` → `production`
(voir `docs/integrations/security-principles.md`).

## Organisation (Clean Architecture légère + Ports & Adapters)

```text
integrations/
├── domain/           # vocabulaire pur : enums, exceptions (zéro dépendance technique)
├── application/
│   └── ports/        # contrats (Protocol) dont dépendront les cas d'usage — DIP
├── infrastructure/   # implémentations des ports (aujourd'hui : adapter désactivé)
└── bootstrap.py      # racine de composition : choisit l'adapter selon la config
```

- **SRP** : un fichier = une responsabilité (l'adapter désactivé ne fait que
  répondre « désactivé » ; le bootstrap ne fait que sélectionner).
- **OCP** : ajouter `TopBoxAdapter` / `AveryAdapter` / `CarrierAdapter` plus
  tard = nouveaux fichiers en `infrastructure/` + branchement dans
  `bootstrap.py`, **sans modifier le domaine métier APSYS**.
- **Liskov** : tout adapter réel doit pouvoir remplacer
  `DisabledProviderAdapter` derrière son port.
- **ISP** : pas de super-interface universelle ; seuls les ports réellement
  nécessaires existent (aujourd'hui : le statut, rien d'autre).
- **DIP** : les futurs cas d'usage dépendront des ports, jamais d'un SDK ou
  d'un client HTTP concret.

## Interdits permanents (même dans les futures missions)

- Ne **jamais** appeler un fournisseur externe depuis une route FastAPI ou un
  repository : toujours passer par un cas d'usage qui dépend d'un port.
- Ne **jamais** faire dépendre `app/domain` ou les services métier APSYS de
  TopBox, Avery, HTTP ou d'un SDK fournisseur.
- Ne **jamais** donner à un fournisseur externe un accès direct à MariaDB.
- Ne **jamais** committer d'URL réelle, de clé API ou de secret fournisseur.

## Vérifications automatiques

`tests/test_integrations_foundation.py` verrouille : intégrations désactivées
par défaut, adapter neutre sans secret ni socket/DNS, bootstrap toujours
neutre, aucun import `httpx`/`requests`/HTTP dans le module, aucune dépendance
`fastapi`/`sqlalchemy` dans `domain/` et `application/`.

## Documentation liée

- `docs/integrations/architecture.md` — principe du futur hub.
- `docs/integrations/security-principles.md` — règles de sécurité.
- `docs/integrations/future-providers.md` — fournisseurs pressentis.
