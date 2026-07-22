# Mission — Rattachement automatique portail client ↔ fiches client

> **Statut : ACTIVE (lancée 2026-07-21, PO).** Branche `feat/portail-rattachement-clients`
> depuis `a15e830` (v1.23.3). Coordination Fable 5, exécuteurs par lot, revue +
> push après chaque lot, PR unique en fin de mission.
> ⚠️ Quota GitHub Actions épuisé jusqu'au 2026-08-01 : développement normal,
> merge de la PR après le reset. La PR #51 (v1.23.4, UI Legacy) mergera avant
> cette mission → prévoir un merge de main (conflit CHANGELOG probable, bénin).

## 1. Besoin exprimé (PO, 2026-07-21, verbatim reformulé)

« Le portail d'accès client doit être rattaché à mes fiches client, qui sont
alimentées automatiquement dans mon process quand j'expédie. Quand la synchro
miroir tourne, ça ajoute automatiquement les produits accessibles au client via
son portail. Même principe pour la base Legacy. »

Aujourd'hui : les entreprises du portail sont des entités indépendantes et
chaque n° de série doit être affecté **à la main** dans « Accès clients »
(`admin_portal_asset_grant`). Double saisie, source d'oubli : un produit expédié
porte déjà son client (`Serial_Number.client`, stampé à l'expédition).

## 2. Décisions PO actées (2026-07-21)

1. **Lien par nom de client** : une entreprise portail référence une ou
   plusieurs fiches client du registre intranet (`clients`) par leur **nom**
   (les deux bases restent étanches — aucune FK inter-bases). Plusieurs noms
   par entreprise (anticipe les orthographes multiples des classeurs Legacy).
2. **Visibilité automatique** : plus d'affectation manuelle produit par
   produit — tout produit du miroir public dont le `client` correspond à un
   nom rattaché devient visible dans le portail de l'entreprise.
3. **Les affectations manuelles restent disponibles en complément** (montrer /
   cacher une exception) ; les révocations manuelles sont TOUJOURS respectées.
4. **Legacy : hors périmètre ici** — le même principe sera appliqué par la
   mission E (le mappage entreprise ↔ noms de client construit ici répond à sa
   question d'arbitrage A1 et sera RÉUTILISÉ tel quel).

**Extension PO actée le 2026-07-21 (même jour) — UX de l'espace client :**

5. Une fois connecté, le client a une interface **calquée sur l'onglet
   Produits intranet** : liste triable/filtrable de SES produits, clic sur un
   produit → sa fiche publique (design actuel).
6. **Impression de la vue filtrée** (vue imprimable navigateur, PAS d'export
   Excel — validé « sans modif » sur la reco).
7. **Deuxième onglet « Bons de livraison »** : le client voit ses BL — autant
   ceux qui contiennent des bundles que ceux avec des produits seuls ; le
   détail d'un BL liste son contenu, chaque produit renvoyant à sa fiche
   publique (et bundle → fiche publique bundle existante).
8. **Règle transverse absolue : le client ne voit QUE ce qui est coché pour la
   fiche publique** (listes blanches de publication existantes ; les BL
   reçoivent leur propre liste blanche sur le même principe).

## 3. Arbitrage coordinateur — matérialisation par la synchro (et non « dynamique pur »)

Deux variantes étudiées pour l'auto-visibilité :
- (b) « dynamique pur » : le portail liste à la volée les produits du miroir
  dont le client ∈ noms rattachés, sans ligne d'accès ;
- (a') « matérialisé par la synchro » : au passage de la synchro miroir, la
  chaîne intranet pose les lignes `portal_asset_access` manquantes.

**Choix : (a'), pour trois raisons de code constatées** :
1. Les URLs du portail reposent sur `portal_asset_id` OPAQUE porté par
   `portal_asset_access` (jamais la série en clair — spec portail §) : le
   dynamique pur obligerait à inventer un second mécanisme d'identifiants.
2. `PortalAssetAccess.source_sync_reference` existe DÉJÀ dans le schéma 0001 —
   le modèle a été conçu pour des droits posés par une synchro.
3. La synchro miroir est déclenchée côté intranet, qui possède déjà le compte
   `apsys_portal_admin` (DML complet base portail) : AUCUN nouveau privilège,
   AUCUN assouplissement d'étanchéité, le compte public ne gagne aucun droit.

Résultat fonctionnel identique à la demande PO : expédition → synchro → le
produit apparaît chez le client. Refus par défaut inchangé côté portail
(`portal_asset_access` reste l'unique source de vérité de lecture).

## 4. Architecture retenue

```
Registre clients (intranet, table clients)
        │  (rattachement par nom, écran superadmin — Lot 2)
        ▼
portal_organization_clients (portail, migration 0002)   ← NOUVEAU
  org_id · client_name · client_name_normalized (unique par org) · is_active
        │
        │  à chaque synchro miroir réussie (hook post-sync, côté intranet) :
        │  pour chaque ligne miroir avec client non vide,
        │  si normalize(client) ∈ mappage actif d'une org active
        ▼
portal_asset_access : UPSERT clé (organization_id, normalized_serial)
  - ligne absente        → créée (portal_asset_id opaque généré comme un grant
                            manuel, source_sync_reference = run de synchro)
  - ligne active         → intouchée
  - ligne RÉVOQUÉE       → JAMAIS réactivée par la synchro (respect du manuel)
  - la synchro n'efface ni ne révoque JAMAIS (additive only) ; la révocation
    reste manuelle (écran existant) ou par désactivation d'entreprise
```

- Normalisation des noms : `ClientRepository.normalize` (existant, déjà utilisé
  par l'index SAV de la fiche publique) — source unique, pas de duplication.
- La synchro miroir existante (`mirror_sync.py`, DELETE+INSERT) n'est PAS
  modifiée dans sa logique de publication : on lui ajoute un hook post-succès.
  Le miroir porte déjà la colonne `client` recopiée de `Serial_Number.client`.
- Idempotence totale : rejouer la synchro ne crée aucun doublon (clé upsert),
  un produit ré-expédié vers un autre client crée le droit chez le nouveau
  SANS retirer l'ancien (retrait = décision manuelle, cf. §2.3).

## 5. Hors périmètre (explicitement)

- Legacy → mission E (réutilisera `portal_organization_clients`).
- La logique de publication PRODUITS du miroir et la fiche publique QR restent
  intactes ; la seule extension miroir autorisée est la **publication des bons
  de livraison** (Lot 3 — chaîne `alembic/mirror`, liste blanche dédiée).
  L'API mobile n'est pas touchée.
- Création automatique d'ENTREPRISES portail depuis le registre clients
  (l'entreprise et ses comptes restent créés à la main — c'est le rattachement
  et les droits produits qui deviennent automatiques).
- Révocation automatique (produit qui change de client / quitte le miroir) :
  additive only, décision PO §2.3.
- Export Excel côté client (impression navigateur seulement, décision PO §2.6).

## 6. Lots

| Lot | Contenu | Modèle · effort | Bump |
|---|---|---|---|
| 1 | Migration portail **0002** (`portal_organization_clients`), entités/ports/repos domaine, service application d'auto-grant + hook post-synchro, tests (multi-tenant, idempotence, révocation respectée, collisions de noms) | Opus 4.8 · high | 1.24.0 |
| 2 | Écran intranet « Accès clients » : rattacher des fiches client (multi-sélection depuis le registre actif), affichage des rattachements + provenance des droits (manuel/synchro), déclencheur de synchro, audit, RBAC superadmin existant | Sonnet 5 · medium | 1.25.0 |
| 3 | Publication des **bons de livraison au miroir** : migration `alembic/mirror` (tables BL + lignes), liste blanche de colonnes BL (réglage intranet, même principe que bundles), extension `_sync_public_delivery_notes`, portée multi-tenant (un BL est visible si ≥1 de ses produits est accessible à l'entreprise ; le détail ne montre QUE les lignes accessibles) | Opus 4.8 · high | 1.26.0 |
| 4 | Espace client — **UX listes** : onglets Produits / Bons de livraison, tri + filtre + recherche sur les colonnes PUBLIÉES, vue imprimable de la liste filtrée, clic produit → fiche publique, clic BL → détail BL (produits + bundles → fiches publiques), pagination, verrous type C5 (multi-tenant, anti-énumération, rate-limit existant) | Sonnet 5 · medium | 1.27.0 |
| 5 | Recette : suite complète Docker, parcours d'acceptation §7 rejoué par routes réelles, doc ops (`PORTAL_CLIENT_OPERATIONS.md`, `PROD_CHECKLIST.md` : portal-migrate 0002 + mirror-migrate), brouillon PR | Sonnet 5 · medium | patch |

## 7. Critères d'acceptation de la mission

1. Parcours réel : expédier un produit (client X rattaché à l'entreprise E) →
   déclencher la synchro miroir → le produit apparaît dans le portail de E,
   fiche consultable, URL opaque — **zéro action dans « Accès clients »**.
2. Multi-tenant strict prouvé : le produit n'apparaît QUE chez E ; un client Y
   non rattaché ne voit rien ; réponses génériques anti-énumération inchangées.
3. Révocation manuelle d'un droit → la synchro suivante ne le réactive PAS.
4. Les affectations manuelles existantes continuent de fonctionner à
   l'identique (non-régression sur les tests portail C5).
5. Espace client : listes Produits et Bons de livraison triables/filtrables,
   impression de la vue filtrée, navigation liste → fiche publique ; le BL de
   l'expédition du critère 1 apparaît dans l'onglet BL avec son contenu.
6. **Aucune colonne non cochée pour la fiche publique n'apparaît nulle part**
   (listes, tris, filtres, impression, détail BL) — prouvé par test.
7. Suite complète AVEC Docker 0 échec / 0 skip ; ruff/bandit/mypy propres.
8. Aucun nouveau privilège SQL pour `apsys_portal_public` au-delà du SELECT
   miroir existant (les nouvelles tables BL vivent dans le MIROIR, déjà
   couvert par `GRANT SELECT ON apsys_qr_mirror.*`) ; aucune donnée principale
   exposée côté public.

## 8. Pièges connus à transmettre aux exécuteurs

- Grants par table : toute nouvelle table lue par le compte public exigerait
  un GRANT posé APRÈS migration + visibilité `information_schema` (leçon
  2026-07-21, cf. `SQL_PRIVILEGES_MODEL.md` règle 7) — ICI le compte public ne
  lit PAS `portal_organization_clients`, ne pas lui donner de droit dessus.
- La synchro miroir est DELETE+INSERT côté miroir : l'auto-grant est un UPSERT
  côté portail, il ne doit JAMAIS suivre ce pattern (les `portal_asset_id`
  doivent rester stables — les URLs clientes en dépendent).
- Écritures en couche application uniquement (jamais dans les repositories) ;
  transactions par invariant ; `utc_now` naïf UTC (convention portail).
- Tests concurrence : deux synchros simultanées ne doivent pas dupliquer un
  droit (contrainte d'unicité + gestion du conflit, cf. flaky 1213 vécu en C7).
- Bons de livraison (Lots 3-4) : `DeliveryNote` est un SNAPSHOT interne
  (`rows_json` = colonnes logistique + une ligne par produit, models.py:729) —
  la publication au miroir passe par une liste blanche de colonnes DÉDIÉE
  (jamais le `rows_json` brut), et le détail côté client ne montre que les
  lignes de produits accessibles à l'entreprise. Le n° de BL (`serial`) figure
  sur le document papier du client : publiable. `created_by_username` et toute
  colonne interne : JAMAIS.
- La synchro miroir BL suit le pattern DELETE+INSERT du miroir (c'est le
  portail, pas le miroir, qui exige des ids stables) ; la visibilité BL est
  dérivée à la lecture (≥1 produit accessible), PAS matérialisée dans
  `portal_asset_access`.
