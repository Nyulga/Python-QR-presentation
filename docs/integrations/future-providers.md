# Fournisseurs pressentis du futur Hub d'intégrations

> Statut : liste de préparation — **aucun de ces connecteurs n'existe**.
> Chaque ligne deviendra une mission dédiée, avec son périmètre, ses contrats
> et sa recette. Ne pas pré-implémenter.

## TopBox

Périmètre pressenti (à confirmer avec les besoins réels et l'API TopBox) :

- **Ordres de fabrication (OF)** : récupération/synchronisation des OF ;
- **Commandes** : création ou suivi de commandes ;
- **Livraisons** : statuts d'expédition, rapprochement avec les bons de
  livraison APSYS ;
- **Factures** : émission ou rapprochement ;
- **Statuts** : remontée des statuts produits/commandes.

Variables préparées : `APSYS_TOPBOX_ENABLED` (défaut `false`),
`APSYS_TOPBOX_MODE` (défaut `disabled`).

## Avery

Périmètre pressenti :

- **Génération ou impression d'étiquettes** via les services Avery, en
  complément du générateur interne actuel (`app/domain/labels/`, gabarit
  L6008/J8165). L'existant reste la référence tant que ce connecteur n'est pas
  livré — aucune étiquette actuelle ne dépend d'un service externe.

Variables préparées : `APSYS_AVERY_ENABLED` (défaut `false`),
`APSYS_AVERY_MODE` (défaut `disabled`).

## Transporteurs (futurs)

- création d'expéditions, étiquettes transport, suivi colis (tracking) ;
- un adapter **par transporteur** (pas de « super-connecteur » générique) ;
- candidats à identifier avec la logistique au moment du besoin.

## ERP / CRM / comptabilité (futurs)

- synchronisation clients, articles, commandes ou écritures selon l'outil
  retenu par APSYS ;
- même règle : mission dédiée, adapter isolé, activation progressive.

## Règles valables pour TOUT fournisseur

1. **Un adapter et un mapper isolés par fournisseur** dans
   `app/integrations/infrastructure/` — les particularités (formats, codes,
   pagination, erreurs) ne sortent jamais de l'adapter.
2. **Aucune dépendance fournisseur dans les services métier APSYS** : le
   métier dépend des ports du hub (`app/integrations/application/ports/`),
   jamais d'un SDK, d'un client HTTP ou d'un format propriétaire.
3. **Ajout par extension** (OCP) : un nouveau fournisseur = nouveaux fichiers
   + branchement dans `bootstrap.py`, sans modification du domaine.
4. **Aucune URL réelle ni clé API dans le dépôt** — voir
   `security-principles.md`.
