# STATUS — Mission rattachement automatique portail ↔ fiches client

Suivi vivant de la mission (fiche : `missions/MISSION_PORTAIL_RATTACHEMENT_CLIENTS.md`).
Chaque exécuteur met à jour SA section à la livraison de son lot ; le
coordinateur (Fable 5) consigne les revues.

## Règles de mission (rappel exécuteurs)

1. Un seul exécuteur à la fois dans ce worktree (`D:\feat-portail-clients`).
2. Environnement : `uv sync --extra dev` (JAMAIS `uv sync` seul — désinstalle
   pytest/ruff).
3. Bump à chaque lot : `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`.
4. Committer son lot (jamais d'amend, jamais de push — push = coordinateur
   après revue). Ne marquer « livré » qu'avec la suite complète AVEC Docker
   confirmée 0 échec / 0 skip.
5. Écritures en couche application ; domaine pur ; aucune donnée sensible dans
   les logs/audit portail (spec §6.1).

## État des lots

| Lot | Exécuteur | Statut | Commit | Suite complète |
|---|---|---|---|---|
| 1 — migration 0002 + auto-grant post-synchro | Opus 4.8 · high | **À LANCER** (brief prêt) | — | — |
| 2 — écran rattachement intranet | Sonnet 5 · medium | en attente Lot 1 | — | — |
| 3 — publication BL au miroir (migration mirror + sync + liste blanche) | Opus 4.8 · high | en attente Lot 2 | — | — |
| 4 — espace client : listes Produits/BL, tri/filtre, impression | Sonnet 5 · medium | en attente Lot 3 | — | — |
| 5 — recette + doc ops | Sonnet 5 · medium | en attente Lot 4 | — | — |

## Revues coordinateur

_(aucune encore)_

## Ancrages vérifiés au lancement (coordinateur, 2026-07-21, sur a15e830 v1.23.3)

- `Serial_Number.client` : `app/domain/models.py:268` (String(150), stampé à
  l'expédition, registre = table `clients` models.py:547).
- Miroir : `app/domain/mirror_sync.py` recopie `client` (l.331/495/564/626) ;
  normaliseur existant `ClientRepository.normalize` (l.611).
- Portail : `PortalAssetAccess` porte DÉJÀ `source_sync_reference`
  (`app/domain/portal/entities.py:82-99`) ; grants manuels =
  `admin_portal_asset_grant` (`app/web/routes/portal_admin.py`) ; dernière
  migration portail = 0001 → cette mission = **0002**.
- Intranet possède `apsys_portal_admin` (DML complet portail) via `.env` —
  l'auto-grant côté intranet ne requiert AUCUN privilège nouveau.
- Bons de livraison : `DeliveryNote` = snapshot interne SANS page publique
  (`app/domain/models.py:729-753`, `rows_json`) ; le miroir ne publie
  aujourd'hui que les bundles (`_sync_public_bundles`, mirror_sync.py:377) →
  la publication BL (Lot 3) est une EXTENSION de la chaîne `alembic/mirror`
  (dernière révision miroir à vérifier au brief Lot 3). Le compte public lit
  déjà tout le miroir (`GRANT SELECT ON apsys_qr_mirror.*`) : aucun grant
  nouveau.

## Notes de calendrier

- Quota GitHub Actions épuisé → CI rouge attendue sur tout push d'ici le
  2026-08-01 ; ne PAS diagnostiquer, ne PAS merger avant le reset.
- PR #51 (v1.23.4) mergera avant cette mission → merge de main à prévoir
  (conflit CHANGELOG attendu, résolution : conserver les deux entrées).
- Production NAS : portail ACTIVÉ le 2026-07-21 (base 0001) — le déploiement
  de cette mission ajoutera `portal-migrate upgrade` (0002), aucun compte SQL
  nouveau.
