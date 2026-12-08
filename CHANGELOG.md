# Changelog

## 1.2.2 — 2026-12-08

**Deux correctifs, aucune migration.**

- **fix(formulaires) : plus de double envoi** (#99, PR #135, story s17). Pendant
  l'envoi d'un formulaire de l'intranet, un second clic ou une seconde
  validation est ignoré ; une confirmation annulée ne bloque rien ; le retour
  « Précédent » réactive les boutons. Sur les réglages clients, un échec
  réseau ou serveur affiche « L'envoi a échoué. Vérifiez la connexion puis
  réessayez. » au lieu de renvoyer le formulaire en silence.
- **fix(backup) : reprise après échec** (#96, PR #97, story s16). Un cycle de
  sauvegarde en échec est retenté après 5 min au lieu de 24 h, au plus 12 fois
  de suite, puis retour au rythme quotidien.
- Outillage de test : Playwright (navigateur Chromium) en dépendance de
  développement uniquement, absent de l'image de production (ADR 001).

## 1.2.1 — 2026-10-22

**fix(ui) : les références commerciales se gèrent sur « Références et fiche
interne », sans page dédiée.** Retour PO sur la 1.2.0, le jour même. PR #95.
Aucune migration, aucun changement de fond : article = interne partout,
commerciale = surfaces publiques seulement.

- La fenêtre « Références commerciales » disparaît (page + entrée de menu).
- À la création d'une référence : **4 cases** — Réf article + Désignation
  article // Réf commerciale + Désignation commerciale (champs commerciaux
  vides → commerciale créée au même code).
- Chaque carte référence article édite les 4 valeurs : saisir un code
  commercial existant RELIE l'article à cette commerciale (partage entre
  articles) ; modifier la désignation commerciale met à jour l'identité
  publique commune (hint « partagée par N » sur les cartes concernées).
- Les sections « Plaque signalétique » et « Publication publique » reviennent
  sur la carte article et pilotent la référence commerciale liée.

## 1.2.0 — 2026-10-22

**feat(catalogue) : dédoublement des références — ARTICLE (interne) /
COMMERCIALE (publique).** Décision PO du 2026-10-21. PR #94, migration
**0026 purement additive** (aucune donnée existante modifiée ni supprimée).

- **Référence article** = l'ancien catalogue de références, renommé à l'écran :
  toujours portée par le produit et utilisée par TOUT l'interne (files et
  règles de contrôle qualité, scan mobile, verrou de mise en stock, fiche de
  fin de fabrication, tableaux, exports, étiquettes). Aucune modification de
  l'application mobile.
- **Référence commerciale** = NOUVEAU catalogue plat, géré dans la nouvelle
  fenêtre « Références commerciales » ; chaque référence article pointe
  obligatoirement vers sa commerciale (plusieurs articles peuvent partager la
  même). Les sections « Plaque signalétique » et « Publication publique »
  déménagent de la carte article vers la carte commerciale.
- **Surfaces publiques basculées sur la commerciale** : fiche publique et
  plaque (miroir), packing list et bon de livraison, désignation RMA du
  portail, aperçu intranet.
- **À la migration** : chaque référence existante est COPIÉE en commerciale
  (code, désignation, publication, plaque) et liée — rien ne change
  visuellement tant que les liens ne sont pas édités. Relancer une
  synchronisation après le déploiement pour rafraîchir le miroir.
- Import catalogue : colonnes optionnelles `reference_commerciale` /
  `designation_commerciale` (absentes → commerciale auto-créée au même code).
  Le modèle Excel d'import est à mettre à jour.

## 1.1.0 — 2026-10-07

**fix(qc) : les règles de contrôle qualité PAR RÉFÉRENCE sont respectées
partout.** Première évolution après le lancement officiel 1.0.0 (⚠️ une
ancienne entrée « 1.1.0 » existe plus bas dans la numérotation antérieure —
celle-ci est bien celle de la nouvelle numérotation). Aucune migration,
aucune donnée touchée. PR #93.

- **Files QC (web, API, accueil mobile)** : chaque produit affiche la
  checklist de SA référence. Avant, deux produits du même sous-ensemble avec
  des références différentes recevaient tous la checklist (et les PDF de
  procédure) d'une seule référence — le dictionnaire interne écrasait les
  règles entre références. Clé par numéro de série ajoutée, clés historiques
  conservées (contrat JSON de l'APK inchangé).
- **Scan mobile** : les contrôles propres à la référence apparaissent au scan
  (ils étaient comptés à l'enregistrement mais absents de l'affichage → des
  produits restaient « à contrôler » alors que tout était coché à l'écran).
  Après mise à jour, des produits « faussement verts » peuvent légitimement
  réapparaître dans les files QC : contrôles de référence jamais faits.
- **Verrou de mise en stock** : un contrôle BLOQUANT scopé référence non fait
  ou KO refuse désormais la mise en stock (web ET mobile). Le verrou joue à la
  transition : les produits déjà en stock ne sont pas re-contrôlés.

## 1.0.0 — VERSION OFFICIELLE 1.0 (renumérotation depuis 1.57.0)

**Décision PO du 2026-09-03 : l'application passe officiellement en version 1.0
pour son lancement.** Aucun changement de code — ce numéro RENOMME l'état exact
de la 1.57.0 (mission « gouvernance par référence » complète, suite 2417/0/0).

⚠️ Lecture de l'historique : c'est la TROISIÈME entrée « 1.0.0 » de ce fichier
(lancement initial de l'ancienne numérotation, renumérotation « fresh install »
de 2026-07, et celle-ci). Les entrées 1.1.0 → 1.57.0 ci-dessous décrivent les
versions ANTÉRIEURES à ce lancement officiel. La numérotation repart d'ici :
prochaine évolution = 1.1.0.

## 1.57.0

**feat(gouvernance) : Sync SQL ne décide plus rien — il transporte.** Lot P5,
dernier lot de la mission gouvernance par référence. Aucune migration.

- **Écran Sync SQL purement technique** : base miroir (lecture seule),
  activation, « Synchroniser maintenant », dernière synchronisation et
  compteurs. Plus aucun choix de champ métier.
- **Nouvel écran Réglages SAV** : copie des dossiers SAV au miroir
  (`rma_public_enabled` + champs) et accès public au formulaire `/sav` —
  déménagés depuis Sync SQL, permissions inchangées.
- **Réglages Logistique** : colonnes publiques des bons de livraison et
  affichage du n° de commande des bundles publics.
- Les clés globales obsolètes (`fields`, `custom_field_ids`, `bundle_fields`,
  `publish_reference`, `publish_sav_contact`) ne sont plus jamais écrites ;
  les configurations existantes se relisent sans erreur (lecture tolérante,
  aucune purge en base).
- Documentation à jour (SAV_RMA §9/10, architecture miroir, PROD_CHECKLIST,
  opérations portail) — garde-fou doc↔code vert.

**La mission « la référence décide ce qui est public » est COMPLÈTE**
(P1→P5 + P3b, versions 1.52.0 → 1.57.0).

## 1.56.0

**feat(gouvernance) : la matrice « Publication publique » dans chaque carte
référence.** Lot P4. Aucune migration.

- Chaque référence se configure dans « Références et fiche interne » : matrice
  Donnée × (Visible sur la fiche publique · Visible dans les bundles), champs
  personnalisés applicables inclus, champs sensibles « 🔒 Toujours interne »
  (non rendus ET refusés serveur — POST forgés testés en HTTP), identité du
  produit cochée-verrouillée (l'interface dit la vérité du résolveur).
- Enregistrement atomique des deux surfaces (tout ou rien), permission
  `produits.modifier`, journal produit.
- Aperçu « Fiche publique » / « Bundle » branché sur LE résolveur de la
  synchronisation (jamais une copie) — ce que vous voyez est ce qui part.
- Suture P3b : « Référence » et « Désignation » sur une seule ligne appariée
  fiche ↔ bundle.

Revue : 16/16 tests UI + 29 gardes rejoués, zones interdites vierges au diff.

## 1.55.0

**feat(gouvernance) : la référence de chaque membre peut s'afficher dans les
bundles publics.** Micro-lot P3b (décision PO du 2026-09-02). Aucune migration.

- Deux nouvelles données publiables en bundle : **Référence** (code) et
  **Désignation** — par référence, comme tout le reste, et **internes par
  défaut partout** : rien ne change tant qu'un administrateur ne coche pas.
- La migration 0025 est intouchée : aucune politique migrée ne porte ces clés
  (elles sont nées après) — le test-verrou documente l'écart en littéraux figés.
- La matrice de publication (lot P4) les proposera automatiquement.

Revue : 21 unitaires + 9 intégration bundle MariaDB rejoués, zéro skip.

## 1.54.0

**feat(gouvernance) : le bundle respecte la politique de chaque référence qui le
compose.** Lot P3 de la mission gouvernance par référence. Aucune migration.

- **Payload par item** : chaque membre d'un bundle n'expose que les clés
  autorisées par la politique `bundle` de SA référence (+ jeton public,
  structurel). La valeur d'un champ non publié est ABSENTE du JSON miroir —
  le « - » affiché est l'affaire du gabarit, pas un masquage de données.
- **`visible_fields` par bundle** : union ordonnée des champs effectivement
  publics des références présentes ; un champ que personne ne publie n'a plus
  de colonne ; une liste vide est un état légitime (le repli « 4 colonnes
  historiques » ne joue plus que sur un payload d'héritage).
- **Champs personnalisés dans les bundles** (capacité NOUVELLE, §12) :
  publiables par référence, indépendamment de la fiche publique.
- **Membre sans référence** : publication minimale sûre + événement système
  (§18) — jamais le réglage global. Plus aucun lien public vide quand la
  colonne série est publiée par une autre référence du bundle.
- Chargeur groupé `allowed_fields_by_reference` (2 requêtes fixes par run).

Preuve croisée post-merge P2+P3 : 51 tests d'intégration MariaDB verts sur
l'arbre assemblé. Suite complète du lot : 2376, 0 échec.

## 1.53.0

**feat(gouvernance) : la fiche publique et la plaque obéissent à la référence.**
Lot P2 de la mission gouvernance par référence. Aucune migration.

- **`sheet_publication_plan`** : le résolveur unique politique → plan de
  publication, consommé par la synchro ET par l'aperçu des réglages (§20) —
  jamais une copie. Deny-list `sensitive` toujours infranchissable, `serial` et
  `public_token` structurels.
- **Sync produit par référence** : politiques chargées en une requête par run,
  champs/customs/contact SAV/identité référence gouvernés par la politique de la
  référence de CHAQUE produit ; `visible_fields_json` devient par produit ;
  produit sans référence → publication minimale sûre + événement système (§18),
  jamais de repli sur la config globale.
- **Plaque signalétique** : liste blanche par référence dans la boucle ; les
  lignes `specs` sont gouvernées par le pseudo-champ `nameplate_specs` ; la
  fiche interne reste strictement non contrainte.
- **§9** : un champ `mandatory` du gabarit interdit par la référence déclenche
  une alerte système nommant référence et champ — la valeur n'est jamais
  publiée, la confidentialité gagne.
- La sélection globale de l'écran Sync SQL n'a PLUS d'effet sur les produits
  (les bundles suivent au lot P3 ; l'écran sera nettoyé au lot P5).

Tests : REF-1..5, §9, §18, PORTAL-1 ; suite complète 2373, 0 échec.

## 1.52.0

**feat(gouvernance) : le socle « la référence décide ce qui est public » — posé,
migré, dormant.** Lot P1 de la mission gouvernance des données publiques par
référence. Migration principale **0025**.

- **Nouvelle table `reference_publication_fields`** : une ligne = « cette
  référence publie cette clé sur cette surface » (`product_sheet`, `bundle`).
  L'absence de ligne = champ interne : un champ ajouté demain ne devient jamais
  public tout seul.
- **Reprise automatique (§16)** : chaque référence existante reçoit la politique
  équivalente à la publication EFFECTIVE d'aujourd'hui (défauts et filtrage
  serveur de la sync répliqués en copies figées, verrouillées par un test qui
  casse si le code canonique bouge). Aucun changement visible côté clients —
  prouvé par la suite complète sans modifier un test existant.
- **`ReferencePublicationRepository`** : liste blanche serveur par surface
  (deny-list `sensitive` infranchissable, `client` cochable — décision PO),
  remplacement atomique, `custom:<id>` validés par portée réelle (global /
  sous-ensemble parent / référence), mode sûr §18 (référence inconnue → jeu
  minimal + événement système), défauts §17 centralisés et branchés sur la
  création de références (saisie et imports).
- **Rien n'est branché** : sync miroir, plaque, bundles et écrans lisent la
  config globale comme avant. La bascule des consommateurs arrive aux lots
  P2 (fiche/plaque) et P3 (bundles).

Suite complète : 2364 tests, 0 échec (2346 existants intacts + 18 nouveaux).

## 1.51.0

**docs(sav) : le mode d'emploi français du module SAV — et une documentation qui
ne peut plus mentir.** Dernier lot de la mission SAV (S7). Aucune migration.

- **`docs/SAV_RMA.md`** : matrice des 12 statuts et de leurs transitions, les
  7 résolutions de clôture, la carte des permissions `rma.*` et leurs défauts
  par rôle, le cycle de vie en schéma, les procédures pas à pas (réception,
  diagnostic, clôture, réouverture, lien public, étiquette), ce qui est installé
  mais éteint, et ce qui n'a jamais été vérifié.
- **Le garde-fou** : un test compare les trois tableaux du document au code,
  dans les deux sens, avec des messages qui nomment le coupable. Détection
  prouvée par cinq mutations. Si la machine à états évolue sans la
  documentation, la suite échoue.
- **R-3** — jouer une migration n'éteint plus les journaux : les quatre
  environnements Alembic passent `disable_existing_loggers=False`, avec un test
  qui échouait avant le correctif et un garde qui couvre tout `env.py` futur.
- **R-2** — l'accès sans connexion au formulaire `/sav` devient un réglage
  cochable (Sync SQL → « Surface publique SAV », sous `reglages.systeme`).
  La valeur en base gagne dès qu'elle a été écrite une fois ; l'environnement
  ne sert que d'amorçage. À ne pas confondre avec la copie des dossiers vers le
  miroir, déjà cochable depuis la v1.44.0.
- **R-1 (défaut opérateur `rma.view_internal_comments`) : volontairement NON
  appliqué.** Le registre des défauts n'est consommé que par les fixtures de
  test — l'appliquer n'aurait rien changé en production. Le solder exige une
  migration de données, hors périmètre : arbitrage ouvert. **En attendant, la
  case reste à cocher à la main sur le rôle opérateur.**
- La section « comment une demande arrive dans la boîte » a été mise à jour au
  merge pour décrire les deux canaux (portail S8 + formulaire public).

Signalé sans correction, documenté tel quel : `rma.export` ne garde aucune
surface ; `rma.add_comments` permet de supprimer le commentaire de n'importe
qui ; un même produit peut être dans deux dossiers actifs (comportement assumé
du code) ; le lien public relève de `rma.edit`.

## 1.50.0

**feat(sav) : le client dépose sa demande de SAV depuis son espace portail —
S8, dernier lot fonctionnel de la mission SAV.** UNE migration, **chaîne
portail uniquement** (révision 0003 : 2 tables).

Décision D9, tenue de bout en bout et verrouillée par test : **une demande
client ne crée JAMAIS un dossier ni un numéro RMA** — elle arrive dans la boîte
« Demandes SAV », et c'est un humain qui convertit.

- **Le portail dépose** (`/client/sav`, compte authentifié obligatoire) dans la
  base portail — boîte aux lettres. Étanchéité : le produit doit appartenir à
  l'organisation du compte, vérifié en session, jamais depuis le formulaire.
  Jusqu'à 4 photos de 8 Mo, format vérifié sur le **contenu réel**, lecture
  bornée, quota 5/24 h par compte, rate-limit. Le client voit « Demande
  reçue » **et rien d'autre**.
- **L'intranet relève** (boucle de fond toutes les 5 min + à l'ouverture de
  l'écran) et recopie dans la boîte principale. Aucune API du public vers
  l'intranet : le geste part de l'intérieur. Relève **at-least-once** avec
  déduplication : une demande ne peut ni se perdre en silence, ni se dupliquer
  (prouvé sous 6 relèves concurrentes sur MariaDB réelle).
- **Garde anti-double-conversion** (reportée de S7) : deux conversions
  simultanées de la même demande donnent UN dossier (prouvé sous 8 threads).
  Le test a d'ailleurs pris en flagrant délit une première version de la
  garde — lecture non verrouillante sous REPEATABLE READ, 8 dossiers créés —
  corrigée en rendant verrouillante la lecture qui décide.
- **Compteur au menu** sur « Demandes SAV », interrupteur
  `APSYS_PORTAL_SAV_ENABLED` (le canal peut rester fermé), aucun mail (lot
  séparé).

⚠️ **Déploiement — trois gestes obligatoires, dans cet ordre** :
`portal-migrate upgrade` → **les deux `GRANT`** pour `apsys_portal_public` sur
les nouvelles tables (**sans eux, l'application publique ENTIÈRE refuse de
démarrer** — tables masquées dans `information_schema`, incident du
2026-07-21 ; instructions dans `database/provisioning/01_create_accounts.sql.example`
§7b) → `up -d`. Et passer le proxy DSM public à `client_max_body_size 40m;`
(premier upload de la surface publique — à 1m, les photos meurent en 413 avant
d'atteindre l'application).

## 1.49.0

**feat(legacy) : signaler et corriger une ligne Legacy — et la correction
survit aux réimportations.** UNE migration, **chaîne Legacy uniquement**
(révision 0002 : 2 tables + 1 colonne nullable ; aucun changement de type).

Avant ce lot, aucune ligne Legacy n'était modifiable — pas même par un
superadmin — et le signalement n'écrivait qu'au journal des bugs : il ne
changeait rien pour le lecteur suivant.

- **Signaler** reste ouvert à tout lecteur (`legacy.consulter`), mais entre
  désormais dans une **file de travail dédiée** (`/legacy/corrections`) avec
  compteur au menu — plus dans le journal des bugs. Contexte relu en base,
  jamais pris au formulaire.
- **Corriger** exige la permission nouvelle **`legacy.corriger`**, accordée à
  **aucun rôle** au déploiement (le superadmin l'a par code ; à distribuer
  dans `/admin/roles`). Distincte de `legacy.administrer` : corriger une
  cellule et détruire un classeur ne se confient pas aux mêmes personnes.
- **La valeur corrigée s'écrit dans la ligne** (la recherche trouve la ligne
  par sa valeur corrigée) ; **l'original est conservé** dans l'historique de
  correction, jamais supprimable. Marqueur « corrigé » sur la fiche, avec
  valeur d'origine, auteur et date.
- **Réimportation** : les corrections sont réappliquées dans la même
  transaction, rattachées par (jeu de données, feuille, n° de série du
  classeur, colonne) — jamais par l'identifiant de ligne, détruit à chaque
  réimport — avec repli sur une **empreinte de contenu** pour les lignes sans
  numéro. Quatre issues possibles, toutes visibles : réappliquée, **résorbée**
  (le classeur porte déjà la valeur), **orpheline** (ligne disparue, valeur
  source changée, colonne disparue, ou correspondance ambiguë — avec le motif),
  remplacée. **Aucune correction n'est jamais supprimée en silence.**
- Verrou de ligne pendant une correction (`FOR UPDATE`) : une réimportation
  concurrente ne peut pas faire disparaître la ligne entre lecture et écriture.

⚠️ **Déploiement : `legacy-migrate upgrade` AVANT `up -d`** — l'intranet refuse
de démarrer si la base Legacy n'est pas à jour. Séquence documentée dans
`docs/database/LEGACY_DB_OPERATIONS.md` §2bis.

## 1.48.0

**fix(intégrité) : plus aucun canal n'échappe à la règle du changement de type
produit — et un produit non conforme n'est plus expédiable via un bundle.**
Aucune migration.

Suite du lot 1.45.0, dont la règle (rétrogradation en amont d'« Expédié »,
refus au-delà) ne couvrait que la sauvegarde web et mobile. Trois chemins
restaient à part :

- **Import CSV** : la règle est extraite en **source unique**
  (`refuse_product_change_when_delivered`) et appelée par l'import. Une ligne
  visant une série déjà affectée est rejetée avec **le motif métier** (statut,
  fiche déjà chez le client) au lieu du générique « Produit deja affecte » ;
  l'import **continue** sur les autres lignes. La réinitialisation du contrôle
  qualité à l'affectation est alignée sur les autres canaux. À noter : une
  garde historique (v1.19.5) refusait déjà toute réaffectation par import — ce
  lot motive le refus et pose une défense en profondeur, il ne ferme pas une
  faille ouverte.
- **Bundles** : une série qui change d'identité **sort de son bundle**
  (décision PO). Le bundle survit, même vide (il cesse simplement d'être
  proposé) ; la sortie est journalisée **des deux côtés** — sur la série et
  sur le colis, pour qu'on comprenne pourquoi un colis annoncé à quatre pièces
  n'en contient plus que trois.
- **Non conformes** (trou découvert au cadrage) : le stock individuel excluait
  les produits non conformes depuis v2.29.1, mais **pas la liste des
  bundles** : un produit non conforme restait expédiable dans un colis. Le
  **bundle entier** est désormais bloqué — écarter le seul élément aurait fait
  partir le carton avec la pièce non conforme dedans, sans trace. L'opérateur
  ouvre le colis, régularise ou retire la pièce ; le bundle redevient
  expédiable seul.
- **Défense en profondeur** : une garde d'éligibilité unique
  (`shipping_eligibility`) est franchie par les **trois** routes d'expédition
  (packing list web, mobile, et l'ancienne route `/logistique/ship`, toujours
  montée bien que plus aucun écran ne poste dessus), pour les produits de
  bundles comme pour les numéros libres. Un refus **vide le lot entier** :
  aucune expédition partielle silencieuse. Le refus emprunte les formats
  existants — l'APK 1.2.1 n'a rien de nouveau à connaître.

⚠️ **Deux requêtes de diagnostic** (fournies et testées, lecture seule) restent
à exécuter sur la base de production : compter les séries déjà incohérentes et
les bundles contenant un non conforme — ces derniers **disparaîtront de la
liste des expédiables dès le déploiement**.

## 1.47.1

**fix(fiche publique) : la plaque signalétique n'est plus rognée en haut (ANO-5).**
Aucune migration.

Défaut constaté en recette v1.43.0 (ligne H2), identique sur mobile et sur PC :
le bandeau de titre « Plaque signalétique » était invisible. Ce n'était pas un
rognage mais un **recouvrement** : l'arc décoratif du hero descend de 90 px dans
la zone de contenu, qui ne commence qu'à 40 px — il peignait par-dessus les
50 premiers pixels de la plaque, soit son bandeau entier, quelle que soit la
largeur d'écran.

- **Correctif d'une ligne** : le conteneur de contenu reçoit l'empilement que
  les enfants du hero portaient déjà (`position:relative;z-index:2`).
- **Le dessin validé est préservé** : l'arc n'a pas bougé d'un pixel, la courbe
  crème et le filet doré habillent toujours la transition — seul l'ordre de
  peinture change. Mesuré au pixel avant/après, en 375 px et en 1280 px.
- La fiche **interne** est inchangée, prouvé octet à octet (même gabarit,
  branche distincte).

## 1.47.0

**feat(logistique) : la packing list porte un code lisible par machine, et devient
un document tourné vers le client.** Aucune migration, aucune dépendance ajoutée,
aucune permission créée.

Besoin d'origine : les ERP de nos clients scannaient l'ancien QR d'étiquette
produit, qui contenait le numéro de série en clair. Depuis le passage au jeton
opaque, un lecteur branché sur un champ « numéro de série » y reçoit une URL,
inutilisable. La réponse est un **second code, sur la packing list** — le document
que le client reçoit — et non une modification de l'étiquette : **aucun carton n'est
à réétiqueter**, toutes les expéditions suivantes portent le code dès le
déploiement.

- **Le code encode UNIQUEMENT le numéro de série**, tel qu'il est stocké : pas
  d'URL, pas de préfixe, pas de séparateur. Y mettre deux champs imposerait une
  convention que l'ERP du client devrait connaître — c'est une négociation
  commerciale, pas un choix technique.
- **Un code par ligne produit**, bundle compris : chaque produit ayant déjà sa
  ligne, aucun traitement particulier n'a été nécessaire.
- **Format réglable** — `code128` (défaut), `qr`, ou aucun code — depuis la page
  Packing lists, sous la permission « Modifier les réglages généraux ». Toute valeur
  inconnue retombe sur le défaut **sans lever** : un PDF d'expédition ne doit jamais
  échouer à cause d'un réglage.
- **Le réglage est lu au rendu, jamais gelé** dans l'instantané : le contenu métier
  d'un document reste figé, sa mise en forme suit le réglage courant. Changer d'avis
  ne demande donc aucune migration de données.
- **Le code passe sous la ligne, pour les deux formats** : un Code 128 encodant
  `IN-000001` mesure 40,70 mm ; lui faire une colonne imposerait de rogner plus de
  22 mm sur la désignation. Module 0,25 mm et barres de 8,0 mm (la règle usuelle
  demande ≥ 6,11 mm) ; QR de 12,0 mm, dessiné avec la validation de taille de module
  active.

### Le document change de nature

- **Les champs logistiques ne sont plus imprimés.** Ils restent saisis, contrôlés à
  l'expédition et conservés dans l'instantané : ce sont des informations de
  préparation interne. Le tableau se limite à `N° · Numéro de série · Référence ·
  Désignation · Bundle`.
- **Séparation par sous-ensemble** au lieu de la famille : chaque bloc porte son
  titre, et le sous-ensemble quitte le tableau au lieu d'être répété sur chaque
  ligne.
- **L'en-tête porte le client et non l'auteur.** Le nom du client est figé dans
  l'instantané à l'expédition, dans la couche application — donc les packing lists
  créées depuis le mobile le portent aussi.

⚠️ **Les packing lists émises AVANT ce lot n'ont pas de client dans leur instantané**
et s'affichent sans cette ligne. Aucun repli sur la fiche produit courante n'a été
ajouté : ce serait injecter une donnée vivante dans un document figé.

✅ **Un défaut préexistant disparaît** : l'ancienne largeur de colonne imposait un
plancher de 16 mm par champ logistique sans plafonner la somme — le tableau
débordait la marge droite dès **3** champs et sortait de la page dès **4**. La
largeur est désormais fixe (162 mm) et ne dépend d'aucun réglage.

⚠️ **Aucune lecture optique n'est prouvée.** Les tests vérifient la valeur et la
position transmises aux primitives de dessin, jamais les pixels produits : qu'un
scanner lise le code sur papier reste à constater sur imprimante.

## 1.46.1

**fix(étiquettes) : compensation de la dérive verticale d'impression de la planche
L6008 (ANO-1).** Aucune migration.

Défaut constaté à la **première impression physique du projet** (recette v1.43.0,
ligne C5) : le contenu des étiquettes est décalé vers le bas d'environ 1 mm.

**La mesure a corrigé le diagnostic initial.** Ce n'est pas un décalage uniforme —
qu'un simple offset aurait corrigé — mais une **dérive progressive** : le contenu
descend rangée après rangée, l'écart atteignant +1,0 mm sur la 26ᵉ. C'est une erreur
d'**agrandissement** du moteur d'impression (avance papier), proportionnelle à la
distance depuis le bord d'attaque. Conséquence pratique : la fonction « Image Shift »
du pilote, qui ne fait que translater, **ne peut pas la corriger**.

Ce n'est pas non plus un défaut du gabarit : la grille est calculée en flottants
exacts (13,50 mm + rangée × 10 mm), l'erreur numérique est de l'ordre de 10⁻¹³ mm.

- **Compensation par contraction de l'axe Y** (`L6008_V_SCALE`), appliquée dans
  `cell_top_from_page_top_pt` — **le point de passage unique** de la grille
  verticale. La rangée 0 ne bouge que de 0,05 mm, la rangée 26 remonte de 1,00 mm,
  les intermédiaires au prorata.
- **La hauteur de cellule n'est pas mise à l'échelle** : seules les *positions*
  dérivent. L'étirement à l'intérieur d'une étiquette vaut 0,04 mm, négligeable.
- Trois tests ajoutés : écart nul en haut de page, exactement la dérive mesurée en
  bas, linéarité entre les deux, et la distance de référence vaut bien 273,50 mm.

⚠️ **`L6008_V_DRIFT_MM` est propre à l'imprimante sur laquelle la mesure a été
faite** (Konica bizhub C258), exactement comme `L6008_PRINT_OFFSET_Y_PT` avant lui.
Sur une autre imprimante, la compensation serait inadaptée : remettre la constante à
`0.0` restitue le gabarit Avery pur.

## 1.46.0

**fix(qualité) : un produit non conforme sort de « à traiter » et ne vit plus que
dans « Contrôles non conformes » (ANO-3).** Aucune migration.

Défaut constaté en recette v1.43.0 : un produit déclaré non conforme restait dans
la liste « Contrôle qualité à traiter », qu'il polluait durablement. Le critère de
cette liste est « pas de contrôle OK » — et un produit non conforme n'a pas de
contrôle OK, donc il y restait.

- **L'exclusion porte sur le STATUT, jamais sur le résultat du contrôle.** L'écran
  « Contrôles non conformes » **inclut** sur `Product.statut` ; exclure « à traiter »
  sur un autre axe aurait créé des produits absents des **deux** listes — donc
  invisibles. En excluant sur l'axe exact qui inclut, les deux listes sont des
  **complémentaires**, par construction. Un test le vérifie comme une propriété.
- **Les deux canaux changent** (web et API mobile), et **aucun produit ne devient
  inaccessible** : la route mobile n'applique le critère qu'en l'absence de numéro ;
  avec `?sn=` ou `?sns=` elle passe par `active_by_serials`, qui l'ignore. Un non
  conforme reste donc atteignable **en le scannant**. Aucun lot mobile requis.
- **Retour à conforme** (comportement existant, désormais verrouillé par un test) :
  un nouveau contrôle OK sur un produit non conforme le fait repasser en conforme,
  et l'historique append-only **conserve les deux passages**.
- **Écran « Contrôles non conformes »** : ajout du lien **Historique** par ligne, aux
  mêmes clés que les deux autres écrans qualité. Le bouton de re-contrôle existait
  déjà.
- **Report du lot 1.45.0 — un libellé qui mentait** : les messages de suppression
  d'historique QC annonçaient « statut(s) remis en **fin de fabrication** » alors que
  le code remet en **« Contrôle qualité en cours »**. Corrigé aux **deux** endroits,
  et le statut est désormais **interpolé depuis la constante** : le message ne peut
  plus diverger du code.
- **Renommage** de « Personnalisation fiche produit interne » en **« Références et
  fiche interne »** : la page héberge la gestion des références, que l'ancien libellé
  masquait (confusion constatée en recette). Cinq endroits alignés, dont le titre
  d'onglet du navigateur. Le bandeau de page bascule sur la clé `attributes.title`
  (déjà au registre, inutilisée) au lieu de `catalog.title`, **partagée par quatre
  écrans**. Aucune route, aucun nom de gabarit, aucune clé nouvelle.

⚠️ **Si le libellé de cette page a déjà été personnalisé à l'écran**, la valeur
stockée continue de gagner sur le nouveau défaut : rétablir le défaut depuis le mode
personnalisation sur les clés `nav.attributes` et `attributes.title`.

⚠️ **Asymétrie constatée, non corrigée** : l'avertissement de réécriture d'un
contrôle qualité n'existe que sur le **canal mobile**. Le chemin web écrase sans
prévenir — l'historique en garde la trace, mais l'opérateur n'est pas averti.

## 1.45.0

**fix(produits) : changer le type d'un produit ne laisse plus une série expédiable
sans contrôle qualité (ANO-4).** Aucune migration.

Défaut constaté en recette v1.43.0 : changer le produit d'une série déjà en fin de
fabrication effaçait son contrôle qualité **sans toucher son statut ni son
emplacement**. La série retombait dans « à traiter » tout en restant `Produit
fabriqué` / `Stock`, visible en logistique — **on pouvait expédier un produit dont
le contrôle venait d'être invalidé**. Sa fiche `FAB` restait par ailleurs attachée
à l'ancien produit.

La cause traversait deux fichiers, d'où son invisibilité : la garde de mise en
stock (`resolve_stock_transition`) est appelée **depuis les routes**, donc avant
la sauvegarde — elle lisait le contrôle qualité *encore valide*, celui que la même
sauvegarde s'apprêtait à effacer.

- **Une seule décision, dans `persist`** — le seul point par lequel les deux canaux
  (web et API mobile) passent obligatoirement. Une garde recopiée dans chaque route
  est une garde qu'on oublie à la troisième.
- **Série encore dans l'entreprise : rétrogradation d'un bloc.** Contrôle qualité
  effacé, statut ramené à « Contrôle qualité en cours », emplacement vidé — le tout
  **dans le même upsert**, donc il n'existe aucun instant où la série serait à la
  fois sans contrôle et en stock.
- **Série sortie de l'entreprise : changement REFUSÉ.** Périmètre du refus =
  `PUBLIC_MIRROR_STATUSES` (`Expédié` et tout l'aval) — ce ne sont pas des statuts
  réécrits à la main, mais exactement ceux pour lesquels une fiche publique existe
  déjà chez le client. *On peut retoucher un produit encore chez nous ; on ne
  réécrit pas ce qu'un client a reçu* — la réponse métier est un nouveau numéro de
  série.
- **Contrat mobile inchangé** : `ProductChangeRefusedError` hérite de
  `ProductStockTransitionError`, que les deux routes savaient déjà traduire
  (redirection avec message / `ApiError` 409). L'APK 1.2.1 n'a aucun format nouveau
  à connaître.
- **La fiche de fin de fabrication n'est jamais touchée** : aucune clé étrangère ne
  la relie à une série, elle reste un document figé et opposable. Son numéro est
  consigné au journal, c'est par là qu'on retrouve quelle fiche a cessé de valoir.
- **Journal** : la rétrogradation et le refus produisent chacun une entrée dédiée ;
  le refus survit à la transaction annulée.

⚠️ **Le correctif empêche de nouveaux cas, il ne répare pas les anciens** : les
séries déjà dans ce double état y restent. Un inventaire des séries `Produit
fabriqué`/`Stock` sans contrôle qualité OK est à faire côté production.

⚠️ **Deux canaux échappent encore à la règle**, découverts et déclarés pendant ce
lot, non corrigés ici : l'**import CSV** (`ProductImportService` écrit sans passer
par `persist`) et les **bundles** (une série rétrogradée sort du stock libre mais
pas de son bundle, et l'expédition par bundle ne re-contrôle aucun produit).

## 1.44.0

**feat(SAV mobile) : contrat serveur RMA pour l'app mobile (lot S6).** Aucune migration.

Endpoints mobiles RMA (`/api/mobile/rma/...`) : liste paginée des dossiers actifs,
détail, création (idempotente), ajout de produit (idempotent), réception, et pièce
jointe photo (multipart, 8 Mo max). Le scan d'un produit affecté expose deux actions
secondaires **additives** — `rma_create_case` et `rma_add_to_case` — annoncées
uniquement si le rôle détient `rma.create` / `rma.edit` (alignées sur les permissions
des routes). Le resolver de jeton mobile gère aussi les jetons de dossier RMA
(étiquette J8165) ; la branche produit historique reste inchangée (rétrocompat APK).
Nouvelles capacités annoncées : `rma.mobile`, `rma.attach_photo`. Garde anti-IDOR
sur l'accès aux produits d'un dossier ; CSRF vérifié avant permission ; idempotence
transactionnelle sur les créations.

## 1.43.0

**feat(séries) : la génération automatique produit `IN-000001`, et les préfixes
du parc historique démarrent dans un bloc réservé.** Aucune migration.

Contexte : les numéros de série historiques (classeurs Excel INNLED / Muza / EVE,
~37 000 séries) ne sont **pas encore importés**. Or la détection de doublon ne
compare qu'à la base courante : générer `A000123` aujourd'hui créait un doublon
**silencieux**, révélé seulement au moment de l'import — étiquettes déjà
imprimées et collées.

- **Préfixe par défaut `IN-` (6 chiffres).** Le champ « Préfixe » laissé vide ne
  produit plus des nombres nus (`0000001`) mais `IN-000001`. Choix
  **structurel** : aucune série historique ne contient de tiret après une
  lettre (les formes à initiale alphabétique n'en ont pas ; la seule forme à
  tiret commence par des chiffres). Une série à initiale alphabétique contenant
  un tiret est donc **disjointe du parc historique par construction**, quelle
  que soit la croissance future des compteurs Excel — sans qu'aucune liste n'ait
  à être maintenue. 9 caractères, un cran sous le plafond de 10 : la police de
  l'étiquette tombe à 4,45 pt au lieu de 3,95 pt à 7 chiffres (mesuré).
- **Planchers du parc historique.** Sur un préfixe historique (les 26 lettres,
  `AA`, `PE`, `030-`), la génération démarre dans un **bloc haut réservé** :
  `A900001`, `AA90001`, `PE9001`, `030-9001`. On ne stocke ni les numéros
  historiques ni leur maximum — un maximum se périmerait à chaque ligne saisie
  dans un classeur, **un plancher non**. Les compteurs Excel travaillent en
  blocs de 100 000 (blocs 0 et 1) et totalisent ~37 000 séries en dix ans : le
  bloc 9 leur est hors de portée.
- **Départ manuel sous le plancher refusé**, sur les **deux canaux** (web et
  mobile), avec le même message nommant le premier numéro autorisé. Sans ce
  refus, une saisie à la main contournait entièrement la réservation.
- **Correctif de fond du calcul du numéro suivant.** `next_parts()` cherchait le
  maximum à une largeur **figée** et ignorait les séries d'une autre largeur :
  avec le préfixe `IN-`, la suite de `IN-000012` serait repartie à `IN-0000001`
  (7 chiffres), soit deux formats sous un même préfixe et aucune erreur levée.
  La largeur est désormais une propriété du schéma pour les préfixes connus.
- **Périmètre inchangé :** contrat mobile (préfixe toujours obligatoire, départ
  toujours explicite), gabarit d'étiquette (emplacement fixe, réduction
  automatique de police), séries déjà en base, et préfixes libres — `NX`, `GLA`…
  gardent exactement le comportement d'avant.

## 1.42.0

**fix(rbac) : le RBAC jusqu'au bout + corbeille à permissions granulaires.**

⚠️ **CHANGEMENT DE COMPORTEMENT — le rôle `admin` PERD deux capacités.** Les deux
nouvelles permissions ne sont accordées à **aucun rôle** : le superadmin les
détient par code, et personne d'autre tant que le PO ne les a pas cochées dans
`/admin/roles`. Concrètement, après déploiement, un `admin` **ne peut plus** :

- supprimer en masse par **préfixe** ou par **catégorie** (`produits.corbeille_masse`) ;
- **vider définitivement** la corbeille (`produits.purger`).

C'est **voulu** : ce sont les trois seules actions de l'écran capables de vider un
catalogue entier sur une faute de frappe, ou de détruire sans recours. Le PO
décide lui-même qui en hérite. **Réversible en deux clics** dans `/admin/roles`,
sans redéploiement. L'`admin` conserve la suppression ciblée (numéro, plage) et la
restauration, et ne gagne **aucun** droit par ce lot.

**Aucune migration** (principale ni miroir) : le registre des permissions est du
code, et ce lot n'accorde aucune permission à aucun rôle.

### Le défaut corrigé

Le PO a coché « Générer des numéros de série » (`series.generer`) sur le rôle
`operateur`, s'est connecté… et la fonction n'est pas apparue. La route était bien
gardée par la permission ; c'est le **lien** qui manquait, parce que `base.html`
testait `user.role in ["superadmin", "admin"]`. Un rôle **sur mesure** ne l'aurait
jamais vu, quoi qu'on y coche. Chaque contrôle de nom de rôle restant était un
endroit où la promesse « une permission cochée produit la fonction » était fausse.

- **Menus** (`base.html`) : « Générer » → `series.generer` ; « Facturation » →
  `facturation.gerer` ; « Corbeille » → `produits.corbeille`. Tuile « Corbeille »
  du tableau de bord alignée (elle menait à un 403 pour l'opérateur).
- **Création de compte par l'API mobile** (`/api/mobile/users/save`) : le rôle est
  validé contre la table `roles`, comme le fait déjà la route web — un rôle sur
  mesure (« Manager ») est enfin accepté, un rôle inconnu reste refusé. Les gardes
  d'autorité superadmin de `/users/save` y sont transposées (deux chemins, une
  seule règle).
- **Visibilité des widgets** (`PageModuleLayoutRepository`) : `MODULE_REQUIRED_ROLES`
  → `MODULE_REQUIRED_PERMISSIONS`. Verdict identique pour les 3 rôles système.
- **Création de produit par l'API mobile** (`/mobile/product/save`,
  `/mobile/scan/save`, `/mobile/csv/import`) : `produits.creer` /
  `referentiel.gerer` au lieu de `RolePolicy.is_admin`, alignés sur la route web.
- **Garde-fou anti-rechute** : `tests/test_rbac_role_names_guard.py` échoue si un
  nom de rôle non-superadmin réapparaît dans une condition d'accès (gabarits,
  routes web et API), sur **plusieurs formes syntaxiques** (`==`, `!=`, `in [...]`,
  `in (...)`, `in {...}`, `not in`, comparaison inversée, `ADMIN_ROLES`/`SCAN_ROLES`),
  avec allowlist explicite et commentée. Les gardes d'autorité `superadmin`
  (dernier superadmin, auto-enfermement, attribution du rôle) restent intactes.

### Corbeille — trois niveaux au lieu d'un

Les sept actions de `POST /serials/action` passaient **toutes** par
`series.generer` : le droit de *générer* des numéros commandait le droit de les
*détruire*, y compris définitivement. `produits.corbeille` existait mais ne gardait
rien. La route vérifie désormais la permission **de l'action demandée** :

| Action | Permission |
|---|---|
| `delete_serial`, `delete_plage` | `produits.corbeille` |
| `restore_serial`, `restore_all` | `produits.corbeille` |
| `delete_prefixe`, `delete_categorie` | `produits.corbeille_masse` *(nouvelle)* |
| `empty_trash` | `produits.purger` *(nouvelle)* |
| affichage de `/serials/manage` | `produits.corbeille` |

L'écran dit la vérité : chaque bloc n'apparaît que si sa permission est détenue —
jamais un bouton qui échoue, jamais un bouton caché dont la route resterait
ouverte. Le libellé du vidage définitif dit maintenant qu'il est **irréversible**,
contrairement à la mise en corbeille.

### À faire par le PO après déploiement

- Dans `/admin/roles`, décider qui obtient **`produits.corbeille_masse`** et
  **`produits.purger`** — personne ne les a au départ, superadmin excepté.
- Vérifier le défaut d'origine : cocher `series.generer` sur un rôle, se connecter
  avec, constater que l'entrée « Générer » apparaît.
## 1.41.0

**feat(logistique) : « bon de livraison » devient « packing list », et un produit
regroupé en bundle quitte le stock individuel.** Aucune migration.

- **Stock individuel = produits LIBRES uniquement.** `count_stock` /
  `stock_list` excluent désormais tout produit membre d'un bundle
  (`_not_bundled_criterion`, NOT EXISTS sur `bundle_items` avec `trim()` des
  deux côtés — même convention de comparaison que `stock_bundles`). Un produit
  regroupé s'expédie par la ligne de son bundle, déjà sélectionnable juste à
  côté dans le même écran : rien ne devient inexpédiable. Objectif métier :
  ne plus pouvoir expédier à l'unité un produit qui appartient à un lot
  constitué. **Auto-réparateur** — `supprimer_bundle` supprimant le bundle EN
  BASE (pas de suppression logique), défaire le regroupement remet aussitôt les
  produits au stock individuel.
- **Renommage « packing list »** sur toute la surface visible : écrans
  Logistique, écran de fin de fabrication, réglages Sync SQL, portail client
  (navigation, liste, détail), titre et pied du PDF, libellé de la permission
  `logistique.expedier`, messages de confirmation.
- **Préfixe des numéros : `BL` → `PL`.** Le `counter_key` stocké en base est
  indépendant du préfixe d'affichage, donc **le compteur continue** : après
  `BL000007` vient `PL000008`, sans remise à zéro ni collision. Les documents
  déjà émis **gardent leur numéro `BL`** — ils restent trouvables par la
  recherche et par leur URL.

**Hors périmètre, volontairement :**

- **L'application Android dit encore « Bon de livraison »** (5 chaînes dans
  `strings.xml` + occurrences Kotlin) : le renommage mobile demande un lot
  dédié et un nouvel APK. Les 3 messages d'erreur renvoyés par
  `/api/mobile/*` sont donc **laissés en « bon de livraison »** — les aligner
  seuls afficherait deux vocabulaires sur un même écran.
- **Les identifiants techniques ne changent pas** : table `delivery_notes`,
  modules `delivery_note` / `bons_livraison`, clés JSON (`delivery_note_serial`),
  routes (`/logistique/delivery-note/…`, `/client/delivery-notes`). Aucun impact
  sur le contrat mobile ni sur les liens existants.
- ⚠️ **Libellés déjà personnalisés via l'édition en ligne** : `ui_text` renvoie
  la surcharge stockée quand elle existe, et seulement à défaut le texte du
  code. Une étiquette retouchée par le PO continuera donc d'afficher « bon de
  livraison » tant qu'elle n'est pas re-modifiée dans l'interface.

## 1.40.0

**feat(sav) : lot S5 — consultation client d'un dossier SAV par jeton
(`/r/{jeton}`), DÉPLOYÉE MAIS ÉTEINTE.**

Le client scanne le QR de l'étiquette S4 et consulte l'état de son dossier sans
compte. C'est la première fois qu'une donnée de dossier SAV franchit la cloison
vers l'extérieur — le lot part donc en production **inactif** (décision PO du
2026-07-25) : tables miroir créées **vides**, aucune projection, `/r/{jeton}` en
404 tant que le PO n'a pas coché l'interrupteur.

- **Migration MIROIR `0005_mirror_rma_cases`** (aucune migration principale) :
  `mirror_public_rma_cases` (clé de lecture `public_token`, UNIQUE) et
  `mirror_public_rma_comments`. Aucune colonne de numéro de série hors du
  `payload_json` — le miroir SAV n'est pas un annuaire de séries interrogeable.
  Les deux tables entrent dans `REQUIRED_MIRROR_TABLES` (GRANT déjà au niveau
  base, aucun GRANT nouveau).
- **Interrupteur + liste blanche** dans les réglages Sync SQL
  (`reglages.systeme`) : `rma_public_enabled` **éteint par défaut** gouverne la
  **COPIE**, pas l'affichage — l'éteindre **purge** les tables miroir à la
  synchro suivante. La liste blanche des champs cochables est **EN DUR dans le
  code** et le chargeur des réglages **filtre** ce qu'il lit : un champ absent
  du code ne peut pas être coché, même par une écriture directe en base.
  Structure toujours projetée (numéro, statut en **libellé FR**, date
  d'ouverture) ; optionnels décochés par défaut (réception, clôture, résolution,
  nom du client, séries, désignations, panne déclarée, messages du SAV).
- **Exclusions structurelles** (aucune case, aucune option) : diagnostic,
  intervention, résultat, technicien, état esthétique, accessoires, commentaires
  `internal`, **toutes** les pièces jointes, **tout** le journal d'événements,
  contact, priorité, affectataire et identifiants internes.
- **Projection** `MirrorSyncService._sync_public_rma_cases` (DELETE+INSERT) :
  un dossier n'est publié que si l'interrupteur est allumé et que son jeton est
  **non nul** — un lien **révoqué** (S4) fait donc disparaître le dossier du
  miroir. **Aucun filtre de statut** : un dossier clôturé ou annulé reste
  consultable. Les commentaires ne sortent qu'à `visibility = customer` ET case
  cochée, l'auteur réduit au libellé neutre « Service SAV ».
- **Route publique `GET /r/{public_token}`** : rate-limit d'abord (429), format
  du jeton ensuite, puis lecture miroir. Jeton malformé, inexistant ou révoqué →
  **même 404, même corps** (aucune fuite d'existence). Lecture seule, aucun
  formulaire, aucun lien vers l'intranet. Gabarit `rma/public_show.html` sans
  filtre `safe` ni asset interne.
- **Piège fermé** : `RmaRepository.find_by_public_token` refuse désormais tôt
  ce qui n'est pas un jeton bien formé. Un appel avec `None` produisait
  `WHERE public_token IS NULL`, c'est-à-dire exactement les dossiers
  **révoqués** — soit l'inverse de la révocation, et un 500 dès deux dossiers.
  Même garde dans le lecteur miroir, avant toute connexion.

- **Robustesse de déploiement** : si le miroir n'est pas encore migré en `0005`,
  l'étape de projection SAV est un **no-op** au lieu de faire échouer la synchro
  entière (fiches produit, bundles et bons de livraison compris) sur un
  `ProgrammingError`. L'exigence de migration reste portée par
  `REQUIRED_MIRROR_TABLES` : l'application **publique**, qui lit ces tables,
  refuse de démarrer sans elles.

**Déploiement : ce lot n'est PAS « code seul »** — il faut passer la migration
du **miroir** (`mirror-migrate upgrade`, build `--profile tools`). Cf. la note
de livraison `docs/ai/BRIEF_SAV_RMA_S5.md` §9.

## 1.39.0

**fix(archive+rbac) : les rôles sur mesure deviennent utilisables — dérive de
type dans la base d'archive, et gestion des rôles sans mot de passe.**

Créer un rôle sur mesure était possible depuis la mission RBAC, mais **y
affecter quelqu'un renvoyait une erreur 500** en production (incident
`5907bebaed46`, journal des bugs #4, v1.37.0) :
`(1265, "Data truncated for column 'role' at row 1")` sur un `INSERT INTO users`
— alors que la table principale était parfaitement conforme (`varchar(50)` +
FK vers `roles(name)`, migration `0021` bien appliquée).

**Cause racine — une classe de défauts, pas un cas isolé.** L'ENUM survivait
dans la **base d'archive append-only**, alimentée par des déclencheurs
`AFTER INSERT/UPDATE/DELETE` posés sur la principale.
`scripts/setup_archive_backup.py` recopiait les types à la création puis ne
gérait plus que les colonnes **nouvelles** : il ne comparait jamais le type
d'une colonne déjà présente. Toute migration qui **change un type** laissait
donc l'archive en arrière, et l'ancien type faisait **échouer l'écriture dans la
base principale**. Les deux seuls changements de type de tout l'historique
étaient tous deux touchés, ce qu'ont confirmé les `SHOW CREATE TABLE` en
production :

- `0021` — `users.role` `enum(...)` → `varchar(50)` : le bug du jour ;
- `0020` — `quality_control_rules.procedure_pdf` `BLOB` → `LONGBLOB` : archive
  restée en `blob` (plafond 65 535 octets), donc **toute procédure QC en PDF de
  plus de 64 Ko était rejetée ou tronquée** — défaut silencieux, corrigé ici.

### Réconciliation des types de l'archive (`scripts/setup_archive_backup.py`)

- **Jamais d'ENUM ni de SET dans l'archive**, à la création comme à la
  réconciliation : ils deviennent `varchar(255)`. L'archive est un **journal
  d'histoire** — elle doit accepter tout ce que la principale a accepté, y
  compris des valeurs devenues invalides depuis. Un ENUM y est une bombe à
  retardement à chaque évolution du vocabulaire (rôles, statuts…).
- **Jamais de rétrécissement** : si la principale s'est rétrécie, la colonne
  d'archive reste large et la divergence est **signalée** — la convertir
  tronquerait de l'histoire déjà enregistrée.
- **Idempotence stricte** : comparateur tolérant aux formes équivalentes
  (`int(11)` ≡ `int`, casse, `character set` / `collate`) ; deux exécutions
  consécutives ⇒ **aucun `ALTER`** (une réécriture inutile coûterait une table
  d'archive entière à chaque déploiement).
- **Compte-rendu explicite** : chaque colonne réconciliée
  (`table.colonne : ancien -> nouveau`) et chaque divergence laissée en place
  est nommée en sortie. Un déploiement qui répare silencieusement une base de
  production est un déploiement qu'on ne sait pas auditer.
- **Aucune migration Alembic** : l'archive n'est pas gouvernée par Alembic. La
  réparation se fait en **rejouant `archive-setup`** avec l'image reconstruite
  (`--profile tools` obligatoire).

### Gestion des rôles (`/users`)

- **Nouvelle action dédiée `POST /users/change-role`** (`utilisateurs.gerer`) :
  changer un rôle **sans toucher au mot de passe**. Le formulaire unique de la
  page exigeait un mot de passe : changer un rôle obligeait jusqu'ici à
  réinitialiser celui de la personne. Dans la liste, la pastille de rôle devient
  un sélecteur par ligne.
- **`session_version` incrémentée** à chaque changement de rôle : sans cela, une
  rétrogradation ne prenait effet qu'à la prochaine déconnexion — la personne
  gardait ses anciens droits en séance.
- **Gardes d'escalade** : rôle inconnu refusé ; **jamais son propre rôle**
  (auto-enfermement) ; **dernier superadmin non rétrogradable** (rétrograder un
  superadmin reste permis s'il en reste un autre) ; **seul un superadmin
  attribue — ou modifie — le rôle superadmin**, sur les deux routes.
- **Contournement fermé** : `/users/save` est un **upsert qui écrase le mot de
  passe**. On pouvait donc reprendre un compte superadmin en le « recréant »,
  alors que `/users/reset-password` l'interdit explicitement. Il refuse
  désormais tout compte superadmin existant — deux chemins, une seule règle.
- Changement de rôle **journalisé** (acteur, cible, ancien rôle, nouveau rôle ;
  aucun mot de passe ni hachage).

### Tests

- `tests/test_archive_type_reconciliation.py` (**intégration**, MariaDB
  testcontainers — ENUM, LONGBLOB et déclencheurs n'existent pas sous SQLite) :
  l'incident reproduit **de bout en bout** depuis l'état réel des bases de
  production, puis l'`INSERT` qui repasse ; le cas `BLOB → LONGBLOB` avec une
  charge de 200 Ko relue intacte ; jamais d'ENUM ; pas de rétrécissement ;
  idempotence ; non-régression de l'ajout de colonne.
- `tests/test_users_change_role.py` (unitaire) : matrice CSRF/permission,
  incrément de `session_version` vérifié explicitement, les quatre gardes, et le
  mot de passe du superadmin **inchangé** après tentative de reprise.

**Pourquoi ni les tests ni la validation au boot ne pouvaient l'attraper** : les
tests rejouent les migrations depuis zéro (la conversion a donc toujours lieu)
et **aucun banc de test ne posait les déclencheurs d'archive** ; la validation
au démarrage ne compare que la révision Alembic et la **présence** des tables,
jamais la forme des colonnes ni la base d'archive. La base annonçait
« 0024 = head », le boot passait au vert.

**Déploiement** : la correction n'a d'effet qu'après avoir **rejoué
`archive-setup`** avec l'image reconstruite — build **`--profile tools`**
obligatoire, sinon l'image reste périmée et ne corrige rien en silence.
## 1.38.0

**feat(sav) : lot S4 — étiquette J8165 du dossier SAV et maîtrise du lien
public (régénération / révocation).**

Le dossier SAV reçoit son **support physique** (une étiquette à coller sur le
carton de retour) et son **adresse publique maîtrisée**. **Zéro migration** : le
schéma `0024` porte déjà `rma_cases.public_token` (nullable, unique) et
`rma_events.event_type` est un VARCHAR libre. Aucune permission nouvelle.

- **Étiquette PDF** `GET /sav/dossiers/{id}/label.pdf` (permission
  `rma.print_label`, `copies` borné à [1, 8]) : planche Avery **J8165**, générée
  par `rma_label_pdf` sur le même gabarit que l'étiquette de bundle. Elle porte
  le numéro `RMA-AAAA-XXXXXX` en évidence, le nom du client, les numéros de
  série (tronqués en « +N » au-delà de cinq) et le **QR du jeton opaque**.
- **Maîtrise du lien public** (`rma.edit`) :
  `POST …/token/regenerate` écrit une nouvelle valeur — **l'ancienne URL cesse
  de fonctionner** — et `POST …/token/revoke` remet la colonne à `NULL` (plus
  aucune URL valide, geste **idempotent**). Régénérer après révocation redonne un
  lien. Aucun de ces gestes n'est bloqué sur un dossier clôturé : couper l'accès
  client après clôture est précisément le cas d'usage.
- **Jamais d'étiquette au QR mort** : sur un dossier révoqué, la route
  d'impression **refuse** avec un message explicite — elle ne régénère pas en
  douce (le PO aurait révoqué pour rien) et ne produit pas de PDF pointant sur
  une URL tronquée.
- **Le jeton ne fuit pas** : deux nouveaux types d'événement
  (`token.regenerated`, `token.revoked`) journalisent le **geste et son auteur**,
  jamais la valeur du jeton — ni dans les métadonnées, ni dans un message de
  flash, ni dans un log. Le lien complet ne s'affiche que sur la page du dossier,
  derrière `rma.view`.
- **UI** : panneau « Lien public & étiquette » sur le détail — URL copiable ou
  mention « Lien public révoqué », bouton d'impression (désactivé tant que le
  lien est révoqué) et boutons Régénérer / Révoquer avec confirmation.
- ⚠️ **Le QR pointe vers `/r/{jeton}`, page livrée en S5** : jusque-là, scanner
  une étiquette donne un **404**. C'est assumé — une étiquette collée sur un
  carton ne se ré-imprime pas quand la page arrive. **Recommandation : ne pas
  imprimer d'étiquettes de production avant S5.**

## 1.37.0

**feat(sav) : lot S3b — réception/diagnostic par produit, commentaires, pièces
jointes (upload + téléchargement) et conversion des demandes publiques.**

S3a avait livré le noyau web du SAV (liste, création, détail, produits, cycle de
vie). S3b **complète la surface interne** en branchant les guards
(`verify_csrf` + `require_web_user`) autour des cas d'usage S2 restants. **Zéro
nouvelle logique métier, zéro migration** (schéma 0024 déjà en production).

- **10 routes** dans `app/web/routes/rma.py`, toutes gardées par une permission
  et — pour les POST — par un jeton CSRF vérifié **avant** tout le reste :
  `receive` / `diagnose` par produit (`rma.receive` / `rma.diagnose`), ajout et
  suppression logique de commentaires (`rma.add_comments`), téléversement,
  téléchargement et suppression logique de pièces jointes
  (`rma.manage_attachments`), liste des demandes `/sav` (`rma.view`) et
  conversion demande → dossier (`rma.create`). Erreur métier ⇒ flash PRG 303,
  jamais de 500.
- **Commentaires internes filtrés à la lecture** : un utilisateur sans
  `rma.view_internal_comments` ne reçoit aucun commentaire `internal` — ni dans
  le contexte de rendu, ni dans le HTML. Corollaire de durcissement : il ne peut
  pas non plus en supprimer un par identifiant forgé.
- **Pièces jointes — trois gardes** : lecture d'upload **bornée** au plafond des
  settings + 1 (jamais de fichier géant chargé en mémoire ; la validation reste
  celle du cas d'usage S2) ; **anti-IDOR** au téléchargement (le dossier de
  l'URL fait partie du critère de lecture — une pièce d'un autre dossier ou
  supprimée logiquement renvoie 404) ; `Content-Disposition: attachment` avec
  nom assaini et `X-Content-Type-Options: nosniff`, le `media_type` servi étant
  celui **stocké** (déduit des magic bytes), jamais deviné du nom de fichier.
- **Extensions de repository (lecture seule, aucun `commit`)** :
  `RmaRepository.attachments_preview` (projection SANS le LONGBLOB — un binaire
  ne transite jamais par une liste), `find_attachment` (binaire différé) et
  `get_attachment_content` (tous deux bornés au dossier), `find_comment` ;
  `SavRepository.count` / `list_recent` (filtre statut + pagination).
- **UI** : sections « Réception & diagnostic », « Commentaires » et « Pièces
  jointes » sur le détail d'un dossier, nouvelles pages `rma/demandes.html` et
  `rma/convertir.html`, entrée de menu « Demandes SAV » gardée `rma.view`.

## 1.36.0

**feat(public) : la plaque signalétique devient la surface UNIQUE de la fiche
publique + « affichage obligatoire » gouverné (admin/super-admin) avec alerte.**

La fiche publique `/p/{token}` affichait les données produit deux fois (plaque +
mini-cartes redondantes). Ce lot fait de la **plaque** le seul affichage des
données produit et ajoute un cran de gouvernance sur son contenu. **Zéro
migration** (le contenu plaque est un AppSetting JSON).

- **D1 — retrait des mini-cartes** (`product/show.html`, vue `mirror_public`) : le
  bloc « Cartes d'infos » et le `{% set payload %}` associé sont supprimés. Hero,
  plaque, Média/Ressources, Contact SAV, QC : inchangés. Le miroir continue de
  fournir la clé `payload` (choix zéro-risque : `values`/hero/plaque en dépendent
  via le même `payload_json`) — seul le template cesse de l'utiliser.
- **D2/D3 — flag « affichage obligatoire »** au niveau ligne du gabarit plaque
  (`mandatory`, défaut `False`). `_clean_sections` normalise désormais ce flag
  (sans quoi il serait effacé à chaque sauvegarde). Case rendue et modifiable
  **uniquement** pour un habilité `reglages.systeme` (admin/super-admin ;
  opérateur exclu) ; sinon cadenas en lecture. **Enforcement serveur** : une
  sauvegarde `reglages.modifier` sans `reglages.systeme` ne peut ni poser/retirer
  un `mandatory`, ni supprimer une ligne obligatoire — `set_template` gèle la
  structure obligatoire sur le gabarit stocké (ne fait jamais confiance au client).
- **D4 — alerte de cohérence** (mini-Sentry) : lors de la synchro miroir, une ligne
  `field` marquée obligatoire mais NON publiée par la Sync SQL lève un événement
  système (`category="system"`, `severity="warning"`, `dedup_key` par champ),
  visible dans `/admin/bugs`. **Le garde-fou Sync SQL reste l'autorité d'affichage** :
  `resolve_sections` continue de filtrer le champ non autorisé ; `mandatory`
  n'alerte et ne verrouille que l'édition — il ne force JAMAIS un affichage.
## 1.35.0

**feat(sav) : web interne SAV/RMA — noyau (liste + création + détail + items +
cycle de vie) — lot S3a. Aucune migration Alembic, aucune logique métier
réécrite.**

Première surface UI UTILISABLE du module SAV : les routes web exposent les cas
d'usage S2 (dormants depuis v1.34.0) en câblant les guards de permission
(`require_web_user`) et le CSRF autour d'eux. Aucune route n'ouvre de transaction
ni ne committe (les cas d'usage le font ; garde-fou architecture inchangé). Une
erreur métier (`RmaDomainError`) redirige avec un message (flash), jamais un 500.

- **Repository liste** (`app/domain/repositories/rma.py`) : `count` / `list_recent`
  filtrables (statut, client, affecté, recherche `LIKE` bornée 100 car. sur n° RMA
  ou nom client), tris `recent`/`status`/`oldest`, bornes limit/offset. Lecture
  seule (retour = entités `RmaCase`).
- **Routes** (`app/web/routes/rma.py`, préfixe `/sav/dossiers`, distinct du
  formulaire public `/sav`) : liste paginée+filtrée ; création (`nouveau` déclaré
  AVANT `{case_id}`) + produit initial facultatif ; détail à sections (en-tête,
  produits, journal, actions) ; actions de cycle de vie — édition, affectation,
  transition nominale, clôture (résolution obligatoire), annulation, réouverture,
  ajout/retrait de produit. Chaque action : `verify_csrf` EN PREMIER, permission
  dédiée `rma.*`, cas d'usage S2 en `try/except` → flash (PRG 303).
- **Templates** (`app/templates/rma/`) : `list.html`, `create.html`, `detail.html`
  + macros de chips statut CENTRALISÉES (`_macros.html`). Défense en profondeur :
  `user_can("rma.xxx")` masque, `require_web_user` interdit ; un dossier terminal
  masque les actions d'édition (miroir serveur). Entrée nav « SAV » gardée
  `rma.view`.
- **Périmètre S3a strict** : PAS de réception / diagnostic / commentaires / pièces
  jointes / conversion de demandes (→ S3b). Le garde-fou du socle ne surveille
  plus que `api` (le contrat mobile reste dormant jusqu'à S6).

## 1.34.0

**feat(sav) : cas d'usage SAV/RMA (couche application) + intégration du statut
produit — lot S2. Aucune route, aucun template, aucune migration (S3/S6 posent
l'interface ; le schéma des 5 tables `rma_*` est déjà en prod depuis 0024).**

Rend vivant le socle RMA dormant posé par S1 (v1.30.0) : la couche application
orchestre le domaine pur + les repositories dans des transactions atomiques, et
branche le statut produit `"SAV"` (passage à la prise en charge, restauration
conditionnelle à la clôture). C'est le contrat applicatif interne que S3 (web) et
S6 (mobile) consommeront — les guards de permission seront posés **autour** de ces
fonctions par S3/S6, pas ici. Le lot se vérifie entièrement par pytest.

- **Cas d'usage (`app/application/rma/`)** : création/édition/affectation et
  transitions de dossier (`cases.py`), produits pris en charge + réception +
  diagnostic (`items.py`), commentaires interne/client + suppression logique
  (`comments.py`), pièces jointes validées (`attachments.py`), conversion d'une
  demande publique `/sav` (`conversion.py`), et l'intégration du statut produit
  (`product_status.py`). Chaque fonction porte sa transaction (`core/uow`),
  journalise l'événement adéquat (`rma_events`), et ne vérifie **aucune**
  permission. Statut initial d'un dossier : `DRAFT` par défaut (point d'entrée de
  la machine à états), `OPEN` acceptable explicitement.
- **Intégration statut produit (le point critique)** : à l'ajout d'un item à
  produit résolu, le statut courant est mémorisé (`previous_product_status`) puis
  le produit passe en `"SAV"` ; à la clôture/annulation/au retrait, il est
  restauré **si** plus aucun autre dossier actif ne retient la série, sinon
  laissé en `"SAV"` ; à la réouverture, repassé en `"SAV"`. **Cas piégeux** (même
  série sur plusieurs dossiers actifs) : on ne mémorise jamais `"SAV"` comme
  statut antérieur — le vrai antérieur est propagé depuis l'autre dossier. Toute
  écriture passe par `ProductWriteMixin.update_status` + `ProductLogger` (motifs
  `rma_open`/`rma_close`/`rma_cancel`/`rma_reopen`/`rma_remove`) ; aucune machine
  à états produit globale.
- **Validation des pièces jointes** (avant stockage) : magic bytes image
  (`sniff_image_type`) / signature `%PDF-`, plafonds de taille et quota par
  dossier configurables (`APSYS_RMA_ATTACHMENT_MAX_BYTES` 8 Mo,
  `APSYS_RMA_DOCUMENT_MAX_BYTES` 20 Mo, `APSYS_RMA_MAX_ATTACHMENTS_PER_CASE` 30).
- **Extensions repository** : `SavRepository.get`/`set_status` (conversion,
  `nouvelle → en_cours`) ; `RmaRepository.serial_exists_in_case`,
  `previous_statuses_for_serial_in_active_cases`, `remove_item`,
  `count_attachments`. Aucun `commit` ajouté (transaction portée par les cas
  d'usage). Exceptions métier additives dans `app/domain/rma/errors.py`.

## 1.33.0

**fix(public) : le miroir public ne publie que les produits « Expédié et aval » —
les séries en cours de fabrication ne sont plus exposées publiquement.**

Depuis la refonte de l'accès public (v1.31.0), toute série présente au miroir est
résoluble publiquement par recherche du n° de série. La synchro publiait pourtant
**tous** les produits non supprimés, sans filtre de statut : des séries encore en
fabrication devenaient consultables avant l'expédition. Ce correctif ferme le
trou. **Zéro migration** — les séries amont déjà présentes au miroir disparaissent
d'elles-mêmes à la première synchro après déploiement (DELETE+INSERT complet).

- **Filtre d'éligibilité statut** : nouveau `PUBLIC_MIRROR_STATUSES`
  (`app/domain/constants.py`) = `Expédié`, `Vendu`, `Installé`, `SAV`, `Réparé`,
  `Réformé`. La synchro des fiches produit (`_sync_public_product_sheets`) filtre
  `p.statut IN (...)` (placeholders liés). Règle PO : *le miroir ne contient que
  le parc sorti d'usine, et un produit sorti d'usine n'en sort plus jamais* (un
  passage SAV/Réparé/Réformé NE retire PAS la fiche — le QR collé chez le client
  doit toujours répondre). Conséquence assumée : scanner le QR d'un produit encore
  en fabrication affiche « fiche introuvable » jusqu'à l'expédition.
- **Auto-grant portail** : `_published_products` suit mécaniquement le filtre —
  l'auto-grant ne voit désormais que des produits expédiés (voulu).
- **Bundles** : un membre de bundle n'est publié (et sa série exposée sur
  `/b/{token}`) que si son produit est éligible ; les membres amont sont retirés
  du payload — invariant « aucune série amont lisible par aucun canal public ».
- **Bons de livraison** : inchangés — l'émission d'un bon expédie les produits
  AVANT le snapshot (`finaliser_bon_livraison`), donc toutes les séries d'un BL
  sont « Expédié » à l'émission et le restent (aval). Aucune fuite possible.
- **Accueil public** : le bouton « Consulter ma fiche » adopte le même gabarit
  que « Accéder à l'espace client » (classe `.btn` manquante ajoutée) — mêmes
  hauteur/padding/rayon.
## 1.32.0

**feat(mobile) : C4bis — action serveur « expédition » au scan d'un produit en
stock (capacité `scan.ship`).**

Extension **strictement additive** du contrat mobile 1.2 (C4) rendant la
logistique (bon de livraison / expédition) de nouveau atteignable au scan, sans
réintroduire le picker de mode. **Aucun nouvel endpoint, aucune migration,
`next_action` inchangé, compat APK 1.1.2/1.2.0 intacte.**

- **Capacité `scan.ship`** ajoutée à `MOBILE_API_CAPABILITIES` (annoncée dans le
  payload de session login + `/me`), parallèle strict de `scan.return_sav`.
- **`secondary_actions: ["ship"]`** émis par `scan_status_payload` **uniquement**
  pour un produit **en stock** (`statut == « Produit fabriqué »` **et**
  `emplacement == « Stock »`, le cas `next_action = "view_product"`). Champ
  additif ; `next_action` reste `view_product`. Mutuellement exclusif avec
  `return_sav` (en stock **ou** expédié, jamais les deux) — reste une **liste**.
- L'expédition réutilise `POST /api/mobile/bundle/create` (+ `ship`) existants
  (consommé par l'APK **1.2.1**, lot mobile séparé). Éligibilité de lot filtrée
  côté mobile ; validation finale inchangée côté serveur.
- Docs `docs/api/MOBILE_API_1_2.md` (§1 tableau des capacités, §9). Tests de
  contrat parallèles dans `tests/test_services.py` +
  `tests/test_rbac_permission_templates.py`.

## 1.31.0

**feat(public) : refonte de l'accès public des fiches produits — recherche par
n° de série SEUL, suppression du code de vérification, rétrocompatibilité des
anciennes URL `?sn=`.**

Le **code de vérification** (« Public Access Key », lots R1/R2) est **supprimé
en entier** : la recherche publique ne demande plus que le numéro de série.
L'énumération du catalogue publié est un risque **assumé par le PO** (le PO
choisit ce qui est publié via la gouvernance Sync SQL), borné par le rate-limit
sévère dédié, la correspondance exacte seule, honeypot et CSRF. **Zéro
migration, aucun impact base.**

- **Recherche publique série seule** : `POST /lookup` (ex-`/lookup/verify`)
  normalise la série, la résout au miroir en jeton opaque et **redirige (303)
  vers `/p/{token}`** (le rendu public normal, inchangé). Série inconnue OU
  fiche non publiée → même message générique unique (aucune distinction).
  Correspondance EXACTE seule (aucune recherche partielle). Conservés :
  rate-limit dédié, honeypot, CSRF double-soumission, longueur bornée, journal
  d'abus. Interrupteur `APSYS_PUBLIC_SERIAL_LOOKUP_ENABLED` (défaut `true`),
  **sans dépendance à un pepper** ; OFF → formulaire absent + `POST /lookup` 404.
- **Rétrocompatibilité `?sn=`** : les anciennes URL fermées en 410 par le LOT 4
  (`/?sn=`, `/product?sn=`, `/lookup?sn=`, `/bundle?sn=`) **redeviennent
  vivantes** — résolution série→jeton → **303 vers `/p/{token}`**, sinon **404
  générique** (même corps quel que soit le motif, plus de 410). Elles passent par
  le **même rate-limit** et le même interrupteur que la recherche (même surface
  d'énumération, GET scriptable). `/p/{token}` et `/b/{token}` restent stricts,
  points d'entrée uniques.
- **Suppressions** : module domaine `app/domain/services/public_code.py` (+
  tests), champ « Code de vérification » du formulaire public, bloc code de la
  fiche interne, réglage `APSYS_PUBLIC_CODE_PEPPER` (retiré des 4 `.env*.example`
  et de la config), **ligne « code » de l'étiquette L6008** (slot
  `verification_code` retiré du layout, du renderer, de `serials.py`,
  `validation.py` et de l'appelant). **Tout le reste de R2 est conservé** : série
  en ligne haute (gras), nom produit absent, `fit_font_size`, anti-chevauchement
  QR, plafond de génération 10 caractères.

## 1.30.0

**feat(sav) : socle du module SAV / RMA — domaine, 5 tables, numérotation
annualisée, permissions (lot S1, DORMANT).**

Première brique de la mission SAV/RMA (7 lots). **Aucun comportement visible
n'est modifié** : ni route, ni écran, ni API, ni cas d'usage — le module est un
socle de stockage et de règles, testé, sur lequel s'appuieront les lots S2 à S7.
Cadrage figé le 2026-07-23 (8 décisions PO).

- **Nouveau paquet domaine PUR `app/domain/rma/`** (stdlib uniquement, pureté
  vérifiée par un test d'imports AST) :
  - **12 statuts** en valeurs techniques anglaises + libellés FR (`DRAFT` →
    Brouillon … `CANCELLED` → Annulé), **4 priorités**, **8 origines**
    (dont `PUBLIC_FORM`, pour la future conversion des demandes du formulaire
    public `/sav`), **7 résolutions**, **16 types d'événements** ;
  - **machine à états** (la première du projet) : table de transitions de la
    fiche mission à l'identique, annulation possible depuis tout statut non
    terminal, **clôture impossible sans résolution**, **réouverture =
    `CLOSED → UNDER_DIAGNOSIS` uniquement** (état le plus neutre pour
    re-instruire un dossier). Elle ne connaît ni la base ni les permissions :
    validation structurelle pure. **Matrice 12×12 testée de façon exhaustive**
    (144 couples, 29 autorisés).
- **5 tables `rma_*`** (migration `0024_rma_module`, chaîne principale) :
  `rma_cases` (numéro unique, client en `ON DELETE RESTRICT` + nom en snapshot,
  jeton public, lien optionnel vers la demande `/sav` d'origine),
  `rma_items` (un produit par ligne, **doublon de série refusé dans un dossier**,
  statut produit antérieur mémorisé pour la restauration à la clôture),
  `rma_events` (journal **append-only**), `rma_comments` et `rma_attachments`
  (visibilité interne/client, **suppression logique** — décision PO D7, contenu
  binaire en **LONGBLOB** : le BLOB par défaut, limité à 64 Ko, aurait tronqué
  les photos). **Aucune table existante n'est modifiée** ; migration réversible,
  cycle complet upgrade → downgrade → upgrade prouvé sur MariaDB 11.4.
- **Numérotation `RMA-AAAA-XXXXXX` à reset annuel** (décision PO D5) : une ligne
  de compteur PAR ANNÉE (`rma_2026`, `rma_2027`…), donc le premier dossier de
  chaque année repart à `000001` sans remise à zéro programmée. L'année est un
  PARAMÈTRE (jamais l'horloge du serveur), le numéro est réservé sous verrou
  `SELECT … FOR UPDATE` dans la transaction de l'appelant et n'est **jamais
  modifiable ni réutilisé**. Au-delà de 999999, le numéro s'élargit plutôt que
  de tronquer.
- **Fiabilisation du démarrage à froid des compteurs** (corrige un défaut réel,
  découvert en test de concurrence) : la création de la ligne compteur manquante
  se fait désormais par une transaction autonome sur MariaDB, après une lecture
  d'existence NON verrouillante. L'ancien motif (savepoint + rattrapage du
  doublon) échouait sous rafale réelle — mesure sur 16 réservations simultanées
  de deux millésimes neufs : **7 échecs/16** avec l'ancien motif, **3/16** avec
  un `INSERT IGNORE` dans la transaction de l'appelant, **0/16** avec la
  transaction autonome. Sans effet pour les compteurs BL/FAB/BDL, dont la
  migration 0022 sème les lignes (leurs tests de concurrence sont rejoués
  inchangés) — mais décisif pour le SAV, où le démarrage à froid est le chemin
  normal de chaque 1er janvier.
- **15 permissions `rma.*`** au registre (nouveau domaine « SAV / RMA », affiché
  automatiquement par l'UI d'administration des rôles) + seed dans la migration :
  l'**opérateur** consulte, réceptionne, diagnostique et commente ; l'**admin**
  obtient tout le domaine **sauf `rma.reopen`** (rouvrir un dossier clôturé reste
  au superadmin, délégable depuis l'UI) ; le superadmin détient tout par code.
  Aucun droit visible ne change : ces permissions ne gardent encore aucune
  surface.
- **Repositories minimaux** (`app/domain/repositories/rma.py`) pour écrire et
  relire le socle — sans aucun `commit` (la transaction appartient à l'appelant),
  sans validation de contenu des pièces jointes (magic bytes et quotas : lot S2),
  et référencés par aucune route.

## 1.29.1

**feat(labels) : étiquette L6008 série + code de vérification, anti-chevauchement
QR, plafond de génération à 10 caractères.**

Suite du lot R1 (recherche publique série + code) : le **code de vérification est
désormais IMPRIMÉ sur l'étiquette**, et l'étiquette cesse de mordre sur le QR.
Décisions PO du 2026-07-23, maquette validée.

- **Nouveau layout L6008** (`app/domain/labels/geometry.py`) : le **numéro de
  série** (gras) passe sur la ligne HAUTE (ancienne position du nom produit) et
  le **code de vérification** prend la ligne BASSE (ancienne position de la
  série). **Le nom produit disparaît de l'étiquette** — l'information reste sur
  la fiche, accessible via le QR. Les coordonnées mesurées des deux lignes, le
  QR (position, taille, quiet zone), les pictogrammes (CE, DEEE, logo),
  « innled.fr » vertical et les offsets de calage imprimante sont **inchangés**.
- **Fin du chevauchement série ↔ QR** (bug réel) : la série était composée à
  taille FIXE (6,07 pt) et débordait sur le QR dès 7 caractères (23,6 pt de large
  pour 20,8 pt disponibles — mesuré). Nouvelle règle : `fit_font_size`
  (`app/domain/labels/renderer.py`) réduit la police par pas de 0,05 pt jusqu'à
  ce que le texte tienne avant la marge de sécurité, **sans jamais tronquer la
  série et sans plancher dur** (une série hors norme s'imprime petite plutôt que
  de mordre le QR). Tailles mesurées : `00001` → 6,07 pt ; `0000001` → 5,30 pt ;
  `AA00001` → 4,90 pt ; `PRE0000001` (au plafond) → 3,45 pt. Le code de
  vérification s'imprime entre 3,90 et 6,00 pt selon les signes tirés.
- **Le paquet `app/domain/labels` reste pur** : le `pepper` n'y entre jamais. Les
  codes sont dérivés par l'appelant (`app/web/routes/serial.py`, via
  `derive_verification_code`) et passés en données à
  `serial_labels_pdf(serials, url_for_serial, code_for_serial=...)`. Pepper non
  configuré → **ligne de code vide** (étiquette sans code, jamais de code
  factice). Test AST de non-régression sur les imports du paquet.
- **Plafond de génération : 10 caractères** (`SerialService.MAX_SERIAL_LENGTH`,
  appliqué par `generer_numeros_serie` **et** `generer_numeros_serie_mobile`).
  Le nombre de zéros de remplissage se réduit automatiquement selon le préfixe
  (préfixe 3 → 7 chiffres, 4 → 6 chiffres…). Un départ manuel trop long, un
  préfixe trop long, ou une plage qui franchirait le plafond en cours de route
  (999999 → 1000000) sont refusés **en bloc**, avec un message unique aux deux
  canaux et **aucune génération partielle**. Les séries existantes ne sont pas
  touchées : leur filet de sécurité est la réduction automatique de police.
- **UI** : aide de saisie « 10 caractères max » sur l'écran de génération ; la
  saisie « famille produit » des deux boutons « Étiquettes L6008 » est supprimée
  (elle n'a plus de destination). Le paramètre `produit` des routes d'export
  reste accepté et journalisé (liens existants préservés).
- Zéro migration, zéro nouvelle dépendance.

## 1.29.0

**feat(public) : recherche publique par n° de série + code de vérification.**

Un client final SANS compte portail et SANS scanner le QR peut consulter la
fiche publique de son produit en tapant son **numéro de série** ET un **code de
vérification court** imprimé sur l'étiquette. Les séries étant SÉQUENTIELLES,
une recherche « série nue » serait énumérable et annulerait le cutover LOT 4
(routes `?sn=` fermées en 410) : le code est une 2ᵉ preuve de possession
(l'équivalent du scan QR). Mission niveau 3 (surface publique, anti-énumération).

- **Code = `base32_custom(HMAC-SHA256(pepper, normalize_serial(serial)))[:6]`**
  (`app/domain/services/public_code.py`, domaine pur, zéro migration/colonne) :
  6 signes d'un alphabet de 32 sans ambiguïté visuelle (ni `O/0` ni `I/1`),
  comparaison en temps constant. Le `pepper` est un secret applicatif PARTAGÉ
  (`APSYS_PUBLIC_CODE_PEPPER`) entre l'app intranet (qui AFFICHE le code) et
  l'app publique (qui le VÉRIFIE).
- **Page publique navy & or** (`app/templates/public/home.html`) : champ série +
  champ code + encart d'aide « le code se trouve sous le n° de série sur
  l'étiquette » + bouton doré. Rendue uniquement si la fonctionnalité est active.
- **`POST /lookup/verify`** (`app/public_main.py`) : honeypot + rate-limit sévère
  dédié (~10/min/IP) + CSRF double-soumission ; **vérification HMAC AVANT toute
  requête miroir** (pas d'oracle de timing base sur l'existence de la série) ;
  succès → **303 vers `/p/{token}`** (fiche publique normale), toute autre issue
  → **UN message générique identique** (aucune confirmation d'existence). Abus
  journalisés en log structuré + compteur (l'app publique n'écrit jamais dans la
  base principale — isolation F3).
- **Fiche produit interne** (`app/web/routes/product.py` + `product/show.html`) :
  affiche « Code de vérification (recherche publique) » calculé à la volée, à
  communiquer au client pour le parc déjà imprimé sans code. Jamais exposé sur
  la fiche publique.
- **Interrupteur** (exigence PO) : actif si `APSYS_PUBLIC_CODE_PEPPER` est
  configuré ET `APSYS_PUBLIC_SERIAL_LOOKUP_ENABLED` (défaut `true`) ≠ `false`.
  Débranché → formulaire absent, `POST /lookup/verify` en 404, fiche interne
  sans code. Les routes 410 anti-énumération et `/p/{token}` sont inchangées.

## 1.28.0

**feat(reglages) : Sync SQL, source unique de la publication publique (gouvernance).**

L'écran de configuration « Sync SQL / fiche publique » devient le reflet fidèle
et la seule autorité de ce qui est copié dans la base miroir et affiché sur la
fiche publique. Trois données partaient auparavant sans être cochables : la
Référence + Désignation, le contact SAV du client (email d'un tiers), et les
champs produit réaffichés par la plaque signalétique via son propre sélecteur,
indépendant de la sync. Mission niveau 3 (impact données publiées, exposition
email tiers) — **défauts ACTIVÉS, zéro changement visible au déploiement**.

- **2 nouveaux réglages cochables**, PAR DÉFAUT ACTIVÉS (`app/domain/repositories/app_setting_public_sheet.py`) :
  `publish_reference` (Référence + Désignation) et `publish_sav_contact`
  (email/nom du distributeur SAV du client). Clé absente du JSON existant
  (installs pré-mission) → `True` (défaut), jamais `False` par accident de
  lecture — aucune fiche publique ne change au déploiement (caractérisation
  testée).
- **`mirror_sync.py`** : les blocs réf/SAV, auparavant TOUJOURS forcés, sont
  désormais conditionnés par les 2 réglages. Décocher `publish_sav_contact`
  retire RÉELLEMENT `_sav_email`/`_sav_title` du payload miroir (pas un simple
  masquage à l'affichage).
- **Plaque signalétique contrainte à la sync** : une ligne `field` (client,
  date fab, statut, réf, désignation…) n'est publiée au miroir que si le champ
  correspondant est coché dans la Sync SQL — `NameplateRepository.resolve_sections`
  (`app/domain/repositories/nameplate.py`) accepte un nouveau paramètre optionnel
  `allowed_fields: set[str] | None = None` (défaut `None` = aucune contrainte,
  la fiche produit interne reste intacte, seul le chemin miroir passe une
  liste blanche). Les lignes `text`/`specs` restent toujours libres.
- **UI** : 2 cases à cocher sur l'écran Sync SQL (« Référence + Désignation »,
  « Contact SAV du client », mention « prend effet à la prochaine synchro » —
  `app/templates/settings/mirror_sync.html` + `app/application/settings/fiche_publique.py`) ;
  note « champs actuellement autorisés » près de l'éditeur de plaque
  (`app/templates/settings/public_product_sheet.html`).
- **Aperçu enrichi** (`app/web/routes/public_sheet_preview.py`) : « ce qui sera
  réellement publié » inclut désormais réf/désignation (si activé), la plaque
  résolue et CONTRAINTE (mêmes règles que la synchro réelle), et une mention
  du contact SAV (si activé et le client en a un) — vraiment représentatif de
  la sortie, plus seulement les champs `PUBLIC_FIELDS` de base.
- Zéro migration Alembic (réglages JSON dans `app_settings`, fusionnés sur les
  défauts). Aucune re-synchro obligatoire après déploiement ; nécessaire
  uniquement après qu'un item soit décoché.

## 1.27.6

**chore(tests) : marqueur `slow` + boucle de dev rapide (lot T1, mission perf-tests).**

`-m unit` promettait « < 2 min » (`pyproject.toml`) mais mesurait 26 min 59 s
(constat T0, `docs/ai/RAPPORT_PERF_TESTS_T0.md`) : « sans Docker » n'est pas
synonyme de « rapide », un test de charge (190 s) et ~50-100 parcours app
complets (13-23 s pièce) vivaient dans `unit`. AUCUN test supprimé, déplacé
hors collecte, skippé ni affaibli — la collecte complète reste **1 204 tests**
avant/après (preuve `--collect-only`).

- **Marqueur `slow`** déclaré dans `pyproject.toml` (`markers = [...]`) et posé
  EXPLICITEMENT sur **59 fonctions de test** (65 items de collecte, un
  paramétré à 7 variantes compté comme 1 fonction) réparties sur 21 fichiers —
  seuil retenu **≥ 5 s/test** (source : re-mesure de contrôle
  `--durations=0`, archivée `docs/ai/t0-logs/unit-durations-full.log`).
  `test_load_c7.py` (test de charge) marqué `slow` ET toujours présent dans la
  suite complète sans filtre.
- **Boucle de dev rapide** : `uv run pytest -m "unit and not slow"` — mesurée
  **989 passed en 2 min 21 s** (< 3 min visé). Complément
  `-m "unit and slow"` : 65 passed en 15 min 50 s (recoupe le `-m unit` complet
  à ~19 min sur cette machine, cf. `docs/ai/MISSION_PERF_TESTS.md`).
- **Documentation corrigée** : commentaire `pyproject.toml` (le « < 2 min »
  mensonger remplacé par la vraie grille et les vrais chiffres), nouvelle
  section renvoi dans `README.md`, nouvelle doc
  `docs/ai/MISSION_PERF_TESTS.md` (grille workflow de dev complète + suivi
  des lots perf-tests) — y compris la clarification `-m concurrency` ⊂
  `-m integration` (double marquage, séparation réelle :
  `-m "integration and not concurrency"`).
- Aucun changement fonctionnel applicatif : ce lot ne touche que
  `pyproject.toml` (config pytest), les fichiers de test (décorateurs) et la
  documentation.

## 1.27.5

**fix(portail) : blocage des auto-grants ambigus + alerte admin (remédiation audit externe P0-1).**

L'auto-grant portail (`grant_from_sync`) est additif par conception : quand un
nom de fiche client normalisé est rattaché à PLUSIEURS entreprises actives,
chaque produit publié de ce client posait un droit chez CHAQUE entreprise —
exposant potentiellement les produits d'un client à une entreprise tierce
(constat P0-1 de l'audit externe 2026-07-22). Décision PO : bloquer uniquement
les NOUVEAUX auto-grants ambigus, ne rien retirer de l'existant, et alerter
l'admin pour arbitrage manuel. Zéro migration, zéro nouvelle UI.

- **Blocage au run (service pur `app/application/portal/auto_grant.py`)** : si
  un nom client normalisé est rattaché à **≥ 2 entreprises ACTIVES**
  (`list_active_normalized`, seuls les rattachements ET entreprises actifs
  comptent), AUCUN droit n'est posé pour ce client au passage — aucune
  entreprise, aucune série. Le cas mono-entreprise reste bit-à-bit identique
  (droits, audit, bilan). `AutoGrantSummary` porte désormais le détail
  exploitable de l'ambiguïté (`ambiguous` : client → entreprises ;
  `ambiguous_serials_skipped` : client → nb de séries non posées). Un audit
  portail `asset_access.auto_grant_ambiguous` est écrit **une fois par client
  ambigu par run** (jamais par série ; aucune série en clair dans les metadata).
- **Alerte admin (composition `app/application/settings/portal_auto_grant.py`)** :
  chaque client ambigu produit un événement système **catégorie `portal`,
  niveau `warning`**, regroupé **par client** (un groupe de bug distinct par
  nom, occurrences incrémentées à chaque synchro tant que non résolu). L'admin
  tranche via l'attribution manuelle existante ou le détachement du
  rattachement en trop (aucune nouvelle UI).
- **`record_system_event` (`app/core/logging.py`)** : nouveau paramètre optionnel
  rétro-compatible `dedup_key` (injecté dans l'empreinte) permettant un groupe
  de bug par clé au sein d'une même catégorie. `dedup_key=None` (défaut) laisse
  l'empreinte STRICTEMENT identique à avant (mirror/backup/etc. inchangés).
  Nouvelle catégorie `portal` ajoutée à `CATEGORY_CHOICES` (colonne String,
  zéro migration ; le filtre UI la reprend automatiquement).

## 1.27.4

**fix(securite) : mini-lot durcissement post-audit externe — HTTPS par surface, observabilité de la synchro miroir, copie offsite vérifiée.**

Trois constats confirmés d'un audit externe (2026-07-22), aucun ne change une
règle métier. Note versions : deux lots livrent avant celui-ci (fix UI portail
1.27.2, hotfix backup permissions+watchdog 1.27.3) — bump direct à 1.27.4.

- **P1-1 — HTTPS par surface (intranet vs public)** : `Settings.base_url`/
  `is_https` combinaient `app_base_url` (intranet) et `public_base_url`
  (public) — un intranet HTTP passait le validateur de production dès que le
  public était HTTPS (et inversement), et le cookie de session intranet ainsi
  que HSTS suivaient le mauvais critère. Ajout de `app_is_https`/
  `public_is_https` (`app/core/config.py`) ; `production_config_validation.check()`
  contrôle désormais PAR SURFACE (`app_is_https` en intranet, `public_is_https`
  — avec erreur explicite si absente en prod — côté public) ; le cookie de
  session (`app/main.py`) et `SecurityHeadersMiddleware` (nouveau paramètre
  `surface`, `app/core/middleware.py`, monté avec `surface="intranet"` /
  `surface="public"` dans `app/main.py`/`app/public_main.py`) suivent chacun
  leur propre surface. `base_url`/`is_https` sont conservés (dépréciés en
  commentaire) : consommés pour la génération de liens QR publics
  (`serial.py`, `mirror_sync.py`, `settings.py`), usage légitime distinct
  d'un contrôle de sécurité.
- **P1-2 — Observabilité de la synchro miroir** : la boucle de fond
  (`_run_mirror_sync_once`, `app/main.py`) avalait toute exception avec un
  simple `logger.warning` — aucun échec n'était persisté, `/health` ne
  regardait que la base principale. Un échec persiste désormais un résultat
  `error` (message expurgé de tout DSN/secret) dans une SESSION NEUVE
  (best-effort), journalise via `logger.exception` + un événement système
  catégorie `mirror` (pas `system`, déjà utilisé pour le refus de démarrage
  sur config invalide — éviter la collision d'empreinte). `last_success_at`
  (`app/domain/repositories/app_setting_mirror_sync.py`) marque le dernier
  succès, distinct de `last_run_at`. Nouvel endpoint intranet
  `/health/ready` (hors schéma) : dégradé (503) si la synchro miroir est
  activée mais périmée (> 2x l'intervalle configuré) ou jamais réussie ;
  `/health` existant INCHANGÉ (sonde Docker/compose).
- **P1-3 — Copie offsite vérifiée** : le bloc backup (`docker-compose.yml`,
  service `apsys-backup`) annonçait « Backup+offsite OK » inconditionnellement
  après un `cp ... || true` — une copie offsite échouée (disque plein, droit
  retiré…) passait pour réussie. Copie désormais fichier par fichier (échecs
  comptés), puis vérification RÉELLE des copies depuis `/offsite` (le
  manifeste local liste des chemins `/backups/...` : réécrit en chemins
  relatifs le temps du `sha256sum -c` pour contrôler les copies, pas les
  originaux). « Backup+offsite OK » seulement si copies + vérification
  passent ; sinon `OFFSITE EN ECHEC (...)` sur stderr, sans rien supprimer
  (le cycle local `/backups` reste valide). Comportements existants
  inchangés : offsite absent/non inscriptible → « Backup OK (offsite
  indisponible) », rétentions 7 j / 30 j, `set -u`-safe.
## 1.27.3

**fix(backup) : le service `apsys-backup` doit pouvoir écrire ses dumps dès le
premier démarrage + watchdog applicatif (fin de la dette « backup non
instrumenté »).**

*(Correctif développé en parallèle de la mission rattachement sous le numéro
provisoire 1.24.0 — renuméroté 1.27.3 à l'intégration sur main, contenu
inchangé.)*

Incident constaté en production NAS le 2026-07-22 : depuis le durcissement
(mission C), `apsys-backup` tourne avec `read_only: true` + `cap_drop: ALL`.
Il tourne en root, mais sans `CAP_DAC_OVERRIDE` root ne peut écrire ni dans
`/backups` (mountpoint du volume `app-backups`, initialisé 100:101/755 par
l'image intranet qui monte le même volume) ni dans `/offsite` (bind mount créé
sans bit d'écriture). Les 5 dumps quotidiens (principale/archive/miroir/
portail/legacy) échouaient en « Permission denied » **silencieusement** — le
backup n'était pas instrumenté (dette assumée de la mission mini-Sentry).
Réparé côté hôte par chown/chmod, mais une installation neuve retombait dans
le piège.

Correctifs :

- `docker-compose.yml` (`apsys-backup`) : réintroduction ciblée de la SEULE
  capability `DAC_OVERRIDE` via `cap_add` (le durcissement reste entier :
  `read_only`, `no-new-privileges`, `cap_drop: ALL`, aucun port). Portée
  contenue : seuls `/backups`, `/offsite` et `/tmp` sont inscriptibles.
  Alternatives écartées (documentées dans le compose) : `user:` + chown, et
  service d'init one-shot.
- `docker-compose.yml` : sonde d'écriture **fail-fast** en tête de script —
  si `/backups` n'est pas inscriptible, le conteneur sort en erreur et passe
  en « Restarting » dans `docker compose ps` au lieu de boucler en silence.
- **Watchdog applicatif** (`app/main.py`) : nouvelle boucle de fond côté
  intranet (qui monte déjà `app-backups` sur `/app/backups`) — premier
  contrôle à +15 min puis toutes les heures ; si le dump principal le plus
  récent (`main-*.sql.gz`) manque ou dépasse
  `APSYS_BACKUP_WATCHDOG_MAX_AGE_HOURS` (défaut 26 h, 0 = désactivé), un
  événement système catégorie `backup` est journalisé via
  `record_system_event` → visible dans le Journal des bugs, groupé par
  empreinte (pas de spam d'occurrences).
- `app/core/config.py` : `backup_watchdog_max_age_hours` (26.0) et
  `backup_dir` ("backups") ; `.env.example` documenté.
- Tests : `tests/test_backup_compose.py` (non-régression sur le durcissement
  du compose : `cap_add` limité à `DAC_OVERRIDE` sur le seul service backup,
  sonde présente) et `tests/test_backup_watchdog.py` (dossier absent,
  watchdog désactivé, dump frais, dump périmé, aucun dump).
- Docs : `docs/PROD_CHECKLIST.md` §14 (5 dumps — et non 3 —, vérification
  `docker compose ps`, watchdog) ; `docs/OPS_DEPLOY.md` troubleshooting
  backup (cas « Permission denied » / conteneur en Restarting).

## 1.27.2

**fix(portail) : listes espace client illisibles sur fond blanc + fiche publique desktop (brief PRIORITAIRE, retour PO post-déploiement v1.27.1).**

Correctif UI/CSS pur (aucun changement fonctionnel : routes, services,
permissions, contenus publiés intouchés) sur retour PO après recette terrain
sur écran PC : les listes Produits/Bons de livraison de l'espace client
apparaissaient sans tableau visible (en-têtes/bordures invisibles, champ de
recherche tronqué), et la fiche publique s'étirait mal sur grand écran.

- **Cause racine (confirmée par introspection DOM sur rendu réel)** :
  `app/static/css/pages/portal-catalog.css` stylait le tableau avec des
  surcouches translucides **blanches** (`rgba(255,255,255,…)`) pensées pour un
  fond sombre, alors que le tableau est rendu dans `.product-sheet-body`
  (fond **blanc**, `--innled-cream-2` = `var(--card)` via
  `legacy/compatibility.css`) — d'où en-têtes/bordures/pagination
  quasi invisibles.
- **Listes espace client** (`portal/products.html`, `delivery_notes.html`,
  `delivery_note_detail.html`) : le tableau adopte désormais le rendu de la
  liste produit intranet — classes `pg-table`/`pg-table-wrap` (déjà chargées
  par `base.html` via `components.css`, aucune nouvelle dépendance),
  complétées dans `portal-catalog.css` par les mêmes jetons de couleur
  (`--ink`, `--field-border`, `--gold`, `--info`…) posés sur fond blanc pour
  le tri, le lien de ligne, l'état vide et la pagination. Un override `th`
  explicite compense l'absence, côté portail, de la neutralisation du style
  `th` legacy que l'intranet obtient via un sélecteur scopé
  `body:not(.public-product-page)`.
- **Largeur des pages listes** : conteneur élargi (`~1480px`, comme
  l'intranet) au lieu de la carte étroite de fiche (`~1120px`) ; correction
  au passage d'un « grid blowout » (`justify-items:center` + piste `auto`
  hérités de `.public-home-shell`) qui aurait fait déborder le tableau élargi
  de la carte sur mobile — piste remise en `minmax(0,1fr)` + étirement
  scopé aux pages listes uniquement. Champ de recherche : largeur minimale
  garantie à partir de 480px (placeholder entier visible), sans regression
  sur petit écran.
- **Fiche publique desktop (additif, `@media (min-width: 992px)`)** :
  padding hero/corps et grille d'infos 2 colonnes affinés sur écran ≥ 992px
  pour l'accueil « Consultation QR » et la fiche bundle — **aucune règle en
  dessous de 992px** : le rendu mobile (scan QR, usage principal) reste
  strictement inchangé.
- **Impression préservée** : `@media print` de `portal-catalog.css` retesté
  (recette d'acceptation §7, `test_recette_acceptance_portail_rattachement.py`)
  — toujours vert.
- Cache-busting des feuilles de style modifiées (`public.css` 2.0.1→2.0.2,
  `portal-catalog.css` 1.0.0→1.1.0) dans tous les gabarits qui les chargent.

## 1.27.1

**test/docs(portail) : recette d'acceptation par routes réelles + doc ops (mission « rattachement », Lot 5 — dernier lot).**

Clôture la mission « rattachement automatique portail ↔ fiches client » :
aucune nouvelle fonctionnalité, uniquement la preuve du parcours d'acceptation
et la documentation d'exploitation NAS.

- **Recette d'acceptation** (`tests/test_recette_acceptance_portail_rattachement.py`) :
  rejoue le §7 de la fiche mission PAR ROUTES HTTP RÉELLES — deux `TestClient`
  réels (`app.main` intranet + `app.public_main` portail client) sur TROIS
  bases MariaDB réelles (principale, portail migrée à head 0002, miroir migrée
  à head 0004, testcontainers). Parcours complet : création entreprise +
  rattachement fiche client par POST réel (Lot 2) → synchro miroir RÉELLE via
  `POST /settings/mirror-sync` (produits + BL, liste blanche opt-in cochée,
  auto-grant Lot 1 déclenché) → connexion espace client (mot de passe
  temporaire → changement forcé) → liste Produits (tri/filtre/pagination) →
  liste Bons de livraison → détail BL → fiche produit par id opaque → révocation
  manuelle par route réelle puis re-synchro (preuve que l'auto-grant ne
  réactive jamais un droit révoqué). Vérifie aussi : colonne sensible
  (`commentaire`) rejetée même soumise (F7), colonnes BL non cochées absentes
  du HTML, produit d'un client non rattaché invisible (multi-tenant),
  anti-énumération sur un BL inexistant, présence de la feuille de style
  `@media print`.
- **`docs/database/PORTAL_CLIENT_OPERATIONS.md` étendu** : §2 (séquence de
  déploiement à 2 migrations, portail 0002 + miroir 0004, rappel
  `docker compose build` avant toute migration), §3bis (exploitation du
  rattachement de fiches client — rattacher/retirer, badge provenance,
  sémantique additive), §3ter (réglage de publication des BL — opt-in, défaut
  rien de coché), §6 (dépannage étendu : produit non rattaché malgré synchro,
  BL absents, warning auto-grant post-synchro répété).
- **`docs/PROD_CHECKLIST.md` §7bis** : renvoi vers la doc ops pour le détail
  des étapes ajoutées par cette mission (aucune commande nouvelle — la
  migration miroir 0004 est déjà comprise dans `mirror-migrate upgrade`
  existant du §7, la migration portail 0002 dans `portal-migrate upgrade`
  existant du §7bis).
- **Brouillon de PR** (`docs/ai/PR_DRAFT_PORTAIL_RATTACHEMENT.md`) : titre,
  résumé des 5 lots avec SHAs, impacts déploiement, plan de test — le PO ouvre
  la PR une fois le quota GitHub Actions réinitialisé (2026-08-01).
- Aucun changement de comportement applicatif. Aucun nouveau privilège SQL.

## 1.27.0

**feat(portail) : espace client — listes Produits / Bons de livraison, tri, impression (mission « rattachement », Lot 4).**

L'espace client (`/client`) gagne deux nouveaux onglets consommant les
données publiées par les Lots 1-3 : le client authentifié peut désormais
parcourir TOUS ses produits accessibles et TOUS ses bons de livraison
(bundles et produits seuls), avec tri/filtre/recherche serveur limités aux
colonnes publiées et une vue imprimable de la liste filtrée courante.

- **Onglet Produits** (`GET /client/products`) : tableau des produits
  accessibles à l'entreprise (`portal_asset_access.list_for_organization`),
  colonnes = liste blanche publiée au miroir (`mirror_public_product_sheets`,
  nouveau lecteur `read_public_products_for_serials`) ; tri par colonne,
  recherche plein-texte sur les colonnes affichées, pagination 50 ; lien fiche
  par `portal_asset_id` opaque (jamais la série en URL).
- **Onglet Bons de livraison** (`GET /client/delivery-notes`) : tableau des BL
  visibles (`read_public_delivery_notes_for_serials`, Lot 3), mêmes règles
  tri/filtre/pagination, colonne « produits accessibles ».
- **Détail BL** (`GET /client/delivery-notes/{serial}`) : le n° de BL est
  PUBLIABLE en URL (contrairement à une série produit) ; lignes accessibles
  seules, liens produits/bundles par id opaque, redirection générique si
  inaccessible/inexistant. Extension mineure du lecteur Lot 3
  (`read_public_delivery_note_detail`) : chaque ligne porte désormais
  `normalized_serial` en interne — résolu en `portal_asset_id` puis RETIRÉ
  avant tout rendu (le Lot 3 lui-même est inchangé au niveau filtrage/sécurité).
- **Impression** : CSS `@media print` sur la même page (liste filtrée
  courante, pas de PDF serveur, pas d'export Excel).
- **Sécurité** : nouveaux `RateLimiter` session+IP dédiés aux listes et au
  détail (mêmes réglages `§11` que les routes existantes), GET/query params
  sans CSRF, aucune série produit en clair en URL/HTML (seuls les
  `portal_asset_id` opaques sortent).
- Nouveau service applicatif `PortalCatalogService`
  (`app/application/portal/catalog.py`) : agrège droits + lecteurs miroir,
  tri/filtre/pagination en mémoire — aucune écriture, domaine/ports respectés.

## 1.26.0

**feat(portail) : publication des bons de livraison au miroir public (mission « rattachement », Lot 3).**

Les bons de livraison peuvent désormais être publiés au miroir public derrière
une liste blanche de colonnes DÉDIÉE (même philosophie que la fiche publique :
le client ne verra QUE ce qui est coché), pour alimenter l'espace client
(onglet « Bons de livraison », Lot 4). Ce lot livre la DONNÉE + les fonctions de
lecture multi-tenant ; l'UI client est le Lot 4.

- **Migration miroir 0004** : `mirror_public_delivery_notes` (en-tête : n° BL +
  colonnes d'en-tête cochées) et `mirror_public_delivery_note_lines` (une ligne
  par produit, portant le n° de série NORMALISÉ — clé de jointure de visibilité
  avec `portal_asset_access`, jamais affichée — le `bundle_serial` éventuel et
  les colonnes de ligne cochées). Ces tables SONT exigées par le validateur
  (`REQUIRED_MIRROR_TABLES`) : le compte public a déjà `GRANT SELECT` au niveau
  base miroir (aucun grant nouveau, pas d'angle mort `information_schema`).
- **Liste blanche BL** : `MirrorSyncService.PUBLIC_DELIVERY_NOTE_FIELDS`
  (colonnes d'en-tête n° commande / date / compteurs + colonnes de ligne
  produit / sous-ensemble / référence / désignation) + sélection des colonnes
  logistiques dynamiques du snapshot (par id de champ). Réglage dans l'écran
  « Sync SQL » existant, même UX cases à cocher. **Défaut = rien de coché
  (opt-in explicite)** : liste blanche vide = tables miroir BL vides.
- **Extension synchro** : `_sync_public_delivery_notes` (DELETE+INSERT comme les
  autres tables miroir) publie TOUS les bons selon la liste blanche ; le
  filtrage par entreprise est DÉRIVÉ à la lecture, jamais matérialisé.
  `rows_json` n'est jamais recopié brut ; `created_by_username` jamais publié.
- **Lecture multi-tenant** (`app/domain/public_mirror.py`, consommée par le
  Lot 4) : `read_public_delivery_notes_for_serials` (bons visibles si ≥1 produit
  accessible) et `read_public_delivery_note_detail` (détail restreint aux lignes
  accessibles + bundles dont ≥1 produit accessible ; `None` générique
  anti-énumération pour un bon inaccessible ou inexistant).

Déploiement NAS : ajoute `mirror-migrate upgrade` (0004). Aucun droit SQL
nouveau, aucune migration portail, aucun changement `.env*`.

## 1.25.0

**feat(portail) : écran de rattachement de fiches client — « Accès clients » (mission « rattachement », Lot 2).**

Le superadmin rattache désormais des fiches client du registre intranet à une
entreprise portail depuis la page de détail entreprise existante. Aucune
migration : la table `portal_organization_clients` et son repository (Lot 1)
existaient déjà — ce lot ajoute la présentation et un mince service
application.

- **Bloc « Fiches client rattachées »** sur `admin_portal_organization_detail` :
  liste (nom d'origine + forme normalisée + statut), ajout par sélection dans
  le registre `clients` ACTIF, retrait (= désactivation du rattachement, pas
  de suppression — les droits déjà posés ne sont pas révoqués, décision PO §2.3).
- **Routes** `POST /admin/portal/organizations/{id}/clients` et
  `POST /admin/portal/clients/{mapping_id}/deactivate` (appartenance
  organisation vérifiée en base, même garde que les routes voisines).
- **Provenance visible** : badge « Synchro » / « Manuel » sur chaque produit/
  bundle attribué, dérivé de `source_sync_reference` / `source_asset_reference`
  (déjà en base depuis le Lot 1).
- **Service applicatif** `PortalOrganizationClientService`
  (`app/application/portal/organization_clients.py`) : normaliseur de nom
  client INJECTÉ (garde-fou d'architecture respecté, comme l'auto-grant du
  Lot 1) ; audit `client_mapping.added` / `client_mapping.removed`.
- Rappel sur la page : les droits se posent à la prochaine synchro miroir, lien
  vers le déclencheur existant (`/settings/mirror-sync`).

Aucune migration, aucun droit SQL nouveau, aucun changement `.env*`.

## 1.24.0

**feat(portail) : rattachement automatique portail ↔ fiches client — auto-grant post-synchro (mission « rattachement », Lot 1).**

Un produit expédié porte déjà son client (`Serial_Number.client`, stampé à
l'expédition). Jusqu'ici, rendre ce produit visible dans le portail d'une
entreprise cliente exigeait une affectation MANUELLE, série par série, dans
« Accès clients ». Ce lot rend la visibilité AUTOMATIQUE : au passage de la
synchro miroir, tout produit publié dont le nom de client correspond à un
rattachement actif d'une entreprise active reçoit son droit d'accès portail.

Périmètre du Lot 1 (socle + comportement, sans UI — l'écran de rattachement
arrive au Lot 2) :
- **Migration portail 0002** : table `portal_organization_clients` (rattachement
  entreprise ↔ noms de fiches client, par nom normalisé, aucune FK inter-bases ;
  UNIQUE `(organization_id, client_name_normalized)`). Volontairement ABSENTE de
  `REQUIRED_PORTAL_TABLES` : lue par le seul intranet, jamais par le compte
  public (évite l'angle mort `information_schema` de la leçon 2026-07-21).
- **Domaine** : entité `PortalOrganizationClient`, port
  `PortalOrganizationClientRepositoryPort`, méthode de port `grant_from_sync`
  (UPSERT ADDITIF : ne réactive jamais un droit révoqué, aucun contrôle
  d'unicité globale — un produit ré-expédié crée le droit chez le nouveau
  client sans retirer l'ancien).
- **Application** : `PortalAutoGrantService` (pur — normaliseur de noms client
  INJECTÉ, jamais importé, pour respecter le garde-fou d'architecture), audit
  portail `asset_access.auto_granted` (série masquée), idempotent.
- **Câblage intranet** (`app/application/settings/portal_auto_grant.py`) branché
  aux deux déclencheurs de synchro existants (boucle de fond + bouton
  « synchroniser maintenant ») : best-effort, no-op si portail non configuré ou
  synchro échouée, événement système `system`/info avec le décompte par run.
- **Miroir** : `MirrorSyncService.run` expose les couples (série, client) réels
  publiés (`published_products`) — seul point d'accroche, publication inchangée.

Additif : les affectations manuelles existantes fonctionnent à l'identique, les
révocations manuelles sont toujours respectées (jamais réactivées par la
synchro). Aucun nouveau privilège SQL pour `apsys_portal_public`.
## 1.23.4

**ui(legacy) : colonne des libellés de la fiche Legacy en navy / texte blanc.**

Demande PO (2026-07-21, constatée au déploiement NAS) : sur le détail d'une
ligne Legacy (`/legacy/rows/{id}`), la colonne de gauche héritait de l'or/brun
générique de `.pg-table th`, peu lisible. Elle passe au navy des fiches
produit (`--navy-900`) avec texte blanc (`--on-dark`) — style scoped
`.legacy-detail-table`, aucune autre page touchée. Jetons du thème existant
(valables clair/sombre), aucun changement de comportement.

Note versionnage : cette entrée portait initialement le numéro 1.23.3,
attribué entre-temps au hotfix provisionnement portail (PR #52) — re-bump
en 1.23.4 à la résolution du conflit, contenu inchangé. La prod NAS du
2026-07-21 (badge « v1.23.3 » côté branche UI) correspond fonctionnellement
à ce 1.23.4.

## 1.23.3

**fix(provisioning) : le compte portail public doit voir `alembic_version` — hotfix activation portail NAS.**

Constaté à l'activation du portail client sur le NAS (2026-07-21) :
`app.public_main` refusait de démarrer avec « [portail] Base non migrée :
table 'alembic_version' absente » alors que la migration portail 0001 était
bien appliquée. Cause : le compte `apsys_portal_public` n'a que des droits
PAR TABLE sur les 5 tables `portal_*` (§7b du provisionnement) ; MariaDB
masque alors `alembic_version` dans `information_schema.tables`, et le
validateur de schéma au boot (`app/core/schema_validation.py`,
`_db_revision`) concluait à tort que la base n'était pas migrée.
Contournement déjà appliqué en production : `GRANT SELECT` manuel.

Correctif (aucun code modifié — provisionnement et documentation seuls) :
- `database/provisioning/01_create_accounts.sql.example` §7b : ajout de
  `GRANT SELECT ON apsys_qr_portal.alembic_version TO 'apsys_portal_public'@'%';`
  avec commentaire expliquant le pourquoi (validation de schéma au boot) ;
- même fichier : commentaire d'ORDRE D'EXÉCUTION — les grants par table du
  §7b exigent des tables existantes (ERROR 1146) et ne peuvent être joués
  qu'APRÈS `portal-migrate upgrade`, contrairement au reste du script ;
- vérification des autres comptes : seul `apsys_portal_public` utilise des
  grants par table ; tous les autres (app, migrators, miroir, archive,
  backup, portal_admin, legacy) ont des grants par base (`db.*`), non
  concernés par cet angle mort ;
- `docs/database/PORTAL_CLIENT_OPERATIONS.md` : symptôme exact + remède
  ajoutés au tableau de dépannage (§6) et avertissement d'ordre dans la
  séquence de déploiement (§2) ;
- `docs/database/SQL_PRIVILEGES_MODEL.md` : ligne `apsys_portal_public` mise
  à jour + nouvelle règle 7 (angle mort des grants par table, à appliquer à
  tout futur compte de ce type).

Déploiement : la prod NAS a déjà le grant (contournement du 2026-07-21) —
rien à rejouer ; ce correctif aligne le modèle de provisionnement pour les
installations futures.


## 1.23.2

**fix(config) : le validateur de production ne bloque plus l'application publique — hotfix post-C3.**

Constaté au premier déploiement NAS de la mission C (2026-07-21) : le
validateur fail-closed (C3) exigeait `APSYS_DB_PASS` non vide pour LES DEUX
applications, alors que le modèle documenté `.env.public.production.example`
impose de laisser les identifiants de la base principale VIDES côté public
(isolation F3 — ce conteneur ne se connecte jamais à la base principale).
Résultat : l'application publique ne pouvait pas démarrer en production avec
la configuration documentée.

Correctif : `check()`/`validate_production_config()` prennent une `surface`
(`"intranet"` par défaut — comportement inchangé pour l'intranet et le CLI
pré-déploiement ; `app.public_main` passe `"public"`). Côté public :
- `APSYS_DB_PASS` vide n'est PLUS une erreur (c'est la configuration normale) ;
  renseigné, il devient un AVERTISSEMENT (entorse à l'isolation, à nettoyer) ;
- les identifiants du MIROIR deviennent BLOQUANTS (absents ou valeur
  d'exemple = refus de démarrer) : c'est la base vitale de cette application.

Tests : reproduction exacte de la panne au niveau `check()` ET au lifespan
réel de `app.public_main` ; les 2 tests existants qui consacraient l'ancien
comportement sont corrigés ; non-régression intranet (APSYS_DB_PASS toujours
exigé). Déploiement : retirer la valeur bouchon posée dans `.env.public`
pendant l'incident (un avertissement la signalera au démarrage sinon).


## 1.23.1

**chore(recette) : recette globale et livraison — mission C, Lot C8 (DERNIER lot).**

Recette de la branche `hardening/backend-post-rbac` (C0→C7, v1.18.0 →
v1.23.0) et préparation de la livraison. **Bump patch** : ce lot ne modifie
AUCUN code de production — recette, tests et documentation uniquement.
Aucune migration.

- **Test de migration représentatif** (`tests/test_recette_migration_c8.py`) :
  upgrade `0021` → `head` → `downgrade` `0021` sur un jeu de données GÉNÉRÉES
  représentatif (111 lignes : produits, bons de livraison, fiches de fin de
  fabrication, bundles — avec des trous de numérotation volontaires,
  y compris le DERNIER numéro de chaque type supprimé). Compteurs (migration
  0022) vérifiés seedés exactement au MAX des serials survivants + 1 ;
  `idempotency_keys` (0023) vérifiée ; zéro perte ni duplication de donnée
  métier au round-trip complet.
- **Gap de méthodologie de test trouvé et comblé (chaîne mirror)** : aucun
  test n'exécutait RÉELLEMENT les 3 migrations `alembic/mirror/versions/`
  avant ce lot (2 fixtures existantes reproduisaient le schéma attendu à la
  main, sans jamais lancer `alembic upgrade head` pour de vrai). Un nouveau
  test comble ce trou — **aucune divergence de schéma trouvée**, le gap
  était méthodologique, pas un bug.
- **Rollback documenté** (`docs/PROD_CHECKLIST.md` §15bis) : ordre exact
  downgrade Alembic → retour d'image Docker → restauration depuis backup si
  nécessaire, pièges connus rappelés.
- **PROD_CHECKLIST à jour** : nouvelles variables optionnelles de la mission
  C0→C7 (§4bis), job CI `mypy-new-layers` ajouté au tableau (§16).
- **Contrat mobile 1.1.2 reconfirmé** : `git diff` vide sur les 8 fichiers
  de test contrat sur toute la branche, 55/55 rejoués verts.
- **Outils** : `ruff`/`bandit`/`mypy`/`pip-audit` propres ; CI et Security
  constatées vertes sur le dernier push (sans relance).
- **STATUS §13** : rapport de recette complet (DoD backend → preuve) +
  synthèse de mission C0→C8 (dettes assumées, backlog futur) ; brouillon de
  PR déposé dans `docs/ai/PR_DESCRIPTION_DURCISSEMENT.md` pour le
  coordinateur.

Détail complet, chiffres et preuves : `docs/ai/STATUS_DURCISSEMENT_BACKEND.md` §13.

## 1.23.0

**feat(qualité) : couverture, typage, séparation des suites et observabilité — mission C, Lot C7.**

Lot d'exécution (11 points, fiche mère §C7) : solde le backlog accumulé
pendant la mission (6 points) + le volet qualité/couverture/observabilité.
**Bump minor** (et non patch) : ce lot MODIFIE du code de production,
contrairement aux lots d'audit C5/C6. Aucune migration.

- **RBAC** : le bouton « Importer un catalogue » suit désormais la permission
  réelle (`user_can("produits.importer")`) au lieu de `user.role ==
  "superadmin"` en dur — un rôle personnalisé doté de la permission le voit
  désormais, même arbitrage que le bouton Legacy (revue R4 mission B).
- **Portail** : limiteur PAR SESSION posé sur `GET /client/assets/{id}`
  (même patron que la recherche existante), refus = même redirection
  générique anti-énumération, jamais un 429 distinctif.
- **Tests** : timeouts testcontainers explicites et documentés par conteneur
  (remplace le filet global `TC_MAX_TRIES` gonflé) ; flaky portail stabilisé
  par un retry borné sur deadlock MySQL 1213 dans le test uniquement (le
  code de production `grant()` n'est pas modifié) ; marqueurs pytest
  `unit`/`integration`/`concurrency` (détection automatique, aucun test
  individuel modifié) ; couverture mesurée en CI (`pytest-cov`, artefact,
  sans seuil bloquant) ; `mypy --strict` sur les nouvelles couches C1/C4
  (job CI dédié, indépendant, zéro erreur) ; 4 tests de charge ciblés (login,
  recherche produits, pagination mobile profonde, import catalogue).
- **Observabilité** : les 413 (corps trop volumineux) sont désormais
  journalisés dans le mini-Sentry existant côté intranet/API mobile (jamais
  côté portail public, isolation F3 préservée) ; audit des 429 : déjà
  entièrement instrumentés depuis les missions B/RBAC, aucun gap réel trouvé.
- **Dépréciations** : 2 avertissements upstream connus (Starlette/httpx2,
  passlib/argon2-cffi) filtrés précisément, non actionnables sans dépendance
  majeure hors périmètre.

Détail complet, chiffres et preuves : `docs/ai/STATUS_DURCISSEMENT_BACKEND.md` §12.

## 1.22.2

**audit(legacy) : audit Legacy DB, imports et charge avec preuves — mission C, Lot C6.**

Audit de sécurité exhaustif de la base Legacy (`apsys_qr_legacy`, mission A)
sur les 8 surfaces de la fiche mère §C6. **Résultat : conformité intégrale,
aucun écart de comportement de production.** Le bump est un **patch** (et non
un minor) : l'audit n'a produit AUCUN changement de code de production — seuls
sont ajoutés des tests de verrouillage et la grille d'audit `STATUS §11`.
Aucune migration (les 4 chaînes restent inchangées).

Sept invariants réels étaient vrais dans le code mais n'étaient couverts par
aucun test dédié (ou pas de bout en bout) ; ils sont désormais verrouillés :

- **Isolation Legacy nommée** (`test_public_main_never_reaches_legacy_database_or_routes`) :
  vérification directe que `app.public_main` ne dépend jamais, même
  transitivement, du moteur Legacy ni des routes qui l'exposent.
- **Anti zip-bomb de bout en bout** (`test_analyze_rejects_zip_bomb_through_the_real_route`) :
  une archive `.xlsx` dont le volume décompressé explose est refusée
  proprement par la vraie route d'analyse (pas seulement par le parseur testé
  en isolation).
- **Troncature de lignes de bout en bout** (`test_analyze_surfaces_row_truncation_through_the_real_route`) :
  au-delà de `max_rows`, la coupure est signalée à l'écran de sélection avant
  toute confirmation, jamais une erreur.
- **Pagination face à des valeurs hostiles** (`test_pagination_hostile_page_values_never_yield_unpaginated_response`) :
  `page` à 0, négatif, énorme ou non numérique ne produit jamais une réponse
  non paginée ni une 500.
- **Test de charge + EXPLAIN** (`test_charge_quarante_mille_lignes_duree_memoire_bornees_et_plan_documente`) :
  40 000 lignes importées en 32,3 s (pic mémoire Python 0,7 Mo) ; recherche
  libre 0,36 s (scan complet attendu — `LIKE` à joker en tête, pas un index
  manquant) ; filtre exact (jeu + feuille) 0,013 s via `index_merge` sur les
  index existants. Aucun index manquant, aucun STOP.
- **Résistance à l'injection de contexte** (`test_report_error_ignores_forged_context_reads_it_from_db`) :
  le signalement d'erreur relit toujours son contexte en base par `row_id` ;
  des valeurs forgées dans le formulaire (n° de série, référence, jeu,
  feuille) n'apparaissent jamais dans le rapport enregistré.
- **RBAC Legacy sur un rôle réellement personnalisé** (`test_custom_role_without_legacy_permission_denied_everywhere`) :
  un rôle sans AUCUNE permission Legacy est refusé sur les 4 routes
  concernées — invariant jamais exercé côté refus jusqu'ici (les 3 rôles
  système ont tous `legacy.consulter` par défaut).

Aucune migration, aucun changement de schéma, aucun changement de route ou de
contrat. Détail complet : `docs/ai/STATUS_DURCISSEMENT_BACKEND.md` §11 (grille
d'audit surface par surface, chiffres du test de charge, plans EXPLAIN).

## 1.22.1

**audit(portail) : audit complet de l'espace client avec preuves — mission C, Lot C5.**

Audit de sécurité exhaustif du portail client (`apsys_qr_portal`) sur les 10
surfaces de la fiche mère §C5, en partant de la revue multi-agents de la PR #41
(v1.6.1). **Résultat : conformité intégrale, aucun écart de comportement de
production.** Les 8 correctifs de la PR #41 sont tous présents et non régressés
par les missions A/B/C1-C4 (grep + lecture directe + rejeu du test de
concurrence). Le bump est un **patch** (et non un minor) : l'audit n'a produit
AUCUN changement de code de production — seuls sont ajoutés des tests de
verrouillage (« regression locks ») et la grille d'audit `STATUS §10`.

Trois invariants réels étaient vrais dans le code mais n'étaient couverts par
aucun test dédié ; ils sont désormais verrouillés (un test échouerait si
l'invariant devenait faux) :

- **Fixation de session** (`test_session_fixation_cookie_arbitraire_non_honore`) :
  un cookie de session inventé n'ouvre aucune session ; la connexion émet via
  `Set-Cookie` un token aléatoire choisi par le serveur, jamais celui présenté
  par le client.
- **Rejeu d'un cookie révoqué** (`test_rejeu_cookie_revoque_apres_logout_refuse`) :
  rejouer le cookie d'une session déconnectée ne rouvre jamais l'accès (la
  révocation est revérifiée à chaque requête, pas seulement effacée du
  navigateur).
- **Révocation immédiate mid-session**
  (`test_revocation_immediate_mid_session_tombe_a_la_requete_suivante`) : un
  droit révoqué pendant une session active rend la fiche générique dès la
  requête suivante, sans casser la session (spec §8, revérification du droit à
  chaque affichage). Les tests existants ne couvraient que la révocation
  AVANT connexion.

Aucune migration, aucun changement de schéma, aucun changement de route ou de
contrat. Détail complet : `docs/ai/STATUS_DURCISSEMENT_BACKEND.md` §10 (grille
d'audit surface par surface).

## 1.22.0

**feat(mobile) : contrat API mobile 1.2 — pagination, batchs idempotents, N+1 — mission C, Lot C4.**

Contrat complet : `docs/api/MOBILE_API_1_2.md` (consommé par le futur Lot D5
Android). **Zéro régression APK 1.1.2** (tests contrat existants verts sans
modification). Migration `0023` (idempotence) ; aucun index `0024` (les requêtes
chaudes utilisent déjà PRIMARY / l'index `serial`, cf. EXPLAIN au STATUS §C4).

- **Pagination curseur de `/api/mobile/products`** (capacité
  `products.cursor_pagination`) : **réponse legacy par défaut** (compat 1.1.2) ;
  pagination OPT-IN (`?cursor=`/`?paginated=1`/`?limit=`) renvoyant une page de
  50 max + `next_cursor` opaque signé + `has_more`. Un changement de filtre
  invalide le curseur → 400 `cursor_invalid`. Keyset `id DESC` (sans dérive).
- **Endpoints batch** (format de réponse unique `{status, results[]}`, atomicité
  PAR INVARIANT MÉTIER) :
  - `POST /api/mobile/batch/scan/check` (capacité `batch.scan_check`) : lecture,
    succès **partiel**, un résultat par élément ;
  - `POST /api/mobile/batch/status` (capacité `batch.status_transition`) :
    transition d'un lot homogène **tout-ou-rien** (cible `stock` en 1.2), un
    élément invalide ⇒ aucune écriture. Nouveau routeur `mobile_batch.py`
    DISTINCT du sous-paquet `mobile` (contrat de routes figé intact).
- **Idempotence** (capacité `idempotency.v1`) : en-tête `Idempotency-Key` (UUID),
  scope (utilisateur, endpoint), rétention 7 jours. Rejeu → réponse d'origine à
  l'identique ; même clé + corps différent → 409 `idempotency_payload_mismatch` ;
  clé expirée → 409 `idempotency_key_expired`. Table `idempotency_keys`
  (migration 0023) ; écriture dans la même transaction que l'opération.
- **`api_capabilities`** : ajout de `products.cursor_pagination`,
  `batch.scan_check`, `batch.status_transition`, `idempotency.v1` (login ET
  `/me`, additif, distinct des permissions RBAC).
- **N+1 éliminés** (preuve par comptage de requêtes) : construction du bon de
  livraison (`/mobile/ship`) et de la fiche de fin de fabrication
  (`/mobile/manufacturing/save`) — une requête de lot (`values_for_products`) au
  lieu d'une par produit.
- **`ApiError`** gagne un `error_code` machine STABLE (additif au message) exposé
  dans la réponse JSON quand fourni ; erreurs historiques inchangées.
- **Retour SAV au scan (addendum C4, décision PO 2026-07-18, additif)** : la
  réponse de scan d'un produit **expédié** ajoute `secondary_actions:
  ["return_sav"]` (`next_action` inchangé = `view_product`, compat 1.1.2) ; le
  batch de transition de statut accepte `target="return_sav"` (Expédié → SAV,
  `motif` optionnel journalisé) ; capacité `scan.return_sav` ; table de routage
  `next_action` → écran documentée au contrat §9.
- Tests : `tests/test_mobile_products_pagination.py`,
  `tests/test_mobile_idempotency.py`, `tests/test_mobile_batch.py`,
  `tests/test_mobile_n1_queries.py`, `tests/test_mobile_batch_mariadb.py`
  (atomicité prouvée en base + migration 0023 up/down).

## 1.21.0

**feat(hardening) : configuration de production fail-closed et supply-chain — mission C, Lot C3.**

L'application refuse désormais de démarrer en production sur une configuration
dangereuse. Aucune migration, aucun changement de schéma.

- **Validateur de configuration fail-closed au lifespan** : la logique de
  `scripts/validate_production_config.py` (secrets faibles/exemple, mots de
  passe SQL d'exemple, HTTPS/cookies sécurisés incohérents avec la prod,
  réseau intranet ouvert, bases miroir/portail partageant des identifiants…)
  est déplacée dans `app/core/production_config_validation.py` (source unique)
  et appelée automatiquement au démarrage des DEUX applications
  (`app.main`/`app.public_main`) quand `APSYS_ENV=production` — démarrage
  REFUSÉ avec message actionnable si invalide. **Mode dev strictement
  inchangé** (le contrôle ne s'exécute que si `is_production`). Le script CLI
  reste disponible pour une vérification manuelle avant déploiement.
- **README** : exemples `.env` HTTP contradictoires en contexte de production
  corrigés — deux profils dev/prod clairement séparés, HTTPS/cookies
  sécurisés obligatoires en production.
- **Supply-chain** :
  - `uv sync --frozen` en CI (`ci.yml`) et dans le `Dockerfile` (échoue si
    `uv.lock` désynchronisé de `pyproject.toml`) ;
  - `pytest` mis à jour à `9.1.1` (purge l'avis `PYSEC-2026-1845`, pip-audit
    ne signale plus aucune vulnérabilité) ;
  - toutes les GitHub Actions épinglées par **SHA de commit** (commentaire
    `# vX.Y.Z` à côté) ;
  - Trivy (CI) : remplace le `curl | sh` non épinglé par un téléchargement de
    la release exacte (v0.72.0) avec **vérification sha256 avant extraction** ;
  - image Docker de base épinglée par **digest**
    (`python:3.12-slim@sha256:57cd7c3a…`) ;
  - **SBOM** (CycloneDX, via Trivy) généré pour les images intranet et
    publique, attaché comme artefact de build CI.
- Tests : `tests/test_production_config_lifespan.py` (refus de démarrage prod
  invalide avec message actionnable, config valide non bloquée, mode dev
  inchangé — intranet ET app publique).

## 1.20.1

**chore(tests) : timeout de demarrage des conteneurs testcontainers porte a 300 s (revue C2).**

Correctif coordinateur : sous charge (suite complete ~45 min), le demarrage d'un
conteneur MariaDB pouvait depasser les 120 s par defaut de testcontainers et
faire auto-skipper a tort des tests d'integration (3 runs : 66/34/13 skips,
zero echec). `TC_MAX_TRIES=300` pose dans `tests/conftest.py` (lu a l'import,
couvre tous les points de creation). Preuve DoD C2 : suite complete
**1001 passed / 0 failed / 0 skipped** (43 min 46). Les timeouts explicites par
conteneur restent au Lot C7.

## 1.20.0

**feat(hardening) : limites des requêtes et uploads — mission C, Lot C2.**

Aucun corps HTTP n'est plus chargé sans borne. Aucune migration, aucun
changement de schéma, aucune nouvelle permission ; APK 1.1.2 intact.

- **Plafond global de corps HTTP** : nouveau middleware ASGI
  `BodyLimitMiddleware` (`app/core/body_limit.py`), le plus externe, sur l'app
  intranet (`APSYS_MAX_REQUEST_BODY_BYTES` = 100 Mo) et l'app publique
  (`APSYS_PUBLIC_MAX_REQUEST_BODY_BYTES` = 1 Mo). Vérifie le `Content-Length`
  ET compte le flux réel (corps *chunked* / `Content-Length` mensonger) sans
  jamais consommer le corps → **413 propre** (JSON pour l'API, texte pour le web).
- **`/api/mobile/login`** (anonyme, avant authentification) : lecture bornée
  dédiée (`APSYS_LOGIN_MAX_BODY_BYTES` = 64 Ko) — un gros corps est coupé sans
  être chargé.
- **4 surfaces d'upload** (photos BL web/mobile, assets publics de famille, PDF
  procédure QC) passées en lecture bornée `max+1` en amont du contrôle de taille.
- **Excel** : garde anti zip-bomb (`app/domain/services/excel_guard.py`) —
  inspection du répertoire central du ZIP (volume décompressé + taux de
  compression) avant openpyxl ; faux `.xlsx` rejeté proprement ; bornes de
  colonnes (1024) et de taille de cellule (32767). Les bornes de lignes
  existaient déjà.
- **Signatures réelles (magic bytes)** : photos de bon de livraison validées par
  leurs octets réels (`app/core/file_signatures.py`, JPEG/PNG/WEBP/GIF/HEIC) —
  les assets publics et le PDF QC l'étaient déjà.
- **Ops** : `docs/PROD_CHECKLIST.md` §10.1 — `client_max_body_size` du reverse
  proxy NAS aligné sur le plafond applicatif.
- Tests : `tests/test_body_limits.py`, `tests/test_excel_guard.py`.

## 1.19.0

**feat(hardening) : numéros de documents transactionnels — mission C, Lot C1.**

Remplace les 3 générateurs de numéros métier `COUNT(*)+1` (bons de livraison,
fiches de fin de fabrication, bundles) par un compteur monotone verrouillé.
Corrige deux défauts : (a) réutilisation d'un numéro après suppression du
dernier document (le COUNT redescendait) ; (b) doublon/500 en création
concurrente (deux transactions lisaient le même COUNT).

- **Migration 0022** (chaîne principale) : table `document_counters`
  (`counter_key` PK, `next_value` BIGINT), une ligne par type de document,
  **initialisée au plus grand numéro existant + 1** (pas un COUNT — pas de
  réutilisation sur base déjà exploitée). Downgrade propre.
- **Service commun `DocumentCounterRepository`**
  (`app/domain/repositories/document_counter.py`) : réservation par
  `SELECT ... FOR UPDATE` sur la ligne du compteur, incrément **dans la
  transaction de la couche application** (aucun commit dans le repository) → deux
  créations concurrentes sérialisées, jamais de numéro réutilisé (un trou après
  rollback est acceptable, une réutilisation ne l'est jamais).
- Format de serial (`BL`/`FAB`/`BDL` + 6 chiffres) et contrats **inchangés**
  (routes web/mobile intactes, APK 1.1.2 non impacté). `BUNDLE_SERIAL_PREFIX`
  sorti en constante.
- Tests : non-réutilisation après suppression (3 types) ; **concurrence réelle
  15 threads sur MariaDB** (unicité + suite contiguë + zéro exception, 3 types) ;
  migration montante/descendante/restauration au MAX+1. `alembic check` sans
  dérive modèle↔migration.
- Étude **soft-delete** des documents de traçabilité (demandée par la fiche) :
  recommandation motivée de **ne pas l'implémenter dans cette mission** (le
  compteur corrige déjà la réutilisation ; le soft-delete répond à un besoin de
  rétention distinct à fort impact transverse) — décision laissée au PO
  (cf. `docs/ai/STATUS_DURCISSEMENT_BACKEND.md` §6.3).

## 1.18.1

**chore(hardening) : baseline C0 — mission C durcissement backend.**

Lot d'ouverture de la mission C (durcissement backend post-RBAC) : baseline
outillée reproductible, inventaire des surfaces (routes/permissions, routes à
corps et leurs bornes, 4 bases et leurs chaînes de migrations), audit
différentiel de chaque affirmation de la fiche mission. **Aucune correction
applicative** — ce lot mesure et cartographie, il ne répare rien (interdiction
explicite du brief C0).

- Ruff propre, Bandit « No issues identified », pip-audit = 1 CVE dev-only
  déjà connue (`pytest`, `PYSEC-2026-1845`), compileall propre.
- Suite pytest complète relancée avec Docker (résultat détaillé dans
  `docs/ai/STATUS_DURCISSEMENT_BACKEND.md`).
- Annexe route→permission du Lot R2 (mission B) revérifiée exhaustivement :
  toujours exacte sur l'état v1.18.0.
- 4 bases/chaînes de migrations cartographiées (principale → 0021, mirror →
  0003, portal → 0001, legacy → 0001 ; durcissement démarre à 0022/0004/0002/0002).
- Nouveau `docs/ai/STATUS_DURCISSEMENT_BACKEND.md` (suivi de mission).
- Test flaky `tests/test_portal_repositories.py::test_grant_concurrence_reelle_un_seul_gagnant`
  rejoué 4× isolément : skip observé imputé à une contention Docker (2 suites
  testcontainers concurrentes), pas à la logique testée.

## 1.18.0

**feat(RBAC) : matrice de non-régression + finitions — clôture de la mission « rôles personnalisables » (Lot R5).**

Dernier lot de la mission B (rôles personnalisables/RBAC) : **preuve**, pas
promesse, que les 3 rôles système gardent exactement leurs droits d'avant la
mission, et que le circuit rôle-personnalisé fonctionne de bout en bout.

- **Matrice paramétrée rôles système × routes** (`tests/test_rbac_non_regression_matrix.py`) :
  générée depuis la table route→permission du Lot R2
  (`docs/ai/missions/ANNEXE_ROUTE_PERMISSION_R2.md`) — un représentant par
  garde distincte (fichier × permission) de l'annexe, 3 rôles système ×
  30 routes = 90 cas paramétrés. Pour chacun : superadmin/admin/opérateur
  obtiennent exactement le même verdict qu'avant la mission (refusé si le tier
  d'origine ne couvrait pas le rôle, autorisé sinon).
- **Cas dynamique** `/products/create` (n° scanné = `scan.utiliser`, création
  libre = `produits.creer`) et **consigne D5** (`produits.importer`/
  `legacy.administrer` refusées à admin ET opérateur, superadmin seul) rejoués
  en tests dédiés.
- **Rôle personnalisé de bout en bout, EN PASSANT PAR LES VRAIES ROUTES HTTP**
  (pas un seed direct en base) : création via `/admin/roles/save` (UI R3,
  superadmin) → 2 permissions cochées (`logistique.expedier` + `mobile.acces`)
  → affectation via `/users/save` (sélecteur de rôle dynamique R3) → connexion
  web (accès accordés/refusés selon les cases cochées, menu REGLES absent) →
  login mobile OK avec les permissions exactes dans le payload.
- **Anti-lockout et journalisation rejoués** : dernier superadmin
  non-rétrogradable, rôle `superadmin` non-supprimable, `access_denied_permission`
  journalisé ET visible sur `/admin/security-events`.
- **Doc déploiement** (`docs/PROD_CHECKLIST.md`) : rappel migration `0021`
  (rôles/permissions, seed iso-comportement) — rebuild de TOUTES les images
  Docker avant `migrate upgrade` (même piège que la dépendance `openpyxl` de
  la mission A).
- **Definition of Done de la mission** : suite complète rejouée **avec Docker
  démarré** (0 skip — tests conteneurs MariaDB inclus : migration 0021,
  non-dérive du schéma modèle↔migration).
- Aucune migration additionnelle (schéma RBAC = celui du Lot R1, migration
  `0021` unique de toute la mission).

## 1.17.1

**fix(tests) : le bouton « Gérer les imports » Legacy suit la permission réelle (arbitrage revue R4).**

Depuis la mission import/export, le bouton s'affichait pour admin alors que la
page `/legacy/imports` lui est interdite (superadmin only, D5) — bouton
cul-de-sac consacré par `test_admin_sees_manage_link`. Le Lot R4 ayant aligné
l'affichage sur `legacy.administrer`, le test est remplacé par
`test_admin_does_not_see_manage_link` + `test_superadmin_sees_manage_link`
(les droits d'accès, eux, n'ont jamais changé). Détecté par la CI (tests
conteneurs MariaDB, skippés localement sans Docker).

## 1.17.0

**feat(RBAC) : affichage par permission (menus, dashboard) + payload mobile additif (mission « rôles personnalisables », Lot R4).**

L'affichage suit désormais les permissions RBAC plutôt que le nom de rôle en
dur ; le mobile 1.1.2 ne voit AUCUNE différence, un futur APK 1.2 reçoit ses
champs.

- **Helper `user_can("permission")`** (`app/core/templating.py`), injecté dans
  le contexte de rendu à côté d'`app_version` : lit l'ensemble des permissions
  du rôle, calculé UNE fois par requête (réutilise le résolveur déjà mis en
  cache par le garde de la route — zéro requête SQL supplémentaire dans le cas
  courant).
- **Menus `base.html`** (groupes REGLES / DONNEES / ADMINISTRATION) et **~20
  flags `is_admin`/comparaisons de rôle** dans 8 fichiers de routes web
  (`admin.py`, `product.py`, `legacy_consult.py`, `logistique.py`,
  `manufacturing.py`, `quality.py`, `serial.py`) migrés vers des permissions
  explicites (`produits.creer`, `produits.modifier`, `produits.corbeille`,
  `produits.exporter`, `referentiel.gerer`, `qc.administrer`,
  `fabrication.valider`, `logistique.administrer`, `reglages.modifier`,
  `reglages.systeme`, `legacy.administrer`, `series.generer`,
  `utilisateurs.gerer`, `roles.gerer`, `journal.consulter`,
  `portail.administrer`). Rendu **IDENTIQUE** pour les 3 rôles système (chaque
  permission choisie reproduit exactement l'ancien `ADMIN_ROLES`/
  `user.role == "superadmin"`, prouvé par tests).
- **Bug corrigé en chemin** (`product.py:568-569`, `/products/create`) : un
  second contrôle `is_admin` redondant après le garde `permission="produits.creer"`
  bloquait à tort un rôle personnalisé pourtant autorisé (nom de rôle ≠
  "admin"/"superadmin" mais permission détenue) — supprimé (dead code, le
  garde de route suffit).
- **Nettoyage** : 7 occurrences d'`is_admin` strictement mortes (jamais lues
  par leur template — `logistique/index.html`, `logistique/delivery_note.html`,
  `manufacturing/finish.html`, `quality/index.html` (+ `category_options` non-op
  associé), `serial/generations.html`, `legacy/row_detail.html`) supprimées des
  routes correspondantes.
- **Édition inline des libellés** (`templating.py`, ex-`inline_ui_edit_enabled`)
  → permission `libelles.editer` (admin+superadmin au seed) au lieu du nom de
  rôle en dur. **Badge « bugs non résolus »** → permission `journal.consulter`
  (au lieu de `user.role == "superadmin"`).
- **API mobile (serveur seulement, décisions figées avec Codex —
  `docs/ai/MISSION_PARTAGEE_MOBILE_1_2_CLAUDE_CODEX.md` §5)** : payload de
  session (login **et** `/me`, `mobile_session_payload`) gagne 2 champs
  additifs — `permissions: [string]` (permissions réelles du rôle, résolveur
  mis en cache par requête) et `api_capabilities: ["rbac.permissions"]`.
  `is_superadmin` conservé (compat APK 1.1.2, `MainActivity.kt` compare encore
  les chaînes de rôle). Tests contrat 1.1.2 existants inchangés (additif pur).
- **Tests** : `tests/test_rbac_permission_templates.py` (15) — non-régression
  des 3 rôles système sur le dashboard `/admin` et les menus `base.html`
  (REGLES/DONNEES/ADMINISTRATION), séparation FINE désormais possible pour un
  rôle personnalisé (ex. seulement `qc.administrer` → voit le panneau QC sans
  voir les autres blocs admin, impossible avant ce lot où `is_admin` était
  tout-ou-rien), `libelles.editer` piloté par permission, payload mobile
  additif (login/me, rôle système et personnalisé).
- Aucune migration (schéma RBAC = celui du Lot R1).

## 1.16.0

**feat(RBAC) : page de gestion des rôles + affectation dynamique (mission « rôles personnalisables », Lot R3).**

Le superadmin gère désormais les rôles depuis le site — plus besoin d'une
migration pour créer un rôle personnalisé.

- **Nouvelle page `/admin/roles`** (guard `roles.gerer`, accordée à AUCUN rôle
  seedé — superadmin uniquement par code, décision R-Q1) : liste des rôles
  (badge « Système », nombre d'utilisateurs, nombre de permissions), création
  d'un rôle personnalisé, édition (description + permissions par cases à
  cocher groupées par domaine, registre `app/domain/permissions.py`),
  suppression.
- **Protections système (décision R-Q3)** : `superadmin` totalement
  intouchable (ni permissions, ni description, ni suppression) ; `admin` et
  `operateur` gardent leur nom figé (de nombreuses comparaisons de chaîne
  ailleurs dans l'app en dépendent encore, migration progressive R4/R5) mais
  leurs permissions restent modifiables ; un rôle personnalisé est librement
  renommable et se supprime seulement s'il n'est plus porté par personne.
  Renommer un rôle personnalisé répercute explicitement `users.role` des
  comptes concernés (pas seulement le `ON UPDATE CASCADE` de la FK, qui ne se
  déclenche pas en SQLite sans activation explicite des clés étrangères).
- **Anti-lockout** (`app/web/routes/users.py`) : impossible de rétrograder le
  dernier compte `superadmin` depuis la page Utilisateurs.
- **Sélecteur de rôle dynamique** (page Utilisateurs) : la liste déroulante et
  la validation du formulaire de création/mise à jour d'un compte lisent les
  rôles réels en base au lieu des 3 valeurs figées ; la réinitialisation
  directe du mot de passe reste réservée aux comptes non-`superadmin` (identique
  pour les 3 rôles système, désormais ouvert aux rôles personnalisés aussi).
- **Journalisation** : toute mutation de rôle (création / modification /
  suppression) enregistre un événement `role_mutation` dans `security_events`
  (qui, quoi, permissions avant/après).
- **Écritures** via un nouveau cas d'usage `app/application/roles.py` ; le
  repository `RoleRepository` gagne des méthodes d'écriture
  (`create`/`delete`/`set_permissions`). Aucune migration (schéma RBAC =
  celui du Lot R1).
- **Tests** : `tests/test_roles_admin_ui.py` — accès réservé à `roles.gerer`,
  CRUD complet, protections système (superadmin intouchable, nom figé pour les
  rôles historiques), suppression bloquée si porté, anti-lockout, renommage
  répercuté sur les utilisateurs, sélecteur dynamique, journalisation.

## 1.15.0

**feat(RBAC) : bascule des guards et des routes vers les permissions (mission « rôles personnalisables », Lot R2).**

Les gardes d'accès ne comparent plus des tuples de rôles figés mais des
**permissions** métier résolues par `PermissionResolver`. Objectif tenu :
**aucun changement de comportement pour les 3 rôles système** (superadmin / admin /
operateur) — c'est le critère de non-régression du lot.

- **Guards** (`app/core/auth.py`, `app/web/routes/access_control.py`) : les gardes
  web et API acceptent un paramètre `permission="…"`. Le résolveur est construit
  **une fois par requête** (carte rôle→permissions chargée en 1 requête, mémorisée
  sur `request.state`) ; le superadmin est court-circuité. Refus journalisé
  `access_denied_permission` (même canal que `access_denied_role`).
- **Bascule mécanique des 28 fichiers de routes** (web + API) : chaque
  `SCAN_ROLES` / `ADMIN_ROLES` / `("superadmin",)` remplacé par SA permission
  (table complète dans `docs/ai/missions/ANNEXE_ROUTE_PERMISSION_R2.md`). Cas
  dynamiques traités : `/products/create` (scan d'un n° = `scan.utiliser`, création
  libre = `produits.creer`) ; préférences perso mobile (layout, mot de passe) =
  authentifié seul. `require_mobile_role` supprimé (son rôle est désormais couvert
  par `require_api_user(permission=…)`).
- **Fix critique login mobile** (`app/api/routes/auth.py`) : l'accès à l'app mobile
  est conditionné à la permission `mobile.acces` (au lieu des 3 rôles en dur) — un
  rôle personnalisé qui la détient peut se connecter (UI opérateur). Les 3 rôles
  système la conservent.
- **Consigne D5 respectée** : import catalogue (`referentiel.py`) → `produits.importer`
  et admin Legacy (`legacy_admin.py`) → `legacy.administrer` — deux permissions
  accordées à AUCUN rôle seedé (superadmin only).
- **Hors guards** : `SerialGenerationRepository.find_for_export` ne compare plus de
  rôle en dur (booléen `can_export_any` résolu de `series.generer` par l'appelant) ;
  renommage produit à la volée (`enregistrer_controles_mobile`) → `produits.modifier`.
- **Constantes** : `ADMIN_ROLES` / `SCAN_ROLES` retirées de tous les guards de
  routes ; conservées et documentées pour les usages d'affichage/menus (Lot R4) et
  la validation du rôle à la création d'utilisateur (Lot R3).
- **Tests** : `test_rbac_permissions_routes.py` (rôle custom web/API, login mobile
  avec/sans `mobile.acces`, `access_denied_permission` journalisé, non-régression
  des 3 rôles système). Amorçage des rôles système dans les bases de test via un
  listener `after_create` partagé (les tests ne rejouent pas la migration). Aucune
  assertion de droits existante modifiée (seul le type d'événement d'un test
  d'observabilité passe de `access_denied_role` à `access_denied_permission`, comme
  spécifié). Aucune migration (le schéma RBAC est celui du Lot R1).

## 1.14.0

**feat(RBAC) : les rôles deviennent des données — modèle, migration 0021 et résolveur (mission « rôles personnalisables », Lot R1).**

Premier lot de la mission RBAC : poser le socle sans RIEN changer au
comportement des 3 rôles système (non-régression absolue). Aucun guard n'est
encore basculé (c'est le Lot R2) ; le code lit toujours `user.role` comme une
chaîne et les 3 valeurs historiques restent valides.

- **Registre canonique des permissions** (`app/domain/permissions.py`, nouveau) :
  26 capacités métier groupées par domaine avec libellés français
  (`ALL_PERMISSIONS`, `is_known_permission`, `permission_label`). Une clé
  inconnue est toujours refusée — jamais d'accès par défaut.
- **Modèle de données** (`app/domain/models.py`) : nouvelles entités `Role`
  (nom unique, `is_system`) et `RolePermission` (une ligne par permission,
  `UNIQUE(role_id, permission)`). `users.role` passe de l'Enum figé à une chaîne
  `VARCHAR(50)` référençant `roles.name` (FK `ON UPDATE CASCADE`) — on garde le
  nom du rôle en clair pour la lisibilité des journaux.
- **Migration `0021`** (`alembic/versions/0021_roles_permissions.py`) : crée les
  2 tables, convertit `users.role`, pose la FK et **sème les 3 rôles système à
  iso-comportement** : `superadmin` sans aucune ligne (toutes permissions par
  code), `operateur` avec les 6 permissions « tout utilisateur connecté »,
  `admin` avec ces 6 + les 14 permissions d'administration courante. Downgrade
  réversible (retour Enum + suppression des 2 tables).
- **Résolveur** (`app/domain/services/permission_resolver.py`, nouveau) :
  `PermissionResolver` traduit un rôle en ensemble de permissions
  (`superadmin` = tout) et répond à `has(role, permission)`. Instantané immuable
  construit une fois par requête depuis `RoleRepository.permission_map`
  (`app/domain/repositories/role.py`, nouveau) — aucun SQL par vérification.
- **Validation de schéma** : `roles` et `role_permissions` ajoutées aux tables
  requises du schéma principal (27 tables).
- **Tests** : registre (vocabulaire, doublons, complétude), résolveur (superadmin
  = tout, rôle inconnu = rien, permission inconnue refusée + journalisée, cache
  par requête), migration réelle MariaDB (seed exact par rôle × permission,
  `users.role` en VARCHAR + FK, downgrade). Suite existante inchangée.

## 1.13.1

**fix(ci) : la CI Security (bandit) était rouge depuis la v1.13.0.**

Les 2 suppressions B608 de `legacy_imports.py` utilisaient la syntaxe ruff
(`# noqa: S608`) que bandit ne lit pas → converties en `# nosec B608`
(style maison, cf. `mirror_sync.py`). Aucun changement de comportement :
les clauses WHERE restent construites en interne avec valeurs paramétrées
(revu mission import/export, Lot 4C).


## 1.13.0

**test(mission import/export) : couverture transverse + documentation d'exploitation NAS (Lot 5, dernier lot — mission complète).**

Consolidation finale de la mission « import/export produits » (Lots 1 à 4D) :
comble les lacunes de couverture identifiées au brief, prépare le déploiement
NAS de la base Legacy et vérifie de bout en bout les 3 parcours principaux en
navigateur.

- **Couverture transverse ajoutée** (`tests/test_legacy_import.py`,
  `tests/test_legacy_consult.py`, `tests/test_catalog_import.py`) :
  - `ExcelParser.read_sheet` : feuille vide, nom de feuille inconnu, cellules
    date/nombre (restitution texte, garantie zéro perte), fichier au contenu
    corrompu (extension `.xlsx` correcte mais octets invalides → exception
    propre, capturée en erreur utilisateur lisible côté route, jamais un 500) ;
  - Import catalogue multi-sous-ensembles : vérification explicite que chaque
    référence créée est rattachée au **bon** sous-ensemble (pas de
    contamination croisée) ;
  - Historique Legacy **volumineux** : pagination sur 150 lignes (> 100/page),
    page 1/2 cohérentes, dernière ligne absente de la première page ;
  - **Droits D5 sur toutes les surfaces d'écriture Legacy** : `/legacy/imports/
    confirm` et `/legacy/imports/{id}/delete` refusent désormais explicitement
    un admin (403) — seul `/legacy/imports/analyze` était testé jusqu'ici.
  - +41 tests (37 côté Legacy, 1 côté catalogue, 4 tests parseur/route ciblés).
- **Documentation d'exploitation NAS** :
  - `docs/database/LEGACY_DB_OPERATIONS.md` (nouveau, modèle
    `PORTAL_CLIENT_OPERATIONS.md`) : architecture, séquence de déploiement
    (⚠️ rappel critique **rebuild de TOUTES les images Docker avant toute
    migration** — `openpyxl` est une dépendance nouvelle, un service migré sans
    rebuild plante au premier import avec `ModuleNotFoundError`, pas au
    démarrage), scénario de validation terrain complet (catalogue + Legacy +
    export filtré), sécurité, rollback, dépannage, dette opérationnelle connue
    (purge du staging d'upload non planifiée — même nature que la dette de
    purge de sessions déjà documentée pour le portail).
  - `docs/PROD_CHECKLIST.md` : nouvelle section **§7ter** (base Legacy,
    optionnelle) + entrée `.env.legacy-migrate` dans le tableau des fichiers
    d'environnement + rappel du piège `openpyxl`.
  - `docs/database/SQL_PRIVILEGES_MODEL.md` : comptes `apsys_legacy_app`
    (DML, intranet uniquement) et `apsys_legacy_migrator` (DDL) documentés.
  - `database/provisioning/01_create_accounts.sql.example` (§8) : création de
    la base `apsys_qr_legacy` + les deux comptes + extension du compte
    `apsys_qr_backup` (lecture seule).
  - `.env.production.example` : bloc `APSYS_LEGACY_DB_*` (désactivé par défaut)
    + limites d'import Legacy explicites (taille, lignes/feuille, TTL staging).
  - `docker-compose.yml` / `.env.backup.example` : le service `apsys-backup`
    inclut désormais le dump quotidien de la base Legacy (si configurée) —
    même schéma que le dump archive (hôte partagé, compte dédié).
- **Smoke navigateur** (parcours vérifiés de bout en bout, captures à l'appui) :
  import catalogue → référence visible au Référentiel ; import Legacy →
  consultation (colonnes dynamiques) + signalement → visible page superadmin
  « Signalements utilisateurs » ; export XLS filtré (Lot 3) → fichier téléchargé
  conforme aux filtres et colonnes affichés à l'écran.
- ⚠️ Gap pré-existant repéré en passant (**hors périmètre de cette mission**,
  signalé séparément) : le service `apsys-backup` ne dumpait jamais la base
  **portail** malgré des droits SQL déjà accordés au compte de sauvegarde et
  une documentation qui le laissait supposer — corrigé pour la base Legacy
  dans ce lot, la même correction pour le portail est proposée comme tâche
  indépendante.
- Bump 1.12.0 → **1.13.0** (pyproject + `__init__` + CHANGELOG). Suite complète
  pytest verte. Mission prête pour PR (le coordinateur ouvre la PR).

## 1.12.0

**chore(produits) : retrait de l'import CSV production côté web (Lot 4D mission import/export, D-retrait).**

L'onglet Produits n'a plus de fonction d'import : le besoin réel du PO
(créer des références, historiser les anciens n° de série) est désormais couvert
par l'import catalogue (Lot 4A) et la base Legacy (Lots 4B/4C). L'ancien import
CSV « fusion en masse dans la production » est retiré.

- `app/web/routes/product.py` : retrait des routes `GET`+`POST /products/import`
  (guard `ADMIN_ROLES`) — `/products/import` répond désormais **404**. Imports
  devenus inutiles nettoyés (`ProductImportService`, `importer_produits`).
- `app/templates/product/import.html` : supprimé.
- `app/templates/product/list.html` : bouton « Importer CSV » retiré.
- `app/web/routes/home.py` : entrée `"products/import"` retirée du mapping de
  redirection PHP historique (`?r=products/import` retombe proprement sur `/`).
- `app/domain/shortcuts.py` : entrée `ShortcutDef("products.import", …)` retirée
  du registre — une préférence utilisateur persistée pointant sur cette clé
  disparaît **silencieusement** (filtrage existant du registre), sans erreur.
- **Conservé intact (API mobile, D-retrait explicite)** : `ProductImportService`,
  `save_scan_item` (`app/domain/services/product_import_service.py`),
  `CsvParser` (toujours utilisé par le service), `importer_produits`
  (`app/application/product/produits.py`, appelé par
  `POST /api/mobile/csv/import`) — **zéro fichier `app/api/` modifié**.
- Tests : `tests/test_products_import_removed.py` (404 GET+POST, bouton absent
  de la liste, redirection PHP gracieuse, clé de raccourci retirée du registre,
  préférence persistée filtrée silencieusement, symboles API mobile intacts).

## 1.11.0

**feat(legacy) : consultation de l'historique Legacy + signalement d'erreur (Lot 4C mission import/export, D6-legacy consultation).**

Tout utilisateur connecté peut désormais **consulter** l'historique des anciens
numéros de série (base Legacy du Lot 4B) en **lecture seule** et **signaler une
erreur** sur une ligne — le signalement atterrit dans le journal des bugs
**existant** (`user_bug_reports`), traité par le superadmin (aucune nouvelle
table ni page de traitement).

- **Page « Historique Legacy »** `GET /legacy` (`app/web/routes/legacy_consult.py`,
  guard `SCAN_ROLES`, lecture seule) : recherche paginée (n° de série, référence,
  désignation, client — colonnes **indexées**), filtres par **jeu de données** et
  par **feuille** (= modèle produit). **Colonnes dynamiques** = entêtes exactes de
  la feuille sélectionnée (valeurs lues depuis `data` JSON) quand jeu + feuille
  sont choisis ; sinon colonnes de base (série / réf / désignation / client /
  feuille / jeu). Pagination façon Lot 2.
- **Vue détail** `GET /legacy/rows/{id}` : toutes les colonnes de la ligne (ordre
  des entêtes d'origine + toute clé supplémentaire de `data`, jamais de cellule
  cachée) + formulaire **« Signaler une erreur »**.
- **Signalement** `POST /legacy/report-error` (`SCAN_ROLES`, CSRF) : réutilise le
  service `signaler_bug` existant, en préfixant la description du **contexte**
  (jeu de données, feuille, n° de série, référence) pour que le superadmin
  retrouve la ligne. Écrit dans la base **principale** (`user_bug_reports`),
  jamais dans la base Legacy.
- **Repository** : `search_rows` / `count_search` (recherche + filtres jeu/feuille,
  colonnes indexées) + `get_row` ajoutés à `SqlLegacyImportRepository`.
- **Navigation** : entrée « Historique Legacy » visible pour **tous les rôles
  connectés** (`base.html`) ; le lien « Gérer les imports » (écriture) reste
  réservé à l'admin/superadmin. L'écriture Legacy (import/remplacement/
  suppression) reste **superadmin** (Lot 4B).
- État neutre si la base Legacy n'est pas configurée.
- Tests : `tests/test_legacy_consult.py` (recherche serial/référence + filtre
  feuille, `get_row` fidèle, consultation opérateur, colonnes dynamiques, détail,
  signalement opérateur → entrée `user_bug_reports` créée, description requise,
  opérateur sans bouton d'admin, POST d'écriture Legacy opérateur → 403).

## 1.10.0

**feat(legacy) : base séparée `apsys_qr_legacy` + import Excel MULTI-FEUILLES en 2 temps (Lot 4B mission import/export, D6-legacy socle).**

Les numéros de série **historiques** (anciens classeurs Excel) vivent désormais
dans une base MySQL **physiquement séparée** (`apsys_qr_legacy`), sans aucun lien
(FK / jointure / écran commun) avec la production. Import et gestion réservés au
**superadmin** (D5). Transpose le pattern du portail client (base dédiée, chaîne
Alembic dédiée, service compose, envs, feature flag). Conforme à
`ANNEXE_FICHIERS_LEGACY_REELS.md` (structure réelle des fichiers du PO).

- **Base & connexion** : `app/domain/legacy_db.py` (`legacy_engine()` mis en
  cache / `None` si non configurée ; `build_legacy_engine()` pour les scripts) ;
  settings `legacy_db_*` + `legacy_database_url` + limites d'import dédiées
  (`legacy_upload_max_bytes` 30 Mo, `legacy_max_rows_per_sheet`,
  `legacy_empty_row_run`, `legacy_staging_ttl_minutes`). Variables
  `APSYS_LEGACY_DB_*` absentes = fonctionnalité **désactivée** (démarrage normal,
  écrans en état neutre).
- **Migrations** : chaîne **dédiée `alembic/legacy`** (migration
  `0001_legacy_initial_schema`) — **aucune migration sur la base principale**
  (0021 reste réservé à la mission RBAC). Runner `scripts/legacy_migrate.py`.
  `validate_legacy_schema` + `REQUIRED_LEGACY_TABLES`
  (`app/core/schema_validation.py`) ; `app/main.py` valide le schéma Legacy au
  démarrage **uniquement si configurée**.
- **Modèle** (migration 0001, 3 tables) :
  - `legacy_imports` (jeu de données : nom, fichier, date, auteur, nb lignes
    total, `headers` JSON = entêtes ordonnées **PAR FEUILLE**
    `{feuille: [entêtes]}` — les colonnes varient d'un modèle à l'autre) ;
  - `legacy_rows` (`sheet` / `serial` **NORMALISÉ** / `reference` /
    `designation` / `client` extraits et **indexés** ; `data` JSON = la ligne
    complète de la feuille, valeurs **originales**, dont n° de série
    secondaires) — FK `import_id` ON DELETE CASCADE. `client` indexé + `serial`
    normalisé = clé du futur rattachement au portail (préparation Mission E) ;
  - `legacy_upload_staging` (fichier uploadé en attente entre les 2 étapes,
    keyé par token, purgé par TTL — pas de système de fichiers, compatible
    conteneur `read_only`).
- **Parseur** (`ExcelParser`, générique) : `.xlsx` **ET** `.xlsm` ; entêtes =
  **ligne la plus dense parmi les ~10 premières lignes non vides** (à égalité :
  la première) — « 1re ligne non vide » ne suffit pas : des feuilles réelles
  (TP470*/TP472*) portent des cellules parasites `T4` en ligne 1 qui, prises pour
  entêtes, perdaient ~10 300 produits (bug attrapé au test à blanc sur les
  fichiers réels) ; entêtes **aplaties** (`Serial\nNumber` → `Serial Number`) ;
  **lignes fantômes** bornées (arrêt après N vides consécutives + plafond dur) ;
  `sheet_names`/`read_sheet` multi-feuilles — `parse()` (Lot 4A) **inchangé**.
- **Import en 2 temps** (`app/application/legacy/`, `app/web/routes/legacy_admin.py`,
  guard `("superadmin",)`, CSRF) : upload → **analyse** (chaque feuille : entêtes,
  ligne d'entêtes retenue, nb de lignes réelles, colonne n° de série détectée,
  feuilles à n° série pré-cochées) → **sélection** des feuilles → **validation**.
  Le fichier est mis en attente côté serveur (staging) entre les 2 étapes.
  Remplacement ciblé (P2) et suppression (cascade) d'UN jeu de données. Détection
  du n° de série principal par alias (`SN/Base`, `SN/Plate`, `Serial Number`…),
  n° secondaires conservés dans `data`. État neutre si base non configurée. Lien
  de nav superadmin (`base.html`).
- **Garantie « zéro perte »** (principe directeur PO, normatif) : aucune cellule
  du fichier n'est perdue à l'import. Une colonne **sans entête mais avec des
  données** reçoit une entête **synthétique** (`colonne_N`) au lieu d'être
  ignorée ; les valeurs de `data` sont **verbatim** (espace final significatif
  « KAISER » conservé — seules les colonnes indexées sont normalisées) ; toute
  **coupure** de lecture (plafond dur `max_rows`) est **affichée** à l'analyse
  (« coupée à la ligne N »), jamais silencieuse ; la **ligne d'entêtes** retenue
  est affichée (les lignes de décor au-dessus restent visibles). Test
  d'acceptation de **fidélité cellule à cellule** sur des feuilles réalistes.
- **Déploiement** : service compose `legacy-migrate` (profile tools, compte DDL
  dédié) + `.env.legacy-migrate.example` (doc ops NAS complète au Lot 5).
- Tests : `tests/test_legacy_migrations.py` (head, tables couvertes, URL, cycle
  MariaDB refus→upgrade→validation→downgrade) et `tests/test_legacy_import.py`
  (parseur : entête 1re ligne non vide, aplatissement, lignes fantômes, plafond,
  multi-feuilles ; extraction serial normalisé/client/sheet + `data` complet ;
  import multi-feuilles, 2 imports coexistent, remplacement ciblé, suppression
  cascade, staging ; flux 2 temps analyse→validation superadmin ; admin→403 ;
  état neutre sans base).

## 1.9.0

**feat(référentiel) : import catalogue — création de références par fichier CSV/XLSX (Lot 4A mission import/export, D4-cat).**

Un fichier CSV ou Excel (`.xlsx`) crée les références (code + désignation) manquantes
dans les sous-ensembles **existants** du référentiel — le besoin réel derrière
l'ancien import produit, remplacé au pivot v4. Réservé au **superadmin** (D5).

- `app/domain/services/excel_parser.py` (`ExcelParser`) et
  `app/domain/services/generic_csv_parser.py` (`GenericCsvParser`) : parseurs
  domaine **purs et génériques** (aucune logique catalogue), entêtes normalisées,
  `.xlsx` en `read_only` (openpyxl). Interface commune `parse(...) -> list[dict]`,
  déjà pensés pour être réutilisés tels quels au Lot 4B (import Legacy).
- `app/application/catalogue/references_import.py`
  (`importer_references_catalogue`) : traite chaque ligne (créée / déjà présente
  / rejetée) en réutilisant **sans duplication** `ReferenceRepository.add`/`by_code`
  (mêmes règles d'unicité que le référentiel manuel). Le sous-ensemble doit déjà
  exister (jamais créé par l'import) ; une référence déjà présente n'est **jamais
  écrasée** ; un doublon dans le fichier est rejeté après sa première occurrence.
- Routes `GET`/`POST /products/references/import` (`app/web/routes/referentiel.py`,
  guard `("superadmin",)`) : upload, traitement, récap créées/présentes/rejetées
  avec motif par ligne. Réutilise `settings.csv_max_bytes` (même limite que
  l'import produit).
- `app/templates/product/references_import.html` : formulaire + modal récap
  (mêmes composants visuels que l'import CSV produit existant).
- `app/templates/product/attributes.html` : bouton « Importer un catalogue »
  visible uniquement pour le superadmin, près de l'ajout manuel de référence.
- Dépendance `openpyxl` ajoutée (`pyproject.toml` + `uv.lock`) — ⚠️ déploiement :
  rebuild de TOUTES les images Docker avant `migrate upgrade`.
- Tests : `tests/test_catalog_import.py` (18) — parseurs (entêtes, cellules vides,
  BOM/délimiteurs), les 4 issues par ligne (créée/présente/rejetée/doublon),
  non-écrasement d'une désignation existante, droits (admin → 403, superadmin →
  OK), lien UI masqué pour l'admin, import CSV et XLSX bout en bout, extension
  non supportée rejetée.

## 1.8.0

**feat(produits) : export XLS + vue imprimable de la VUE FILTRÉE (Lot 3 mission import/export).**

Depuis la page Produits, l'export et l'impression respectent désormais **exactement
ce qu'on voit** : les mêmes filtres (recherche, famille, sous-ensemble, référence —
décision Q1 : pas de nouveaux filtres) et les **colonnes configurées de l'utilisateur**
(dont champs personnalisés). L'ancien bouton « Export actifs XLS » (qui exportait
TOUS les produits en ignorant les filtres) est remplacé par un export filtré + un
bouton « Imprimer ».

- **Export XLS** `GET /products/export` (`ADMIN_ROLES`) : généré **en flux**
  (aucune matérialisation de la liste, audit A02) via un itérateur filtré
  `ProductRepository.export_active_filtered_iter` (mêmes critères que la page,
  lecture base par lots) + enrichissement Réf/Désignation + valeurs personnalisées
  **par lot** (mémoire bornée). Colonnes = colonnes visibles de l'utilisateur,
  hors « Action ».
- **Impression** `GET /products/print` (`ADMIN_ROLES`, décision Q2) : page épurée
  autonome, sélection complète sans pagination, CSS `@media print`, bouton
  « Imprimer » → `window.print()` (JS externe `static/js/product-print.js`, la CSP
  interdit le JS inline). Bornée à 5000 lignes (protection mémoire NAS) avec
  avertissement de troncature au-delà.
- Refactor sans duplication : primitives d'export XLS (échappement de cellule,
  enveloppe HTML, streaming) extraites dans `app/web/routes/xls_export.py`,
  partagées par l'export séries (`serial.py`, comportement inchangé) et le nouvel
  export produits.
- Orchestration lecture seule en `app/application/product_export.py` (colonnes
  visibles, mise en forme des cellules, streaming/matérialisation) — routes minces.
- `app/templates/product/list.html` : boutons « Export XLS » + « Imprimer »
  portant les filtres courants (vue produits uniquement).
- Tests : `tests/test_products_export_print.py` (droits admin, respect des filtres
  q/famille/sous-ensemble/référence, colonnes utilisateur + champ personnalisé,
  enrichissement réf, exclusion « Action », export = générateur paresseux,
  vue imprimable + troncature).

## 1.7.0

**feat(séries) : historique paginé des générations de numéros de série (Lot 2 mission import/export).**

Nouvelle page `GET /serials/generations` (onglet Générer → « Historique des
générations ») listant, tri antichronologique et paginé (50/page), les
générations passées : date, auteur, préfixe, plage de numéros, quantité. Par
ligne, re-téléchargement direct du XLS et régénération du PDF étiquettes L6008
(saisie du nom produit au moment du téléchargement, comportement inchangé —
routes existantes `serials_generation_export`/`serials_generation_labels`,
non modifiées).

- `app/domain/repositories/serial.py` : `SerialGenerationRepository.count_all`
  et `.list_paginated` (tri `created_at desc, id desc`).
- `app/web/routes/serial.py` : route `GET /serials/generations`
  (`ADMIN_ROLES`, pagination façon `quality.py`/`logistique.py`).
- `app/templates/serial/generations.html` : nouveau template (famille visuelle
  des pages « bons de livraison » / « fiches de fin de fab » — `ds-panel`,
  `ds-table`, pager `pg-pager`).
- `app/templates/serial/generate.html` : lien d'accès « Historique des
  générations » dans l'en-tête.
- Tests : `tests/test_serials_generations_route.py` (guard de rôle, état vide,
  contenu de la liste, tri antichronologique, pagination).

## 1.6.4

**chore(ui): retrait du bouton « Export complet » de l'onglet Générer (Lot 1 mission import/export).**

Les boutons « Export complet » (redirects vers `/serials/export`) disparaissent de la page
d'onglet Générer (Générer des numéros). La route reste inchangée (utilisée par l'onglet Gérer
et remplacée au Lot 3 par un export filtré de la page Produits). Le flux de la page Générer
exposait deux accès redondants ; un seul était pertinent (exporter les résultats après une
génération) — les deux sont retirés pour simplifier l'UI.

- `app/templates/serial/generate.html` : retrait des 2 ancres `/serials/export` 
  (bloc `.gen-result-actions` et bloc `.gen-panel-head` statut « aucun résultat »).

## 1.6.3

**fix(seed) : le seed de référence pose désormais une référence de démo par sous-ensemble réel.**

`scripts/seed_initial_reference_data.py` (`docker compose run --rm migrate
seed-reference-data`) créait les familles et sous-ensembles mais aucune
référence (`product_references`, 3e niveau du catalogue) — sur une base
fraîchement migrée + seedée, la création de produit (`/products/create`)
était donc bloquée dès la sélection d'un sous-ensemble par « Aucune référence
disponible : un administrateur doit d'abord en créer une. » (règle métier
« référence obligatoire »).

- Ajout de `_REFERENCES` (code + désignation) et de la boucle de création
  correspondante dans `seed_reference_data()`, même garantie d'idempotence
  (*check-then-insert* par `code`, jamais d'écrasement d'une référence déjà
  éditée par un administrateur) ;
- une référence par sous-ensemble **réel** seulement (Tête T4, Rallonge T4,
  Embase T4, Tête Muza, Caisson Muza, Muza Touch) — les deux sous-ensembles
  sentinelles (« Numéro de série non affecté », « Article non créer »)
  restent volontairement sans référence : le flux d'affectation les exclut
  déjà de la règle « référence obligatoire », leur en poser une n'aurait
  aucun effet utile.
- `tests/test_seed_reference_data.py` étendu (compte des références créées,
  idempotence, rattachement famille, absence sur les 2 sentinelles).

## 1.6.2

**fix(fiche bundle publique) : lien mort des produits membres (410 Gone).**

Depuis le cutover anti-énumération (LOT 4), la route héritée `/product?sn=`
répond systématiquement 410 pour tout visiteur public. Le tableau des membres
d'un bundle public y pointait encore, rendant chaque numéro de série cliqué
depuis une fiche bundle publique inutilisable.

- `app/domain/mirror_sync.py` : le jeton opaque (`public_token`) du produit
  membre est désormais lu (`_lookup_bundle_products`) et publié dans le miroir
  (`_sync_public_bundles`), systématiquement — comme `product_serial` —
  indépendamment des colonnes choisies par l'admin pour l'affichage du bundle ;
- `app/templates/public/bundle.html` : le lien du numéro de série route vers
  `/p/{public_token}` (fiche publique du membre) quand ce jeton est disponible,
  et retombe en texte simple sinon (produit hérité jamais backfillé) — jamais
  plus de lien mort. Réconcilié avec le garde `portal_view` du portail client
  (mission « espace client », mergée entre-temps sur `main`) qui partage ce
  même gabarit : le portail garde sa propre règle (jamais de lien, quel que
  soit le jeton), inchangée.
- Tests : `test_run_syncs_bundle` (MariaDB) verrouille la propagation du jeton
  dans le payload miroir ; deux nouveaux cas dans `test_public_app_cutover.py`
  couvrent le rendu (lien `/p/{token}` présent, et absence totale de tout lien
  `/product?sn=` avec ou sans jeton).

## 1.6.1

**fix(portal) : durcissement post-revue multi-agents (10 angles) — 8 correctifs, mission « espace client » déjà terminée.**

Revue de code complète de toute la branche `feature/client-portal-access` (diff vs
`origin/main`, 76 fichiers) menée à la demande du PO après la livraison du Lot 6, via
10 agents « chercheurs » indépendants (5 angles correction + 3 angles nettoyage + altitude
+ conventions) puis vérification. Un 9e signalement (sémantique `rowcount` MySQL sur une
mise à jour de statut) a été **infirmé empiriquement** (conteneur MariaDB jetable,
`CLIENT_FOUND_ROWS` actif par défaut côté pymysql/SQLAlchemy) et clos sans changement de code.

- **[Sécurité, critique] TOCTOU sur l'unicité globale d'une attribution** (`PortalAssetAccessService.grant`) :
  le contrôle d'unicité et l'écriture avaient lieu dans deux transactions séparées, sans
  verrou — deux attributions concurrentes du même numéro de série à deux entreprises
  différentes pouvaient toutes deux réussir (violation directe du critère d'acceptation #4).
  Fix : `grant()` déplacé dans le repository, verrou `SELECT ... FOR UPDATE` sur les lignes du
  numéro de série avant décision, une seule transaction. Prouvé par un test de concurrence
  RÉEL (8 threads, `threading.Barrier`, MariaDB réel) : exactement 1 gagnant, 7 conflits,
  0 exception inattendue (`test_grant_concurrence_reelle_un_seul_gagnant`).
- **[Sécurité] `revoke()` ne vérifiait pas l'appartenance à l'organisation** : le paramètre
  `organization_id` ne servait qu'à l'audit, pas au contrôle d'accès — une requête avec le
  mauvais `organization_id` révoquait quand même le droit réel. Fix : `organization_id`
  obligatoire, clause `WHERE ... AND organization_id = :org` dans l'`UPDATE`.
- **[Robustesse] Race condition sur l'unicité d'identifiant de compte** (`create_account`) :
  vérification puis insertion en deux étapes sans capture de la contrainte `UNIQUE` — une
  création concurrente du même identifiant remontait une `IntegrityError` SQLAlchemy brute
  (500) au lieu du message métier attendu. Fix : capture `IntegrityError` →
  `UsernameAlreadyExistsError`.
- **[Robustesse] `ValueError` non catché sur `organization_id`** (`portal_admin.py`, 3 routes) :
  parsing `int(str(...))` maison au lieu du helper `filter_int()` déjà utilisé ailleurs dans
  le dépôt — une valeur non numérique provoquait une 500 au lieu d'un fallback propre.
- **[UX/Sécurité] Collision de mot de passe temporaire entre deux actions admin concurrentes** :
  stocké sous une clé de session FIXE — créer un compte puis en réinitialiser un autre avant
  de recharger la page écrasait silencieusement le premier mot de passe temporaire, jamais
  affiché. Fix : dict en session keyé par `account_id`, chaque mot de passe survit
  indépendamment jusqu'à son propre affichage.
- **[UX] CTA « Accéder à l'espace client » menant à un 404 brut** quand le portail n'est pas
  configuré (état explicitement supporté, ex. déploiement sans `APSYS_PORTAL_DB_*`). Fix :
  `portal_configured` dans le contexte de `home.html`, bouton masqué si absent.
- **[UX] Lien de pied de page fiche produit portail pointait vers `/`** (accueil publique
  anonyme) au lieu de `/client` en contexte `portal_view=True` — incohérence avec le même
  correctif déjà appliqué à `bundle.html`.
- **[UX] Intitulé de colonne trompeur** dans l'admin portail (« 1re connexion », qui n'existe
  pas dans le modèle) — affichait en réalité le statut du mot de passe temporaire. Renommé
  « Mot de passe ».

Tests : `tests/test_portal_repositories.py` (+2, dont le test de concurrence réel),
`tests/test_portal_admin.py` (+2 régression), fakes (`tests/portal_fakes.py`) alignés sur les
nouvelles signatures. **Suite complète : 741 passed, 0 failed** (19 min 29). `ruff check`,
`compileall`, `bandit -r app -ll` propres. Aucune migration nécessaire.

## 1.6.0

**test(portal) + docs(portal) : garde-fous complémentaires, exploitation, rollback, recette Docker (Lot 6, DERNIER LOT).**

- **Isolation structurelle corrigée** : les 5 repositories SQL portail (Lot 2) déplacés de
  `app/domain/repositories/portal_*.py` vers **`app/domain/portal_repositories/portal_*.py`**
  (paquet neuf, sans agrégateur). `app/domain/repositories/__init__.py` ré-exporte TOUS les
  repositories de la base principale ; Python l'exécute dès qu'un seul sous-module est importé,
  même par chemin complet ciblé — l'app publique important les repos portail par l'ancien
  chemin la recouplait donc **structurellement** à la base principale (aucune connexion réelle
  ouverte, SQLAlchemy est paresseux, mais violation du critère d'isolation #5). Détecté par le
  nouveau garde-fou `tests/test_portal_isolation.py`.
- **`tests/test_portal_isolation.py`** (nouveau) : l'app publique et `app/portal_web/*`
  n'importent jamais (même transitivement, scan AST niveau MODULE — pas les imports différés
  internes aux fonctions, pattern F3 déjà établi dans ce dépôt) `app.core.database` ni
  `app.web.routes` ; aucun SQL brut dans les routes (publiques et admin) ; smoke test consolidé
  garantissant qu'aucune route protégée `/client*` n'oublie sa garde de session.
- **`tests/test_portal_http_helpers.py`** (nouveau) : comble un angle mort réel — AUCUN test des
  Lots 3-5 n'exerçait `settings.is_production=True` ; la branche `__Host-`/`Secure=True` des
  cookies portail (arbitrage A1) n'avait jamais été testée. 15 tests purs (aucun serveur).
- **Documentation d'exploitation** : nouveau `docs/database/PORTAL_CLIENT_OPERATIONS.md`
  (architecture, procédure de déploiement, scénario de validation terrain complet, sécurité,
  **rollback** — dont désactivation réversible sans perte de données via `APSYS_PORTAL_DB_*`
  vidé, sans passer par une migration `downgrade`). `docs/PROD_CHECKLIST.md` étendu (§7bis,
  7e fichier `.env.portal-migrate`, point de vérification terrain avant ouverture).
- **CI** : aucun changement nécessaire — `pytest -q` auto-découvre les nouveaux fichiers de
  tests, `ruff check app scripts tests` et `bandit -r app` couvrent déjà tous les nouveaux
  chemins par leur portée large existante.
- **Recette Docker Desktop réelle** (mission complète, `docker compose -p feat-portal`,
  ports/noms distincts de toute stack déjà active) : 3 chaînes de migration appliquées sur
  MariaDB neuve, comptes SQL provisionnés, superadmin créé, intranet + public démarrés sains.
  **Parcours bout-en-bout vérifié en conditions réelles** (pas seulement via TestClient) :
  création entreprise/compte/attribution (mot de passe temporaire affiché UNE fois, vérifié
  disparu au rechargement suivant) → connexion client → changement de mot de passe forcé →
  recherche → fiche rendue **sans aucune fuite de token** (vérifié précisément, pas par
  approximation) → refus générique sur série inexistante → URL jamais porteuse de la série →
  en-têtes `no-store`/`noindex` confirmés (curl) → QR `/p/{token}` toujours fonctionnel en
  anonyme → `/lookup` et `/?sn=` toujours 410 → aucune route `/client` dans `/openapi.json` →
  journal portail intranet reflète fidèlement les 8 événements réels de la session. Stack
  entièrement démontée après vérification (conteneurs, réseau, volumes, images).
- **Signalement en cours de recette** : le seed de données de référence
  (`migrate seed-reference-data`) crée des sous-ensembles mais aucune **référence produit**
  (table `product_references`, 3e niveau du catalogue) — la création de produit par
  l'interface standard `/products/create` est donc bloquée sur une base neuve tant qu'aucune
  référence n'existe. Contourné pour la recette (insertion SQL directe du produit de test) ;
  hors périmètre de cette mission (fonctionnalité de catalogue pré-existante), signalé au PO.

## 1.5.0

**feat(portal) : administration intranet « Accès clients » (Lot 5, superadmin).**

- **Nouvelle section intranet `/admin/portal`** (`app/web/routes/portal_admin.py`, superadmin
  seul, lien sidebar ADMINISTRATION) : liste des entreprises portail + création ; fiche
  entreprise (comptes, produits/bundles attribués, journal portail) avec activation/
  désactivation en cascade. Composition inline (repos/services du Lot 2 reconstruits par
  requête sur `portal_engine()` — connexion PORTAIL dédiée, jamais la base principale).
- **Comptes** : création (mot de passe temporaire **généré**, jamais typé par l'admin —
  spec §10.1), réinitialisation, activation/désactivation. Le temporaire est **affiché une
  seule fois** via `request.session` (jamais dans l'URL/les logs) — lu puis effacé au premier
  rendu de la page suivante.
- **Attribution (spec §7, arbitrage A10)** : la série saisie est vérifiée dans la base
  **PRINCIPALE** (`ProductRepository`/`BundleRepository`) AVANT toute écriture dans la base
  portail ; refus explicite si absente. Unicité globale d'un actif (A8) : refus si déjà
  attribué activement à une AUTRE entreprise, message clair. Révocation idempotente (2e
  révocation → message propre, jamais d'erreur serveur).
- **Journal interne (arbitrage A4, révisé pendant l'implémentation)** : `record_security_event`
  écarté (réservé aux tentatives *refusées*, sémantique différente d'un CRUD légitime) au
  profit du pattern déjà utilisé par `users.py` — `_logger.warning("portal_xxx actor=...
  cible=...")`, un log par action (spec §13, 6 événements nommés). `portal_audit_logs`
  (base portail) reste la source structurée, déjà alimentée automatiquement par les services
  du Lot 2 — visible sur la fiche entreprise.
- 2 gabarits `admin/portal_index.html` / `admin/portal_organization_detail.html` (styles
  `ds-*`/`pg-*` existants réutilisés ; ajout `.ds-inline-form`, `admin.css` → v2.0.3).
- **Tests (+18)** `tests/test_portal_admin.py` : droits (anonyme/opérateur/superadmin), CRUD
  organisations/comptes, affichage unique du temporaire (vérifié sur 2 GET successifs),
  invalidation de session au reset (vérifiée en base portail : `session_version` bumpée),
  attribution succès/échec (série absente, déjà prise ailleurs), révocation idempotente,
  état neutre si portail non configuré. Base principale SQLite, base portail MariaDB réelle
  (testcontainers) — même conteneur que les Lots 1/2.

## 1.4.0

**feat(portal) : recherche manuelle par série autorisée + fiche portail (Lot 4).**

- **`POST /client/search`** (session + CSRF lié à la session) : recherche EXACTE normalisée,
  pattern POST/Redirect/GET — succès → `303 /client/assets/{portal_asset_id}` (identifiant
  OPAQUE, la série n'apparaît JAMAIS dans une URL) ; **tout le reste passe par UN SEUL
  chemin générique** `303 /client?result=notfound` + « Produit introuvable ou non
  accessible. » : série inexistante, révoquée, appartenant à une autre entreprise, refus de
  débit (20/session + 40/IP sur 10 min, AVANT tout accès base) et même droit valide dont la
  fiche miroir n'est pas synchronisée — indistinguables.
- **`GET /client/assets/{portal_asset_id}`** : REVÉRIFIE le droit à chaque affichage
  (compte + entreprise + actif) puis rend la fiche depuis les lecteurs MIROIR — mêmes
  données que la fiche QR publique (spec §9.5). **Sanitisation A9** (`portal_web/fiche.py`) :
  `public_token`/`qr_url` expurgés du contexte (top niveau, values, payload, items du
  bundle, colonnes) AVANT tout rendu — prouvé par des fiches de test piégées.
- **Fiche bundle portail** : gabarit public réutilisé avec `portal_view=True` — les liens
  membres `/product?sn=` (morts en 410 depuis le cutover, et interdits en URL portail) sont
  rendus en texte. (Au passage : ces liens restent AFFICHÉS côté fiche QR publique où ils
  tombent en 410 — bug préexistant hors périmètre, signalé au PO.)
- **`read_public_bundle` RESTAURÉE** dans `app/domain/public_mirror.py` (supprimée comme
  code mort par la PR #40 — elle redevient le lecteur de la fiche bundle portail).
- **Home publique (spec §9.1)** : champ de recherche anonyme SUPPRIMÉ (il pointait sur
  `/lookup`, fermé en 410) ; bouton « Accéder à l'espace client » + texte d'orientation.
  Les résolutions par série restent fermées (410) — non-régression testée.
- **Home portail** : formulaire de recherche (spec §9.4) + message générique.
- **Tests (+17)** `tests/test_portal_web_search.py` : isolation inter-entreprises au niveau
  HTTP, uniformité des refus (recherche ET accès direct), aucune fuite de token (fiches
  piégées), rate limit indistinguable, PRG sans série en URL, cutover intact, sanitisation.

## 1.3.0

**feat(portal) : authentification et sessions client sécurisées — routes `/client/*` (Lot 3).**

- **Nouveau paquet présentation `app/portal_web/`** (app publique uniquement) : `routes.py`
  (GET/POST `/client/login`, POST `/client/logout`, GET `/client`, GET/POST
  `/client/password` — toutes hors OpenAPI), `http.py` (cookies, CSRF, empreintes),
  `composition.py` (racine de composition DIP : repositories SQL → services ; portail
  désactivé = 404 uniforme sur tout `/client*`).
- **Sessions serveur** : cookie `__Host-apsys-portal` en production / `apsys-portal` hors
  production (arbitrage A1 — le préfixe impose Secure), HttpOnly, SameSite=Lax, Path=/,
  Max-Age = borne absolue 8 h ; inactivité 30 min glissante ; **rotation à la connexion et
  après changement de mot de passe** ; l'ancienne session meurt par bump atomique de
  `session_version`.
- **CSRF double niveau** (spec §10.3) : double-soumission (cookie anonyme apparié au champ
  caché) pour la connexion ; **jeton HMAC dérivé de la session** (lié, non transférable
  entre comptes, rien à stocker) pour déconnexion/mot de passe (et recherche au Lot 4).
- **Anti-abus AVANT tout accès base** (spec §11) : limiteurs mémoire séparés — 5/IP/15 min
  et 5/identifiant/15 min à la connexion, 5/session/heure au changement de mot de passe ;
  refus rate-limit JAMAIS écrits en base (pas d'amplification) ; réglages `APSYS_PORTAL_*`
  (défauts = spec).
- **Anti-énumération** : message de connexion UNIQUE, corps de réponse STRICTEMENT identique
  compte inconnu / mauvais mot de passe (testé par égalité de corps).
- **Parcours première connexion** : `force_password_change` redirige tout `/client*` vers le
  changement de mot de passe (politique 12+/4 classes, confirmation, refus du mot de passe
  identique) puis rouvre une session neuve.
- **En-têtes `Cache-Control: no-store` / `Pragma: no-cache` / `X-Robots-Tag: noindex,
  nofollow`** posés par middleware sur TOUTES les réponses `/client*` (redirections
  comprises).
- 3 gabarits `templates/portal/` (connexion, espace, mot de passe) dans le style de la
  fiche publique ; la recherche par série arrive au Lot 4.
- **Tests (+23)** `tests/test_portal_web_auth.py` (TestClient bout-en-bout sur services
  en mémoire — fakes partagés extraits dans `tests/portal_fakes.py`) ; QR publics revérifiés
  (cutover /p /b /lookup intact).

## 1.2.0

**feat(portal) : domaine, ports, repositories et services du portail client (Lot 2).**

- **Domaine pur `app/domain/portal/`** (stdlib uniquement, garde-fou CI) : entités gelées
  (`PortalOrganization`/`PortalAccount` — statut d'entreprise dénormalisé —/`PortalSession`/
  `PortalAssetAccess`/`PortalAuditEvent` + résultats typés), règles pures (normalisation
  d'identifiant, token de session + hash SHA-256, empreintes HMAC poivrées ip/user-agent,
  masquage de série pour l'audit, mot de passe temporaire conforme politique), erreurs
  métier, et les **5 ports** de la spec §14 (ISP, une interface par agrégat).
- **Repositories SQL** `app/domain/repositories/portal_*.py` (moteur portail dédié, SQL
  explicite 100 % statique — bandit B608 néant) : une transaction par écriture ; les flux
  critiques tiennent en UN UPDATE (`set_password` bumpe `session_version` atomiquement =
  invalidation globale des sessions, spec §10.2) ; réactivation d'un droit révoqué en
  conservant son `portal_asset_id` historique.
- **Services applicatifs `app/application/portal/`** (SRP spec §14, DIP : ports uniquement) :
  `PortalAuthenticationService` (réponse générique unique, hash TOUJOURS vérifié même compte
  inconnu — anti-énumération temporelle A21, verrouillage 5 échecs/15 min, changement de mot
  de passe), `PortalSessionService` (absolu 8 h, inactivité 30 min glissante, rotation,
  révocation, purge), `PortalAssetAccessService` (refus par défaut, isolation stricte
  inter-entreprises, attribution avec unicité globale d'un actif — A8), 
  `PortalAccountAdministrationService` (entreprises/comptes/temporaires affichés une fois),
  `PortalAuditService` (best-effort : une panne d'audit ne bloque jamais le flux).
- **Tests (+62)** : 20 règles pures, 4 garde-fous d'architecture (domaine sans framework,
  cas d'usage sans HTTP/ORM/repositories, sens unique des dépendances), 29 tests de services
  sur doubles mémoire (générique login, verrouillage, sessions glissantes/absolues/version,
  isolation assets, admin), 9 intégrations MariaDB réelle (testcontainers, conteneur partagé).
- Aucune route HTTP dans ce lot : le câblage `/client/*` arrive aux Lots 3-4.

## 1.1.0

**feat(portal) : socle base de données du portail client (Lot 1 mission « espace client »).**

- Nouvelle chaîne de migrations **`alembic/portal/`** (3e historique Alembic, indépendant
  du principal et du miroir) : révision `0001_portal_initial_schema` créant les 5 tables
  de la base DÉDIÉE `apsys_qr_portal` — `portal_organizations`, `portal_accounts`,
  `portal_sessions` (hash de token uniquement), `portal_asset_access` (droits explicites,
  refus par défaut), `portal_audit_logs` (sans FK, append-only). Aucun impact sur la base
  principale ni le miroir ; downgrade documenté (DROP, sauvegarde préalable obligatoire).
- Runner d'exploitation **`scripts/portal_migrate.py`** (current/history/upgrade/stamp/
  validate-schema — socle `_alembic_runner` réutilisé) + service Compose **`portal-migrate`**
  (profil tools, compte DDL dédié `apsys_portal_migrator` injecté via `.env.portal-migrate`).
- Configuration **`APSYS_PORTAL_DB_*`** + `Settings.portal_database_url` : variables
  absentes = portail désactivé (même convention que le miroir). Moteurs dédiés dans
  `app/domain/portal_db.py` (`portal_engine` applicatif, `build_portal_engine` scripts).
- **Validation read-only au boot public étendue** (`validate_portal_schema`) : si la base
  portail est configurée, l'app publique refuse de démarrer tant qu'elle n'est pas migrée
  à head (règle F6). Portail non configuré : démarrage strictement inchangé.
- **Provisioning moindre privilège** (`01_create_accounts.sql.example` §7 +
  `SQL_PRIVILEGES_MODEL.md`) : `apsys_portal_public` (droits par table : audit en INSERT
  pur, droits d'accès en lecture seule), `apsys_portal_admin` (DML intranet, aucun DDL),
  `apsys_portal_migrator` (DDL portail seul) ; compte backup étendu en lecture seule.
- Tests `tests/test_portal_migrations.py` : cycle réel refus → upgrade → validation →
  downgrade sur MariaDB (testcontainers, auto-skip sans Docker) + garde-fous sans Docker
  (head lisible, tables requises couvertes par le DDL, URL portail encodée).
- Aucune route portail dans ce lot : les routes `/client/*` arrivent aux Lots 3-4.

## 1.0.2

**chore(code mort) : retrait de fonctions/méthodes jamais appelées (Python).**

Nettoyage de code mort *isolé* (aucun appelant, aucun test associé), détecté via
`vulture` + vérification croisée sur tout le dépôt (app + templates Jinja + tests).
Aucun import devenu orphelin (ruff vert), suite de tests verte.

- `app/core/logging.py` : `set_request_id` ;
- `app/domain/public_mirror.py` : `read_public_bundle` (le chemin public officiel
  passe par `read_public_bundle_by_token`) ;
- `app/domain/repositories/app_setting_product_fields.py` : `set_product_field_labels` ;
- `app/domain/repositories/category.py` : `family_name_for_category`,
  `family_name_for_category_id` ;
- `app/domain/repositories/product_field.py` : `all_fields`, `_options_for_field` ;
- `app/domain/repositories/quality_rules.py` : `active_by_products`,
  `product_ready_for_stock` (la variante par identifiants `_ids` reste utilisée) ;
- `app/domain/repositories/settings.py` : `set_qr_url_template` (no-op) ;
- `app/domain/repositories/shortcuts.py` : `get_visible` ;
- `app/web/routes/shortcuts.py` : `resolve_shortcut_urls`.

> Non inclus (décision produit) : la cascade de libellés **par rôle / par
> utilisateur** (`app_setting_ui_text` + module `app/domain/ui_texts.py` +
> `tests/test_ui_texts.py`) et la catégorie *test-only* (`grid_issues`,
> `data_issues`, `resolve_for_client`, `specs_for_reference`, `by_code`) —
> fonctionnalités dormantes *testées*, conservées comme le socle intégrations.

## Mobile 1.1.2 (vc103)

**chore(code mort) : retrait de code mort (mobile).**

- `ApsysApi` : endpoint Retrofit `listBundles` (le mobile ne liste plus les bundles)
  et DTO `LogoutResponse` (jamais désérialisé) — `createBundle` et ses DTO avaient
  déjà été retirés en 1.1.1 ;
- `ApiClient` : helper `cookiesFor` (jamais appelé) + imports `HttpCookie` / `URI` ;
- `MainActivity` : fonctions privées orphelines `openManufacturingScreen`,
  `handleScanWorkflow`, `saveLogisticsClientIfNeeded`, `exportScansToSite`,
  `showBatchLocationDialog` (~160 lignes, reliquats de refactos).

## Mobile 1.1.1 (vc102)

**fix(mobile) : QC — plus d'étapes « par défaut » inventées + nettoyage (Lots 2 & 4-bis).**

- **QC aligné sur le serveur (v2.64.0)** : le mobile **ne fabrique plus** de contrôles
  « par défaut » (`Controle visuel/fonctionnel/etiquette`) quand aucune règle n'est
  configurée. Un sous-ensemble / une référence **sans règle** = **aucun contrôle requis**
  (le serveur fait passer le produit QC OK) ; l'écran l'indique (« validation directe »)
  au lieu de présenter des étapes qui n'existent pas côté serveur. Les info-bulles
  (`help_text`) et le PDF de procédure restent affichés quand le serveur les fournit.
- **Nettoyage code mort** : suppression de `createBundle` + `BundleCreateRequest` /
  `BundleCreateResponse` (méthode d'API jamais appelée depuis la v2.53.0, sans route
  serveur correspondante).

## Mobile 1.1.0 (vc101)

**feat(mobile) : affectation par référence dans le flux de lot + alignement web (Lot 1).**

Aligne l'affectation de lot (avant QC) sur la logique web :
- on **affecte par sous-ensemble** ; la **famille produit est dérivée** du sous-ensemble
  (affichée en lecture seule, plus saisie manuellement) ;
- une fois le sous-ensemble choisi, l'opérateur choisit une **référence** parmi celles du
  sous-ensemble (**code + désignation**), alimentée par le `reference_tree` du serveur ;
- la **référence est obligatoire** dès que le sous-ensemble en propose (garde-fou identique
  à l'éditeur produit) ;
- `SaveScanItem` transmet désormais `reference_id` → le produit affecté porte sa référence,
  ce qui **débloque la résolution des règles QC propres à la référence** (déjà prête côté
  serveur, `active_by_product_ids`).
- **SOLID/DRY** : cascade « sous-ensemble → références » factorisée dans un composant
  réutilisable `ReferenceSelector`, partagé par l'éditeur produit et l'écran de lot.

⚠️ Nécessite le complément back-end : `save_scan_item` doit lire/persister `reference_id`
par item (cf. `docs/ai/DEMANDE_INTEGRATION_ALIGNEMENT_save_scan_item.md`).

## 1.0.1

**fix(mobile↔back) : `save_scan_item` persiste `reference_id` (alignement mobile).**

Demande d'intégration back-end de la branche mobile `feat/alignement-mobile-python` (v1.1.0) : l'affectation de lot mobile (`POST /api/mobile/scan/save`) envoie désormais un `reference_id` par article, mais `ProductImportService.save_scan_item` l'**ignorait** au save → le produit restait sans référence → le contrôle qualité ne pouvait pas résoudre les **règles propres à la référence**. La clé `reference_id` est ajoutée aux deux dicts d'upsert (admin **et** opérateur) ; `_assignment_values` fait déjà le parsing/validation. **Rétrocompatible** (client sans `reference_id` → `None`, comportement inchangé), **aucune migration** (`Serial_Number.reference_id` existe déjà). C'est le complément back-end de la correction QC-par-référence (barrière QC, 2.73.1) : le save de lot **écrit** la référence, le save QC la **lit**. Test `test_save_scan_item_persists_reference_id_and_qc_rules_resolve` (MariaDB) : produit persisté avec `reference_id` → règle scopée référence résolue de bout en bout.

## 1.0.0 — Mise en production initiale

**Release de lancement.** Reset du versionnage à `1.0.0` (Python **et** application mobile, `versionName = 1.0.0`, `versionCode = 100`) à l'occasion de la première mise en production contrôlée sur le NAS. Le contenu fonctionnel est celui accumulé jusqu'à la 2.73.1 (les 9 features du référentiel, journal de bugs/observabilité, photos d'emballage mobile) plus les correctifs de recette prod.

- **Traçabilité — lisibilité du log de contrôle qualité (suite recette prod BUG-6)** : la ligne `controle_qualite` de l'historique ne montrait encore que des champs techniques bruts (`checks`, `controle_visuel/fonctionnel/etiquette`, `completed_steps`…). Ils sont désormais masqués ; seul **« Résultat contrôle »** s'affiche, en clair (`en attente` / `conforme` / `non conforme`).
- L'historique complet des versions `2.x` est conservé ci-dessous à titre de référence.

## 2.73.1

**fix(qualite) : correctifs remontés en recette de mise en production (NAS).**

- **[BLOQUANT] Barrière qualité contournée pour les règles par référence** : l'enregistrement d'un contrôle qualité (web ET mobile) résolvait les règles QC **sans la référence** (`active_for_product_ids` sans `reference_id`) alors que l'affichage la passe. Résultat : les règles scopées référence étaient ignorées au save → « aucun contrôle configuré = OK » → un produit **non contrôlé**, voire un **« Non conforme » bloquant**, passait « conforme » et filait en fiche de fin de fabrication. Corrigé côté web (`enregistrer_controles.py`) et mobile (`enregistrer_controles_mobile.py`) + garde : une ligne laissée entièrement « à contrôler » n'est plus traitée.
- **Assainissement de l'écran Contrôle qualité** : le save n'affecte/réinitialise **plus** le sous-ensemble par effet de bord (l'affectation se fait à l'affectation/scan). Suppression de l'ancienne ré-affectation `assign_category`+`reset_for_serial` qui pouvait effacer un contrôle (ex. simple renommage de sous-ensemble). Libellé du bouton corrigé (`quality.save` : « Enregistrer les controles »).
- **[BLOQUANT feature] PDF de procédure QC > 64 Ko** : la colonne `quality_control_rules.procedure_pdf` était un `BLOB` (64 Ko) → tout PDF réel échouait à l'upload (`1406 Data too long`). Passée en `LONGBLOB` (migration `0020_qc_procedure_pdf_longblob`), comme les photos d'emballage.
- **Génération de N° de série (gros lot) → page d'erreur du reverse proxy** : la liste complète des résultats était stockée dans le cookie de session signé ; au-delà de ~10 numéros, le cookie dépassait le tampon d'en-têtes de nginx (DSM). On ne mémorise plus que l'id de génération ; la liste est reconstruite depuis la base à l'affichage.
- **Tests** : `test_qc_save_reference_bug.py` (règle bloquante par référence : Non conforme => KO, non contrôlé => jamais OK ; MariaDB), `test_qc_procedure_pdf_longblob.py` (PDF > 64 Ko ; MariaDB), `test_large_generation_keeps_session_cookie_small` (cookie borné + résultats reconstruits).

## Mobile 0.9.64 (vc74)

**feat(mobile) : photos d'emballage à l'expédition — capture + upload (#9).**

Partie Kotlin de la feature #9 (le back-end est livré en 2.69.0 ; contrat dans
`docs/ai/missions/MISSION_9_PHOTOS_EMBALLAGE_MOBILE.md`).
- après la création d'un **bon de livraison** (`/api/mobile/ship`), l'app propose
  un écran **« Photos d'emballage »** : **Appareil photo** (capture) ou **Galerie**
  (sélection multiple via le sélecteur système, sans permission de stockage) ;
- chaque photo est **redimensionnée sur l'appareil** (≤ 1600 px, JPEG qualité 80,
  `PackagingPhotoScaling`/`PackagingPhotoResizer`) puis envoyée en **multipart** à
  `POST /api/mobile/delivery-note/{serial}/photo` ; le **compteur** renvoyé par le
  serveur s'affiche, les refus (`ok:false`) sont montrés à l'opérateur ;
- **lecture seule** côté mobile : la consultation/suppression des photos se fait
  côté intranet. Aucun changement des contrats QC/expédition existants ;
- filet de tests JVM pur (`PackagingPhotoScalingTest`).

## 2.73.0

**feat(bugs) : Lot 7 (dernier lot) de la campagne journal de bugs → observabilité — événements système, export JSON, liens GitHub (pas de migration).**

- **`record_system_event(category, message, *, severity="error", metadata=None)`** (`app/core/logging.py`) : journalise un incident technique de fond (pas d'exception HTTP, pas de requête) dans la **même table** `error_logs`, via le même pipeline groupé que `persist_error` (empreinte basée sur `category` seule : les tentatives successives du même incident se regroupent en un seul bug, compteur d'occurrences) ; même contrat best-effort (session dédiée, ne lève jamais) ;
- **catégories `archive`/`system`** ajoutées à `CATEGORY_CHOICES` (`mirror`/`backup`/`migration` déjà présentes depuis le Lot 1) ;
- **instrumentation additive** : échec réel de synchronisation miroir (`MirrorSyncService.run`, catégorie `mirror`, uniquement sur `SQLAlchemyError` — pas sur un simple défaut de configuration) ; validation de schéma en échec au démarrage (`app/main.py` lifespan, catégorie `migration`, tentative best-effort avant le refus de démarrage inchangé) ;
- **backup non instrumenté (dette assumée)** : le service `apsys-backup` est un conteneur bash/MariaDB séparé, sans accès applicatif Python — aucun hook in-process disponible sans élargir la surface de risque ;
- **export JSON développeur** : `generer_export_json(entry, occurrences)` (fonction pure, même esprit que le rapport Markdown du Lot 4) servi par `GET /admin/bugs/{id}/report.json`, bouton « Export JSON » ;
- **liens GitHub finalisés** : `linked_github_issue`/`linked_github_pr` affichés en lecture seule (lien cliquable si URL complète) au-dessus du formulaire d'édition ; le bouton « créer une issue » (nécessiterait un token API GitHub) reste hors périmètre, comme prévu dès la spéc initiale ;
- **tests** : `tests/test_system_events.py` (12 cas) — regroupement par catégorie, contrat best-effort, échec de synchronisation miroir simulé ⇒ événement visible (et un simple défaut de configuration ⇒ aucun bruit), export JSON sans secret, droits d'accès sur la nouvelle route.

## 2.72.0

**feat(bugs) : Lot 6 de la campagne journal de bugs → observabilité — signalements utilisateurs (migration 0019).**

- **migration `0019_user_bug_reports`** : nouvelle table `user_bug_reports` (user_id, username, page, request_id, what_was_doing/expected/obtained, status, linked_error_log_id), ajoutée à `REQUIRED_MAIN_TABLES` (25 tables) ;
- **bouton « Signaler un bug »** dans le chrome interne, ouvert à **tout utilisateur connecté** (pas seulement superadmin) : formulaire simple (`/report-bug`) capturant automatiquement la page courante et le `request_id` en cours ;
- **texte libre rédigé avant écriture** (`app/application/journaux/user_bug_reports.py::signaler_bug`) via la redaction centralisée — un utilisateur peut coller un mot de passe par erreur ;
- **page `/admin/user-bug-reports`** (superadmin uniquement) : filtre par statut, détail, marquer traité/rouvrir, **liaison manuelle vers une entrée `error_logs`** (validée : refuse une cible inexistante sans écriture, `LinkedBugNotFoundError`), purge totale ;
- **`request_id` exposé aux templates** (`current_request_id` dans `app/core/templating.py::render()`) pour préremplir le formulaire ;
- écritures via `app/application/journaux/user_bug_reports.py` (zéro commit en présentation, garde-fou vague3 vérifié vert) ;
- **tests** : `tests/test_user_bug_reports.py` (18 cas) — création, redaction, liaison (cible valide/invalide/déliaison), statut, purge, droits (tout rôle connecté peut signaler ; consultation superadmin seule).

## 2.71.0

**feat(bugs) : Lot 5 de la campagne journal de bugs → observabilité — événements de sécurité (migration 0018).**

- **migration `0018_security_events`** : nouvelle table `security_events`, distincte des bugs applicatifs (event_type, severity, source, method, path, username, user_id, client_ip, user_agent, message, metadata_json_redacted, resolved, created_at). Ajoutée à `REQUIRED_MAIN_TABLES` (24 tables) ;
- **`record_security_event()`** (`app/core/logging.py`) : même contrat best-effort que `persist_error` — session dédiée, ne lève jamais, message/métadonnées passés par la redaction centralisée ;
- **instrumentation additive stricte** (aucun changement de comportement des chemins concernés, confirmé par la suite existante) : CSRF invalide (`verify_csrf`/`verify_api_csrf`), rôle insuffisant sur route protégée web/API (`require_web_user`/`require_api_user`), rate-limit login web/API, rate-limit + honeypot + désactivation SAV public (intranet uniquement, isolation F3 préservée), IP hors réseau autorisé (`PrivateNetworkMiddleware`) ;
- **page `/admin/security-events`** (superadmin uniquement) : filtres type/gravité/statut, détail rédigé, marquer traité/rouvrir, purge totale — cas d'usage dédiés (`app/application/journaux/security_events.py`, zéro commit en présentation) ;
- **rétention** : `APSYS_SECURITY_EVENT_RETENTION_DAYS` (180 j par défaut) ;
- **tests** : `tests/test_security_events.py` (19 cas) — chaque type d'événement enregistré, redaction message/métadonnées, non-régression explicite (CSRF/rôle/rate-limit/réseau continuent de refuser à l'identique, y compris si la persistance de l'événement échoue), droits d'accès. Non-régression confirmée sur les suites existantes `test_login_ratelimit.py`/`test_login_rate_guard.py`/`test_security_permissions.py`/`test_security.py` (48 passed) ;
- **portée assumée** : l'accès anonyme simplement redirigé (page protégée sans rôle requis particulier) et le « hôte non autorisé » (middleware Starlette `TrustedHostMiddleware` tiers, non wrappé pour éviter tout risque de régression sur un chemin de sécurité) ne sont pas instrumentés — dette documentée.

## 2.70.0

**feat(bugs) : Lot 4 de la campagne journal de bugs → observabilité — interface admin complète, workflow de résolution, export Markdown, purge sélective (pas de migration).**

- **workflow de résolution complet** : `status` couvre `open → in_progress → resolved / ignored / duplicate` (retour à `open` possible). Nouveaux cas d'usage (`marquer_en_cours`, `ignorer_bug`, `marquer_doublon`, `mettre_a_jour_liens`) + `resoudre_bug` étendu (commentaire + version corrigée). `marquer_doublon` refuse un auto-doublon ou une cible inexistante (`DuplicateTargetError`, sans écriture) ; rouvrir un bug efface son historique ignoré/doublon ;
- **liens GitHub / version corrigée** (`linked_github_issue/pr/commit_sha`, `fixed_in_version`) éditables indépendamment du statut ;
- **liste `/admin/bugs`** : compteurs globaux (total / ouverts / critiques / nouveaux 24 h, `ErrorLogRepository.dashboard_counters()`), filtres combinables (source/catégorie/gravité/statut/version/recherche), tri (plus récent / dernière occurrence / nb occurrences) ;
- **détail du bug** : panneau « Résumé », statut complet (5 valeurs) dans les badges, panneaux « Liens GitHub » et « Actions » (en cours / résoudre avec commentaire / ignorer avec raison / doublon / rouvrir / purger les occurrences) ;
- **export « rapport développeur »** : `generer_rapport_developpeur()` (fonction pure, spéc §9.3) servi en Markdown brut par `GET /admin/bugs/{id}/report.md` ; bouton « Copier rapport développeur » (`bug-report-copy.js`, copie presse-papiers côté client, aucune écriture serveur) ;
- **purge sélective** : résolus depuis plus de N jours, tous les ignorés, occurrences d'un bug précis (le groupe est conservé) ;
- **badge dashboard admin** (superadmin uniquement) : tuile « Bugs ouverts » dans la vue rapide, avec compte des critiques ;
- **tests** : `tests/test_error_log_workflow.py` (33 cas) — transitions de statut avec auteur/date, filtres combinés, tri, compteurs, export sans secret, purges sélectives, droits sur chaque nouvelle route ;
- **fix environnement** : `tzdata` ajouté aux dépendances (`zoneinfo` sur Windows n'a pas de base IANA système — corrige l'affichage des dates en local, notamment pour les tests) ;
- **migrations renumérotées** : la PR #32 (plaque signalétique CE, hors périmètre de cette mission) a mergé sur `main` pendant l'exécution avec sa propre migration `0014_reference_nameplate_specs` — les migrations des Lots 1/2 de cette campagne sont renumérotées `0016_error_logs_observability` et `0017_error_log_occurrences` (seconde collision de la mission, cf. `docs/ai/PROJECT_MEMORY.md`).

## 2.69.0

**feat(bugs) : Lot 3 de la campagne journal de bugs → observabilité — contexte enrichi + redaction renforcée (pas de migration).**

- **contexte capturé à chaque exception** (colonnes déjà posées au Lot 1) : `environment`, `app_version` (depuis `app/__init__.py`), `commit_sha` (via `APSYS_COMMIT_SHA`), `route_name`, `user_id`, `user_agent`, `referer`, `query_string_redacted`, `request_body_redacted` ;
- **redaction renforcée du corps de requête** (`redact_request_body`) : ne lit **jamais** le flux (seulement ce que Starlette a mis en cache — `_form` / `_body` — pour ne casser aucun handler en aval). Formulaire urlencoded/multipart → dict rédigé par clés, **fichiers uploadés jamais lus** (`***fichier***`) ; JSON → `redact()` récursif ; texte → `_redact_str` ; binaire → `***binaire***`. Résultat borné à **8 Ko** ; query string rédigée bornée à 4 Ko. **Cookies jamais capturés** ;
- **`user_role` / `username`** résolus en best-effort depuis `user_id` dans la session neuve de `persist_error` (la session de la requête est HS après l'exception ; la session ne stocke que `user_id`) ;
- **détail du bug** : le panneau « Contexte » affiche route / rôle / environnement / version / commit / user-agent / referer ; nouveau panneau « Requête » (query string + corps, déjà rédigés) ;
- **tests** : `tests/test_error_log_context.py` — redaction query string + corps (urlencoded, upload, JSON imbriqué, binaire, > 8 Ko tronqué, rien en cache, cookie jamais capturé), enrichissement + valeurs par défaut, résolution `user_id`→`username`/`user_role`, bout-en-bout `persist_error` ;
- **config** : nouveau réglage `APSYS_COMMIT_SHA` (`commit_sha`, vide par défaut).

## 2.68.0

**feat(bugs) : Lot 2 de la campagne journal de bugs → observabilité — regroupement par empreinte + occurrences détaillées.**

- **migration `0017_error_log_occurrences`** : nouvelle table `error_log_occurrences` (une ligne par apparition réelle, rattachée au bug groupé par FK CASCADE) + index sur `error_logs.fingerprint`. Additive, `error_log_occurrences` ajoutée à `REQUIRED_MAIN_TABLES` (validation de schéma au boot) ;
- **regroupement par empreinte** : `compute_fingerprint()` = SHA-256 de `source | méthode | chemin_normalisé | exc_type | cadre_applicatif`. Le chemin préfère le gabarit de route FastAPI (`/product/{id}`), sinon `normalize_path()` neutralise les segments variables (numériques, UUID, jetons hex). Le cadre applicatif = frame de trace la plus profonde du paquet `app` ;
- **`persist_error` refondu** (contrat best-effort inchangé vu de l'extérieur) : `record_occurrence()` cherche le bug groupé **actif** de l'empreinte (`SELECT … FOR UPDATE`, sérialise les incréments concurrents sur MariaDB), incrémente `occurrence_count` + `last_seen_at`, et crée une occurrence — sinon crée un nouveau groupe. Un bug **résolu qui réapparaît crée un nouveau groupe ouvert** (détection de régression) ;
- **rétention par ancienneté** : `APSYS_ERROR_LOG_RETENTION_DAYS` (90 j, bugs groupés) et `APSYS_ERROR_OCCURRENCE_RETENTION_DAYS` (30 j, occurrences détaillées), appliquées à chaque persistance en plus du plafond de lignes ;
- **UI** : badge « ×N » (répété N fois) dans la liste ; panneau « Regroupement » (total, première/dernière apparition, empreinte) + « Occurrences récentes » (20 dernières) dans le détail du bug ;
- **tests** : `tests/test_error_log_grouping.py` — normalisation/empreinte, regroupement, réapparition après résolution, purge/rétention, `persist_error` best-effort + bout-en-bout, et **incréments concurrents sérialisés sur MariaDB** (testcontainers).

## 2.67.0

**feat(bugs) : Lot 1 de la campagne journal de bugs → observabilité — gravité/catégorie/statut, fix du compteur, workflow de résolution tracé.**

- **migration `0016_error_logs_observability`** : étend `error_logs` avec le socle complet de la campagne (§5.1) — `severity`, `category`, `status`, et les colonnes préparant les Lots 2 à 4 (regroupement, contexte enrichi, workflow). Additive uniquement, `resolved` conservé et synchronisé avec `status`. Backfill des lignes historiques (`status` déduit de `resolved`, `first_seen_at`/`last_seen_at` = `created_at`) ;
- **fix compteur "non résolues"** : `/admin/bugs` affichait un chiffre faux dès la page 2 ou avec un filtre (calcul côté template sur la page affichée). Le compteur est désormais calculé en base sur tout le périmètre filtré (`ErrorLogRepository.count(only_unresolved=True, …)`) ;
- **classement par défaut** : toute exception non gérée est classée `severity="error"` / `category="unknown"` / `status="open"` (`build_error_record`), affiché en badges sur la liste et le détail ;
- **workflow de résolution tracé** : résoudre une entrée mémorise qui (`resolved_by_user_id`/`username`) et quand (`resolved_at`) ; rouvrir efface ces informations. Affiché dans le détail du bug ;
- **tests** : premiers tests du module (`tests/test_error_log_journal.py`, 19 cas) — droits d'accès (superadmin seul), repository (création, compteurs, filtres, workflow, compatibilité des lignes historiques), caractérisation de la redaction existante ;
- **doc** : `docs/observabilite/journal_bugs.md` créée, mise à jour à chaque lot.

## 2.69.0

**feat(logistique) : photos d'emballage des bons de livraison — back-end (#9).**

Back-end de la feature #9 (l'app mobile Kotlin = autre session ; contrat dans
`docs/ai/missions/MISSION_9_PHOTOS_EMBALLAGE_MOBILE.md`).
- **migration 0015** : table `delivery_note_photos` (contenu image en LONGBLOB,
  rattaché au bon de livraison, CASCADE) — traçabilité INTERNE, jamais publié ;
- **API mobile** : `POST /api/mobile/delivery-note/{serial}/photo` (multipart,
  JPEG/PNG/WEBP/HEIC ≤ 8 Mo, CSRF, rôles SCAN) + `GET …/photos` (liste) ;
- **web** : service du binaire `GET /logistique/delivery-note/photo/{id}` +
  galerie / upload multiple / suppression sur la fiche du bon de livraison ;
- validation (type/taille, max 30/BL), journal d'audit, tests dédiés.

## 2.68.0

**feat(fiche publique) : plaque signalétique 100 % personnalisable (gabarit sections/lignes) (#6).**

Plus rien de codé en dur : la plaque publique est un **gabarit global éditable**
depuis Réglages > Fiche publique.
- **sections** (titre libre) → **lignes** ; chaque ligne a un type de valeur :
  **Texte fixe** · **Champ produit** (menu : N° série, Statut, Référence,
  Désignation, Date fab, Client…) · **Specs de la référence** (déployées depuis la
  carte Référence) ;
- ajout/suppression de sections et de lignes **côté client** (aucun rechargement,
  `nameplate-editor.js`) ; sérialisé en JSON à la soumission ;
- la synchro miroir **résout le gabarit par produit** (`resolve_sections`) et publie
  les sections concrètes (méta `_nameplate`) ; le template public boucle dessus ;
- stockage `app_settings` `nameplate_template`, rétro-compatible (ancien format
  identité converti à la lecture) ;
- vérifié end-to-end sur le vrai miroir (text/field/specs résolus par produit).

## 2.67.4

**feat(fiche publique) : bloc « Identité » de la plaque entièrement personnalisable (#6).**

- dans **Réglages > Fiche publique**, la section « Identité » de la plaque n'est
  plus 4 champs fixes (Fabricant/Adresse/Tél/Contact) mais des **lignes LIBRES**
  (libellé + valeur) : **ajouter / renommer / supprimer** n'importe quel champ
  (ex. ajouter SIRET, retirer Téléphone…), même éditeur que les specs ;
- stockage `app_settings` = `{enabled, made_in_france, fields:[{label,value}]}`
  (rétro-compatible avec l'ancien format à champs fixes, converti à la lecture) ;
- synchro miroir + template public rendent désormais `nameplate.fields` (boucle) ;
- 4 lignes de départ proposées (Fabricant/Adresse/Tél/Contact) si rien d'enregistré.

## 2.67.3

**feat(fiche publique) : refonte du template public + rendu de la plaque CE (#6) — lot 4.**

- **refonte complète de la fiche publique** (vue `mirror_public`) d'après le design
  Claude Design « Fiche publique » (navy & or) : hero à dégradé + bord crème
  incurvé, cartes d'infos à pastilles, sections Ressources / SAV / footer ;
- **plaque signalétique CE** rendue depuis `product.nameplate` : sections
  **Identité** (fabricant global) · **Identification** (n° série, produit, réf,
  désignation) · **Conformité** (statut + specs par référence) + bandeau
  **CE / DEEE / drapeau France** (affiché seulement si la plaque est activée) ;
- **100 % styles inline + SVG** (respect CSP : `style-src 'unsafe-inline'`,
  `script-src 'self'`, `font-src 'self'` → police système, pas de webfont) ;
  responsive via `clamp()` + grilles `auto-fit` (aucune media-query) ;
- lignes de plaque affichées seulement si valeur présente (dégradation propre).

## 2.67.2

**feat(fiche publique) : plaque signalétique CE (#6) — synchro miroir (lot 3).**

- la synchro miroir publie le **bloc plaque** dans le payload public de chaque
  produit, comme entrée **méta `_nameplate`** (même mécanisme que `_sav_*`) —
  **aucune migration miroir** : identité fabricant globale + specs « Conformité »
  de la référence du produit, uniquement si la plaque est **activée** ;
- lecture publique : `_map_public_product_row` décode `_nameplate` en dict
  structuré `nameplate` (exclu de l'affichage des champs) pour le template ;
- **données publiques par nature** (plaque CE légalement visible) : aucune donnée
  interne/client exposée ;
- vérifié bout-en-bout sur le vrai miroir (405 fiches, bloc présent et exclu de
  l'affichage) + tests unitaires ; 22 tests de synchro non régressés.

## 2.67.0

**feat(fiche publique) : fondation de la plaque signalétique CE (#6) — data layer.**

Première étape de la refonte de la fiche publique + plaque signalétique (design
Claude Design « Fiche publique », direction navy & or) :
- modèle + **migration 0014** : table `reference_nameplate_specs` (lignes
  « Conformité » PAR RÉFÉRENCE : libellé + valeur + ordre) ;
- `NameplateRepository` : identité fabricant **globale** (app_settings :
  Fabricant/Adresse/Tél/Contact/Made-in-France/activation) + CRUD des specs par référence.

Étapes suivantes (à venir) : réglages (saisie identité + specs), synchro miroir
du bloc plaque, refonte du template public.

## 2.67.1

**feat(fiche publique) : plaque signalétique CE (#6) — écrans de réglage (lot 2).**

- **Réglages > Fiche publique** : nouvelle section « Plaque signalétique — identité
  fabricant » (portée globale) — Fabricant, Adresse, Téléphone, Contact, activation
  de la plaque, « Conçu & fabriqué en France » ;
- **Personnalisation fiche interne** (carte Référence) : nouvelle section « Plaque
  signalétique — Conformité », lignes libellé/valeur **par référence** (ex.
  Alimentation, Puissance, Classe élec., Indice IP), ajout/retrait **côté client**
  (aucun rechargement, même principe que l'éditeur de valeurs Réf/Désignation) ;
  « Enregistrer les specs plaque » remplace toutes les lignes en un POST.
- Tests dédiés (identité + specs par référence, remplacement total) ; ruff clean ;
  50 tests de non-régression verts (attributs/réf/réglages).

Étape suivante : synchro miroir du bloc plaque + refonte du template public.

## 2.66.1

**refactor(architecture) : zéro transaction en présentation — campagne « vague 3 » (lots 0-6).**

Refactor **iso-fonctionnel** : tous les `commit()` / `rollback()` de
`app/web/routes/` et `app/api/routes/` (21 commit + 4 rollback au départ) sont
déplacés vers des cas d'usage `app/application/` ; la décision transactionnelle
sort aussi du domaine (`product_save.py`). Aucun changement de comportement.

- **verrou CI** (`tests/test_architecture_garde_fous.py`) : sentinelle allowlist
  « zéro transaction en présentation » (allowlist désormais **vide, ∅**) +
  anti-shadowing (PR #28) ; toute réapparition d'un `commit()`/`rollback()` en
  route casse la CI ;
- **API produits / utilisateurs** : `api/routes/product.py`, `users.py` →
  `app/application/product/` & `utilisateurs/` ;
- **API mobile fin de fab / logistique** (contrat APK figé) : `mobile/manufacturing.py`,
  `mobile/logistique.py` → `app/application/manufacturing/fin_fabrication_mobile.py`,
  `app/application/logistique/champs_logistique_mobile.py` (+ réutilisation de
  `finaliser_bon_livraison`) ; succès partiels, erreurs HTTP-200 et rollbacks
  conditionnels reproduits à l'identique ;
- **API numéros de série** : `api/routes/serial.py` → `app/application/serials/`
  (génération mobile, administration corbeille, trace d'export) ;
- **Web+API contrôle qualité / réglages / admin** : `web/routes/quality.py`,
  `api/routes/quality.py`, `settings.py` (Fiche Client), `admin.py` → nouveaux
  paquets `app/application/qualite/`, `settings/clients.py`,
  `raccourcis.enregistrer_vue_rapide` ; `_selected_category` (crée un sous-ensemble
  → écriture BD) migre en `app/application/catalogue/` ;
- **domaine propre** : `ProductSaveService.persist` ne commit plus (flush final
  conservé) ; nouveau cas d'usage `app/application/product/enregistrer_produit`
  porte le commit ; docstring `repositories/reference.py` corrigée ;
- **preuves** : contrat de routes inchangé (134 décorateurs `@router` identiques
  à la base) ; suite complète verte (testcontainers MariaDB) ; ruff 0. Exceptions
  d'infrastructure documentées et conservées : `core/uow.py` (le pattern),
  `main.py` (job démarrage/synchro), `core/logging.py` (purge journaux),
  `domain/public_mirror.py` (moteur de synchro miroir).

## 2.66.0

**feat(facturation) : vue Facturation — regroupement par n° de commande / OF + statut « Facturé » en masse (#4).**

- nouveau **statut « Facturé » indépendant** du parcours physique (colonnes produit
  `facture` + `date_facturation`) : un produit peut être « Expédié » ET « Facturé »,
  sans que l'un écrase l'autre ;
- le **n° de commande** (`order_number`) est désormais **recopié sur le produit à
  l'expédition** (`ProductRepository.ship`, les 2 chemins : expédition simple +
  bon de livraison) — il n'était jusqu'ici porté que par le bon de livraison ;
- nouvelle **vue « Facturation »** (menu dédié, admin) : filtre par **n° de
  commande** et par **ordre de fabrication**, case **« tout sélectionner »** +
  bouton **« Marquer facturé »** / « Annuler » (réutilise le pattern fin de fab) ;
- **fiche produit** (interne + formulaire) : badge « Facturé » dans le bandeau +
  ligne N° de commande / Facturation ; le n° de série de la vue Facturation mène
  à la fiche ;
- **page Produits** : 2 nouvelles **colonnes optionnelles** (masquées par défaut,
  activables dans le personnalisateur) — **N° de commande** et **Facturé** ;
- **migration 0013** : ajoute `order_number`, `facture` (DEFAULT 0),
  `date_facturation` sur `Serial_Number` (non bloquant).

## 2.65.0

**feat(qualite) : ajout « en direct » des contrôles / étapes QC (façon Réf/Désignation) + alignement du bloc d'ajout d'étape.**

- **ajout côté client sans rechargement** : « Ajouter un contrôle » et « Ajouter
  une étape QC » insèrent la ligne immédiatement à l'écran (comme l'éditeur de
  valeurs Réf/Désignation) ; c'est le seul bouton **« Enregistrer le plan »** qui
  persiste tout en un POST (champs `nc_*`). **Aucun fragment serveur** → plus de
  superposition « page dans la page » (remplace l'approche live abandonnée) ;
- **repli sans JS conservé** : les boutons restent des `submit`, le serveur
  traite `add_ctrl_*` / `add_step_*` comme avant ;
- **fix alignement** : le bloc « Ajouter une étape QC » (Ordre ét. / Nom étape /
  Premier contrôle) était décalé car `.isp-optinput` (min-width 150px) débordait
  la colonne de 90px — grille `qc-addgrid` dédiée qui neutralise ce min-width ;
- **brique « Ajouter une information » globale** : le bloc « Informations
  standard — Portée globale » (Personnalisation fiche interne) peut désormais
  ajouter un champ **global** (même brique visuelle que par sous-ensemble /
  référence, `new_field_category_id` absent = portée globale, backend inchangé) ;
- **champs de saisie en fond BLANC** (`--isp-input` #fff + fallback sur la page
  Règles QC hors `[data-isp]`) : fin du « crème sur crème » peu lisible ;
  harmonisé QC / standard / sous-ensemble / référence (pied de carte réf gardé crème).

## 2.64.2

**fix(api-mobile) : le menu déroulant « client » atteint enfin l'APK — suppression du module mort `mobile.py` (BLOQUANT prod).**

- Le paquet `app/api/routes/mobile/` (refactor M3) shadowait le module homonyme
  `app/api/routes/mobile.py` : Python charge toujours le paquet, le module était
  du code mort jamais importé. La feature v2.63.0 (champ « client » en menu
  déroulant strict alimenté par la Fiche Client) y avait été codée par erreur →
  absente de l'API réelle, menu clients vide côté APK.
- Portage fidèle dans le paquet vivant : `_logistique_system_fields(...,
  client_names=None)` (`payload_fields.py`, défaut None = comportement inchangé
  pour les deux appels internes) ; `GET /api/mobile/logistique/context` passe
  désormais `ClientRepository(db).names()` (`logistique.py`). Le web n'était pas
  affecté (couche application séparée).
- Suppression de `app/api/routes/mobile.py` (la suppression prévue par M3,
  jamais committée) ; les ré-exports du paquet (`_logistique_custom_fields_for_product`,
  `_specific_fields_by_serial`) et le contrat de routes sont inchangés.
- Tests : non-régression sur les options du champ « client » du contexte
  logistique mobile (noms des clients actifs, triés) + garde-fou
  `test_module_shadowing_guard.py` qui échoue si un module `X.py` coexiste avec
  un paquet `X/` sous `app/`.

## 2.64.1

**refactor(web) : couche application pour les numéros de série — routes sans transactions (§10, vague 2).**

Suite du pattern `app/application/` (M2), à comportement STRICTEMENT identique :
- `app/application/serials/` : génération de numéros (validation, plage, anti-doublon,
  insertion, journal, commit/rollback) + traçage des exports (XLS / étiquettes PDF) ;
- `app/web/routes/serial.py` : plus aucun `db.commit()`/`db.rollback()` brut (la
  génération et le log d'export vivent dans les use-cases ; `serials_action` utilisait
  déjà le context manager `transaction`).

## 2.64.0

**feat(qualite) : Règles QC harmonisées (design réf/désignation) + sous-ensemble sans QC possible.**

- **refonte visuelle** de l'écran Règles QC alignée sur réf/désignation (classes
  `isp-`) : blocs d'ajout en cartes inline, contrôles en **cartes** avec
  « Configurer » dépliable, puces de portée (Produit / sous-ensemble / référence) ;
- le « Bloquant » devient un **interrupteur** (toggle CSS pur, sans JS) ;
- **un sous-ensemble peut rester vide** : plus de recréation automatique ni
  d'injection de contrôles « par défaut » (`default_if_missing=False` partout) ;
- **aucun contrôle QC = QC OK** : le produit passe l'étape sans blocage (web +
  mobile) — `product_ready_for_stock*` et `build_plan` traitent l'absence de règle
  comme conforme ;
- **fix** : la suppression d'un contrôle passe par un formulaire dédié (`form=`)
  → plus de « contrôle introuvable » (collision avec les `rule_id[]` du formulaire) ;
- aucune migration. Tests : `test_quality_plan`, `test_quality_rule_reference_scope`,
  `test_qc_reference_rules_ui` mis à jour (comportement « sans défaut »).

## 2.63.0

**feat(clients) : « Distributeurs SAV » devient « Fiche Client » — registre unique des clients.**

- la page/nav « Distributeurs SAV » devient **Fiche Client** (`/settings/clients`) ;
- **modèle unique `Client`** (nom unique, **adresse**, email SAV facultatif,
  téléphone, site, actif) ; chaque client porte son propre contact SAV. La table
  de correspondance « client → distributeur » est supprimée — **migration `0012`**
  (renomme `distributeurs`→`clients`, ajoute `adresse`, email SAV nullable, nom
  unique, drop `client_distributeurs`) ;
- le **champ « client »** des fiches produit (logistique web + contexte API
  mobile) devient un **menu déroulant strict** alimenté par ce registre ;
- **SAV public** : le bouton route vers l'email de la fiche client correspondante
  (résolu par nom à la synchro miroir), sans jamais exposer le nom du client ;
- écran « Fiche Client » en **amélioration progressive « sans refresh »**
  (nouveau module `live-forms.js` : ajout/édition/suppression sans recharger,
  repli POST classique sans JS, CSP-safe) ;
- registre repart de zéro (les anciens noms restent sur les produits mais ne sont
  dans le menu qu'une fois créés en Fiche Client) ;
- tests : `test_clients.py`, `test_clients_routes.py` (dont fragment live).

⚠️ Déploiement : appliquer `0012` avant le boot, puis resynchro miroir (SAV).

## 2.62.8

**refactor(web) : couche application pour identité / journaux / raccourcis — routes sans transactions (§10, vague 2).**

Suite du pattern `app/application/` (M2), à comportement STRICTEMENT identique
(aucune migration, aucun changement d'URL/message/redirection/permission) :
- `app/application/utilisateurs/` : comptes (création/màj, réinitialisation, suppression
  avec garde-fou d'intégrité) + changement de mot de passe personnel ;
- `app/application/journaux/` : résolution / purge du journal de bugs ;
- `app/application/raccourcis/` : enregistrement / réinitialisation des raccourcis.

Routes `users.py`, `auth.py`, `logs.py`, `shortcuts.py` ramenées à de la présentation
pure : **0 `db.commit()`/`db.rollback()`** (8 migrés).

## 2.62.7

**refactor(web) : couche application pour les produits — routes sans transactions (§10, vague 2).**

Suite du pattern `app/application/` (M2) appliqué aux routes `product.py`, à
comportement STRICTEMENT identique (aucune migration, aucun changement
d'URL/message/redirection/permission) :
- nouveau paquet `app/application/product/` (use-cases portant `commit`/`rollback`) :
  `tableau.py` (colonnes du tableau : réinitialisation + enregistrement) et
  `produits.py` (mise en corbeille, import CSV, résolution d'alerte article) ;
- `app/web/routes/product.py` ne fait plus que présentation : **0 `db.commit()`/`db.rollback()`** (7 migrés).

## 2.62.6

**refactor(web) : couche application pour les réglages — routes sans transactions (§10, vague 2).**

Suite du pattern `app/application/` (M2) appliqué aux routes `settings.py`, à
comportement STRICTEMENT identique (aucune migration, aucun changement
d'URL/message/redirection/permission) :
- nouveau paquet `app/application/settings/` (use-cases portant `commit`/`rollback`) :
  `interface.py` (message d'accueil, textes d'interface), `fiche_publique.py`
  (sync miroir, URL publique, assets fiche publique), `regles_qc.py` (règles QC :
  défauts, enregistrement, suppression, procédure PDF) et `distributeurs.py`
  (CRUD distributeurs SAV + correspondance client) ;
- `app/web/routes/settings.py` ne fait plus que présentation (parsing, lecture des
  fichiers uploadés, validation → redirect, message) : **0 `db.commit()`/`db.rollback()`**
  (17 migrés).

## Mobile 0.9.63 (vc73)

**feat(mobile) : aide + procédure PDF par contrôle qualité (lecture seule, backend v2.61.0).**

À côté de chaque point de contrôle qualité, l'APK affiche désormais, quand le serveur les fournit :
- le **texte d'aide** (`help_text`) sous le libellé du contrôle ;
- un bouton **« Procedure »** (si `has_procedure_pdf`) qui télécharge la procédure via
  `GET /api/mobile/quality/procedure/{rule_id}.pdf` et l'ouvre dans un viewer PDF natif.

Détails :
- 3 champs ajoutés à `QualityRuleDto` (`help_text`, `has_procedure_pdf`, `procedure_pdf_filename`),
  valeurs par défaut → rétrocompatible avec les réponses `/api/mobile/quality` sans ces champs ;
- nouvel appel Retrofit `qualityProcedurePdf(ruleId)` (`@Streaming`, binaire) ;
- PDF écrit dans `getExternalFilesDir("procedures")/pdf` et partagé via `FileProvider`
  (nouvelle entrée `external-files-path` `procedures/`), ouverture en `ACTION_VIEW` ;
- l'APK reste **lecture seule** : l'aide et le PDF se gèrent côté intranet
  (`/settings/quality-controls`). Aucun changement de contrat sur `scan/check` ni `quality/save`.

## 2.62.5

**refactor(web) : couche application pour le référentiel/catalogue — routes sans transactions (§10, vague 2).**

Poursuite du pattern `app/application/` (posé par la mission M2) sur les routes du
catalogue, à comportement STRICTEMENT identique (aucune migration, aucun changement
d'URL/message/redirection/permission) :
- nouveau paquet `app/application/catalogue/` (use-cases portant `commit`/`rollback`) :
  `categories.py` (sous-ensembles + familles), `references.py` (références : ajout /
  suppression / archivage) et `attributs.py` (classes d'attributs + champs système
  « Informations standard ») ;
- `app/web/routes/referentiel.py` ne fait plus que présentation (parsing, message,
  redirection) : **0 `db.commit()`/`db.rollback()`** (13 migrés).

## Mobile 0.9.62 (vc72)

**refactor(mobile) : éclatement du god object `MainActivity.kt` (mission M1), strictement iso-fonctionnel.**

Aucun changement de comportement, d'écran, de texte, de flux ni de contrat `/api/mobile/*` ;
aucune dépendance ajoutée. `MainActivity.kt` passe de **4 049 à 2 947 lignes (-27 %)** par extraction
de responsabilités dans des collaborateurs cohésifs et documentés (KDoc FR) :
- **écrans** → renderers `ui/` : accueil, sélecteur de scan, fin de fabrication, contrôle qualité,
  logistique, fiche produit (cascade Référence M20), numéros de série (génération/corbeille),
  affichage (produits/historique/utilisateurs/mot de passe), affectation de lot ;
- **primitives d'UI programmatique** → `ui/NativeScreenBuilder` (cartes, textes, champs, listes,
  boutons, bandeau de statistiques) ; `MainActivity` conserve des délégués d'une ligne ;
- **caméra CameraX + lecture QR ML Kit** → `camera/CameraController` (aperçu, analyse, zoom persisté,
  cycle de vie) ;
- suppression de code mort (`addActionCard`) et d'imports inutilisés.

`MainActivity` garde son rôle de coordination (cycle de vie, liaison des vues, navigation, machine à
états scan/lot) — état mutable partagé volontairement gardé ensemble (SKILL §14). Build APK vert,
comportement inchangé.

## 2.62.4

**refactor(domain) : découpage des repositories `quality` et `product_query`, imports rétrocompatibles.**

Éclatement de deux god files du domaine (SKILL §14), à comportement SQL
STRICTEMENT identique (déplacement pur, aucune migration, aucune dépendance,
**aucun import consommateur modifié** grâce aux façades) :
- `app/domain/repositories/quality.py` (955 L) → façade de ré-export +
  `quality_controls.py` (contrôles + historique + sérialisation),
  `quality_rule_scopes.py` (mixin de résolution de portée des règles) et
  `quality_rules.py` (règles QC : lecture / CRUD / procédure PDF / plan) ;
- `app/domain/repositories/product_query.py` (878 L) → façade recomposant
  `ProductQueryMixin` + `product_query_base.py` (primitives SQL partagées),
  `product_query_search.py` (lectures générales) et
  `product_query_quality_lists.py` (listes filtrées par état qualité/fabrication).

Tous les modules font ≤ ~460 lignes (hors façades). Les classmethods publiques de
`QualityControlRuleRepository` (clés de portée, plan qualité…) restent accessibles
à l'identique via composition de mixins. Comportement de l'application inchangé.

## 2.62.3

**refactor(web) : couche application pour la logistique et la fin de fabrication — routes sans transactions (§10).**

Éclatement de « god files » à comportement STRICTEMENT identique (aucun changement
d'URL, de message, de redirection, de permission, de schéma ; aucune migration) :
- nouveau paquet `app/application/` (couche des cas d'usage) : chaque cas d'usage
  porte sa transaction (`commit`/`rollback`), les routes ne font plus que
  présentation (parsing, CSRF, permissions, appel du use-case, redirection) ;
- `app/application/logistique/` : expédition, bon de livraison (création/suppression),
  bundles (suppression/étiquette), champs logistique (application + validation +
  enregistrement) → `app/web/routes/logistique.py` passe de 758 à ~516 lignes,
  **0 `db.commit()`/`db.rollback()`** ;
- `app/application/manufacturing/` : validation des fiches de fin de fabrication,
  mise en stock, bundle fin de fab, suppression de fiche → `manufacturing.py`
  passe de 579 à ~314 lignes, **0 `db.commit()`/`db.rollback()`** ;
- `app/web/routes/common.py` (nom vague, 5 concerns mélangés, §14) supprimé et
  éclaté en modules explicites : `routing.py`, `access_control.py`,
  `category_selection.py`, `public_sheet_preview.py`, `rules_context.py` ;
  `attach_reference_labels` déplacé en `app/application/reference_labels.py` ;
- nouveaux tests unitaires des cas d'usage (expédition, mise en stock, bundle,
  suppression) + test d'intégration de la route web `/logistique/ship` (jusqu'ici
  non couverte).

Aucune migration Alembic, aucune dépendance, aucun changement de contrat API/UI.

## 2.62.2

**refactor(api) : decoupage API mobile par domaines, contrat inchange.**

- Remplacement du monolithe `app/api/routes/mobile.py` par le paquet
  `app/api/routes/mobile/` : dashboard/jeton, fabrication, logistique et champs
  payloads partages.
- Renommage de `app/api/routes/helpers.py` en modules explicites
  `mobile_payloads.py` et `request_parsing.py`, avec imports de routes mis a jour.
- Ajout d'un test de cablage qui verrouille les methodes, chemins, noms et ordre
  des routes mobiles de l'ancien contrat.

## 2.62.1

**fix(serials) : numéro séquentiel simple sur 7 chiffres (au lieu de 8).**

- la largeur par défaut de la génération séquentielle sans préfixe passe de 8 à
  **7 chiffres** (`0000001`, `0000002`…), à la demande du PO (un zéro de moins).

## 2.62.0

**feat(qualite) : règles QC spécifiques à une référence, en plus du sous-ensemble.**

- l'écran **Réglages → Règles QC** propose désormais les **références** comme
  portée (puces « Références : … » sous le sous-ensemble courant), à côté de
  « Produit complet » et des sous-ensembles ;
- une référence démarre **sans contrôle** (pas de contrôles par défaut) : ses
  règles **s'ajoutent** à celles de son sous-ensemble au moment du contrôle
  (coexistence, jamais de remplacement) — le moteur de résolution le faisait déjà
  (v2.31.0/v2.40.0), il ne manquait que l'écran pour créer ces règles ;
- routes de réglages QC (création/màj/suppression + procédure PDF) valident et
  conservent la portée référence (`reference_id`) ;
- aucune migration (colonne `reference_id` déjà présente sur
  `quality_control_rules`) ;
- tests : `test_qc_reference_rules_ui.py` (création via l'écran + résolution
  cumulative sous-ensemble + référence + isolation).

## 2.61.0

**feat(qualite) : procédure (texte d'aide + PDF) attachée à chaque point de contrôle.**

- chaque règle/point de contrôle QC peut porter un **texte d'aide** (info-bulle
  affichée à l'opérateur) et un **PDF de procédure uploadé** (« Ajouter un PDF »),
  stocké en base (validé par magic bytes, 20 Mo max) ;
- **réglages QC** (`/settings/quality-controls`) : champ d'aide par contrôle +
  upload / consultation / retrait du PDF (formulaires dédiés via l'attribut
  `form=`, sans JS inline) ;
- **page opérateur** (`/quality`) : icône (i) avec le texte d'aide en info-bulle
  et un lien pour ouvrir la procédure PDF, à côté de chaque contrôle ;
- **service du PDF** : `GET /quality-controls/{id}/procedure.pdf` (tout utilisateur
  connecté) et `GET /api/mobile/quality/procedure/{id}.pdf` (auth API, rôle scan) ;
  le contexte `/api/mobile/quality` expose `help_text` et `has_procedure_pdf` par
  règle pour l'APK ;
- 4 colonnes ajoutées à `quality_control_rules` (**migration principale 0011**,
  additive) : `help_text`, `procedure_pdf`, `procedure_pdf_filename`,
  `procedure_pdf_content_type` ;
- tests : `test_qc_procedure.py` (repo + upload/service web+mobile/suppression).

⚠️ Déploiement : appliquer la migration `0011` avant le boot.

## 2.60.0

**feat(sav) : le bouton SAV de la fiche publique route vers le distributeur du client (email pré-rempli).**

- nouveau référentiel **Distributeurs** (nom, email SAV, téléphone, site, actif)
  et **correspondance client → distributeur** (le champ `client` du produit reste
  un texte libre ; la correspondance ignore casse et espaces) — écran de réglages
  `/settings/distributeurs` (admin) ;
- tables `distributeurs` + `client_distributeurs` (**migration principale 0010**,
  additive, aucun impact tant qu'aucune correspondance n'est saisie) ;
- à la **synchronisation miroir**, le distributeur du client est résolu et son
  email est embarqué dans le payload public via des entrées « méta » (`_sav_email`,
  `_sav_title`) — **le nom du client n'est jamais exposé** ;
- **fiche publique** : le bouton SAV ouvre un email pré-rempli (mailto) vers le
  distributeur du client ; il surcharge le bouton SAV par famille, ou est
  synthétisé si la famille n'en a pas ; repli sur le bouton par famille sinon ;
- tests : `test_distributeurs.py`, `test_distributeurs_routes.py`,
  `test_public_sav_distributeur.py` (filtrage des entrées méta + helper mailto).

⚠️ Déploiement : appliquer la migration `0010` puis **relancer une synchro miroir**
pour que les produits déjà expédiés récupèrent leur distributeur.

## 2.59.0

**feat(serials) : génération de numéros de série séquentielle simple, sans préfixe ni famille obligatoires.**

- le **préfixe** et le **numéro de départ** deviennent **facultatifs** sur la page
  « Générer des numéros » : laissés vides, l'application génère des numéros
  séquentiels simples (`00000001`, `00000002`…), sans avoir à renseigner une
  famille produit ;
- si le numéro de départ est vide, le **prochain numéro disponible** est calculé
  automatiquement (largeur 8 par défaut) — pour un préfixe donné ou en global ;
- le comportement historique reste possible : en saisissant un préfixe et/ou un
  numéro de départ, la génération par plage préfixée fonctionne comme avant ;
- tests : `test_serial_service.py` (mode séquentiel sans préfixe) et
  `test_serials_generate_route.py` (route de bout en bout : `00000001…` +
  continuation de séquence).

## 2.58.0

**feat(integrations) : socle DORMANT du futur hub d'intégrations externes (TopBox, Avery, transporteurs, ERP/CRM).**

Préparation sécurisée, sans aucun connecteur réel ni impact utilisateur :
- nouveaux drapeaux `APSYS_INTEGRATIONS_ENABLED`, `APSYS_INTEGRATION_WORKER_ENABLED`,
  `APSYS_INTEGRATION_GATEWAY_ENABLED`, `APSYS_TOPBOX_ENABLED`/`_MODE`,
  `APSYS_AVERY_ENABLED`/`_MODE` — tous désactivés par défaut, documentés dans
  `.env.example` (aucun secret, aucune URL réelle) ;
- nouveau module dormant `app/integrations/` (Clean Architecture légère +
  Ports & Adapters : enums de domaine, port de statut, `DisabledProviderAdapter`
  neutre, bootstrap) — branché sur AUCUN flux existant, n'importe aucune
  bibliothèque HTTP, n'exige aucun secret ;
- documentation `docs/integrations/` (architecture cible, principes de sécurité,
  fournisseurs pressentis) + `app/integrations/README.md` (règles du module) ;
- tests `tests/test_integrations_foundation.py` : défauts sûrs, zéro secret,
  zéro activité socket/DNS, garde d'architecture AST (pas de httpx/requests/
  fastapi/sqlalchemy dans les couches concernées), boot avec config par défaut.

Aucune migration Alembic, aucune dépendance ajoutée, aucune route/webhook/worker,
aucun port ou service Docker supplémentaire. Comportement de l'application inchangé.

## 2.57.1

**fix(tests) : la suite complète ne déclenche plus le rate-limit de connexion (429).**

- Deux tests échouaient uniquement en suite complète (`test_resolve_token_success`,
  `test_mobile_product_save_builds_normalized_command`) : les gardes `_login_guard`
  (API mobile + web) vivent au niveau module et comptent chaque tentative de login —
  y compris les réussites — depuis l'IP unique du TestClient ; au-delà de
  20 logins en 300 s, tout login suivant recevait un 429.
- Nouvelle fixture autouse `_fresh_login_guard` dans `tests/conftest.py` : substitue
  à chaque test un `LoginRateGuard` vierge aux seuils de production (monkeypatch,
  restauré après chaque test). Tests/fixtures uniquement : aucun changement de code
  applicatif ni de configuration, le rate-limit de production est inchangé.

## 2.57.0

**fix(logistique) : les champs spécifiques se masquent vraiment + garde-fou sélection multi-réf.**

- **Correctif d'affichage** : l'attribut `hidden` sur les champs spécifiques était
  écrasé par `display:flex` (`.logi-field`/`.logi-field-group`) → tous les champs
  restaient visibles en permanence. Règle CSS `.logi-field[hidden] { display:none }`
  ajoutée : seuls les champs de la sélection s'affichent désormais.
- **Garde-fou multi-références** : si on sélectionne des **produits libres de
  références différentes** dont au moins une a des champs spécifiques, on affiche un
  message (« Merci de vérifier votre sélection… ») et l'**expédition est bloquée**
  (bouton désactivé) tant que la sélection n'est pas homogène. Les **bundles** ne
  sont pas concernés : un bundle affiche toujours l'union de tous ses champs, même
  si ses réf diffèrent. Chaque case produit porte `data-ref`. Front-only.

## 2.56.0

**feat(logistique) : champs spécifiques affichés EN LIVE selon la sélection.**

Dans le rail Logistique, les champs spécifiques (sous « Client ») n'apparaissent
plus seulement quand la liste est filtrée par référence : ils s'affichent/masquent
**en direct** au fur et à mesure qu'on **coche des produits et/ou des bundles**,
en montrant exactement les champs requis pour la sélection. Chaque produit et
chaque bundle porte `data-spec-fields` (ids de ses champs spécifiques) ; l'ensemble
est pré-rendu masqué et le JS `logistique-rail.js` révèle les conteneurs concernés.
Route : `spec_field_ids` par produit et par bundle + jeu complet
`selectable_specific_fields`. Front-only, aucune migration.

## 2.55.0

**feat(web) : Réf/Désignation cliquables (filtre) + champs spécifiques par lot quand filtré par réf + « tout sélectionner » en fin de fab.**

- **Réf / Désignation cliquables** dans les tableaux Fin de fab et Logistique :
  un clic recharge la liste filtrée sur cette référence (ne montre que ses produits).
- **Champs spécifiques par lot** : quand la liste est filtrée sur **une** référence,
  ses champs spécifiques à remplir apparaissent en saisie par lot —
  **Fin de fab** à côté d'Ordre de fabrication (« Valeurs communes au lot »),
  **Logistique** dans le rail sous « Client ». Remplis une fois → appliqués à toute
  la sélection. `_save_logistique_custom_fields` enregistre désormais aussi les
  champs **spécifiques** par lot (avant : seulement les globaux).
- **Case « tout sélectionner »** ajoutée aux deux tableaux de Fin de fabrication
  (utile pour l'affectation par lot). JS scoped par formulaire, CSP-safe.

Front + logique d'enregistrement, aucune migration.

## 2.54.0

**feat(web) : bascule Stock individuel / Stock bundle en Logistique + colonnes Réf/Désignation + bouton Bundles en Fin de fab.**

- **Logistique** : deux boutons au-dessus du tableau principal — **« Stock
  individuel »** et **« Stock bundle »** — basculent l'affichage entre la liste des
  produits en stock et la liste des bundles expédiables (le sélecteur de bundles
  quitte le rail pour ce 2ᵉ onglet). Les cases cochées persistent d'un onglet à
  l'autre et alimentent le même bon de livraison.
- **Colonnes Référence + Désignation** ajoutées aux tableaux **Logistique** (stock
  individuel) et **Fin de fabrication** (fiches à remplir + entrée en stock) ;
  `reference_code`/`reference_designation` attachés aux lignes dans les routes.
- **Fin de fabrication** : bouton **« Bundles »** dans l'en-tête → liste des bundles.

Front-only, aucune migration.

## 2.53.0

**feat(mobile) : parité API du bundle en fin de fab + expédition par bon de livraison.**

Backend mobile aligné sur les Phases A/B (le client Kotlin/APK suit via
`docs/ai/CONTRAT_MOBILE_BUNDLE_BON_LIVRAISON_v2.53.0.md`) :

- **Nouveau** `POST /api/mobile/manufacturing/bundle` — regroupe des produits
  validés en bundle **et** les met en stock, sans expédier (parité web
  `/fin-fabrication/bundle`). Corps : `items[]` + `label`.
- **Modifié** `POST /api/mobile/ship` — crée désormais un **bon de livraison** :
  accepte `serials` (produits libres) **et** `bundle_serials` (bundles entiers,
  dépliés en leurs produits expédiables), expédie tout et renvoie
  `delivery_note_serial`.
- **Retiré** `POST /api/mobile/bundle/create` (la création de bundle en logistique
  n'existe plus).
- `/api/mobile/logistique/context` expose `stock_bundles` (sélecteur d'expédition).

Aucune migration (schéma inchangé depuis 0009).

## 2.52.0

**feat(logistique) : expédition par bon de livraison (produits + bundles), fin de la création de bundle en logistique.**

L'expédition en Logistique se fait désormais via un **bon de livraison** unique.
On renseigne commande + champs logistiques, puis on sélectionne des **produits
libres et/ou des bundles entiers** (dépliés en leurs produits expédiables) et on
crée le bon de livraison : tous les produits passent en « Expédié » et un document
PDF interne (numéro `BLxxxxxx`, snapshot figé, **sans page publique**) est généré.
L'ancienne action « Créer un bundle » disparaît de la Logistique (elle vit
maintenant en Fin de fabrication, v2.51.0).

- Nouveau modèle `DeliveryNote` + table `delivery_notes` (migration **0009**,
  principal seul, pas de miroir), `DeliveryNoteRepository` (snapshot JSON,
  numérotation `BL`, recherche/suppression), générateur `delivery_note_pdf`
  (socle de rendu partagé avec la fiche de fin de fab).
- Routes `POST /logistique/delivery-note/create`, `GET /logistique/bons-livraison`
  (liste/recherche), `GET /logistique/delivery-note/{serial}` (détail),
  `GET /logistique/delivery-note/{serial}.pdf`, suppression admin.
- `BundleRepository.stock_bundles()` (bundles expédiables) + `product_serials()`.
- Sélecteur de bundles dans le rail Logistique ; `schema_validation` inclut
  `delivery_notes`.

## 2.51.0

**feat(fin-fab) : création de bundle en fin de fabrication (regroupe + met en stock, sans expédier).**

Le regroupement en bundle quitte la Logistique pour la **Fin de fabrication**. Sur le
panneau « Entrée en stock » (produits validés, statut « Produit fabriqué »), un
nouveau bouton **« Créer un bundle (mise en stock) »** — avec un **libellé libre** —
regroupe les produits sélectionnés **et** les met en stock, **sans les expédier**
(contrairement à l'ancien bundle logistique qui expédiait). Nouvelle route
`POST /fin-fabrication/bundle`. L'expédition se fait désormais uniquement via un bon
de livraison en Logistique (Phase B). Aucune migration.

## 2.50.0

**feat(web) : filtre par référence étendu à toutes les pages de recherche internes.**

Le menu déroulant « Référence » (déjà présent sur Produits et Contrôle qualité) est
ajouté aux autres tableaux internes : **Logistique/Stock**, **Fin de fabrication**,
**Contrôle qualité OK** (`/quality/passed`) et **Non conformes** (`/quality/failed`).
La recherche texte par code/désignation y fonctionnait déjà (builders de critères
partagés) ; on complète avec le filtre déroulant. Les méthodes repo concernées
(`count_stock`/`stock_list`, `count_quality_passed`/`quality_passed_filtered`,
`count_non_conforming`/`non_conforming_filtered`,
`count_manufacturing_sheet_candidates`/`manufacturing_sheet_candidates_filtered`,
`count_ready_for_stock`/`ready_for_stock_filtered`) acceptent désormais `reference_id`.
Nouveau partial réutilisable `partials/reference_filter_field.html`. Pagination +
« Effacer » tiennent compte du filtre. **La page publique (miroir) n'est pas touchée.**
Aucune migration.

## 2.49.0

**feat(pdf) : Référence + Désignation en colonnes OBLIGATOIRES de la fiche de fin de fabrication.**

Le PDF de fin de fabrication affiche désormais **Référence** et **Désignation** comme
colonnes fixes (juste après le sous-ensemble), toujours présentes — au même titre que le
numéro de série, et indépendamment du toggle « afficher dans le PDF » (qui reste réservé
aux champs spécifiques). Les valeurs sont figées dans l'instantané de la fiche à la
validation (web `_sheet_entry` + mobile), résolues via `reference_id`. Largeurs de
colonnes rééquilibrées pour tenir sur l'A4. Produit sans référence = cellule vide (colonne
conservée). Fiches déjà persistées (instantané antérieur) : colonnes vides, sans erreur.
Aucune migration.

## 2.48.0

**feat(web) : toggle « afficher dans le PDF de fin de fabrication » au niveau référence.**

Prolonge le toggle PDF (jusqu'ici réservé aux champs communs du sous-ensemble) aux
**champs propres à une référence**. Page « Personnalisation fiche produit interne » :
chaque information spécifique d'une référence porte désormais la même bascule
« Afficher dans le PDF de fin de fabrication » que les champs communs (même endpoint
`/products/classes`, persistance via le parseur existant `field_show_in_sheet_<id>`).

Génération du PDF (`/fin-fabrication`) : la collecte des colonnes spécifiques résout
maintenant par **(sous-ensemble, référence)** du produit — elle incluait uniquement les
champs communs (`reference_id NULL`) et manquait les champs de référence cochés. Les
valeurs par produit étaient déjà collectées avec la référence. Opt-in inchangé (par
défaut aucun spécifique). Aucune migration (colonne `show_in_manufacturing_sheet`
existante, migration 0008).

## 2.47.0

**feat(web) : recherche + filtre par référence dans les tableaux Produits et Contrôle qualité.**

Reprise de la campagne références. La **barre de recherche** des pages Produits et
Contrôle qualité matche désormais aussi le **code de référence** et la **désignation**
(en plus du numéro, sous-ensemble, statut, client…), via une sous-requête sur
`product_references` (aucune jointure ajoutée à la requête principale). Un nouveau
**filtre déroulant « Référence »** (options groupées par sous-ensemble, références
actives uniquement) s'ajoute aux filtres Produit/Sous-ensemble existants et se combine
avec eux (ET). Les liens de pagination et le bouton « Effacer » tiennent compte du
nouveau filtre. Aucune migration.

## 2.46.0

**merge(mobile) : intégration du travail APK M16–M22 + M20 (contrat Références / cascade).**

Fusionne la branche `refactor/mobile-solid-m16-m21` (préparée par l'instance APK,
circuit Option B : l'APK prépare, le socle committe). Apporte dans `main` le refactor
SOLID du client Android (`mobile-android/`) — extraction des payloads (scan, qualité,
fabrication, logistique, produit), presenters de dialogues, resolvers de scan/token,
filet de tests JVM — et le **lot M20** : consommation du contrat Références (cascade
Famille → Sous-ensemble → Référence, `reference_id` dans les payloads `product/save` et
`scan/save`, garde-fou UX « référence obligatoire ») aligné sur le backend v2.45.1.
Ajoute aussi les docs de coordination/recette APK (`docs/ai/`, `docs/design/mobile-app/`).

Périmètre **strictement mobile + docs** : le backend `app/`, les migrations Alembic et
les tests serveur restent ceux de `main` (v2.45.1) — la branche portait un backend
antérieur (v2.29.0) volontairement **écarté** au profit de `main`. Aucune migration,
aucun changement de contrat serveur. Build APK à la charge de l'instance APK.

## 2.45.1

**feat(web) : point c — parité de l'enforcement « référence obligatoire » sur le save web.**

Étend le point c (v2.45.0) au **save web** `POST /admin/save` (fiche
`/products/create`), avec le **même garde-fou backward-safe** que le mobile et le même
contrat (Référence obligatoire / invalide / aucune référence disponible). Côté web, les
erreurs sont renvoyées par **redirection vers la fiche avec message** (pas d'`ApiError`).
Vérifié :8002 (assignation sans réf → « Référence obligatoire » ; réf valide →
enregistré ; sous-ensemble sans réf → « Aucune référence disponible » ; ré-édition
inchangée → non bloquée). Aucune migration.

## 2.45.0

**feat(mobile) : point c — référence obligatoire à l'affectation (`/api/mobile/product/save`).**

Le PO a activé le **point c** (jusqu'ici différé). À l'affectation d'un produit à un
sous-ensemble qui possède **au moins une référence active**, `reference_id` devient
obligatoire, avec le contrat d'erreur figé C15 :

- **400** « Référence obligatoire. » — aucune référence fournie.
- **400** « Référence invalide pour ce sous-ensemble. » — la référence n'appartient
  pas au sous-ensemble choisi.
- **409** « Aucune référence disponible : un administrateur doit d'abord en créer
  une. » — le sous-ensemble n'a aucune référence active.

**Backward-safe** : aucune exigence si l'affectation (sous-ensemble **+** référence)
est **inchangée** par rapport à l'existant — y compris si cette référence a depuis été
**archivée** (ré-édition légitime ; durcissement par rapport au diff APK initial qui
l'aurait rejetée). Produit non affecté = non concerné.

Périmètre : **endpoint mobile uniquement** (l'enforcement web repose sur la cascade UI
de `create.html` ; non centralisé dans `persist` pour ne pas impacter les flux
fin-de-fab / logistique qui ré-enregistrent des produits legacy sans référence).
Aucune migration. Tests : `tests/test_mobile_references_contract.py` (400/400/409 +
archivée→409). Réponse à l'APK : `docs/ai/REPONSE_POINT_C_REFERENCE_OBLIGATOIRE.md`.

## 2.44.0

**feat(références) : Référence + Désignation sur la fiche produit interne ET publique.**

Exigence figée de la campagne références : afficher le **code référence** et sa
**désignation** sur les deux fiches (le même template `product/show.html` sert les
deux).

- **Fiche interne** (`/product?sn=`) : lignes **Référence** + **Désignation** en tête
  de la carte « Informations » (depuis `detail_by_serial`, déjà résolu).
- **Fiche publique** (miroir) : la synchro (`mirror_sync.py`) joint désormais
  `product_references` et **ajoute toujours** `reference_code` + `reference_designation`
  au `payload_json` de la fiche publique — **sans migration miroir** (le payload
  existe déjà ; rendu générique par le template public). N'apparaissent que si le
  produit porte une référence → **rétro-compatible** (produits sans référence =
  sortie miroir inchangée, test de caractérisation vert).

Après déploiement : une **synchronisation miroir** est nécessaire pour que les fiches
publiques existantes portent la référence.

## 2.43.0

**feat : Vue rapide personnalisable du tableau de bord + retrait des raccourcis (récup batch, partie 2).**

Dernière partie de la récupération de `feat/batch-specific-sheet-fields` (v2.29.0),
choix PO « remplacer » :

- **Vue rapide personnalisable** : le tableau de bord (`/admin`) affiche des boutons
  d'accès rapide (Non affectés, Stock, SAV, Corbeille, Contrôles OK, QC à traiter,
  Qualités non OK) que chaque utilisateur peut **masquer/afficher**. On ne stocke que
  les clés masquées (`UserQuickViewRepository`, table `user_dashboard_layouts`,
  `page_name = quick_view:dashboard`, **sans migration**). Route `POST /admin/quick-view`.
- **Raccourcis retirés** : la barre « Mes raccourcis » et sa page `/raccourcis` sont
  **supprimées** (route désenregistrée, lien menu retiré). Le module `shortcuts` reste
  en dépôt mais n'est plus branché.

Vérifié :8002 (dashboard 200 + Vue rapide, save/reset des tuiles masquées en base,
`/raccourcis` → 404). 130 tests SQLite verts.

## 2.42.0

**feat : récupération dashboard/logistique (partie 1) — page « Qualités non OK » + filtres.**

Suite de la récupération de `feat/batch-specific-sheet-fields` (v2.29.0), parties
additives / à faible risque :

- **Page dédiée `/quality/failed`** (« Qualités non OK ») miroir de `/quality/passed` :
  liste des produits `Non conforme`, recherche + filtre sous-ensemble + pagination.
  `ProductQueryMixin.count_non_conforming` / `non_conforming_filtered` ; stat
  `non_conforme` exposée ; lien depuis `/quality`.
- **Filtre « Produit » (famille) masqué** sur Fin de fabrication ET Logistique (le
  filtre sous-ensemble, qui affiche « Famille — Nom », suffit).
- **Logistique** : mini-module « Bundles récents » remplacé par un bouton vers la
  vue Bundles complète (`/products?view=bundles`).

Non inclus (reporté, plus risqué) : **Vue rapide personnalisable** + **retrait des
raccourcis** (réécriture du tableau de bord `admin/index.html` — supprime une
fonctionnalité active). Aucune migration.

## 2.41.0

**feat + fix : récupération de `feat/batch-specific-sheet-fields` (partiel) — toggle PDF fin de fab + 2 bugs.**

Récupération sélective de la branche `feat/batch-specific-sheet-fields` (jamais
fusionnée, désynchronisée). La **saisie par lot** est abandonnée (sera refaite au
niveau **référence**) ; on garde ici :

- **fix** : `count_stock` / `stock_list` excluent les produits `Non conforme` remis
  en stock (ils remontaient à tort en logistique / expédiables).
- **fix** : `create.html` enregistrait le texte « None » (`.get(key,'')` renvoie
  `None` si la clé vaut `None`) → `(… ) or ''`.
- **feat — toggle « afficher dans le PDF de fin de fabrication »** par champ
  spécifique (opt-in, masqué par défaut). Colonne `product_custom_fields.show_in_manufacturing_sheet`
  (**migration `0008`**, re-chaînée après `0007`) ; bascule dans la config d'un champ
  spécifique de sous-ensemble (carte ISP) ; le PDF de fin de fab = champs globaux
  **+** spécifiques marqués. **Le niveau référence/désignation reste à câbler** (le
  filtre PDF est encore indexé par sous-ensemble).

## 2.40.0

**feat(mobile) : contrat Références exposé sur `/api/mobile/*` (points a/b/d — additif, zéro rupture).**

Aligne les endpoints mobiles sur le socle Références (v2.31→2.38) pour débloquer le
lot APK M20. **Aucune migration, aucun changement de comportement** (tout est additif).

- **(a) Session** (`login` / `me`, `mobile_base_payload`) expose la cascade :
  `reference_tree` (map `sous_ensemble_id → [références actives]`) + `references`
  (liste à plat). Objet référence = `{ id, sous_ensemble_id, family_id, code,
  designation, is_active }`. Archivées exclues.
- **(b) `GET /scan/check`** expose `reference_id` / `reference_code` /
  `reference_designation` **au niveau racine** (toujours présents ; `null` / `""`
  quand le n° n'est pas affecté). Restaient jusqu'ici uniquement imbriqués dans
  `product`.
- **(d) Plan QC par référence** : `active_by_product_ids` passe désormais le
  `reference_id` du produit au résolveur → les règles QC **propres à la référence**
  s'ajoutent à celles du sous-ensemble (transparent pour l'APK). Sans référence,
  comportement historique inchangé.

Non inclus (choix PO) : le point **c** (`reference_id` *obligatoire* à l'affectation
avec 400/409) — laissé backward-safe pour l'instant.

## 2.39.0

**feat(mobile) : avertissement (non bloquant) avant réécriture d'un contrôle qualité au rescan production.** *(Préparé sur `feat/mobile-qc-overwrite-warning`, intégré à `main` après la campagne références.)*

Au rescan en mode production d'un produit dont le contrôle qualité ou la
fabrication sont déjà renseignés (contrôle `ok`/`ko`, statut avancé « Fiche de
fin de fab » / « Produit fabriqué » / « Expédié » / « Non conforme », ou produit
en Stock/Client), l'APK doit prévenir l'opérateur avant de rouvrir l'écran de
contrôle : un nouveau contrôle écraserait des données déjà validées. On **ne
bloque pas** la modification — on avertit et on **journalise** la réécriture.

- Règle centralisée dans une fonction **pure** du domaine `quality_overwrite_reason`
  (source unique, testable sans base) partagée par l'affichage (`scan/check`) et
  la journalisation (`quality/save`).
- `GET /api/mobile/scan/check` expose deux champs toujours présents et
  rétrocompatibles : `warn_quality_overwrite: bool` + `warn_quality_reason: str`
  (une APK plus ancienne les ignore simplement).
- `POST /api/mobile/quality/save` journalise l'action dédiée
  `controle_qualite_reecriture` (consultable dans l'historique produit) quand la
  sauvegarde écrase un contrôle/produit déjà renseigné.
- **Aucune migration** : lecture de données existantes + écriture d'un `ProductLog`.
- Côté APK : dialogue natif livré (`0.9.45`/`0.9.46`), branché sur
  `warn_quality_overwrite`.

## 2.38.0

**feat(personnalisation) : aperçu de fiche cumulé sous-ensemble + référence (handoff design — lot C).**

La colonne d'aperçu de droite devient un **cumul** conforme à la maquette :

- **En-tête bleu** « `<Sous-ensemble>` · `<Code réf>` » + désignation de la référence.
- Le corps de la fiche met en avant les lignes **Réf** et **Désignation**
  (fond crème, texte doré).
- Bloc **« INFORMATIONS SPÉCIFIQUES CUMULÉES »** : d'abord les infos communes du
  sous-ensemble (tag teal **S-E**), puis les infos **propres à la référence
  sélectionnée** (tag bleu **Réf**), chacune avec son badge d'étape (Fab / Logi).
- **Sélection de la référence prévisualisée** : bouton **« Aperçu »** sur chaque
  carte (param `reference_id`), la carte active est mise en évidence (« Dans
  l'aperçu »). Par défaut, la première référence active du sous-ensemble.

Côté route `product_attributes` : nouveau param `reference_id`, `selected_reference`
et `sheet_reference_rows` (champs propres à la référence) exposés au gabarit ;
`_preview_row` porte désormais `entry_stage`. Aucune migration. Bump asset
`informations-specifiques.css` (2.38.0).

## 2.37.1

**fix(personnalisation) : le volet « Configurer » passe sous la carte au lieu d'écraser le nom.**

`.isp-field` était en `flex` sans `flex-wrap` : le volet d'édition (`flex-basis:100%`)
ne pouvait pas passer à la ligne et se calait à droite, réduisant la colonne du nom à
un filet où le texte se coupait lettre par lettre (« Re / a / la / fin / de / fabrication »).
Ajout de `flex-wrap: wrap` (le volet tombe sur sa propre ligne pleine largeur) +
`min-width` sur la colonne du nom. Bump asset `informations-specifiques.css` (2.37.1).

## 2.37.0

**feat(personnalisation) : édition des valeurs sans rechargement + volet d'ajout repliable.**

Ergonomie de l'éditeur d'informations (cartes sous-ensemble ET référence) :

- **Ajout de valeurs sans reload** : le champ « Ajouter une valeur » a désormais un
  bouton **« + valeur »** (et la touche Entrée) qui insère la valeur comme **ligne
  éditable côté client**, sans recharger la page. On en ajoute autant qu'on veut,
  chaque ligne a sa croix pour l'enlever ; c'est **un seul « Enregistrer »** qui écrit
  tout en un POST (un seul rechargement).
- **Bouton « Enregistrer »** (or) ajouté à gauche de **« Supprimer l'information »**
  dans le volet « Configurer », aux deux niveaux — enregistre ce champ d'un coup.
- **Volet « Ajouter une information » repliable**, **indépendant** par sous-ensemble
  et par référence : **plié par défaut**, le **« + » à gauche** déplie/replie.

Aucun changement back ni migration (le serveur encaissait déjà plusieurs
`field_option[]` par envoi) ; JS ajouté dans `initInformationsSpecifiques`
(`data-isp-optadd` / `data-isp-optbase` / `data-isp-addtoggle`). Bump assets
`app.js` (`20260703-1`) + `informations-specifiques.css` (`2.37.0`).

## 2.36.0

**feat(personnalisation) : retour des valeurs de menu déroulant sur les cartes (sous-ensemble + référence).**

Le thème harmonisé (lots A/B) n'exposait plus que le libellé + l'étape à la création
d'une information : chaque champ était donc créé en **saisie libre**. On remet le
comportement d'**avant le thème** — une information peut porter **plusieurs valeurs**,
qui se traduisent côté opérateur par un **menu déroulant** (aucune valeur = saisie
libre). Concrètement, sur les cartes `.isp-` : (1) la ligne « + information »
(sous-ensemble **et** référence) reçoit une saisie « Choix du menu déroulant »
(`new_field_options`, séparées par des virgules) ; (2) le volet « Configurer » d'une
information existante liste ses **valeurs éditables/supprimables** + une case d'ajout
(`field_option_<id>[]` / `field_new_option_<id>`), et un compteur « · N choix » apparaît
sur le nom. Les cartes **référence** passent des pastilles à des **lignes éditables**
(un seul formulaire `/products/classes` par référence : édition + suppression + ajout).
**Aucun changement back ni migration** (le service `save_attribute_classes` gérait déjà
ces champs) ; nouveau partial `partials/isp_options_editor.html`. Bump asset
`informations-specifiques.css`.

## 2.35.1

**feat(personnalisation) : refonte « Références » en cartes (handoff design) — lot B.**

La section « Références (versions) » passe en **cartes** conformes à la maquette :
formulaire « + Nouvelle référence » en haut (code mono + désignation + bouton or),
barre d'outils (compteur, recherche code/désignation, toggle « Masquer les
désactivées »), puis une carte par référence — code (pastille mono bleue) +
désignation éditables, chip « N info » qui déplie les **informations propres en
pastilles** + ligne d'ajout (segmented Fin de fab / Logistique), et pied
**Enregistrer (or) · interrupteur Activée · Supprimer (rouge)**. Recherche /
dépliage / filtre en JS (`initInformationsSpecifiques`). Câblé sur les routes
existantes (`/products/references[/archive|/delete]`, `/products/classes`) — le
bouton « Enregistrer » du pied pilote le formulaire de renommage via l'attribut
HTML `form=`. Bump assets `app.js` + `informations-specifiques.css`.

## 2.35.0

**feat(personnalisation) : refonte « Informations spécifiques » (handoff design) — lot A.**

Première étape de l'implémentation du design « Hiérarchie produit avec référence
et désignation » (variante harmonisée). La section « Informations spécifiques »
du sous-ensemble passe en **cartes** : interrupteur actif/inactif, badge d'étape,
lien « Configurer » qui révèle l'édition, et surtout un **sélecteur segmenté
« Remplie en : Fin de fab / Logistique »** (2 étapes, mappées sur `entry_stage`
production / logistique). Bouton or « Enregistrer le sous-ensemble ». Nouveau CSS
`pages/informations-specifiques.css` (préfixe `.isp-`, sous `[data-isp]`) ;
interactions dans `app.js` (`initInformationsSpecifiques`). Aucun changement
backend : câblé sur la route `/products/classes` existante. Lots B (références en
cartes) et C (aperçu live cumulé) à suivre.

## 2.34.2

**fix(personnalisation) : aperçu fiche interne cohérent avec la sélection.**

Dans l'aperçu de la page « Personnalisation fiche produit interne », les valeurs
« Numéro de série » et « Produit » étaient figées sur « MUZA » quel que soit le
sous-ensemble sélectionné. Désormais **« Produit » (famille) suit la sélection**
(famille du sous-ensemble affiché) et le bandeau d'aperçu aussi ; le **numéro de
série** devient un exemple générique (`SN000042`, non lié à une famille). Statut,
Client et Date de fabrication restent des exemples fixes (illustration).

## 2.34.1

**refactor(qualité) : retrait du bandeau « Nettoyage historique QC ».**

Le panneau admin de suppression en masse de l'historique QC (par liste de numéros
ou « Tout supprimer ») est retiré de la page Contrôle qualité. La suppression de
l'historique QC se fait désormais uniquement **par produit, depuis la fiche
produit** (bouton « Supprimer historique QC »). La route `/quality/history/delete`
est conservée pour cet usage par numéro de série.

## 2.34.0

**feat(tableaux) : Réf + Désignation dans Produits et Contrôle qualité ; QC épuré.**

- **Colonnes Réf + Désignation** ajoutées aux tableaux **Produits** et **Contrôle
  qualité**, juste après « Sous-ensemble ». Les lignes de liste (qui ne portaient
  que `reference_id`) sont enrichies en une requête groupée
  (`ReferenceRepository.codes_by_ids` + `attach_reference_labels`).
- **Page Produits** : ordre par défaut Numéro · Sous-ensemble · Réf · Désignation ·
  Statut · Emplacement · Client · Date (= date de fabrication) · Ordre de
  fabrication · Action. Les colonnes « Produit » (famille), « Dernière modif
  par/le » sont **masquées par défaut** (réactivables dans le personnalisateur).
- **Page Contrôle qualité** : le **sous-ensemble n'est plus un menu déroulant** →
  affiché en lecture seule (il est fixé à l'affectation ; sa valeur est postée
  telle quelle, le save ne la modifie pas). Colonnes réordonnées (Numéro ·
  Sous-ensemble · Réf · Désignation · Résultat · Contrôles demandés · Commentaire ·
  Statut actuel · État). Colonne **« Reset test » supprimée**. Les 4 colonnes de
  détail (Saisi par · Date saisie · Dernière modif · Historique) sont **masquées
  par défaut** et n'apparaissent qu'en **mode personnalisation**
  (`body.ui-customize-active`). Bouton « Enregistrer le contrôle ».

## 2.33.1

**fix(affectation) : ne plus verrouiller un numéro fraîchement scanné.**

Le verrouillage (v2.32.0) s'appuyait sur `product.sous_ensemble_id` pour décider
si un produit était affecté. Or un numéro non affecté est rattaché à la catégorie
sentinelle « Numéro de série non affecté » (id non nul) → le formulaire
d'affectation se retrouvait **verrouillé dès le premier scan**, bloquant
l'affectation. La condition inclut désormais `produit != « non affecté »` : seul
un produit réellement affecté est verrouillé.

## 2.33.0

**feat(catalogue) : champs spécifiques à deux niveaux — sous-ensemble + référence.**

Les champs personnalisés spécifiques peuvent désormais descendre au niveau
**référence** : un sous-ensemble porte ses champs **communs** (partagés par
toutes ses références) et chaque **référence** peut porter ses champs **propres**.
Sur la fiche d'un produit, on affiche les champs communs de son sous-ensemble
**plus** ceux de sa référence (« deux références d'un même sous-ensemble peuvent
différer »). Le moteur de portée (v2.31.0) est désormais **alimenté** par la
référence du produit sur toutes les surfaces.

- Gestion (page « Personnalisation ») : sous chaque référence, un bloc « Champs
  propres à cette référence » (liste + ajout), en plus des champs communs du
  sous-ensemble. `save_attribute_classes` lit `new_field_reference_id`.
- Affichage/saisie câblés à `product.reference_id` : fiche interne (`/product`,
  `/products/create`), **fin de fabrication** (liste + validation), **logistique**
  (validation avant expédition/bundle), et les endpoints **mobile** équivalents
  (scan, contexte fin de fab/logistique, save). Un produit sans référence ne voit
  que les champs communs (rétro-compatible).
- Correction connexe : le save produit **mobile** conserve désormais la référence
  déjà affectée (il ne l'envoie pas encore) au lieu de l'effacer, et lit une
  `reference_id` fournie par le client si présente (prêt pour le contrat mobile).

## 2.32.0

**feat(affectation) : verrouillage de l'affectation (sous-ensemble + référence).**

Une fois un numéro de série affecté à un sous-ensemble, le sous-ensemble et la
référence sont **verrouillés** sur la fiche produit : ils s'affichent pré-remplis
mais non modifiables. Un bouton « Modifier l'affectation » demande une
confirmation explicite (accessible à **tous les rôles**) avant de déverrouiller
les champs. Toute modification de sous-ensemble ou de référence sur un produit
déjà affecté est tracée dans les **logs du produit** (action
`affectation_modifiee`).

- Détail produit (`detail_by_serial`) : expose désormais `reference_id`,
  `reference_code` et `reference_designation` (jointure `product_references`) ;
  `product_dict` inclut `reference_id` (donc capturé dans les snapshots de logs).
- Fiche `create.html` : les `<select>` sous-ensemble et référence sont `disabled`
  quand le produit est affecté ; des champs miroir cachés portent les valeurs
  verrouillées (un `<select disabled>` n'étant pas soumis). Le déverrouillage JS
  (après confirmation) réactive les `<select>`, désactive les miroirs et
  reconstruit la liste des références.
- `ProductSaveService.persist` journalise `affectation_modifiee` (ancien/nouveau
  sous-ensemble + référence) uniquement sur un produit **déjà affecté** dont
  l'affectation change (jamais à la première affectation).
- Bump de l'asset `app.js` (cache-busting) pour diffuser le nouveau comportement.

## 2.31.0

**feat(catalogue) : références/désignations — 3e niveau sous le sous-ensemble (socle données).**

Introduit les « références » : un sous-ensemble peut exister en plusieurs
versions référencées, chaque référence portant un **code** court (ex. « TPN52 »,
la contraction) et une **désignation** textuelle claire (ex. « Tête T4 CCT avec
carte HF »), saisie par un administrateur et affichée en lecture seule aux
opérateurs. Un numéro de série pointera vers sa référence à l'affectation.

- Nouvelle table `product_references` (id, `sous_ensemble_id`, `family_id`,
  `code` UNIQUE global, `designation`, `is_active`, `sort_order`) + colonne
  `Serial_Number.reference_id` (nullable). Migration `0005_add_product_references`
  (additive, réversible).
- `ReferenceRepository` : liste par sous-ensemble (actives / archivées), recherche
  par code/id, création (code unique global, `family_id` déduit du sous-ensemble),
  renommage, **archivage** (`is_active`) et **suppression bloquée** si la référence
  est utilisée par un produit (aucune perte d'historique).
- **Champs personnalisés scopés référence** : un champ perso peut viser une
  référence précise (`product_custom_fields.reference_id`, migration `0006`).
  Portée à 3 niveaux **global / sous-ensemble / référence** ; rétrocompatible (les
  champs existants restent globaux ou de sous-ensemble). La suppression d'une
  référence est bloquée si elle porte des champs.
- **Règles qualité scopées référence** : une règle QC peut viser une référence
  précise (`quality_control_rules.reference_id`, migration `0007`). Résolution
  **famille → sous-ensemble → référence** ; une référence sans règle propre hérite
  des contrôles de son sous-ensemble. Rétrocompatible. Suppression d'une référence
  bloquée si elle porte des règles.
- **Référentiel admin** : CRUD des références sous chaque sous-ensemble de
  l'accordéon (ajouter / renommer / **archiver** / supprimer), avec code + désignation.
  Routes `POST /products/references` (+ `/delete`, `/archive`) ; suppression bloquée
  si la référence est portée par un produit/champ/règle (message explicite).
- Reste : cascade d'affectation (choix de référence **obligatoire** au scan +
  désignation en lecture seule + câblage des résolveurs), fiches interne/publique et
  mobile (lots suivants).

Tests : `test_reference_repository.py` (CRUD complet, SQLite) + `test_alembic_no_drift.py`
(migration appliquée + parité modèle vérifiées sur MariaDB testcontainers).

## 2.27.2

**fix(alembic) : id de révision miroir 0003 trop long pour MariaDB (`VARCHAR(32)`).**

La migration miroir `0003` portait un id de révision de **35 caractères**
(`0003_mirror_add_bundle_public_token`), or Alembic stocke la révision courante
dans `alembic_version.version_num VARCHAR(32)`. Sur MariaDB/MySQL, `mirror-migrate
upgrade` échouait donc avec `1406 Data too long for column 'version_num'` : le DDL
de 0003 s'appliquait, mais la révision ne s'inscrivait pas (miroir bloqué à `0002`).
Les tests CI, sur **SQLite** (qui n'impose pas la longueur des `VARCHAR`), ne le
voyaient pas — le défaut n'apparaît que sur une vraie base MariaDB.

- Id raccourci en `0003_mirror_bundle_public_token` (31 car.) + fichier renommé.
- Tête de l'historique miroir : aucun autre référencement de l'ancien id.
- Reproduit et corrigé sur une **vraie MariaDB 11.4** (déploiement local isolé).

## 2.27.1

**fix(mobile-api) : la logistique mobile enregistre les champs spécifiques du sous-ensemble.**

Prépare l'affectation **par lot** des champs spécifiques côté mobile (mission
Codex pour l'APK). Le save logistique mobile (`_apply_mobile_logistique_fields`)
n'itérait que les champs **globaux** : une valeur de champ **spécifique** (étape
logistique) saisie dans la requête n'était pas enregistrée — alors que la
validation, elle, les exige déjà (risque de blocage). La fin de fabrication
collectait déjà ses spécifiques ; la logistique est désormais à parité.

- **Save** : nouveau helper `_logistique_custom_fields_for_product` (globaux +
  spécifiques d'étape logistique, actifs, du sous-ensemble) → la logistique
  enregistre désormais les spécifiques (parité fin de fab).
- **Affichage** : le contexte logistique (`GET /api/mobile/logistique/context`)
  expose désormais `specific_logistique_fields_by_serial` (comme le payload
  `/api/mobile/manufacturing` le fait déjà pour la production) — sinon l'APK
  n'aurait rien à afficher sur l'écran logistique. Helper `_specific_fields_by_serial`
  extrait au niveau module (réutilisé par les deux payloads).
- Additif : aucun changement si le sous-ensemble n'a pas de champ spécifique ;
  globaux et champs système inchangés ; l'ancienne APK ignore ces clés.
- Tests : `tests/test_mobile_logistique_specific.py` (sélection) +
  `tests/test_mobile_logistique.py` (contexte expose les spécifiques).

> Contexte : permet à l'APK (Codex) d'offrir la saisie « par lot » d'un champ
> spécifique quand tout le lot scanné partage le même sous-ensemble (parité avec
> le web). Contrat exact + mission dans `docs/ai/CANAL_AUDIT_POUR_CODEX.md`.

## 2.27.0

**LOT 4b audit sécurité 2026 — QR à jeton opaque (anti-énumération), bundles.**

Complète le LOT 4a (produits) : les QR de **bundle** (étiquettes Avery J8165)
encodaient le numéro `BDL…` en clair, lui aussi énumérable. Même traitement et
même **cutover dur** que pour les produits.

- **Jeton opaque bundle** : colonne `bundles.public_token` (UNIQUE) + backfill
  (migration `0003_add_bundle_public_token`), généré à la création du bundle
  (`BundleRepository.create_bundle`). Miroir : `mirror_public_bundles.public_token`
  (migration miroir `0003`).
- **Lien QR bundle** : `_bundle_public_url` (web + mobile) construit désormais
  `{mirror}/b/{public_token}` au lieu de `/bundle?sn=BDL…`.
- **Site public** : nouvelle route `/b/{token}` (résolution bundle par jeton). La
  résolution par numéro est **fermée (410 Gone)** sur `/bundle`, et le cutover
  produit+bundle est désormais **complet** : `/`, `/lookup`, `/product`, `/bundle`
  renvoient 410 pour tout `?sn=`. Plus aucune résolution publique par numéro.
- Sync miroir : propage `public_token` des bundles.

> ⚠️ Déploiement : `migrate upgrade` (principal) **et** `mirror-migrate upgrade`
> (miroir) requis. Réimprimer les étiquettes des bundles en circulation.
> Note APK : si un ouvrier scanne un QR bundle (`/b/{token}`), l'APK le traitera
> comme inconnu (les bundles ne sont pas une cible de scan ouvrier) — sans impact.

## 2.26.1

**fix(manufacturing) : les produits expédiés ne réapparaissent plus en « Fin de fabrication ».**

Régression du renommage des statuts (v2.23.0) : depuis que l'expédition pose le
statut `Expédié`, les filtres « fiche à remplir » (qui n'excluaient que
`Produit fabriqué` via `!= FINISHED_MANUFACTURING_STATUS`) laissaient repasser les
produits `Expédié` (et tout statut postérieur), car ils gardent un contrôle
qualité OK.

Correctif : filtre **positif** « fiche à remplir = QC OK **et** statut ==
`Fiche de fin de fab` » (`MANUFACTURING_SHEET_STATUS`), qui exclut robustement
`Produit fabriqué`, `Expédié` et au-delà.

- `app/domain/repositories/product_query.py` : `count_manufacturing_sheet_candidates`
  et `manufacturing_sheet_candidates_filtered` → `== MANUFACTURING_SHEET_STATUS`
  *(déjà livré dans le commit v2.26.0)*.
- `app/api/routes/mobile.py` : liste fin de fab mobile (`pending_rows`) → idem
  *(déjà livré dans le commit v2.26.0)*.
- `app/api/routes/product.py` : `needs_manufacturing_sheet` → `== MANUFACTURING_SHEET_STATUS`.
- `app/domain/services/product_import_service.py` : un produit `Expédié` re-scanné
  route vers `view_product` (et non le contrôle qualité).
- `tests/test_services.py` : 2 tests sur `scan_status_payload` (fin de fab → QC ;
  expédié → consultation).

> 100 % serveur — **aucune APK nécessaire** : l'app mobile affiche la liste
> `pending_products` du serveur et suit le `next_action` serveur. Correctif issu
> de `docs/ai/RAPPORT_fix_expedies_fin_de_fab.md` (autre instance). Les parties
> requête/mobile ont été livrées par mégarde dans le commit v2.26.0 (QR) ; cette
> entrée complète et documente le correctif.

## 2.26.0

**LOT 4a audit sécurité 2026 — QR à jeton opaque (anti-énumération), produits.**

Les liens QR publics encodaient le numéro de série en clair
(`/product?sn=AA0002`) : un tiers pouvait incrémenter le numéro et énumérer tout
le catalogue public. Décision PO : **cutover dur**. Le numéro de série reste
imprimé sous le QR et affiché sur la fiche, mais n'est plus la clé d'accès.

- **Jeton opaque** (`app/domain/services/public_token.py`) : `secrets.token_urlsafe`
  (~80 bits, URL-safe), généré à la création de chaque produit. Nouveau lien QR
  `{mirror}/p/{public_token}` (ex. `https://sav.votre-domaine.fr/p/Xk7Qm2Lp9Rt4`).
- **Schéma** : colonne `Serial_Number.public_token` (UNIQUE) + backfill des
  produits existants (migration `0002_add_public_token`). Miroir : colonne
  `mirror_public_product_sheets.public_token` (migration miroir `0002`).
- **Site public** : nouvelle route `/p/{token}` (résolution par jeton). La
  résolution d'une fiche PRODUIT par numéro de série est **fermée (410 Gone)**
  sur `/product`, `/` et `/lookup`. Les bundles restent par numéro (lot 4b).
- **App mobile** : nouvel endpoint authentifié `GET /api/mobile/resolve-token`
  (jeton → numéro de série) pour que le scanner ouvrier lise les étiquettes à
  jeton. Les anciennes étiquettes `?sn=` restent lisibles côté APK (rétrocompat).
- Sync miroir : propage `public_token` et construit le `qr_url` à partir du jeton.

> ⚠️ Déploiement : `migrate upgrade` (principal) **et** `mirror-migrate upgrade`
> (miroir) requis. Les produits déjà étiquetés doivent être réimprimés pour que
> leur QR pointe vers `/p/{token}`. Adaptation APK Android pilotée via Codex.
> Reste **lot 4b** : même traitement pour les bundles (QR Avery J8165).

## 2.25.6

**LOT 8 — Revue finale + rapport de réponse à l'audit 2026-06-26.**

- **`docs/audit/RAPPORT_AUDIT_REPONSE_2026.md`** : réponse formelle à l'audit
  — statut de chaque finding A01–A29, bilan des 7 nouvelles protections, risques
  résiduels classés par sévérité/probabilité, checklist de déploiement complète,
  prochaines étapes.
- **`docs/audit/SECURITY_HARDENING_2026.md`** : tous les lots 1–8 marqués complets
  (LOT 4 noté « différé — coordination Codex APK en cours »).

Campagne de durcissement v2.25.0 → v2.25.6 terminée.
Déploiement NAS possible depuis cette version.

## 2.25.5

**LOT 5 audit sécurité 2026 — script de déploiement NAS + guide ops.**

- **`scripts/deploy_release.py`** : pré-déploiement NAS — 5 vérifications bloquantes
  (branche main, git propre, versions cohérentes, entrée CHANGELOG, config prod),
  scan secrets non bloquant (IP LAN, chemins Synology, marqueurs CHANGE-ME), puis
  génération des commandes SSH/Docker. Lit la config NAS depuis `.env.deploy`
  (gitignore) ou variables d'environnement.
- **`.env.deploy.example`** : modèle commité pour `APSYS_NAS_HOST/USER/DEPLOY_PATH`.
- **`docs/OPS_DEPLOY.md`** : guide complet — premier déploiement (étapes MariaDB,
  comptes SQL, superadmin), mise à jour courante, rollback commit + dump SQL,
  vérifications post-déploiement, commandes fréquentes, troubleshooting.

## 2.25.4

**LOT 6 audit sécurité 2026 — CI sécurité (gitleaks + pip-audit + trivy + bandit).**

- **Workflow `.github/workflows/security.yml`** : 4 jobs de sécurité déclenchés sur
  push, PR et hebdomadairement (cron lundi 03h00 UTC).
  - *gitleaks* : détection de secrets dans le diff et l'historique git (bloquant).
  - *pip-audit* : CVE sur les dépendances Python déclarées dans `pyproject.toml`
    (bloquant).
  - *trivy* : scan filesystem (deps + config) — bloquant sur `CRITICAL` uniquement ;
    les exceptions justifiées vont dans `.trivyignore`.
  - *bandit* : SAST Python sévérité MEDIUM+ (`-ll`) — bloquant.
- **`.trivyignore`** : fichier vide versionné, prêt à recevoir des exceptions
  documentées (CVE + raison + date).
- **`pyproject.toml`** : `bandit[toml]` ajouté aux dev deps ; config `[tool.bandit]`
  (cible `app/`, exclut `tests/` et `scripts/`, skip B704).
- **`app/domain/mirror_sync.py`** : 5 annotations `# nosec B608` (SQL paramétré
  interne, pas d'injection possible) ; 4 occurrences B704 couvertes par skip global.

## 2.25.3

**LOT 7 audit sécurité 2026 — Docker hardening + logout POST/CSRF.**

- **Logout sécurisé (CSRF)** : la route `/logout` passe de GET à POST. Elle exige
  désormais un token CSRF valide — un simple lien `<a>` dans une autre page ne peut
  plus déclencher une déconnexion à l'insu de l'utilisateur (CSRF logout). Le bouton
  de déconnexion dans la sidebar est un `<form method="post">` avec un champ caché
  `csrf_token` injecté automatiquement par le contexte de rendu.
- **Docker hardening (7 services)** :
  - `security_opt: [no-new-privileges:true]` sur **tous** les services : empêche un
    process d'acquérir des privilèges supplémentaires via `setuid`/`setgid`.
  - `cap_drop: [ALL]` sur les services Python (app, migrate, admin-cli, mirror-migrate,
    archive-setup, archive-restore) et backup : supprime toutes les Linux capabilities
    non nécessaires.
  - `read_only: true` + `tmpfs: [/tmp]` sur les mêmes services : le système de
    fichiers du conteneur est en lecture seule ; `/tmp` reste inscriptible en RAM ;
    les volumes (logs, backups) restent inscriptibles normalement.
  - `db` (MariaDB) : `no-new-privileges` uniquement — MariaDB requiert des caps
    internes (`DAC_OVERRIDE`, `SYS_NICE`) incompatibles avec `cap_drop: ALL`.

> Déploiement : `docker compose up -d --build` suffit. Aucune action DB requise.

## 2.25.2

**LOT 2 audit sécurité 2026 — sauvegardes complètes (3 bases + SHA-256).**

- **Dumps archive + miroir** : le service `apsys-backup` dumpe désormais les trois bases
  (`main`, `archive`, `mirror`) au lieu de la seule base principale. Chaque base est
  conditionnelle (désactivée si la variable correspondante est vide).
- **Manifeste SHA-256** : fichier `manifest-YYYYMMDD-HHMM.sha256` généré à chaque session
  (vérifiable avec `sha256sum -c`). Copié dans le répertoire offsite avec les dumps.
- **Rétention étendue** : les trois familles de fichiers (main-*, archive-*, mirror-*)
  + les manifests suivent la même rétention (7 j local, 30 j offsite).
- **Compte dédié `apsys_qr_backup`** : `SELECT`-only sur les trois bases, aucun DDL.
  Ajouté au template SQL (`database/provisioning/01_create_accounts.sql.example`) et
  au modèle `.env.backup.example`.
- **Doc restauration SQL** : `docs/database/ARCHIVE_BACKUP.md` — procédure de restore
  depuis un dump compressé + vérification SHA-256 avant restauration.

> Déploiement : créer le compte `apsys_qr_backup` sur MariaDB avant de redémarrer
> `apsys-backup`. Mettre à jour `.env.backup` avec les nouvelles variables archive/miroir.

## 2.25.1

**LOT 1 audit sécurité 2026 — isolation secrets par service (docker-compose).**

- **Isolation `MYSQL_ROOT_PASSWORD`** : le conteneur applicatif (`apsys-qr`) ne voit plus jamais le mot de passe root MariaDB. Auparavant, `env_file: .env` l'exposait à tous les services.
- **Nouveau `.env.db`** (service `db` seul) : MYSQL_ROOT_PASSWORD + MYSQL_USER/PASSWORD/DATABASE (bootstrap MariaDB).
- **Nouveau `.env.backup`** (service `apsys-backup` seul) : MYSQL_USER/PASSWORD/DATABASE + APSYS_BACKUP_OFFSITE_PATH — **sans** ROOT_PASSWORD (le dump n'en a pas besoin).
- **`.env.production.example` épuré** : ne contient plus de variables `MYSQL_*`; renvoi explicite vers `.env.db.example` et `.env.backup.example`.
- **`.gitignore`** : les nouveaux exemples `.env.db.example` et `.env.backup.example` sont whitelistés.
- **`.env.production.example`** : ajoute `APSYS_LOGIN_IP_ATTEMPTS_PER_WINDOW` (introduit par LOT 3 / v2.25.0).

> Cette version inclut les LOTs 3 (rate-limit composite, v2.25.0) et 1 (isolation secrets). Déployer après avoir créé `.env.db` et `.env.backup` sur la cible.

## 2.24.0

**Migrations Alembic explicites + préparation production neuve + durcissement audit (F1/F2/F4).**

> Rebasé sur la 2.23.0 (renommage des statuts du cycle de vie, déjà sur `main`).
> La 2.23.0 reste la release statuts ; cette 2.24.0 ajoute le socle Alembic par-dessus.

- **Archive append-only (backup total de la principale)** : nouvelle base `apsys_qr_archive`, alimentée par triggers `AFTER INSERT/UPDATE/DELETE` (`scripts/setup_archive_backup.py`, service `archive-setup`) + **snapshot initial** des données existantes. Chaque écriture de la principale y est recopiée ; **rien n'y est jamais supprimé** (même les lignes effacées de la principale sont conservées). Base **inaccessible depuis l'application** (triggers à definer privilégié). **Compatible Alembic** : relancer `archive-setup` après chaque `migrate upgrade` (réconcilie tables/colonnes/triggers — prouvé).
- **Restauration superadmin** : `scripts/restore_from_archive.py` (service `archive-restore`) reconstruit l'état (dernière version par `id`, hors `DELETE`, point-in-time via `--at`) dans une base **neuve** et **refuse d'écraser la principale**. Outil privilégié, jamais exposé à l'app. Validé sur le bench (suppression exclue de l'état restauré, refus de cibler la principale = exit 2). Doc : `docs/database/ARCHIVE_BACKUP.md`.
- **Migrations EXPLICITES, jamais au boot de l'app** : ajout de services Compose dédiés `migrate` (base principale) et `mirror-migrate` (base miroir), profil `tools` (jamais démarrés par `docker compose up`). L'application démarre une base déjà migrée. Plus aucun ALTER manuel dans les scripts de déploiement.
- **`alembic` en dépendance runtime** (`pyproject.toml`) : il était en dépendance *dev*, donc absent de l'image de prod — c'est ce qui le rendait « inerte » sur le NAS.
- **Source concurrente retirée** : mount `schema_mysql_v32.sql` (`docker-entrypoint-initdb.d`) supprimé du `docker-compose.yml`.
- **Sécurité par défaut** : les défauts de config `require_authentication`, `public_qr_enabled`, `public_sav_enabled` passent en *fermé par défaut* (login requis, surfaces publiques désactivées) si le `.env` les omet.

Phase 2 (production neuve) :

- **Baseline explicite `0001_initial_production_schema`** : schéma complet (20 tables) en `op.create_table` explicites, généré depuis `Base.metadata` puis revu (plus de `create_all`). Ancienne chaîne `baseline_v32 → 0007` archivée dans `docs/archive/alembic-legacy/`. `alembic check` : « No new upgrade operations detected ».
- **Plus AUCUN DDL au démarrage de l'app** : `ensure_quality_control_schema()` et ses helpers supprimés de `app/core/database.py`. Au boot, l'app **valide** le schéma en lecture seule (`app/core/schema_validation.py`) et **refuse de démarrer** si la révision n'est pas à head ou si des tables manquent.
- **Seed hors migration** : `scripts/seed_initial_reference_data.py` (idempotent par *check-then-insert*, UTF-8, sans `INSERT IGNORE` masquant), lancé via `migrate seed-reference-data`.
- **Nouvelles actions runner** : `migrate validate-schema` / `seed-reference-data`, `mirror-migrate validate-schema`.
- **Validateur de config prod** `scripts/validate_production_config.py` + modèles versionnés `.env.production.example` / `.env.public.production.example`.
- **Modèle de comptes SQL séparés** (app / migrator / mirror_writer / public_reader) : `docs/database/SQL_PRIVILEGES_MODEL.md` + template `database/provisioning/01_create_accounts.sql.example`.
- **Runbook** : `docs/PRODUCTION_FRESH_INSTALL.md` (13 étapes).
- **DDL inline miroir retiré** : `CREATE TABLE`/`ALTER` supprimés de `mirror_sync.py` et `public_assets.py`. Le schéma miroir est posé uniquement par `mirror-migrate upgrade` (`alembic/mirror`). Validé sur base miroir vierge (3 tables + `validate-schema` VALIDE).
- **Tests réparés** : `test_full_sheet_renders_pdf` (assertions fiables au lieu de chercher les serials dans les octets compressés du PDF) ; fixtures miroir adaptées (posent le schéma, le code ne le crée plus) ; stub `FakeProduct` réaligné sur le modèle (`emplacement`/`ordre_fabrication`).
- Validé end-to-end (clean-slate) : `migrate upgrade` → 0001, `validate-schema` VALIDE, `seed-reference-data` 4/8/7 puis 0/0/0 (idempotent), app *healthy* sans DDL au boot ; validate refuse une base vide (exit 1) ; ruff OK ; suites unitaires + intégration miroir/assets vertes.
- ⚠️ **Reste** : tests d'intégration base vierge isolée en CI, création effective des comptes SQL, validation depuis clone propre, commits atomiques. Voir `docs/audit/ALEMBIC_CORRECTION_AUDIT.md`.
## 2.23.5

**Fin de fabrication WEB : champs perso spécifiques au sous-ensemble (débloque le deadlock).**

- La page web Fin de fabrication (`finish.html`) affiche désormais, **par produit**, les champs perso **spécifiques** à son sous-ensemble (colonne « Champs spécifiques »), en plus des champs globaux du lot.
- La validation **collecte et enregistre** ces champs spécifiques (en plus des globaux) → un champ spécifique « obligatoire en fin de fab » n'est plus un deadlock côté web (il est saisissable). Aligné sur la règle `missing_required_labels(category_id=…)`.
- Côté serveur : la route `manufacturing_finish` expose `specific_production_by_product` et `manufacturing_finish_save` collecte les valeurs spécifiques. Pas de changement de schéma.

## 2.23.4

**Fondation serveur : champs perso *spécifiques* à un sous-ensemble (sans APK).**

- Nouvelle méthode `ProductFieldRepository.active_specific_fields(category_id, entry_stage)`.
- **Édition produit mobile** : le contexte (`helpers.py`) et la sauvegarde (`/api/mobile/product/save`) incluent désormais les champs *general* **spécifiques** au sous-ensemble (en plus des globaux) → ils s'affichent et s'enregistrent **sans nouvelle APK** (l'app rend déjà `custom_fields`).
- **Fin de fabrication mobile** : le payload expose `specific_production_fields_by_serial` / `specific_logistique_fields_by_serial` (maps par n° de série, **additifs**) et la validation collecte/enregistre les champs spécifiques (production) → prépare l'affichage par produit côté app (partie Kotlin = Codex, cf `CANAL_AUDIT_POUR_CODEX.md`).
- Aucun changement de schéma. Reste à faire : affichage par produit sur l'app (Codex + APK) et champs spécifiques sur la page web fin de fab.

## 2.23.3

**Scan : un produit déjà contrôlé (QC OK) ne renvoie plus vers le contrôle qualité.**

- `scan_status_payload` calcule désormais `next_action` selon l'**avancement** du produit (statut) au lieu de renvoyer toujours `quality_control` : après un QC OK (statut « Fiche de fin de fab ») un re-scan route vers la **fin de fabrication** ; « Produit fabriqué » hors stock → mise en stock ; « Non conforme » → fiche ; sinon contrôle qualité. Web + mobile (l'app route déjà sur `next_action`, donc **sans nouvelle APK**).

## 2.23.2

**Refactor « god files » + suppression code mort + rebrand Innled (sans changement fonctionnel).**

Réconcilié sur `main` (v2.23.1, renommage statuts préservé). Décomposition des fichiers-dieu en façades + mixins/modules par concern (responsabilité unique) :
- **Rebrand Apsys → Innled** : nom d'app, libellés, messages d'erreur, noms de fichiers exportés, docstrings, en-têtes CSS, identifiants techniques (log, cookie de session `innled_session`, cache PWA, clés localStorage). Intouché : base/user MySQL `apsys_qr`, package, préfixe d'env `APSYS_`.
- **Code mort supprimé** : templates orphelins (`rules_context`, `rules_save_bar`, `errors/404`), `rules-save-bar.js`, CSS `.err-*`, fonction `_quality_result_from_details`.
- **God files décomposés** : `repositories/product.py` (façade + `product_query`/`product_write`/`product_trash`/`product_export`/`product_mapper`/`product_field`/`product_alert`) ; `repositories/settings.py` (façade + 4 mixins `app_setting_*` + `ui_text_defaults`) ; `repositories/quality.py` (+`quality_plan`) ; `web/routes/product.py` (+`referentiel`) ; `services.py` (→ package).
- **Mutualisations** : `quality_details.py` (helpers web/api). **Fix ISP** : `selectable_categories` ajouté à `AbstractCategoryRepository`. **UoW** : `transaction()` adopté sur `api/settings` + `shortcuts_reset` (amorce).
- API publique, URLs et schéma DB **inchangés**. Validé : ruff 0 ; filet du brief (`test_product_save_service`, `test_mobile_logistique`) vert ; `ProductRepository.ship()` + sémantique statuts préservés.

Durcissement pré-production (audit consolidé) :

- **F1 — comptes SQL app/migration réellement séparés** : le service `migrate` lit désormais `env_file: [.env, .env.migrate]`. `.env.migrate` (modèle `.env.migrate.example`) surcharge `APSYS_DB_USER/PASS` avec le compte **`apsys_qr_migrator`** (DDL), pour ce seul service. Le compte applicatif (`.env`, `apsys_qr_app`, sans DDL) ne reçoit plus le mot de passe migrateur. Corrige l'échec de `migrate upgrade` sur base neuve en moindre privilège (le compte app n'a pas `CREATE/ALTER`).
- **F2 — création du premier superadmin réparée** : nouveau service `admin-cli` (profil `tools`, entrypoint `scripts/create_admin.py`). L'ancienne commande `run --rm migrate python scripts/create_admin.py` était cassée — l'entrypoint `db_migrate.py` recevait `python` comme action invalide (exit 2). Runbook mis à jour (`docs/PRODUCTION_FRESH_INSTALL.md`).
- **F4 — compte d'archive dédié, plus de fallback root** : les services `archive-setup` / `archive-restore` lisent `env_file: [.env, .env.archive]` (modèle `.env.archive.example`, compte `apsys_qr_archive_admin`) ; le fallback `:-root` du `docker-compose.yml` est supprimé (échec clair si `.env.archive` absent). Le template `database/provisioning/01_create_accounts.sql.example` crée désormais ce compte avec ses droits minimaux (`SELECT, TRIGGER` sur la principale ; `SELECT, INSERT, CREATE, ALTER, INDEX` sur l'archive ; droits de restauration sur `apsys_qr_restored`) et pré-crée la base `apsys_qr_archive`. Correction doc : le `SELECT` sur l'archive (lu par le snapshot initial) manquait dans le modèle de privilèges et `ARCHIVE_BACKUP.md`.
- **F3 — service public isolé de la base principale** : le handler d'exception de `app/public_main.py` n'appelle plus `persist_error()` (qui écrivait dans `error_logs` de la principale via `SessionLocal`) ; les erreurs publiques sont journalisées localement (stdout/fichier, traceback rédigé). Le service public ne dépend plus en rien de la base principale.
- **F6 — validation du schéma miroir au démarrage du public** : `public_main.py` reçoit un `lifespan` qui valide le schéma miroir en lecture seule et **refuse de démarrer** si le miroir est absent, non migré ou pas à head (jamais d'accès au principal). Symétrique de la validation intranet.
- **F5 — IP réelle derrière reverse proxy** : `uvicorn --proxy-headers` (intranet + public) ; derrière un proxy de confiance (`FORWARDED_ALLOW_IPS`, défaut `127.0.0.1`, jamais `*`), le rate limiter public et la liste blanche réseau intranet voient l'IP réelle du client. `FORWARDED_ALLOW_IPS` documenté dans les `.env.*.example`.
- **F7 — blocage technique des champs internes à la publication** : `clean_public_fields` et `clean_public_bundle_fields` (`app/domain/mirror_sync.py`) excluent désormais **côté serveur** tout champ marqué `sensitive`, quel que soit le réglage `public_product_sheet_settings`. Le `commentaire` interne (seul champ `sensitive`) n'est donc jamais synchronisé vers le miroir (ni fiche, ni bundle), même si un superadmin le coche — le flag n'était jusqu'ici que décoratif. Pour interdire un autre champ : le marquer `sensitive`. Test `tests/test_public_field_denylist.py`.
- **F8 — cloisonnement réseau (bind `127.0.0.1` par défaut)** : les ports intranet (`8000`) et public (`8081`) sont liés à `127.0.0.1` par défaut (`${APSYS_BIND_HOST:-127.0.0.1}` / `${APSYS_PUBLIC_BIND_HOST:-127.0.0.1}`) au lieu de `0.0.0.0` — plus d'exposition sur toutes les interfaces. Le reverse proxy du même hôte les joint en local ; un accès LAN direct se fait par override explicite de la variable. Au passage, `--proxy-headers` a été réintégré dans le `command:` de `docker-compose.public.yml` (qui écrasait le CMD du Dockerfile et neutralisait F5 sur le public). Doc : interdiction de NAT/exposition Internet du port intranet.
- **Sauvegarde — pré-câblage hors-NAS** : le service `apsys-backup` ajoute un contrôle d'intégrité (`gzip -t`), une **copie vers `/offsite`** (`${APSYS_BACKUP_OFFSITE_PATH:-./backups-offsite}`, rétention 30 j) et une remontée d'échec en stderr (avant : succès supposé, jamais d'alerte). Le dump local 7 j est inchangé. Bascule vers un vrai hôte distant (NFS/CIFS) = changer la seule variable `APSYS_BACKUP_OFFSITE_PATH`. ⚠️ Une copie sur le même disque n'est pas une sauvegarde de catastrophe : viser un autre volume/hôte + Hyper Backup externe.
- **Finition** : image MariaDB **épinglée `mariadb:11.4.12`** (compose + fixtures de test) au lieu du tag glissant `11.4` ; **`alembic check` en CI** via un test d'intégration testcontainers (`tests/test_alembic_no_drift.py`) qui migre une MariaDB réelle et **échoue si les modèles divergent** de la baseline `0001` (première exécution réelle : aucune dérive) ; scripts SQL **legacy v1.x** déplacés dans `docs/archive/sql-legacy/` (README « ne jamais exécuter » — Alembic est la seule source du schéma). `backfill_statuts_v2_23_0.sql` et `database/provisioning/` restent actifs.
- **F1 (renfort) — auto-grant MariaDB neutralisé** : l'image MariaDB accorde `ALL PRIVILEGES` à `MYSQL_USER` (= `apsys_qr_app`) sur `MYSQL_DATABASE` au 1er démarrage du conteneur `db` — le compte applicatif héritait donc du **DDL**, contournant le moindre privilège (le `GRANT` du provisioning étant additif). Le template `database/provisioning/01_create_accounts.sql.example` **révoque** désormais ce grant avant de poser les seuls droits DML (`REVOKE ALL PRIVILEGES, GRANT OPTION FROM apsys_qr_app`). Défaut révélé par la **répétition d'install neuve de bout en bout** (les tests F1 isolés provisionnaient le compte à la main, sans l'auto-grant).
- **Sauvegarde — `--single-transaction --skip-triggers`** (conséquence du correctif ci-dessus) : `apsys-backup` (et le dump manuel du runbook) dumpe désormais avec ces deux flags. Sans l'auto-grant, le compte applicatif (DML seul) n'a ni `LOCK TABLES` ni `TRIGGER`, que `mariadb-dump` exige par défaut → le dump échouait (`ERROR 1044` puis `1227`). `--single-transaction` donne un dump InnoDB cohérent avec le seul `SELECT` ; `--skip-triggers` évite le besoin du privilège `TRIGGER` (les triggers d'archive sont recréés par `archive-setup`, et l'archive append-only reste la sauvegarde de référence). Révélé par la même répétition e2e. *(Pour un dump 100 % complet : un compte `apsys_qr_backup` dédié SELECT+SHOW VIEW+TRIGGER serait l'option, non retenue ici par simplicité.)*
- **Refactor (DRY) — socle commun des runners Alembic** : le dispatch identique de `scripts/db_migrate.py` et `scripts/mirror_migrate.py` (argparse, build `Config`, current/history/upgrade/stamp, gestion d'erreur) est factorisé dans `scripts/_alembic_runner.py` (paramétré par `noun`/`script_location`/actions spéciales/garde). Chaque runner ne garde que ses spécificités (validation lecture seule, seed, garde « base miroir configurée »). **Comportement et messages strictement inchangés** — vérifié : `--help`/`history`/garde miroir hors-ligne + e2e `upgrade`/`validate-schema`/`seed` des deux runners → sorties identiques. ~50 lignes dédupliquées.

## 2.23.1

**Personnalisation fiche produit — un seul bloc « Informations standard ».**

- Le bloc des champs **natifs** (client, emplacement…) et celui des **champs perso globaux** (ex. testouille, Version) sont **fusionnés en un seul bloc**, avec **un seul bouton « Enregistrer l'affichage »** (avant : 2 sous-blocs séparés par un trait + 2 boutons). Plus cohérent visuellement.
- Les champs perso globaux restent **activables/désactivables et réordonnables** ; aucun n'est supprimé.
- **L'ajout** d'une information supplémentaire reste **uniquement par sous-ensemble** (BLOC 2), inchangé.
- Technique : extraction du partial `partials/fi_field_rows.html` (lignes de champs réutilisées) ; le formulaire du bloc poste les champs natifs ET les champs perso globaux à `/products/classes` (marqueur `save_system_fields`). Aucun changement de schéma ni de données.

## 2.23.0

**Libellés du cycle de vie produit — renommage complet (statut + emplacement).**

Nouveaux libellés métier, alignés sur le parcours réel de l'atelier :

| Avant | Après |
|---|---|
| statut `Controle qualite` | **Contrôle qualité en cours** |
| statut `Fiche fin fabrication` | **Fiche de fin de fab** |
| statut `Fin de fabrication` / `Stock` | **Produit fabriqué** |
| *(expédition : emplacement seul)* | statut **Expédié** |
| emplacement `Expedie` | emplacement **Client** |

- **Deux axes séparés** : `Stock` n'est plus qu'un **emplacement** (le produit fini *est* en stock après validation de la fiche) ; le statut final devient **Produit fabriqué**. L'expédition pose désormais **statut `Expédié` + emplacement `Client`** (avant : emplacement `Expedie` seul) via une nouvelle méthode `ProductRepository.ship()`.
- **Back** : `app/domain/constants.py` scinde statut et emplacement (`STOCK_LOCATION`, `SHIPPED_LOCATION`, `SHIPPED_STATUS`) ; logique stock/expédition mise à jour (logistique web + mobile, sauvegarde produit, candidats fiche/stock, scan QC).
- **App mobile Android** : comparaisons de statut/emplacement et fixtures démo alignées sur les nouvelles valeurs (⚠️ **recompilation + redéploiement APK requis**).
- **Données existantes** : script `database/backfill_statuts_v2_23_0.sql` (base NAS + miroir public) à exécuter une fois au déploiement. ⚠️ Déploiement **coordonné 3 systèmes** : intranet + backfill DB + release mobile.
- Aucun changement de schéma ni de dépendance.

## 2.22.2

- **Étiquettes L6008 — calage géométrique** (après tests d'impression réels) :
  - `L6008_CONTENT_X_SHIFT_PT` ramené de **4,0 → 0** : à 4 pt le contenu était décalé vers la droite et le bord droit du QR débordait de ~1,46 mm dans le vide entre deux étiquettes (hors autocollant). À 0, le QR rentre entièrement dans la cellule.
  - `L6008_PRINT_OFFSET_Y_PT` réglé à **−0,5 mm** : tout le contenu descend de 0,5 mm (le contour de cellule reste à la position Avery officielle).
  - `L6008_QR_Y_PT` désormais **centré verticalement** dans la cellule (débord égal ~0,40 mm en haut et en bas) au lieu de l'ancien −1,35 pt qui le calait trop bas.
  - Aucun changement de dépendance ni de schéma DB.

## 2.22.1

- **Fix** : le menu déroulant du sélecteur de famille était coupé par le `overflow:hidden` ajouté au bandeau (pour le filigrane NN). Filigrane désormais borné par la hauteur du bandeau (top/bottom), sans `overflow:hidden` → le menu s'affiche complètement.

## 2.22.0

**Sync SQL : épuration de l'écran.**

- **Aperçus retirés** : « Aperçu fiche publique » et « Aperçu fiche bundle publique » supprimés de la page.
- **Champs synchronisés** : on n'affiche plus le **nom technique** de la colonne (serial, product_family, custom_x, order_number…) ; seul le **libellé français** reste visible (devenu le texte principal de chaque case).

## 2.21.7

- Tableau **Traçabilité interne** : libellés (colonne bleue) en **texte blanc** ; les valeurs (fond clair) restent en noir.

## 2.21.6

- Tableau **Traçabilité interne** : colonne des libellés en **bleu bandeau** (remplace le dégradé marron/doré), **texte en noir**.

## 2.21.5

- Tableau **Traçabilité interne** : tout le tableau en bleu bandeau, **texte entièrement blanc** (libellés + valeurs).

## 2.21.4

- Formulaire d'édition produit : carte principale renommée **« Informations »**.
- Tableau **Traçabilité interne** recoloré : colonne des libellés en **bleu bandeau** (texte blanc lisible) au lieu du dégradé doré.

## 2.21.3

**Fiche produit : cohérence lecture ↔ édition.**

- **Formulaire d'édition** (`/products/create?sn=`) habillé du **même visuel** que la fiche interne : bandeau bleu avec retour, n° de série + badges **statut** et **Conforme**, sous-titre famille · sous-ensemble. L'ancien en-tête interne est retiré (titre porté par le bandeau).
- **Bouton « Demande SAV » retiré** de la fiche en lecture (`/product?sn=`) ; il ne reste que **Modifier**, qui ouvre la même fiche en mode éditable.

## 2.21.2

**Fiche produit interne refaite (`/product?sn=`).**

- Nouvelle mise en page selon le design : bandeau bleu avec **retour Produits**, **n° de série** + badges **statut** et **Conforme**, sous-titre famille · sous-ensemble.
- Colonne principale : carte **Informations** (date fab., ordre de fab., **champs perso** globaux + spécifiques du sous-ensemble avec leurs valeurs, commentaire) + carte **Contrôle qualité** (résultat global + détail par contrôle avec son statut).
- Colonne latérale : boutons **Modifier** (vers la fiche d'affectation) et **Demande SAV**, + carte **Traçabilité** (12 derniers évènements du produit, libellés FR).
- Route enrichie (détail produit, contrôle qualité, journaux, valeurs des champs perso). La **vue publique** (base miroir) est inchangée.

## 2.21.1

**Chrome : bandeau agrandi + filigrane NN, dark mode affiné, titres dédupliqués.**

- **Bandeau agrandi** (padding 34px, titre 30px) et **filigrane NN innled** en fond (`innled-watermark-nn.png`, blanc translucide) ; le logo à gauche est retiré au profit du filigrane.
- **Titres dédupliqués** : les pages non refaites (Produits, Contrôle qualité, Utilisateurs, Logistique, Fin fabrication, Générer, Corbeille, Historique, Import, Fiches, Mes raccourcis, Sync SQL, Mot de passe, Journal des bugs) n'affichent plus leur ancien titre interne — il est remonté dans le bandeau (libellé éditable conservé). Sous-titres et actions inchangés.
- **Dark mode affiné** : jetons sémantiques (succès/avertissement/erreur/info), or et liens lisibles sur fond sombre ; contraste de la topbar (pastille version, avatar, bordure) corrigé.

## 2.21.0

**Chrome unifié : bandeau bleu sur toutes les pages, logo, dark mode.**

- **Bandeau bleu commun à toutes les pages intranet** : rendu par `base.html` (logo innled + titre de la page, + sous-titre et sélecteur de famille sur les pages Règles). Auparavant réservé aux 4 pages Règles. CSS déplacé dans `shell.css` (global) ; `partials/rules_header.html` supprimé, sélecteur extrait dans `partials/rules_famsel.html`.
- **Logo innled dans le bandeau** de chaque page (cliquable → Accueil).
- **Accueil** : « Focus du jour » (message + engrenage d'édition) déplacé dans le bandeau bleu commun ; le reste du tableau de bord inchangé.
- **Mode sombre** : bouton **Sombre/Clair** dans la topbar, mémorisé par navigateur (localStorage), appliqué avant le paint (aucun flash, CSP-safe via `theme-init.js`). Thème dérivé des jetons de design (`:root[data-theme="dark"]` dans `tokens.css`) — surfaces/textes/bordures ; sidebar, bandeau navy et or de marque conservés. Premier jet, à affiner.
- **Topbar crème** confirmée sur toutes les pages (déjà globale) ; en mode sombre elle suit le thème.

## 2.20.0

**Champs spécifiques : obligatoires à leur étape (enforcement).**

- Un champ **spécifique à un sous-ensemble** marqué *Fin de production* ou *Logistique* devient **obligatoire** pour valider l'étape correspondante, au même titre que les champs globaux — côté **web** (Fin de fabrication, Logistique) et **mobile** (fin de fabrication, expédition/bundle).
- La valeur se saisit sur la **fiche produit** (mode affectation) ; si elle est vide, la validation de l'étape est bloquée avec le libellé du champ manquant.
- Repo : `required_fields(entry_stage, category_id=None)` et `missing_required_labels(..., category_id=None)` deviennent scoppés par sous-ensemble (défaut inchangé = champs globaux). Les appels Fin de fab. / Logistique / mobile passent désormais le `sous_ensemble_id` du produit.

## 2.19.0

**Fiche publique : refonte design (page 4).**

- **Page Fiche publique refaite** selon le design : bandeau navy + **sélecteur de famille**, stepper / panneau gauche / barre de sauvegarde flottante / panneau « Base publique cible » retirés ; sidebar inchangée.
- **Carte URL publique** (superadmin) épurée : champ + bouton « Enregistrer l'URL » sur une ligne, rappel « Actuellement utilisée … (depuis le .env) ».
- **Médias & ressources** (badge famille + « Ce produit ») : liste à gauche (Photo, Document technique, Vidéo, Bouton SAV) avec pastille **Affiché / Masqué**, éditeur à droite (case « Afficher sur la fiche publique », Libellé public, Fichier public stylé, Fichier actuel, vignette **Aperçu**). Master-detail réutilisé (CSP-safe, sans inline-JS).
- **Aperçu de la fiche publique** (badge « Portée globale ») affiché en **cartes** (Numéro de série / Produit / Sous-ensemble / Client …).
- Barre d'actions : **Enregistrer la fiche publique** + **Voir le site public** (vers l'URL publique effective).
- Aucun changement back-end : routes `/settings/public-product-sheet` et `/settings/public-base-url` inchangées.

## 2.18.0

**Règles QC : refonte design (page 3).**

- **Page Règles QC refaite** selon le design : bandeau navy + **sélecteur de famille** (comme les autres pages Règles), stepper retiré (nav par sidebar), sidebar inchangée.
- **Sélection de la cible par chips** : « Produit complet » (portée famille, commune à tous les sous-ensembles) + une chip par **sous-ensemble**. La cible sélectionnée affiche son **plan QC** (étapes & contrôles) ; défaut = Produit complet.
- **Cartes d'étape** conformes à la maquette : badge n° d'étape, titre, « Ordre d'exécution … validée avant de passer à la suite », pastille « N contrôle(s) », tableau (Ordre ét. / Nom étape / Contrôle / Ordre ctrl / Bloquant / Action).
- **Ajout granulaire** : « + Ajouter un contrôle » dans chaque carte d'étape et « + Ajouter une étape QC » (avec son premier contrôle), via disclosures natives (CSP-safe). Tout est enregistré d'un coup avec **« Enregistrer le plan »** — le back-end accepte désormais plusieurs ajouts par enregistrement (un nouveau contrôle par étape + une nouvelle étape).
- Route `/settings/quality-controls` : nouveau paramètre `category_id` (cible affichée) propagé dans les redirections d'enregistrement/suppression.

## 2.17.1

**Fiche interne — ajustements après revue (retours PO).**

- **Ajout d'information retiré du bloc global** : on ne crée plus d'« information standard » hors sous-ensemble. L'ajout (`+ Ajouter une information`) n'apparaît désormais que sur un **sous-ensemble** sélectionné. Le bloc global ne montre les anciens champs globaux que s'il en reste à gérer (affichage/ordre).
- **Chips de sous-ensembles agrandies** à la même taille que les boutons d'action (hauteur 46 px, même police/rayon que `Enregistrer`).

## 2.17.0

**Fiche interne : refonte design (page 2) + champs spécifiques par sous-ensemble.**

- **Nouveau : champs propres à chaque sous-ensemble.** En plus des « Informations standard » (globales, communes à tous les sous-ensembles), chaque sous-ensemble peut avoir ses **propres champs**. Modèle : colonne `product_custom_fields.category_id` (NULL = global, sinon = sous-ensemble), FK `ON DELETE CASCADE`. Migration Alembic `0006` + schéma SQL d'init mis à jour.
- **Page Personnalisation fiche interne refaite** selon le design : bandeau navy + **sélecteur de famille**, bloc **Informations standard** (badge *Portée globale*), nouveau bloc **Informations spécifiques** (badge *Par sous-ensemble*) avec **chips de sous-ensembles** ; l'**aperçu live** combine champs globaux + spécifiques du sous-ensemble choisi. Stepper retiré (nav par sidebar) ; sidebar inchangée.
- Repo `ProductFieldRepository` : `active_fields(entry_stage, category_id)` (global, ou global+spécifique d'un sous-ensemble), `global_fields()`, `fields_for_category()` ; `add(category_id)`. `table_fields()` reste global. Comportement existant inchangé (tous les champs actuels sont globaux).
- **Champs spécifiques : même logique d'étape que les standards** (Fiche générale / Fin de production / Logistique) — sélecteur d'étape rétabli sur le bloc spécifique.
- **Saisie + affichage** des champs spécifiques sur la **fiche produit** (`/products/create` mode affectation) : un produit affiche, en plus des champs globaux, les champs propres à son sous-ensemble (section « Informations spécifiques ») ; sauvegarde via `/admin/save`.
- **Défaut famille** : les pages Règles n'ouvrent plus « Article non créé » par défaut mais la 1ʳᵉ vraie famille (`resolve_rules_family_context`).
- **Fix** : un champ d'étape *Logistique* n'apparaît plus sur la page **Fin de fabrication** (le template `manufacturing/finish.html` affichait à tort les champs logistiques dans le sous-bloc « Mettre en stock »). Les champs logistiques ne sont plus rendus sur Fin de fabrication.
- À suivre : enforcement « champ obligatoire à l'étape » pour les champs spécifiques (production/logistique) sur les validations Fin de fab. / Logistique / mobile.

## 2.16.1

**Référentiel — ajustements après revue (retours PO).**

- **Sélecteur « Famille de produit » retiré** du bandeau (doublon inutile sur cette page ; le partial `rules_header.html` le rend désormais conditionnel via `rules_header_family_select`).
- **Filtre produit/sous-ensemble retiré** (et `referentiel.js` supprimé).
- **« Article non créé » verrouillé** : catégorie système non dépliable pour gestion, aucun ajout de sous-ensemble (garde sa logique de sélection par l'opérateur).
- **Carte « Sous-ensembles sans produit » retirée** (plus de sous-ensemble hors produit).
- **Bandeau navy : titre + sous-titre forcés en blanc** (battait la règle globale `body:not() h1` qui les rendait sombres/illisibles).

## 2.16.0

**Refonte de la page Référentiel produits (mode catalogue) selon le nouveau design.**

- **Bandeau navy commun aux pages Règles** (`partials/rules_header.html`) : titre + sous-titre (`ui_edit`/`ui_help`) et **sélecteur de famille** déroulant (dropdown natif `<details>`, navigue dans l'onglet courant). Pleine largeur (annule le padding de `.page-content`).
- **Liste accordéon des produits** : chaque produit est une carte dépliable (`<details>`, la famille sélectionnée est ouverte). Aperçu : avatar, nom, « N sous-ensembles · réf. NOM », bouton **Déplier**.
- **Sous-ensembles en chips** (nom + croix de suppression) + champ « Ajouter un sous-ensemble ». **Renommer / Supprimer le produit** via un tiroir (`<details>`).
- **Carte « Créer un produit »** (accent or) en tête + **filtre client** (`referentiel.js`) sur nom de produit et de sous-ensemble.
- **Stepper retiré** de la page (navigation entre pages Règles via la sidebar). Le **mode affectation** (`?sn=`) est inchangé. Sidebar et menus inchangés.
- Aucun changement back-end : réutilise les routes catalogue existantes (`/products/categories`, `…/delete`, `/products/families/delete`) et le contexte `resolve_rules_family_context`. Marqueurs `ui_edit`/`ui_help` (engrenage) préservés.

## 2.15.0

**Textes explicatifs : modifiables ET masquables (admin/superadmin via l'engrenage).**

- Nouveau helper de template **`ui_help(key, default)`** : un texte explicatif éditable (crayon, comme un libellé) **et masquable** (œil 👁 dans l'engrenage).
- **Masquage global et réversible** : un admin masque un texte explicatif → invisible pour **tout le monde** ; en mode personnalisation, l'admin le revoit en grisé/barré et peut le réafficher. Stockage `ui_hidden_texts` (clé app_settings), endpoint `POST /api/ui-text/visibility`.
- **44 textes explicatifs convertis** en `ui_help` sur 18 pages (sous-titres de page, aides, hints, intros, légendes). Les libellés/badges (nav, boutons, colonnes, badges de portée) restent en `ui_edit` (renommables mais non masquables).
- JS : l'engrenage affiche un œil à côté du crayon pour les textes `data-ui-help` ; CSS `.ui-hide-eye` / `.is-help-hidden`.

## 2.14.0

**Renommage des libellés repensé (engrenage) + libellés globaux.**

- **Édition par crayon** : en mode personnalisation (engrenage), admin/superadmin voient un **crayon ✏️ à côté de chaque libellé** ; cliquer sur le crayon rend *ce* libellé éditable (au lieu de rendre tous les libellés éditables d'un coup). Sauvegarde inchangée (`POST /api/ui-text`).
- **Libellés globaux** : un renommage par un admin/superadmin s'applique désormais **à tout le monde** (le rendu n'applique plus la cascade par rôle / par utilisateur — `_load_ui_texts` renvoie les libellés globaux).
- **Suppression des pages de libellés par rôle et par utilisateur** : routes `/settings/libelles-roles` et `/mes-libelles`, templates associés, liens de navigation et router retirés.
- **Opérateur** : conserve la personnalisation du tableau produit (colonnes), des modules et des raccourcis ; il ne peut plus renommer les libellés (aucun libellé éditable ne lui est exposé).
- Note : les helpers de cascade rôle/utilisateur de `AppSettingRepository` (`resolved_ui_texts`, `set_role_ui_texts`, `set_user_ui_texts`…) ne sont plus appelés (à élaguer dans un lot ultérieur).

## 2.13.0

**Suppression des modules CMS (intranet + site public).**

- Retrait complet du **CMS site intranet** (`/cms/intranet`) et du **CMS site public** (`/cms/public`) — jugés inutiles. Supprimés : routes `web/routes/cms.py`, templates `templates/cms/`, `static/js/cms-editor.js`, `static/css/pages/cms.css`, repo `repositories/cms.py`, modèles `CmsContent`/`CmsMedia`, liens de navigation, raccourcis CMS, création des tables au démarrage.
- La fonction « masquer un numéro de série du site public » (`cms_public_hidden_serials`) est retirée, y compris son filtrage dans `MirrorSyncService` (la sync miroir ne filtre plus de numéros masqués).
- Migration Alembic `0005_drop_cms_tables` : `DROP` des tables `cms_contents` / `cms_media`.
- **Non touché** : `/settings/public-product-sheet` (configuration réelle des fiches publiques QR) et l'outil de personnalisation (engrenage).

## 2.12.1

**Correctif : erreur 500 sur les pages de libellés (CMS natif).**

- `GET /settings/libelles-roles` et `GET /mes-libelles` renvoyaient une 500 (`TypeError: 'builtin_function_or_method' object is not iterable`). Cause : les templates itéraient `group.items` où `group` est un dict — Jinja résolvait `.items` comme la **méthode** `dict.items` au lieu de la clé. Corrigé en accès explicite `group['items']` dans `role_ui_texts.html` et `user_ui_texts.html`. Détecté sur le banc de test local.

## 2.12.0

**Historique des contrôles qualité + durcissement d'audit.**

- **Historique QC (audit A27)** : nouvelle table `controles_qualite_historique` (append-only). `controles_qualite` ne gardait qu'une ligne par numéro de série — un re-contrôle écrasait le précédent sans trace. Désormais chaque enregistrement (`event="saved"`) et chaque réinitialisation (`event="reset"`, instantané pris **avant** l'écrasement) est conservé. Affiché dans **Historique produit** (`/products/history`), panneau « Historique contrôles qualité », du plus récent au plus ancien. Le nettoyage « reset test » (`delete_history` / `delete_all_history`) efface aussi l'historique correspondant. Révision Alembic `0004` + filet de création au démarrage.
- **Index `emplacement` (A18)** : `idx_serial_number_emplacement` (filtres stock). Révision Alembic `0003`.
- **Perf liste QC (A13)** : `quality_candidates` pousse tout le filtre métier en SQL (plus de post-filtre Python sur `limit×2`).
- **Mutualisation web/mobile (A09 phase 1)** : validation de passage en stock partagée via `ProductSaveService.resolve_stock_transition` (mêmes contrôles et messages web + mobile). Phase 2 (cœur upsert) : fondation `ProductSaveCommand` / `persist` + filet testcontainers, câblage des routes à venir.
- **Migrations base miroir (A15)** : environnement Alembic dédié `alembic/mirror/` + runner `scripts/mirror_migrate.py` (le DDL des tables miroir sort du runtime ; filet inline conservé en transition).
- **Intervalle de sync miroir configurable (A24)** : `APSYS_MIRROR_SYNC_INTERVAL_HOURS` (défaut 24 h, plancher 60 s) au lieu d'un délai codé en dur.
- **Nettoyage CSS (A25)** : `compatibility.css` élagué (44 alias morts retirés, 41 encore utilisés conservés).
- **Doc sécurité (A10)** : `/api/product` documenté — accès anonyme uniquement si `require_authentication=false` ET `public_qr_enabled=true` (défaut : login requis).
- **Fix verrou SAV public** : `sav.py` lit `public_sav_enabled` / `require_authentication` par requête (plus de settings figé à l'import).

## 2.11.0

**Logistique mobile — parité complète avec le web + endpoint contexte.**

- **Nouveau `GET /api/mobile/logistique/context?sns=...`** : retourne pour un lot de sériels les produits, les champs fixes logistique (labels, options), les champs personnalisés logistique affichés (doublons de champs système exclus), et les valeurs déjà enregistrées par produit. L'app Android l'appelle avant d'afficher l'écran logistique.
- **`POST /api/mobile/bundle/create` — comportement aligné web** : crée le bundle *puis* passe tous les produits en `Expedie` (avant seul le bundle était créé). La réponse inclut désormais `shipped` (nombre de produits expédiés) et `public_url`.
- **Validation logistique unifiée (`_prepare_mobile_logistique_action`)** : tronc commun bundle + ship — numéro de commande obligatoire, application de tous les champs fixes logistique (batch → ligne) et de tous les champs personnalisés logistique, `db.flush()` + vérification parité web (`_missing_all_logistique_fields`) puis `db.rollback()` si champ manquant. Tous les champs affichés sont obligatoires (champs fixes *et* personnalisés), identique au comportement web v2.4.0.
- **Compatibilité ascendante** : `order_number` prioritaire, `label` lu en fallback (ancienne app 0.9.22). Champs envoyés par lot (`system_fields`, `custom_fields`) ou par ligne (`items[].system_fields`, `items[].custom_fields`).
- **Fix robustesse** : extraction des sériels dans `_prepare_mobile_logistique_action` via `_mobile_serials()` (gère array JSON *et* string CSV) — cohérent avec `GET /mobile/logistique/context`.
- **Tests** : `tests/test_mobile_logistique.py` (3 tests, pattern no-lifespan SQLite) — contexte filtre les doublons de champs système, ship applique `system_fields.client`, bundle bloque si champ manquant puis expédie quand tout est rempli.
- **Android 0.9.23** : `logisticsContext()`, `SystemFieldDto`, `MobileLogisticsContextResponse`, nouveaux champs `BundleCreateRequest`/`ShipRequest`, champ `shipped` dans la réponse bundle. `versionCode` 33.

## 2.10.0

CMS natif (Lot 4) — **retrait contrôlé de Directus** (app uniquement ; commandes NAS ci-dessous).

- **`config.py`** : champ `directus_admin_url` (+ variables d'env `APSYS_DIRECTUS_ADMIN_URL` / `DIRECTUS_ADMIN_URL`) supprimés. La variable d'env sera ignorée si elle subsiste dans un `.env` existant.
- **`templating.py`** : injection de `directus_admin_url` dans le contexte de base retirée (+ import `get_settings` devenu inutile retiré).
- **`web/routes/cms.py`** : référence `settings.directus_admin_url` retirée du contexte rendu et docstring mis à jour.
- **`templates/cms/intranet.html`** : bloc `{% if directus_admin_url %}` (bouton « Ouvrir Directus ») supprimé.
- **Docs archivées** : `docs/DIRECTUS_CMS_COLLECTIONS.md` et `docs/DIRECTUS_CMS_DEPLOYMENT.md` déplacés dans `docs/archive/` (conservés pour référence, non utilisés).
- **NAS (commandes à exécuter manuellement — non exécutées par l'agent)** :
  1. Sauvegarde à froid : `docker compose -f docker-compose.directus.yml stop && tar czf backups/directus-migration/$(date +%F)/directus-full.tar.gz directus/ .env.directus`
  2. Dump SQL : `docker exec apsys-directus-db sh -c 'mariadb-dump -uroot -p"$MARIADB_ROOT_PASSWORD" apsys_directus_cms' > backups/directus-migration/$(date +%F)/directus_cms.sql`
  3. Retrait du stack : `docker compose -f docker-compose.directus.yml down`
  4. Retirer `DIRECTUS_ADMIN_URL` du `.env` de l'app QR si présent (sinon ignoré).

## 2.9.0

CMS natif (Lot 3) — **filtrage des widgets de page par permissions effectives de l'utilisateur**.

- **`MODULE_REQUIRED_ROLES` (domaine pur)** : registre de restrictions par rôle ajouté à `PageModuleLayoutRepository`. Miroir des protections de routes existantes — les pages déjà protégées (catalogue, génération/gestion de sériels, réglages QC, utilisateurs) ont leurs modules assortis des mêmes rôles requis (`ADMIN_ROLES` ou `superadmin` uniquement).
- **`allowed_for_role(page, role)`** : nouvelle classmethod qui retourne le sous-ensemble de modules accessible pour un rôle donné. Module absent du registre de restrictions = accessible à tous les rôles. `role=None` = rétrocompatibilité totale (aucun filtrage).
- **`default_layout(page, role=None)`, `validate_layout(page, raw, role=None)`, `get_layout(user_id, page, role=None)`, `save_layout(user_id, page, raw, role=None)`** : chaque méthode propage le rôle pour garantir qu'un utilisateur ne voit que les modules qui lui sont autorisés, y compris lors du chargement d'un layout persisté après un changement de rôle.
- **Correction bug « wipe on unknown »** : un module inconnu ou inaccessible dans un layout persisté est désormais **ignoré silencieusement** (plus de remise à zéro de toute la personnalisation de l'utilisateur). Seul un format invalide (pas une liste) déclenche encore une erreur fatale.
- **API `/api/page-layout`** (get / save / reset) : les trois endpoints transmettent désormais `user.role` au repo — le layout retourné ne peut plus contenir de module hors portée du rôle.
- **Tests** : `tests/test_layout_modules.py` (16 tests purs, sans base) — filtrage par rôle, défaut vide pour rôle non autorisé, skip silencieux module inconnu/doublon/inaccessible, erreur fatale sur format invalide, rétrocompatibilité `role=None`.

## 2.8.0

CMS natif (Lot 2a) — **hiérarchie de libellés d'interface** (défaut < global < rôle < utilisateur).

- **Libellés personnels par utilisateur** : chaque utilisateur connecté renomme pour lui-même les libellés de l'interface via la page **« Mes libellés »** (`/mes-libelles`), ou restaure les valeurs héritées. Les libellés résolus suivent la priorité **défaut APSYS < global (admin) < rôle < utilisateur** (mission §5). La **clé technique reste stable** : seule la valeur affichée change ; routes, permissions et exports continuent d'utiliser les clés internes.
- **Résolution en cascade centralisée** : nouveau domaine pur `app/domain/ui_texts.py` (fusion + validation par liste blanche de clés) ; `AppSettingRepository.resolved_ui_texts(user, role)` assemble les couches et **met en cache le résultat par (rôle, utilisateur)** avec le même TTL que la base globale, purgé à toute écriture. Le rendu (`templating.render`) passe désormais l'utilisateur → un libellé personnalisé s'applique partout.
- **Sans nouvelle table ni migration** : la surcouche rôle vit dans `app_settings` (clé `ui_texts_role:<role>`), la surcouche utilisateur dans la table existante `user_dashboard_layouts` (page `user_ui_texts:labels`).
- **Édition des libellés par rôle (admin)** : le superadmin définit des libellés propres à un rôle via **« Libellés par rôle »** (`/settings/libelles-roles`) — ils priment sur le global et restent surchargeables par chaque utilisateur (Lot 2b).
- **Compatibilité totale** : sans aucune surcouche, le comportement est identique aux libellés globaux actuels.
- **Tests** : `tests/test_ui_texts.py` (8 tests purs) — ordre de cascade, clé inconnue ignorée, valeur vide/bornée, retour à la valeur héritée.

## 2.7.0

CMS natif (Lot 1) — **raccourcis personnels du tableau de bord** (première brique du remplacement de Directus par une personnalisation native).

- **Raccourcis personnels par utilisateur** : chaque utilisateur compose sa barre de raccourcis sur le tableau de bord (`/admin`) — ajouter/retirer, renommer, réordonner, masquer, puis restaurer les valeurs par défaut, via la page **« Mes raccourcis »** (`/raccourcis`). Les préférences persistent après déconnexion/reconnexion.
- **Registre officiel sécurisé** : les raccourcis proviennent d'une **liste blanche** (`app/domain/shortcuts.py`, domaine pur) — clé technique stable → nom de route → permission → libellé par défaut → icône. **Aucune URL libre** : l'utilisateur ne choisit qu'une clé du registre ; le serveur revalide systématiquement (clé connue, droits effectifs du rôle, libellé borné et échappé). Un raccourci devenu hors droits est **filtré automatiquement**.
- **Sans nouvelle table ni migration** : les préférences réutilisent la table existante `user_dashboard_layouts` (préfixe `user_shortcuts:`), comme les dispositions de modules et de colonnes. Les chemins sont résolus par **nom de route** (`request.url_path_for`), jamais en dur.
- **Tests** : `tests/test_shortcuts.py` (18 tests purs, sans base) — intégrité du registre, filtrage par rôle, validation (clé inconnue / URL ou HTML injecté / doublon / bornes), résolution d'affichage, retrait automatique d'un raccourci inaccessible.

## 2.6.1

Recalage des étiquettes série L6008 sur le gabarit Avery officiel.

- **Grille dérivée du gabarit officiel (en mm)** : toute la géométrie L6008 est désormais calculée à partir des valeurs exactes du fichier Avery `Avery-Etiquette-L6008.avery`, regroupées dans un dictionnaire unique `AVERY_L6008_MM` (`app/domain/labels/geometry.py`) : page 210×297 mm, 7×27, étiquette 25,4×10 mm, marge gauche 8,48 mm, marge haute 13,50 mm, pas 27,94×10 mm, gouttière 2,54 mm. Plus aucune constante de grille codée en points en dur — une seule source de vérité, en métrique. Le PDF fait exactement une A4 (impression à 100 %).
- **PDF = gabarit pur, calage côté imprimante** : le PDF n'encode plus aucun décalage propre à une imprimante (offset de calage remis à **0** — `L6008_PRINT_OFFSET_X/Y_PT` dans `geometry.py`). Le décalage de registration résiduel (~0,6 mm sur la Konica Minolta bizhub C258) se règle désormais dans l'imprimante via la fonction **« Image Shift / Décalage image »** du pilote — exactement comme l'assistant de calibrage d'Avery (même gabarit officiel + calibrage par machine). Les deux constantes restent disponibles si l'on devait un jour recaler dans le PDF lui-même.
- **Tests** : grille vérifiée contre les valeurs officielles + offset de calage à zéro (gabarit pur) + garde « aucune étiquette ne sort de la page » (`tests/test_labels_geometry.py`).

## 2.6.0

Fiches de fin de fabrication **persistées, consultables et recherchables** : la validation crée automatiquement la fiche (web **et** mobile).

- **« Valider la fiche fin de fabrication » crée désormais la fiche PDF** : en un seul geste, la validation enregistre le statut/OF/date/champs **et** persiste une *fiche de fin de fabrication* (snapshot du lot réellement validé). Produit seul **ou** par lot. Le bouton « Fiche PDF » séparé est supprimé (fusionné). Blocage inchangé : OF + date + champs obligatoires de *Personnalisation fiche interne* requis avant validation.
- **Nouvel onglet « Fiches de fin de fabrication »** (`/fin-fabrication/fiches`) : liste + **recherche** (n° de fiche `FAB-xxxxxx`, ordre de fabrication, n° de série produit, date, auteur), ouverture du **PDF régénéré** à la demande, suppression réservée aux administrateurs.
- **Fiche fidèle sans stocker le binaire** : la table `manufacturing_sheets` fige un instantané JSON (colonnes = champs « production », lignes = produits avec **famille + sous-ensemble** + valeurs). Le PDF est **régénéré** depuis cet instantané → reste fidèle même si la configuration des champs change ensuite. Schéma auto-appliqué (`ensure_quality_control_schema`, `CREATE TABLE IF NOT EXISTS`) + `database/upgrade_manufacturing_sheets_v2_6_0.sql`.
- **PDF enrichi** : recapitulatif A4 **groupé par famille** (esprit « une feuille par famille » du classeur Excel), nom du **sous-ensemble** par produit, **colonnes dynamiques** pour les champs production, et **logo Innled** de l'application dans le bandeau (à la place du logo Excel).
- **Parité mobile** : `POST /api/mobile/manufacturing/save` crée aussi la fiche côté serveur (la consultation/recherche se fait sur l'intranet).
- **Tests** : `tests/test_manufacturing_sheets.py` (création seule + lot, régénération depuis l'instantané, recherche, parité mobile, droits, suppression admin).

## 2.5.1

Isolation complète de l'easter egg T-Rex hors de l'application publique (durcissement, aucun impact métier).

- **Easter egg désormais 100 % intranet** : la logique JS (auparavant dans le `app/static/js/app.js` partagé) est extraite dans des assets internes dédiés `app/static_internal/easter-egg.js` + `easter-egg.css`, et le GIF est déplacé de `app/static/media/t-rex.gif` vers `app/static_internal/media/t-rex.gif`. Ces assets sont servis via un montage **`/internal-static` présent uniquement sur l'app intranet** (`app/main.py`) et chargés **seulement pour les pages authentifiées** (`partials/easter_egg.html` inclus sous le garde `{% if user %}` de `base.html`). `?egg=1` ne déclenche donc plus rien côté public.
- **Absence physique côté image publique** : le `Dockerfile` passe en multi-étapes ; l'étage `public` **supprime physiquement** `app/static_internal/` (l'étage `intranet` reste la cible par défaut, build intranet inchangé). `docker-compose.public.yml` cible `target: public`. Même avec une ancienne URL connue, le public obtient un **404** (`/static/media/t-rex.gif`, `/internal-static/...`).
- **Service worker** : `t-rex.gif` retiré de l'`APP_SHELL` de `app/static/sw.js` et `CACHE_VERSION` bumpé (`v13`) pour purger les caches publics existants.
- **Tests** : `tests/test_easter_egg_isolation.py` vérifie les 404 publics, l'absence de toute référence (`egg`/`easter`/`t-rex`) dans les pages/templates publics, le service worker et `public_main.py`, et la disponibilité du GIF côté intranet.

## 2.5.0

Suppression des bundles (réservée aux administrateurs) + contrôle de l'exposition publique du numéro de commande dans la synchronisation SQL.

- **Suppression d'un bundle** : nouvelle action **admin** (`POST /logistique/bundle/{serial}/delete`, rôles `ADMIN_ROLES`, CSRF + confirmation). Elle supprime le **regroupement** (ligne `bundles` + `bundle_items`) **sans toucher aux produits** : ceux-ci restent à leur statut/emplacement courant (p. ex. `Expedie`). `BundleRepository.delete_bundle()`. Boutons « Supprimer » sur la **fiche bundle** (`logistique/bundle.html`) et dans la **liste Produits → Bundles** (`product/list.html`), visibles uniquement pour les administrateurs. La fiche bundle **publique** correspondante disparaît à la **prochaine synchronisation miroir** (la sync fait un remplacement complet de la table).
- **Numéro de commande exposable au choix** : le n° de commande du bundle (`bundles.label`) s'affichait sur la fiche bundle **publique** sans aucune option de contrôle dans la page **Sync SQL**. Nouveau réglage `bundle_show_order_number` (case à cocher dans la section bundle de `settings/mirror_sync.html`, **activé par défaut** = comportement inchangé). Décoché, le numéro de commande n'est plus écrit dans le miroir public (ni colonne `label` ni payload) → la fiche bundle publique ne l'affiche plus, à la prochaine synchronisation. (`mirror_sync.py`, `repositories/settings.py`, `web/routes/settings.py`).

## 2.4.0

Refonte du volet d'expédition logistique (rail d'actions à droite, champs tous obligatoires, fusion de l'enregistrement dans les actions) + accès direct aux bundles depuis l'onglet Produits.

- **Rail d'actions à droite** (`logistique/index.html`) : le tableau de stock occupe la colonne gauche ; à droite, un **rail collant** regroupe le récap de **sélection en direct** (produits cochés, retrait au clic), le **numéro de commande**, les **champs fixes / valeurs communes** à appliquer, un indicateur de complétude live, puis les boutons. JS CSP-safe `app/static/js/logistique-rail.js` ; les contrôles du tableau et du rail partagent le même formulaire via l'attribut `form="logiForm"` (pas de formulaires imbriqués).
- **Bouton « Enregistrer champs » supprimé** : sa fonction est **fusionnée dans les deux actions**. *Créer un bundle* et *Expédier sans bundle* enregistrent d'abord les champs (système + personnalisés), puis exécutent l'action. Tronc commun `_prepare_logistique_action()` dans `app/web/routes/logistique.py`.
- **Création de bundle → statut Expédié** : créer un bundle passe désormais aussi les produits en `Expedie` (comme l'expédition simple), via `set_emplacement`.
- **Tous les champs affichés obligatoires (validation bloquante serveur)** : pour les deux actions, il faut une sélection, le **numéro de commande** ET **chaque champ affiché** du volet (système + personnalisés). Sinon l'opération est refusée avec la liste des champs manquants (`_missing_all_logistique_fields`, plus seulement les champs marqués « requis »). L'indicateur live du rail guide la saisie ; le serveur reste l'autorité (gère lot vs valeur par ligne). Boutons aux **couleurs conservées** (vert / or) et toujours visibles.
- **Accès aux bundles depuis l'onglet Produits** : nouveau bouton **« Voir les bundles »** (`/products?view=bundles`) qui bascule la liste vers les bundles (n° · commande · nb produits · date · lien détail) sans passer par Logistique. Route `products` étendue (`view`), `BundleRepository.list_bundles`.

## 2.3.0

Recalibrage du générateur d'étiquettes Avery L6008 (QR plus grand et fiable, grille fidèle au gabarit) + choix du nom produit dans une liste de familles ou en saisie libre.

- **QR code nettement agrandi et fiabilisé** : la boîte QR passe de **6,77 mm à 10,80 mm** (mesure exacte du gabarit de référence : 30,625 pt, à x = 65,5 pt / 37,432 pt du haut pour la 1re cellule). Le QR reste **vectoriel** (jamais bitmap, jamais redimensionné après coup), avec **zone de silence ≥ 4 modules** et un **fond blanc explicite**. À 6,77 mm un module faisait ~0,23 mm (sous le seuil de lisibilité 0,25 mm) ; à 10,80 mm il est à ~0,37 mm. Garde-fou : si l'URL encodée est trop longue pour rester lisible, la génération **lève une erreur explicite** plutôt que produire une étiquette douteuse (`LabelDataError`).
- **Grille fidèle au gabarit** : pas horizontal **79,2 pt** (et non 28 mm arrondis), pas vertical 28,34646 pt (10 mm), 7 colonnes × 27 lignes = **189 emplacements**, lecture gauche→droite puis haut→bas, **sans décalage cumulatif** sur les colonnes/lignes. Le numéro imprimé et le numéro encodé proviennent toujours de la même source (identiques).
- **Typographie alignée sur la référence** : la référence est composée en Arial ; le rendu utilise **Liberation Sans** (clone métriquement identique, libre), installée via le paquet `fonts-liberation` dans l'image Docker, avec **repli automatique sur Helvetica** si absente. Le nom produit s'ajuste sur une seule ligne (réduction légère puis troncature) pour **ne jamais mordre sur le QR** ni les pictogrammes.
- **Nom produit = liste des familles OU saisie libre** : sur la page « Générer des numéros », le champ texte libre du nom imprimé devient un champ avec **liste déroulante des familles produit** (`<datalist>`, conforme CSP) tout en autorisant la **saisie libre**. Le symbole `®` est ajouté automatiquement (de façon idempotente), comme sur le gabarit.
- **Séparation des responsabilités** : l'ancien fichier `app/domain/labels.py` devient un paquet `app/domain/labels/` — `geometry.py` (constantes/coordonnées, sans reportlab), `qr.py` (QR vectoriel + contrôle de lisibilité), `fonts.py` (polices), `renderer.py` (planche L6008), `documents.py` (fiche de fin de fabrication + bundle J8165), `serials.py` (préparation des données), `validation.py` (contrôles de non-régression). Les imports publics (`serial_labels_pdf`, `manufacturing_finish_sheet_pdf`, `bundle_label_pdf`) restent inchangés ; l'endpoint, le nom de fichier PDF et le flux UI ne changent pas. Le QR du bundle réutilise le rendu vectoriel central.
- **Tests** : `tests/test_labels_geometry.py` — géométrie (7×27×189, 1er/dernier QR, absence de dérive et de débordement, QR > 10 mm), données (189 serials uniques, affiché == encodé), garde-fou de densité QR, et rendu PDF (planche complète, nom long, planche vide). Les tests de rendu se *skippent* proprement si reportlab/qrcode sont absents.

## 2.2.0

Fiche interne : tableau unique « Informations standard » (maquette v2 — bascules + aperçu live) et champs obligatoires par étape (web + mobile).

- **Tableau unifié « Informations standard »** : la page « Personnalisation fiche produit interne » présente désormais un seul tableau en **deux colonnes** (maquette `apsys-qr-regles-maquette-v2`) — à gauche la liste des champs, à droite l'**aperçu de la fiche mis à jour immédiatement**. Les informations standard natives (numéro de série, produit, statut, client, date/ordre de fabrication) restent **verrouillées** (fonctionnement inchangé : seuls leurs choix rapides et leur étape de saisie sont modifiables). On peut **ajouter de nouvelles informations standard** sur le même principe que les anciennes « complémentaires » : nom, étape de remplissage (*fiche générale / logistique / fin de fabrication*), éléments d'un menu déroulant (sinon **champ libre** par défaut).
- **Bascule afficher/masquer par champ** (réintroduite, comme la maquette) : chaque champ ajouté a un interrupteur « afficher sur la fiche interne » (= `is_active`). Un champ masqué n'apparaît pas sur la fiche et n'est pas exigé. Les champs natifs verrouillés restent toujours visibles. Front : input caché `field_active_<id>` (1/0) synchronisé par la bascule ; back : lecture dans `ProductCatalogService.save_attribute_classes()` (fin du forçage `is_active=True`).
- **Ordre par glisser-déposer** : les champs ajoutés se réordonnent à la souris (poignées), le `sort_order` est renuméroté côté client (`field_order_<id>`). JS externalisé conforme CSP : `app/static/js/attributes-sheet.js`.
- **Champs obligatoires par étape (web ET mobile)** : un champ rattaché à l'étape **Fin de fabrication** ou **Logistique** doit être rempli pour valider l'étape correspondante. Règle métier dans `ProductFieldRepository.required_fields()` / `missing_required_labels()`. Points de blocage :
  - *Fin de fabrication* (étape `production`) → `POST /fin-fabrication/save` (web) et `POST /mobile/manufacturing/save` (mobile).
  - *Logistique* (étape `logistique`) → à l'**expédition** et à la **création de bundle** (web `/logistique/ship`, `/logistique/bundle/create` ; mobile `/mobile/ship`, `/mobile/bundle/create`), au même endroit que le contrôle « client » existant. L'entrée en stock n'est pas bloquée (les champs logistiques se remplissent ensuite).
- **Normalisation démarrage** : `core/database.py` ne force plus `is_active=1` (sinon un champ masqué volontairement réapparaîtrait à chaque redémarrage) ; seul `show_in_table=1` reste normalisé (les colonnes se règlent dans l'onglet Produits).
- **Libellés** : `DEFAULT_UI_TEXT_GROUPS` mis à jour (titre du tableau → « Informations standard », aperçu, nouveaux libellés de bascule/étapes/aide), en ASCII. Cache-bust `pages/products.css?v=2.2.0`.

## 2.1.3

Correctif d'encodage global (accents/mojibake) + correctif de mise en page de la page de connexion.

- **Accents corrompus (mojibake) dans toute l'application** : 26 templates contenaient des chaînes en double encodage UTF-8 (octets UTF-8 relus en cp1252 puis ré-encodés en UTF-8) → affichage de `Ã©` au lieu de `é`, `contrÃ´le qualitÃ©`, `Â·`, box-drawing `â”€` dans les commentaires, emoji `ðŸ”’`, etc. Réparation par remappage des séquences mojibake vers leurs octets d'origine puis décodage UTF-8 strict (ne touche ni l'ASCII ni les accents déjà corrects) : **603 remplacements** sur 26 fichiers, 0 séquence restante. Les sources Python/JS/CSS étaient déjà saines. Visible notamment sur la page d'accueil (« contrôle qualité », « APSYS QR · v… ») et le Journal des bugs.
- **Mise en page cassée de la page d'accueil / connexion** : `app.css` conservait les règles `.login-card` / `.login-form-col` de l'**ancienne** maquette (carte unique de 940px en grille 2 colonnes, `min-height:520px`). La maquette actuelle (`home.html`) structure la grille via `.login-frame` ; `.login-card` n'est plus que l'enveloppe du formulaire (`max-width:400px`, définie dans `pages/login.css`). Le sélecteur `body.login-page .login-card` (spécificité plus forte) écrasait `login.css` → carte blanche vide de 520px et titre/sous-titre/formulaire placés en colonnes (chevauchement « Bienvenue » + « Pensez à bien… »). Correctif : suppression des 3 blocs périmés (`.login-card`/`.login-form-col` + overrides media 760/980/820px) dans `app.css`. Cache-bust `app.css?v=2.1.3`, `pages/login.css?v=2.1.3`.

## 2.1.2

Correctif majeur de mise en page (colonnes inversées) + correctif CSP.

- **Colonnes inversées (LE « affichage cassé »)** : dans `.rules-shell` (grille `264px + 1fr`), l'auto-placement de la grille plaçait la liste des produits (`.rules-side`, 1er enfant) dans la colonne large et compressait l'espace de travail (`.rules-workspace`) à 264px → zone de travail inutilisable. Diagnostiqué par inspection navigateur : `side.left=634 / width=654` vs `workspace.left=350 / width=264` (inversé malgré l'ordre DOM correct, sans `order`/`grid-column`/`rtl`). Correctif : placement **explicite** dans `components.css` — `.rules-shell > .rules-side { grid-column: 1 }` (étroite), `.rules-shell > .rules-workspace { grid-column: 2 }` (large). Cache-bust `components.css?v=2.1.2`.

- **Violation CSP (`script-src 'self'`)** : `partials/rules_save_bar.html` contenait le **seul** script inline du projet (logique de la barre de sauvegarde sticky des 4 pages Règles). La CSP définie dans `app/core/middleware.py` bloquait son exécution → erreur console `Executing inline script violates… 'script-src 'self''` et barre « Enregistrer les modifications » inopérante. Script **externalisé** dans `app/static/js/rules-save-bar.js` (chargé via `<script src>`, conforme `'self'`), avec garde `DOMContentLoaded`. Aucun autre script/handler inline dans les templates (vérifié).
- **Crash page Sync SQL (`NameError`)** : `GET /settings/mirror-sync` levait `name 'selected_family_id' is not defined` (visible dans le Journal des bugs) → erreur 500. La variable, ajoutée en 2.0.2 à `_public_sheet_preview_rows()`, n'était pas résolue dans cette route (contrairement à `public-product-sheet` et `quality-controls`). Correctif : résolution de la famille par défaut via `resolve_rules_family_context(CategoryRepository(db), 0)` avant le rendu (`app/web/routes/settings.py`).
- **Note** : ces correctifs n'affectent pas la grille de mise en page (`.rules-shell` est en `display:grid` et fonctionne — confirmé par inspection navigateur).

## 2.1.1

Correctifs de la fusion 2.1.0 — les modifications n'apparaissaient pas à l'écran (deux couches masquaient le template).

- **Libellés figés (cause racine)** : le dictionnaire `DEFAULT_UI_TEXT_GROUPS` (`app/domain/repositories/settings.py`) contenait encore l'ancien vocabulaire (« Champs fixes », « Champs complementaires », ancien sous-titre). Or `ui_edit(clé, défaut)` n'utilise le défaut du template **que si la clé est absente** de ce dictionnaire → l'ancien libellé gagnait toujours. Bloc `attributes.*` réécrit comme **source de vérité unique** (nouveau vocabulaire, toutes les clés de la page, clés mortes supprimées : `available_on_sheet`, `show_in_table`, `save_fixed`, `new_field*`, `delete_field*`, `fixed_help`, `preview_help`, `yes`). Non accentué (fichier ASCII pur → pas de mojibake).
- **Mise en page cassée (cache navigateur)** : la chaîne de cache-bust `components.css?v=2.1.0` n'avait jamais changé pendant les multiples redéploiements → le navigateur servait une feuille de style périmée et la grille `.rules-shell` ne s'appliquait plus. Cache-bust avancé : `components.css?v=2.1.1`, `app.css?v=2.1.1`, `pages/products.css?v=2.1.1`. Aucun changement de règle CSS (la grille était correcte).

## 2.1.0

Fusion de la page « Personnalisation fiche interne » — une seule liste « Informations de la fiche produit ».

- **Liste unifiée** : les anciens blocs « Champs fixes » et « Classes » sont réunis dans un seul panneau « Informations de la fiche produit » → sous-bloc **Informations standard** (verrouillées, en premier) puis **Informations complémentaires** (ajoutables).
- **Renommage** : « Champs fixes » → « Informations standard » ; « Classes » → « Informations complémentaires » ; « Nouvelle classe » → « Ajouter une information ».
- **Simplification saisie** : retrait des cases « Disponible sur la fiche » et « Afficher comme colonne du tableau ». Toute information définie est désormais toujours présente sur la fiche ; le filtrage des **colonnes** se règle dans l'onglet **Produits**. Back-end : `is_active` et `show_in_table` forcés à `True` dans `ProductCatalogService.save_attribute_classes()` (création + mise à jour).
- **Aucune fusion de stockage** : les champs standard (`emplacement`, `client`, `date_fab`, `ordre_fabrication`) restent des réglages applicatifs structurels (couplés à la page Logistique et aux colonnes du tableau Produits) ; les champs complémentaires restent en base. Deux formulaires distincts conservés (SRP) — `id` des champs et noms de champs POST inchangés (tableau Produits préservé).
- **Normalisation données** : au démarrage (`core/database.py`), `UPDATE product_custom_fields SET is_active=1, show_in_table=1 WHERE is_active=0 OR show_in_table=0` — bascule les informations complémentaires héritées sur « toujours visibles » ; idempotent (no-op une fois normalisé, sans marqueur).
- **CSS** : ajout des utilitaires `.r-subtitle` et `.r-separator` dans `components.css` (tokens existants) ; cache-bust `components.css?v=2.1.0`.

## 2.0.2

Consolidation module RÈGLES — correction données cross-famille, layout QC, barre de sauvegarde.

- **Bug critique** : `_public_sheet_preview_rows()` filtre désormais par `product_family_id` — fin du mélange de données entre familles (ex: "Article non créé" affichait MUZA).
- **Layout QC** : `.qc-scope-md` passe en `grid-template-columns: 1fr` (nav horizontale en haut, formulaire en dessous) ; `min-height: 0` sur la nav — supprime la grande zone vide.
- **Barre de sauvegarde sticky** : `partials/rules_save_bar.html` inclus dans les 4 pages Règles — détecte les modifications, soumet le bon formulaire, avertit avant navigation.
- **Nettoyage inline styles** : remplacement de `style="…"` par `.r-hint`, `.r-field-help`, `.r-actions`, `.ds-muted-sm` dans les 4 templates + `_qc_form.html`.
- **État vide aperçu fiche publique** : message explicite si aucun champ sélectionné au lieu d'un bloc vide.

## 2.0.1

Refonte de l'onglet RÈGLES — panneau familial sticky + navigation 4 onglets unifiée.

- **Panneau gauche sticky** : liste des Produits (familles) avec sous-ensembles ; sélection persistée via `?product_family_id=` sur les 4 pages.
- **4 onglets unifiés** : Structure (`/products/create`), Fiche interne (`/products/attributes`), Règles QC (`/settings/quality-controls`), Fiche publique (`/settings/public-product-sheet`).
- **Helper partagé** `resolve_rules_family_context()` dans `common.py` — résolution famille + sous-ensembles pour les 4 routes.
- **QC filtré par famille** : `quality_targets` restreints à la famille sélectionnée ; master-detail horizontal `.qc-scope-md`.
- **Scope badges** : "Produit sélectionné", "Portée globale", "Commun au produit", "Spécifique au sous-ensemble", "Ce Produit".
- **CSS** : `.rules-shell`, `.rules-side`, `.rules-tabs`, `.rules-scope-badge`, `.rules-workspace` — responsive 960 px.
- **Correctifs CSS** : `color: var(--on-dark)` restauré sur `.dash-hero h1` et `.login-brand-hero h1` (spécificité body class) ; grille 2 colonnes `.login-card` préservée.

## 2.0.0

Architecture CSS externalisée, refonte visuelle complète, module CMS et nettoyage CSS −70 %.

## 1.26.0

Architecture CSS externalisée — zéro bloc `<style>` dans les templates, polices 100 % offline.

- **Architecture CSS en couches** : `fonts.css` → `tokens.css` → `reset.css` → `app.css` (legacy) →
  `legacy/compatibility.css` → `shell.css` → `components.css` → `responsive.css` → `pages/*.css`.
  Chaque page charge uniquement sa feuille de style spécifique via `{% block head %}`.
- **22 blocs `<style>` supprimés** des templates (`home.html`, `admin/index.html` + 20 autres).
  CSS extrait vers `pages/dashboard.css`, `pages/login.css`, `pages/admin.css`,
  `pages/products.css`, `pages/settings.css`, `pages/logistics.css`, `pages/cms.css`,
  `pages/public.css`.
- **Polices 100 % offline** : `fonts.css` déclare les `@font-face` Archivo variable font
  (latin + latin-ext, 35 + 33 KB) et Material Symbols Rounded — plus aucune requête vers
  Google Fonts CDN. Fonctionne en intranet isolé sans Internet.
- **Macros Jinja2** (`macros.html`) : 14 primitives partagées (`ph`, `panel`, `kpi`, `chip`,
  `btn`, `field`, `toggle`, `pager`…) et `_chips.html` (`status_chip` auto-variante).
- **Composants CSS** enrichis : `.pg-disabled`, `.ds-field-help`, `.ds-panel-body/row`,
  `.ds-stack`, `.ds-flex-wrap` ; `.ds-alert` margin-bottom 20 px par défaut ;
  `.ds-panel` margin-bottom 22 px par défaut.
- **Brand mobile** : `INNLED` en majuscules dans la topbar mobile (cohérence sidebar desktop).
- **Preview server** : `preview_server.py` lit le port via `PORT` env var ; `launch.json`
  avec `autoPort: true` pour le tooling Claude Code.

## 1.25.3

Correctif CSP — cause racine du design non appliqué sur le dashboard.

- `style-src 'self' 'unsafe-inline'` : les blocs `<style>` de `{% block head %}` et les attributs
  `style="..."` inline (CSS custom properties `--c`) étaient bloqués par le navigateur.
  Sans ce correctif, toutes les pages utilisant du CSS scopé apparaissaient sans mise en forme.
- `font-src 'self'` : ajout explicite pour la police locale `MaterialSymbolsRounded.woff2`.

## 1.25.2

Correctif conflits CSS app.css / components.css.

- `body { font-family: var(--font-sans) }` : police Archivo appliquée (app.css forçait Segoe UI).
- `.app-main { padding: 0 }` : suppression du padding 22px hérité d'app.css qui décalait topbar et contenu.
- `.app-frame input/select/textarea { margin-bottom: 0 }` : suppression de la marge parasite qui cassait les inputs dans les tableaux.
- Reset `width: auto` sur les checkboxes/radios pour éviter `width: 100%` hérité.
- Cache-bust `components.css` mis à jour.

## 1.25.1

Correctif icônes Material Symbols.

- Police `Material Symbols Rounded` maintenant hébergée localement (`app/static/fonts/MaterialSymbolsRounded.woff2`).
- Suppression de la dépendance externe Google Fonts — fonctionne en intranet isolé.
- `@font-face` + classe `.material-symbols-rounded` déclarés dans `tokens.css`.
- Cache-bust `tokens.css` mis à jour.

## 1.25.0

Redesign complet de l'interface intranet.

- **Nouveau design system** : tokens CSS (`tokens.css`), composants partagés (`components.css`),
  sidebar navy gradient avec pastilles colorées, topbar, classes utilitaires `.ds-*` / `.pg-*`.
- **Toutes les pages redessinées** : home, dashboard, produits (list, create, attributes, history,
  import, show), qualité (index, passed), fabrication, logistique (index, bundle), numéros
  (generate, manage), CMS (intranet, public), paramètres (mirror-sync, public-sheet, quality-controls),
  utilisateurs (index, password), SAV (form, success), admin (bugs, bug-detail), 404, offline.
- Macros Jinja2 partagées (`macros.html`) : `ph`, `panel`, `kpi`, `chip`, `btn`, `field`, `alert`.
- Aucun changement backend (routes, base de données, logique métier inchangés).

## 1.24.1

- **Correctif Sync SQL** : les bascules (toggles) du mapping s'affichaient
  ratatinees a 16x16 et chevauchaient l'ancienne case a cocher. Cause : `app.css`
  force `width/height: 16px !important` sur toutes les cases. Le selecteur du
  toggle est desormais scope a la meme specificite qu'`app.css` (et charge
  apres), avec `!important` sur les dimensions, pour s'afficher correctement
  (46x26, curseur qui glisse, vert/gris).

## 1.24.0

Refonte design (suite) — mediatheque du CMS intranet (§5.1 complete).

- **Mediatheque** : nouvelle table `cms_media` (auto-migree au demarrage).
  Televersement d'images (JPG, PNG, WebP, GIF, SVG) et de PDF (10 Mo max),
  grille de vignettes, service des fichiers (route dediee), suppression.
  Nouveau KPI « Medias » sur le tableau de bord CMS.
- Les blobs ne sont charges qu'au service du fichier (jamais en liste) pour
  preserver la memoire.
- Le module editorial natif §5.1 (contenus + statuts + editeur enrichi +
  mediatheque) est desormais complet ; reserve au superadmin.

## 1.23.2

Refonte design (suite) — editeur enrichi du CMS intranet (§5.1).

- **Editeur enrichi** : barre d'outils (gras, italique, titre, liste, lien,
  effacer le format) sur une zone `contenteditable`, sans dependance externe
  (`cms-editor.js`). Le HTML est synchronise dans un input cache soumis avec le
  formulaire. Remplace la zone de texte simple du corps de contenu.
- L'ecran de connexion etait deja conforme a la maquette (§4.1) : carte navy/or,
  bandeau de marque, champs, « Se souvenir de moi », bouton or — aucune
  modification necessaire.
- Note : la mediatheque (televersement de medias) reste a implementer ; le corps
  HTML devra etre assaini avant tout affichage hors du back-office superadmin.

## 1.23.1

Refonte design (suite) — pastilles de statut colorees (handoff §2).

- Nouveau composant **chip** (`.chip` + `.chip--*`) : fond teinte (~12 %), texte
  en couleur pleine, point. Couleur choisie par une fabrique `status_chip`
  (`_chips.html`) + strategie : vert (stock/OK), bleu (expedie/vendu), or (fin
  fabrication / controle qualite), rouge (non conforme), orange (SAV), violet
  (non affecte), gris (autres).
- Applique aux colonnes **Statut** de Produits, Logistique et CMS public. Les
  statuts ne sont plus du texte brut.
- Aucun changement metier ; composant token-ise, reutilisable.

## 1.23.0

Refonte design (suite) — CMS site intranet : module editorial natif (§5.1).

- **Module editorial natif** : nouvelle table `cms_contents` (auto-migree au
  demarrage, aucune migration manuelle). Tableau de bord (KPIs publies /
  brouillons / planifies / archives), **CRUD complet** des contenus
  (page / article / document / bloc), statuts editoriaux, editeur
  (titre, slug, type, statut, corps), liste responsive (cartes en mobile).
- Le CMS intranet ne depend plus de Directus pour la gestion de base des
  contenus ; Directus reste accessible en complement (contenus avances).
- Mediatheque et editeur enrichi (barre d'outils riche) prevus en iteration
  suivante. Reserve au superadmin.

## 1.22.0

Refonte design (suite) — split du CMS en deux modules (handoff §5).

- **CMS site public** (`/cms/public`) : bandeau de perimetre, KPIs (numeros
  publies / masques), liste des numeros de serie avec **bascule de visibilite**
  par numero. Masquer un numero le persiste (`app_settings`) et **l'exclut
  reellement de la base miroir** a la prochaine synchronisation.
- **CMS site intranet** (`/cms/intranet`) : portail editorial. La gestion des
  contenus reste assuree par le CMS Directus integre (lien) ; le module editorial
  natif complet (contenus, mediatheque, editeur) est prevu en iteration suivante.
- **Navigation** : deux entrees « CMS site intranet » et « CMS site public »
  remplacent l'ancien lien unique « CMS interne ». Reserve au superadmin.
- Aucune table ajoutee : la visibilite publique est stockee en `app_settings`.

## 1.21.0

Refonte design (suite) — Sync SQL : mapping des colonnes vers la base miroir.

- **Sync SQL** : la selection des champs repliques est presentee **par table
  miroir** (`mirror_public_product_sheets`, `mirror_public_bundles`) : colonnes
  en monospace, cles (`serial` / `product_serial`) **verrouillees** (badge
  « Cle », toujours synchronisees), bascule (toggle) par colonne, ligne teintee
  en vert si active, compteur live « X / Y champs » par table.
- **Aucun changement backend** : memes champs de formulaire (`public_fields[]`,
  `public_bundle_fields[]`, `public_custom_field_ids[]`) et meme persistance
  (`public_product_sheet_settings`). La synchro exclut deja les colonnes
  decochees des ecritures miroir et inclut toujours les cles.
- Demarrage de la **bibliotheque de composants** (`components.css`) : composant
  `toggle` token-ise reutilisable ; `sync-mapping.js` pour le compteur (Observer).

## 1.20.1

Refonte design (suite) — tableaux responsives.

- **Tableaux -> cartes (mobile)** : sous 760px, les tableaux se transforment en
  cartes empilees, sans defilement horizontal (exigence audit §8). Strategie CSS
  par `data-label` (TableStrategy desktop / CardStrategy mobile, meme balisage).
- Convertis avec libelles par cellule : **Produits**, **Utilisateurs**,
  **Logistique**. Convertis en cartes empilees (tableaux denses en saisie) :
  **Controle qualite**, **Fin de fabrication**.
- Cellules de saisie sans libelle affichees en pleine largeur ; cellules de
  lecture libellees (libelle a gauche, valeur a droite).
- Aucune route ni logique metier modifiee.

## 1.20.0

Demarrage de la refonte design (handoff v1.19.3), par phases.

- **Fondation** : `app/static/css/tokens.css` — source unique de verite
  (couleurs navy/or, typographie Archivo, espacements, rayons, ombres) issue du
  handoff §2. Aucune valeur en dur dupliquee.
- **Navigation mobile (correctif P0)** : sous 980px, la barre laterale devient
  un **tiroir** glissant depuis la gauche (`mobile-nav.css` + `mobile-nav.js`),
  avec voile ; ouverture au hamburger de la topbar, fermeture par voile, clic
  d'un item ou touche Echap. Cibles tactiles >= 44px. Remplace l'ancien
  comportement « barre empilee ».
- **Polices** : Archivo + Material Symbols Rounded (Google Fonts) avec repli
  `system-ui` si l'intranet est hors-ligne.
- Aucune route, vue ni regle metier modifiee.
- Phases suivantes prevues : tableaux -> cartes, refonte ecran par ecran,
  mapping colonnes Sync SQL persiste, split CMS intranet/public.

## 1.19.3

- **Champs fixes (fiche interne)** : chaque champ fixe (Client, Emplacement,
  Date, Ordre de fabrication) recoit un selecteur « A remplir dans »
  (Fiche generale / Fin de production / Logistique), comme les Classes. Le champ
  « Client » est de nouveau gerable ici (ses choix rapides) et est regle par
  defaut sur « Logistique ».
- **Logistique** : tout champ fixe regle sur « Logistique » s'affiche dans le
  tableau en **menu deroulant (choix rapides) + saisie libre**, en solo (par
  ligne) ou par lot (valeur commune appliquee a la selection). Le client reste
  **obligatoire** avant expedition ou creation d'un bundle.
- Mecanique generique : la saisie « champ fixe -> page concernee » reutilise le
  meme principe d'etape (`entry_stage`) que les Classes.

## 1.19.2

- **Accueil** : la banniere « Focus du jour » s'affiche de nouveau correctement
  (fond bleu navy) — le de-cartonnage ne l'aplatit plus (exception CSS
  `.panel:not(.dashboard-focus)`). Correctif design fourni.
- **Personnalisation fiche interne** : le champ « Client » est retire de la
  section Champs fixes (il n'est plus un choix rapide configurable la).
- **Logistique** : on affecte desormais un client par produit (saisie sur la
  ligne) ou par lot (champ commun applique a la selection). Le client devient
  **obligatoire** : impossible d'expedier ou de creer un bundle tant qu'un
  produit selectionne n'a pas de client. L'enregistrement des champs logistiques
  persiste aussi le client.
- Cache-buster CSS porte a `app.css?v=20260615-2`.

## 1.19.1

- **Accueil** : l'encart « Focus du jour » retrouve son fond bleu (au lieu du navy).
- **Referentiel produits** : un sous-ensemble cree ne peut plus etre deplace vers
  un autre Produit (champ de rattachement verrouille) ; il reste renommable et
  supprimable. L'ajout d'un sous-ensemble se fait desormais directement dans le
  volet du Produit selectionne (`new_category_name_{famille}`), sans menu global.
- **Personnalisation fiche interne** : la section « Champs fixes » (Emplacement,
  Client, Date) passe en maitre-detail, comme les Classes et les autres pages REGLES.
- **Regles QC** : les sous-ensembles sont regroupes sous leur Produit. On clique
  sur un Produit (ex. Muza), on voit ses sous-ensembles, puis on ouvre les
  controles de chacun (avec retour au Produit). Aucun changement backend : la
  famille etait deja fournie par les cibles QC.
- **Fiche publique** : suppression de l'apercu medias publics (l'edition et
  l'enregistrement restent inchanges).

## 1.19.0

- **Refonte visuelle globale (3 fronts)** : nouvelle identite de marque INNLED
  unifiee, palette navy `#061B34` + or `#C59A4A`, declinee sur l'intranet, le
  site public et l'application mobile Android.
- **Design « de-cartonne »** : suppression des cartes/fiches imbriquees au profit
  de sections plates separees par des filets ; tableaux larges a defilement
  horizontal automatique.
- **Pages REGLES en maitre-detail** : referentiel produits, fiche produit interne
  (Classes), regles QC et fiche publique passent en liste a gauche / edition a
  droite (nouveau `master-detail.js`, 100 % presentationnel).
- `app.css` refondu et nettoye (un seul bloc `:root`, dedoublonnage). Aucune
  route, aucun nom de champ, aucun jeton CSRF modifie.
- **Mobile** : `colors.xml` / `themes.xml` / drawables alignes sur la palette
  navy/or (noms de ressources inchanges). Necessite une reconstruction de l'APK.
- Cache-buster CSS porte a `app.css?v=20260614-6`.

## 1.18.3

- **Etiquettes L6008** : la planche de numeros de serie reproduit desormais
  fidelement le gabarit inaltérable Avery — marquage CE, logo innled, symbole
  DEEE (poubelle barree) et « innled.fr » vertical sur les bords. Seuls le QR
  code, le numero de serie et le champ texte libre varient.
- Le champ texte libre (emplacement du « MUZA® » du gabarit) reprend le nom du
  produit et ajoute automatiquement le symbole ®.
- Nouveaux assets `app/static/labels/` (CE, logo innled, DEEE) embarques dans
  l'image ; zone de silence du QR reduite pour remplir l'emplacement du gabarit.

## 1.18.2

- **API mobile** : le passage en stock ne se redeclenche plus a tort lors d'une
  simple modification d'un produit deja en stock — la detection d'intention stock
  repose desormais sur la valeur brute envoyee par le client (emplacement_input),
  non sur la valeur conservee en base (qui tombait toujours a « Stock » pour les
  produits deja stockes et relancait le portail de validation a chaque re-ecriture).

## 1.18.1

- **Logistique** : corrige le doublon du champ Client — les champs personnalises
  dont le libelle correspond a un champ systeme deja affiche (client, serial,
  produit…) sont maintenant filtres automatiquement dans la table logistique.
- **Fin fabrication** : les encarts statistiques « Fiches a remplir » et
  « Prets a entrer en stock » sont maintenant cliquables et defilent vers la
  section correspondante du tableau.
- **Fin fabrication** : les panneaux s'adaptent automatiquement a la hauteur du
  contenu — plus de tableau tronque ni de defilement force quand la liste de
  produits est longue.
- **Tableau produits** : la colonne « Ordre de fabrication » est desormais
  disponible dans le selecteur de colonnes personnalisable (`/products`).

## 1.18.0

- Ajoute un **apercu live** dans les 3 menus de personnalisation de fiche :
  cocher/decocher une case affiche ou masque instantanement la donnee
  correspondante dans une maquette fictive, sans rechargement de page.
- Fiche interne (`/products/attributes`) : chaque Classe apparait/disparait de
  l'apercu selon la case "Disponible sur la fiche".
- Fiche publique - champs (`/settings/mirror-sync`) : apercu live des champs
  fixes et des Classes copies vers la fiche publique (deja partiel, generalise).
- Fiche bundle publique (`/settings/mirror-sync`) : nouvel apercu live des
  colonnes affichees dans le tableau des produits d'un bundle.
- Fiche publique - medias (`/settings/public-product-sheet`) : nouvel apercu live
  des medias (photo, document, video, contact SAV) affiches selon les cases.
- Moteur d'apercu generique reutilisable (`data-preview-toggle` /
  `data-preview-row` / `data-preview-group`) cote front, sans dependance.

## 1.17.8

- Audit SOLID / GURU : toutes les violations confirmees sont corrigees (DIP `AbstractCategoryRepository`, F821/F841 ruff, references PHP retirees des docstrings et de la doc).
- Ajoute un **journal de bugs complet** : capture de toutes les exceptions non gerees (intranet + miroir public) avec traceback, request ID, IP, utilisateur ; redaction automatique des secrets avant toute persistence.
- Nouveaux reglages `.env` : `APSYS_LOG_LEVEL`, `APSYS_LOG_TO_FILE`, `APSYS_LOG_DIR`, `APSYS_LOG_SQL`, `APSYS_LOG_RETENTION_MAX_ROWS`.
- Journalisation console + fichier rotatif (`/app/logs/apsys-app.log`, 5 Mo x 5 fichiers) avec `request_id` injecte dans chaque ligne.
- Ajoute la table `error_logs` (auto-migree au demarrage, aucune migration manuelle necessaire).
- Ajoute la page superadmin **`/admin/bugs`** : liste filtrable (source, etat, recherche libre), detail avec traceback complet, marquage resolu/rouvert, purge globale.
- Badge de comptage des bugs non resolus dans la barre de navigation (superadmin uniquement).
- Volume Docker `app-logs` : les logs persistent entre les redemarrages de conteneur.

## 1.17.7

- Ajoute l'etape **Fin fabrication** entre le controle qualite et la logistique.
- Apres QC OK, un produit passe en statut `Fiche fin fabrication` au lieu de
  pouvoir partir directement en stock.
- Ajoute la page `/fin-fabrication` avec saisie par lot et saisie individuelle :
  date de fabrication, ordre de fabrication et champs personnalisables de fin
  production.
- Ajoute une entree stock separee sur cette page : seuls les produits en
  `Fin de fabrication` avec date + ordre de fabrication peuvent etre places en
  `Emplacement = Stock`.
- Ajoute le routage des champs personnalises vers `Fiche generale`,
  `Fin de production` ou `Logistique`.
- Ajoute la saisie des champs logistiques sur la page Logistique avant bundle ou
  expedition.
- Met a jour l'API et l'APK mobile : plus de passage stock direct apres QC OK ;
  le scan logistique verifie aussi le statut finalise.

## 1.17.6

- Ameliore le mode de personnalisation interne : boutons rapides pour
  reinitialiser la disposition de la page et les colonnes du tableau courant.
- Etend la personnalisation visuelle a la page Logistique et a la fiche bundle
  interne : modules deplacables, redimensionnables et masquables par utilisateur.
- Ajoute des colonnes personnalisables sur le tableau "Produits du bundle" :
  ordre, visibilite et reset depuis le mode personnalisation.
- Les colonnes obligatoires restent protegees cote serveur pour eviter une fiche
  bundle inutilisable.
- Les operateurs conservent uniquement les droits de disposition/colonnes ; le
  renommage des libelles reste reserve aux roles admin et superadmin.

## 1.17.5

- Mobile Android 0.9.22 : ajoute un bouton **Scan logistique** separe du scan
  atelier/QC.
- Le scan logistique verifie les produits scannes avec la logique de l'onglet
  Logistique : seuls les produits actifs avec `Emplacement = Stock` sont
  acceptes dans le lot ; les produits introuvables, en corbeille ou hors stock
  sont ecartes avec explication.
- Une fois le lot logistique verifie, l'operateur peut choisir **Creer un
  bundle** ou **Expedier sans bundle**, comme sur le site.
- **CMS interne Directus (module isole et reversible)** : ajout d'un deploiement
  totalement separe (`docker-compose.directus.yml`, `.env.directus.example`,
  dossier `directus/`) avec base, utilisateur SQL, volumes et reseau Docker dedies,
  sans aucun acces a la base metier QR/QC/SAV. Telemetrie, IA et MCP desactives
  (`TELEMETRY/AI_ENABLED/MCP_ENABLED=false`). Expose uniquement sur le LAN (8055).
- Seule modification applicative : un lien de menu **"CMS interne"** visible
  uniquement pour le superadmin et seulement si `DIRECTUS_ADMIN_URL` est defini
  (sinon masque, impact nul). L'app QR ne contacte jamais Directus au runtime ;
  si Directus est arrete, l'app QR fonctionne normalement.
- Documentation : `docs/DIRECTUS_CMS_DEPLOYMENT.md` (deploiement, rollback,
  sauvegarde, verifications d'isolement, procedure prudente de limitation des
  sorties Internet) et `docs/DIRECTUS_CMS_COLLECTIONS.md` (collections futures,
  non synchronisees).

## 1.17.4

- Corrige le contraste du tableau "Produits du bundle" sur la fiche publique :
  les valeurs sont maintenant lisibles en noir sur fond blanc.
- Corrige le passage mobile vers la logistique : quand un produit est passe en
  `Stock`, l'API et l'APK renseignent aussi `Emplacement = Stock`, champ utilise
  par la page Logistique.
- Le scan mobile repropose le passage en stock si un produit a deja le statut
  `Stock` mais pas encore l'emplacement `Stock`.

## 1.17.3

- Corrige la synchro SQL des fiches bundle publiques : les lignes du bundle sont
  maintenant enrichies par recherche normalisee des numeros de serie, avec
  fallback sur les produits sortis/supprimes, afin de remplir les colonnes
  Produit, Sous-ensemble, OF, Statut, Emplacement, dates et QC.

## 1.17.2

- Corrige la recherche publique manuelle : un numero `BDL...` redirige maintenant vers la fiche bundle publique au lieu de la fiche produit.
- Enrichit la fiche bundle publique avec des informations produits configurables : produit, sous-ensemble, ordre de fabrication, statut, emplacement, client, dates et QC.
- Ajoute dans Sync SQL une section de personnalisation des champs visibles sur la fiche bundle publique.

## 1.17.1

- Debloque le mode personnalisation pour tous les utilisateurs connectes.
- Les administrateurs peuvent toujours renommer les libelles ; les operateurs peuvent personnaliser leur disposition personnelle (deplacement, redimensionnement, masquage de modules/colonnes) sans droit de renommage.

## 1.17.0

- Fiche bundle interne : nouveau bouton **Etiquette J8165 (PDF)** avec selecteur du nombre d'exemplaires (1 a 8 par planche). Genere une etiquette de colis au format Avery J8165 (2 colonnes x 4 lignes, 99,1 x 67,7 mm) portant le **QR du bundle** (lien public `/bundle?sn=BDLxxxxxx`), le numero de bundle, sa designation et le nombre de produits.
- Reutilise le moteur `reportlab` introduit en 1.16.0 (aucune nouvelle dependance). Nouvelle route `GET /logistique/bundle/{serial}/label.pdf?copies=N`.
- Complete la generation d'etiquettes : L6008 pour les numeros de serie (1.16.0) + J8165 pour les bundles.

## 1.16.0

- Generateur de numeros de serie : nouveau bouton **Etiquettes L6008 (PDF)** qui produit automatiquement une planche d'etiquettes Avery L6008 (7 colonnes x 27 lignes = 189 etiquettes/page) pour la derniere generation. Chaque etiquette reprend le design fourni (marque `innled.fr` + nom produit + numero de serie) et porte un **QR code propre a son numero** pointant vers la fiche publique `{URL publique}/product?sn=NUMERO`.
- Le **nom du produit** (ex: MUZA) se saisit au moment de l'export (les numeros generes ne sont pas encore affectes a un produit). Les autres elements de l'etiquette restent inchanges.
- Generation PDF cote serveur via la dependance **reportlab** (QR vectoriel natif, sans Pillow). Grilles Avery mesurees sur les gabarits fournis dans `app/domain/labels.py` ; helper bundle J8165 inclus pour la suite (etiquettes de bundle).
- Routes : `GET /serials/export-last-labels?produit=...` et `GET /serials/generations/{id}/labels?produit=...`.

## 1.15.0

- Mobile (Android 0.9.20) : depuis le scan par lot, l'action secondaire ouvre un menu permettant de **Creer un bundle** (regroupe les produits verifies, renvoie le n^o de bundle + lien public) ou **Expedier** les produits (sortie de stock). Nouveaux endpoints API `POST /api/mobile/bundle/create`, `POST /api/mobile/ship`, `GET /api/mobile/bundle/list` cote backend.
- Cote app : ajout des appels Retrofit `createBundle` / `shipProducts` / `listBundles` et des modeles associes dans `ApsysApi.kt`.

## 1.14.0

- Fiche bundle PUBLIQUE : les bundles sont synchronises vers la base miroir (nouvelle table `mirror_public_bundles`, via le bouton/synchro Sync SQL). L'app publique expose une route `/bundle?sn=BDLxxxxxx` qui affiche le numero de bundle, la liste des produits inclus (avec lien vers leur fiche publique) et les documents techniques agreges des familles concernees. Le QR code du bundle pointe vers cette fiche.
- Le rendu public reste isole (lecture miroir uniquement, aucun acces a la base intranet).

## 1.13.0

- Logistique (web) : nouveau champ fixe "Ordre de fabrication" (saisie libre) sur la fiche produit, nouvel onglet **Logistique** listant les produits avec Emplacement=Stock (filtrable comme l'onglet Produits).
- Depuis la Logistique, selection/scan de produits avec deux actions : **Creer un Bundle** (regroupe les produits, genere un n^o de serie bundle `BDL000001...`, cree une fiche bundle interne avec QR code SVG) ou **Expedier sans bundle** (passe l'Emplacement a "Expedie", sortie de stock).
- Nouvelles tables `bundles` / `bundle_items` (auto-creees au demarrage), colonne `Serial_Number.ordre_fabrication`. Ajout de la dependance `qrcode` pour generer le QR du bundle.
- Reste a faire (phases suivantes) : fiche bundle publique via la base miroir, flux de creation de bundle dans l'app Android (scan par lot), et export etiquette PDF du QR.

## 1.12.1

- Corrige la page de connexion dans la direction navy/gold : panneau logo sombre, formulaire lisible et largeur responsive correcte.
- Remplace les symboles de la Vue rapide par de vrais pictogrammes SVG et repositionne l'engrenage du Focus du jour au-dessus du bloc Version intranet.
- Corrige les problemes d'affichage des pages Fiche publique et Sync SQL : grilles plus robustes, blocs lisibles, textes non chevauchants.

## 1.12.0

- Applique la direction artistique INNLED navy/gold sur l'intranet et la partie publique : sidebar premium, accents dores, fond creme, hero dashboard incurve et sections plus integrees.
- Remplace les logos par les ressources officielles : logo blanc sur fonds sombres, logo sombre sur fonds clairs, et filigrane `NN` fourni dans le Focus du jour.
- Supprime visuellement la topbar interne pour remonter le Focus du jour en haut de page et rapprocher le dashboard de la maquette validee.
- Harmonise formulaires, boutons, tableaux, cases a cocher et pages publiques sans modifier routes, permissions, champs de formulaire ni logique metier.

## 1.11.5

- Refonte (etape 1) : adopte le design system INNLED avec les tokens exacts demandes (`--primary #1463E8`, sidebar `#04172F`->`#082E61`, success/danger/warning, radius, ombres) comme source unique via un `:root` canonique + alias de compatibilite, sans casser le markup existant.
- Dashboard : ajoute le logo INNLED en filigrane (blanc, faible opacite, a droite) dans le bandeau Focus du jour, et rend la Vue rapide homogene (une rangee a separateurs fins plutot que six cartes).

## 1.11.4

- Rapproche la sidebar interne de la maquette : largeur 260-280 px, logo direct sans bloc blanc, vrais pictos SVG inline, items plus lisibles et etat actif arrondi.
- Adoucit le hero du dashboard et reduit sa hauteur pour un rendu moins massif.
- Fait mieux occuper la largeur disponible aux pages internes, avec padding global plus proche de la maquette.
- Ameliore les cartes statistiques avec pastilles visuelles, bordures fines et ombres douces.
- Corrige les cases a cocher/radios trop grandes apres la refonte CSS.

## 1.11.3

- Refond la page de connexion sans sidebar : carte centrale responsive, logo et formulaire visibles proprement sur PC.
- Elargit le panneau lateral de l'intranet pour une meilleure lisibilite.
- Fait utiliser davantage la largeur disponible aux pages internes et reduit l'effet de cartes centrees.
- Force le cache CSS avec une nouvelle version d'asset.

## 1.11.2

- Corrige l'affichage du logo Innled dans la sidebar intranet et la sidebar de connexion : suppression du cartouche clair qui rendait le logo illisible sur le rendu deploye.
- Force le cache CSS avec une nouvelle version d'asset.

## 1.11.1

- Rapproche l'intranet de la maquette validee : sidebar plus fine, navigation compacte, pastilles colorees, topbar discrete, cartes et tableaux moins massifs.
- Transforme la connexion en page avec sidebar visuelle et formulaire direct, sans changer la route `/login` ni les noms de champs.
- Conserve le design public miroir intact.

## 1.11.0

- Refonte visuelle de l'application intranet uniquement : sidebar fixe bleu nuit, navigation groupee, topbar discrete, cartes, tableaux, formulaires et boutons harmonises autour d'un design system CSS centralise.
- Modernise la page de connexion avec le logo Innled existant, une carte plus propre et une palette coherente avec l'intranet.
- Preserve la partie publique miroir et la fiche publique existante : les nouveaux styles sont scopes sur les pages internes et le login.
- Aucun changement metier, aucune route modifiee, aucune migration SQL necessaire.

## 1.10.0

- Ajoute un champ **URL publique** editable dans l'onglet Fiche publique (super-admin uniquement) : stocke l'adresse en base, prioritaire sur le `.env` (vide = retombe sur `.env`), et l'utilise partout y compris la **generation des QR codes** et la synchro miroir. Plus besoin de toucher au `.env` pour changer le lien des QR.
- Reprend le schema d'etapes numerote et colore (`qc-flow-guide`) sur **Personnalisation fiche produit interne** (Classe -> elements -> menu deroulant) et **Referentiel produits** (Produit -> Sous-ensemble -> n° de serie -> fiche), et colore aussi celui des Regles QC (cercles orange/vert/navy par etape).
- Rend la **page d'accueil publique responsive et centree** sur navigateur PC : colonne centree a largeur max, hero proportionne et texte centre, formulaire de recherche centre, sans casser l'affichage mobile.

## 1.9.0

- Separe le suivi en deux : **Statut** (etape de production automatique, en lecture seule sur la fiche : Non affecte -> Controle qualite -> Fin de fabrication) et **Emplacement** (nouveau champ manuel a choix rapides, "Stock" par defaut, ajout de choix possible). Nouvelle colonne `Serial_Number.emplacement` (auto-creee au demarrage) et colonne Emplacement disponible dans le tableau Produits.
- Page Controle qualite sortie du systeme de modules a hauteur fixe : elle s'affiche desormais en pleine hauteur (plus de contenu coupe au defilement).
- Les Classes ajoutees/supprimees dans "Personnalisation fiche produit interne" sont automatiquement proposees dans les choix de la page Sync SQL (section renommee "Classes").
- Ajoute un schema explicatif colore "Classe -> elements -> menu deroulant" sur la page de personnalisation, facon Referentiel produits.
- Passe de couleur transverse et sobre (accents de titres, liens serie, bordures d'alerte, eyebrows, pastille de version) pour donner du peps sans refondre l'interface.

## 1.8.0

- Remplace la personnalisation fiche par des **Classes** a un seul niveau (suppression des sous-classes de la 1.7.0) : chaque Classe porte des "elements" et s'affiche en menu deroulant sur la fiche interne; elle peut aussi etre cochee comme colonne du tableau Produits. Les champs complementaires existants et leurs valeurs sont conserves.
- Renomme la page et le menu en "Personnalisation fiche produit interne".
- Champ "Date de fabrication" : pre-rempli a la date du jour et saisi via un calendrier borne (1er janvier de l'annee en cours -> aujourd'hui, pas de date future).
- Controle qualite : tableau plus compact et adaptatif, et suppression de la case "Passer en stock si controle OK".
- Barre de personnalisation reduite a une icone engrenage (le texte d'aide n'apparait qu'en mode edition).

## 1.7.1

- Corrige l'erreur 422 `int_parsing` sur les filtres des onglets Produits et Controle qualite quand un filtre Famille ou Sous-ensemble reste sur "Tous" (valeur vide). Les parametres `product_family` / `product_type` sont desormais tolerants au vide (`filter_int`).

## 1.7.0

- Ajoute une arborescence de personnalisation fiche produit `Classe -> Sous-classe -> Attributs`, independante des familles produit (tables `attribute_classes`, `attribute_subclasses`, colonne `product_custom_fields.subclass_id`).
- Permet de creer/supprimer classes et sous-classes et d'affecter chaque attribut a une sous-classe depuis `Personnalisation fiche produit`; la sous-classe s'affiche sur la fiche produit.
- Ajoute la page `Controle qualite OK` (liste filtrable et paginee des produits ayant passe le QC) et y branche la tuile `Controles OK` de la vue rapide.
- Transforme la page `Controle qualite` en liste de tous les produits sans QC valide, filtrable (recherche, Produit, Sous-ensemble) et paginee comme l'onglet Produit.
- Rend les filtres Famille et Sous-ensemble independants sur la liste produits (plus de reinitialisation du sous-ensemble lors du choix d'une famille).
- Ajoute une page d'accueil a l'application publique (`app.public_main`) avec recherche manuelle par numero de serie.
- Unifie le port du conteneur public sur `8081` (interne uvicorn, mapping hote et healthcheck) dans `docker-compose.public.yml`.

## 1.6.3

- Ajoute une page `Personnalisation fiche produit public` pour configurer les medias publics par Produit.
- Stocke les photos, documents, videos et liens SAV dans `mirror_public_family_assets`, rattaches a `product_family_id`.
- Synchronise `product_family_id` dans `mirror_public_product_sheets` pour choisir automatiquement les medias de la famille scannee.
- Refonte la fiche produit publique avec hero navy, grille d'informations moderne et footer de synchronisation.
- Retire les medias de la page `Sync SQL`, qui reste dediee aux champs publics et a la synchronisation.

## 1.6.2

- Fixe definitivement le port hote du conteneur public sur `8081:8080` afin d'eviter le conflit avec Adminer sur `8080`.
- Met a jour la documentation de deploiement public pour pointer Synology Reverse Proxy vers `127.0.0.1:8081`.

## 1.6.1

- Supprime l'onglet intranet dedie `Lien QR`; le lien public est maintenant affiche dans `Sync SQL`.
- Force le modele QR standard vers `{mirror_base_url}/product?sn={serial_url}` afin d'eviter les divergences cachees.
- Refonte de la fiche produit publique avec un affichage plus proche du design intranet actuel.
- Ajoute des elements publics configurables pour la fiche miroir : photo, document technique PDF, video de montage et bouton contact SAV.
- Stocke ces elements publics dans la base miroir `mirror_public_assets`, lisible par le conteneur public seulement.

## 1.6.0

- Ajoute une mini-application publique separee `app.public_main` qui expose uniquement `/product`, `/health` et les assets statiques.
- Ajoute `docker-compose.public.yml` pour lancer un conteneur public `apsys-qr-public` sur le port local `8080`.
- Ajoute `.env.public.example` afin que le service public utilise uniquement un compte SQL miroir en lecture seule.
- Centralise la lecture de la fiche publique miroir dans `app.domain.public_mirror`.
- Evite d'exposer l'application intranet complete derriere le domaine public.

## 1.5.9

- Retire la tuile confuse `Produits affectes actifs` de la vue rapide.
- Fait lire la fiche `/product?sn=...` depuis la base miroir pour les visiteurs non connectes quand la base miroir est configuree.
- Conserve la fiche interne sur base principale pour les utilisateurs connectes.
- Ajoute une documentation d'architecture publique miroir FreePro / Gandi / Synology.
- Ajoute un SQL modele pour creer un utilisateur public miroir en lecture seule.
- Renforce `.env.example` sur la separation intranet / miroir et l'interdiction d'exposer MariaDB.

## 1.5.8

- Ravive la palette de l'accueil avec les couleurs de la preview validee.
- Rend les tuiles de la vue rapide cliquables vers les pages utiles.
- Remplace le module `Message d'accueil` par un engrenage admin directement dans le focus du jour.
- Force le modele de lien QR a utiliser `{mirror_base_url}` afin de pointer vers la fiche publique miroir.
- Ajoute `APSYS_MIRROR_PUBLIC_BASE_URL` et affiche la cible SQL miroir locale/externe dans l'administration.

## 1.5.7

- Ajoute la version intranet en haut a droite sur les pages connectees.
- Enrichit la barre laterale avec le compte connecte et l'etat de synchronisation SQL.
- Agrandit le focus du jour sur l'accueil admin et l'aligne avec la preview validee.
- Ajoute les panneaux `Produits et avancement` et `Dernieres actions` sur le tableau de bord.
- Rend les nouveaux libelles personnalisables par le superadmin.

## 1.5.6

- Applique la direction visuelle `Atelier compact` au site intranet.
- Rend les pages connectees plus denses, plus larges et moins centrees sur des cartes blanches.
- Transforme le premier panneau du tableau de bord en bandeau focus sombre et les statistiques en ruban compact.
- Harmonise les tableaux, filtres, boutons, badges et panneaux pour un rendu plus outil metier atelier.

## 1.5.5

- Corrige l'affichage de la barre laterale sur les pages `Generer`, `Corbeille` et `Utilisateurs`.
- Retire le mode etroit de la page `Utilisateurs` pour conserver la largeur normale de l'application.

## 1.5.4

- Concentre la navigation globale dans la barre laterale sur les pages connectees.
- Supprime les boutons de header qui doublonnaient avec la navigation laterale.
- Remplace le premier panneau du tableau de bord par le message `Focus du jour`.
- Conserve les actions contextuelles utiles comme exporter, importer, affecter ou ouvrir une fiche precise.

## 1.5.3

- Ajoute une barre laterale Innled sur les pages connectees pour donner une structure d'application intranet.
- Applique une refonte CSS sobre : panneaux plus plats, tableaux plus denses, boutons harmonises et palette Innled plus professionnelle.
- Simplifie les actions rapides de la page admin pour eviter la duplication avec la navigation laterale.
- Ajoute une maquette statique de reference dans `docs/design-preview-v1.5.3.html`.

## 1.5.2

- Transforme la synchronisation SQL miroir en fiche publique configurable champ par champ.
- Ajoute la preview de fiche publique dans `/settings/mirror-sync` avec affichage des sources SQL envoyees.
- Vide les anciennes tables miroir detaillees si elles existent, sans exiger le droit SQL `DROP`.
- Ajoute une preview dans `/products/attributes` et renomme l'onglet en `Personnalisation fiche produit`.
- Cree automatiquement la famille `Article non cree` et y rattache les choix de type article/sous-ensemble non cree.

## 1.5.1

- Ajoute un ecran admin `/settings/qr-link` pour configurer le modele d'URL encode dans les QR codes.
- Applique ce modele aux exports XLS web/mobile et a l'export de derniere generation.
- Ajoute une synchronisation SQL miroir configurable superadmin avec donnees autorisees par liste blanche.
- Ajoute les variables `.env` optionnelles `APSYS_MIRROR_DB_*` pour la base SQL miroir.
- Ajoute le SQL modele `database/setup_mirror_database_v1_5_1.sql`.
- Deplace les attributs de fiche produit vers l'onglet dedie `/products/attributes`.
- Corrige la page Produits : elle ne cree plus d'attributs, elle permet seulement d'afficher/masquer/reordonner les colonnes existantes.

## 1.5.0

- Ajoute les colonnes relationnelles `product_family_id` et `sous_ensemble_id` sur `Serial_Number`.
- Ajoute les memes liaisons ID sur `quality_control_rules` pour rattacher les regles QC aux Produits ou aux sous-ensembles sans dependre des noms.
- Migre automatiquement les anciennes donnees basees sur `produit` / `product_name` vers les nouveaux IDs quand c'est possible.
- Met a jour les filtres, affectations produit et plans QC pour utiliser les IDs en priorite, avec compatibilite ancienne par nom.
- Remplace les exports web et mobile CSV par des exports Excel `.xls`, toujours proteges contre l'injection de formules.
- Ajoute le SQL manuel `database/upgrade_ids_and_xls_v1_5_0.sql`.

## 1.4.16

- Renomme la table SQL visible `produits_qr` en `Serial_Number`.
- Ajoute une migration automatique au demarrage pour renommer l'ancienne table NAS sans perdre les donnees.
- Met a jour le schema de base neuve pour creer directement `Serial_Number`.
- Met a jour les cles etrangeres des logs produit et des champs personnalises vers `Serial_Number`.
- Ajoute le SQL manuel `database/upgrade_rename_serial_number_v1_4_16.sql`.

## 1.4.15

- Renomme la table SQL visible `categories_produits` en `sous_ensemble_produit`.
- Ajoute une migration automatique au demarrage pour renommer l'ancienne table NAS sans perdre les donnees.
- Met a jour le schema de base neuve pour creer directement `sous_ensemble_produit`.
- Ajoute le SQL manuel `database/upgrade_rename_sous_ensemble_v1_4_15.sql`.
- Conserve la logique applicative existante : les sous-ensembles restent rattaches aux Produits via `family_id`.

## 1.4.14

- Corrige la suppression d'historique controle qualite quand aucun numero n'est saisi.
- Ajoute un bouton admin/superadmin pour supprimer tout l'historique QC de tous les produits en une seule action.
- Supprime en masse les fiches `controles_qualite` et les logs produit d'action `controle_qualite`.
- Remet en `Fin de fabrication` les produits actifs concernes par un historique QC afin de refaire les tests proprement.
- Journalise l'action globale avec `quality_history_deleted_all` sans recreer de log `controle_qualite`.

## 1.4.13

- Realise une passe d'audit et d'optimisation pour exploitation NAS avec plusieurs utilisateurs.
- Ajoute un pool SQLAlchemy configurable via `.env` avec recycle, timeout et verification des connexions.
- Ajoute des indexes MariaDB idempotents sur les recherches produits, historiques, statuts et controles qualite.
- Reduit les requetes de statistiques produits et controle qualite en agregats SQL uniques.
- Ajoute un cache court et invalide proprement pour les libelles personnalisables de l'interface.
- Ajoute un cache par requete pour le referentiel Produit / sous-ensemble afin d'eviter les relectures repetitives.
- Encadre le rate-limit en memoire avec une limite de cles et un verrou pour les acces simultanes.
- Fixe Docker sur un worker applicatif unique et ajoute un healthcheck applicatif.
- Supprime les anciennes routes API `dashboard-layout` remplacees par `page-layout` et nettoie le depot legacy associe.

## 1.4.12

- Ajoute la suppression d'historique controle qualite pour un produit ou plusieurs produits, reservee aux admin/superadmin.
- Supprime les fiches QC et les logs `controle_qualite`, puis remet les produits actifs en `Fin de fabrication` pour refaire les tests.
- Clarifie le vocabulaire utilisateur : `Produit` pour Muza/Technopar/Eve et `Sous-ensemble` pour Caisson/Tete/Rallonge/etc.
- Permet de configurer des regles QC sur un Produit complet, en plus des regles propres a chaque sous-ensemble.
- Combine les controles du Produit complet et du sous-ensemble lors du plan QC, cote web et API mobile.
- Met a jour les libelles Android visibles pour l'affectation Produit / sous-ensemble.

## 1.4.11

- Rend personnalisables tous les nouveaux libelles du panneau `Champs et colonnes du tableau`.
- Ajoute les textes de formulaire, aides, confirmations et placeholders aux textes applicatifs configurables.
- Rend personnalisables les nouveaux libelles visibles du `Referentiel articles` et de la fiche article.
- Conserve le comportement : les champs/colonnes se configurent depuis `Liste produits` en mode `Personnalisation Application`.

## 1.4.10

- Deplace la creation des champs/colonnes personnalises depuis `Referentiel articles` vers `Liste produits`.
- Affiche ce panneau uniquement quand le mode `Personnalisation Application` est actif sur la page produits.
- Conserve `Referentiel articles` pour les familles produits, les articles et les choix fixes de fiche.
- Fait revenir les sauvegardes/suppressions de champs vers `Liste produits`.
- Ajoute les libelles personnalisables dedies aux champs et colonnes du tableau produits.

## 1.4.9

- Simplifie l'ecran `Referentiel articles` pour le rendre compréhensible par l'utilisateur.
- Remplace le jargon visible `classe / sous-classe / attribut` par `Famille produit / Article / Champ de fiche`.
- Regroupe les articles par famille et affiche les articles sans famille dans une zone dediee.
- Ajoute un guide visuel en 3 etapes : Famille produit, Article, Champs de fiche.
- Clarifie les messages de sauvegarde et de suppression.

## 1.4.8

- Ajoute le niveau `Classe produit` au-dessus des sous-classes existantes : Muza, Technopar 4, Eve, etc.
- Permet d'ajouter, renommer et supprimer les classes produit et de rattacher chaque sous-classe a une classe.
- Ajoute un filtre classe + sous-classe dans la liste produits et une colonne `Classe`.
- Bloque le passage en stock tant que le controle qualite complet du produit n'est pas termine et OK.
- Expose les classes et sous-classes dans l'API mobile et adapte l'affectation mobile de lot.
- Met a jour Android en version `0.9.12` / `versionCode 22`.
- Ajoute la migration `database/upgrade_product_families_v1_4_8.sql`.

## 1.4.7

- Renomme l'application mobile en `Innled QR`.
- Ajoute l'icone de raccourci Innled et le logo complet sur l'ecran de connexion mobile.
- Ouvre l'application mobile sur le tableau de bord apres connexion.
- Agrandit les boutons `Menu` et `Actualiser`, et ajoute une marge basse de securite pour eviter la barre Android.
- Ajoute l'affectation d'un meme type produit a tout le lot scanne, sans changer les controles qualite individuels.
- Supprime la fonction SAV et l'import CSV de l'application mobile.
- Ameliore le contraste et la lisibilite des boutons dans les cartes mobiles.
- Met a jour Android en version `0.9.11` / `versionCode 21`.

## 1.4.6

- Ajoute les boutons `H-` et `H+` en mode Personnalisation Application pour regler la hauteur des modules.
- Applique la hauteur sauvegardee dans la grille des modules au lieu de recalculer automatiquement la taille au contenu.
- Rend personnalisables les principaux libelles, aides, entetes et boutons de la page Regles QC.
- Met a jour le cache CSS/JS pour charger la nouvelle personnalisation.

## 1.4.5

- Ajoute la suppression de comptes utilisateur par le superadmin.
- Ajoute la reinitialisation du mot de passe des comptes admin et operateur depuis la page utilisateurs.
- Protege le compte connecte et le dernier superadmin contre une suppression accidentelle.
- Invalide les anciennes sessions apres reinitialisation de mot de passe via `session_version`.

## 1.4.4

- Revoit le workflow mobile par lot en parcours lineaire.
- Retire l'affectation produit de l'ecran scanner mobile.
- Ajoute une page mobile dediee a l'affectation des numeros non definis.
- Conserve le lot scanne pendant la verification, l'affectation et les etapes de controle qualite.
- Fait avancer le lot vers l'etape QC suivante uniquement quand l'etape courante le permet.
- Met a jour Android en version `0.9.10` / `versionCode 20`.

## 1.4.3

- Adapte le workflow mobile par lot : scan en liste, verification en base, affectation produit, QC par etape, puis choix du statut final.
- Ecarte les numeros inexistants avant toute operation et affiche la liste des numeros rejetes.
- Ajoute le chargement QC mobile par lot via `sns=` sur `/api/mobile/quality`.
- Met a jour Android en version `0.9.9` / `versionCode 19`.

## 1.4.2

- Clarifie le parametrage QC sous forme Produit -> etapes -> controles.
- Ajoute le choix controle bloquant / non bloquant sur chaque regle QC.
- Applique la logique de validation : un KO bloque seulement si le controle est bloquant.
- Affiche les controles bloquants/non bloquants sur la fiche QC web et mobile.
- Ajoute la migration `database/upgrade_quality_blocking_v1_4_2.sql`.

## 1.4.1

- Remplace l'ancien positionnement fixe des modules par une grille auto-hauteur.
- Ajoute une grille visible en mode `Personnalisation Application`.
- Permet de deplacer, masquer, restaurer et ajuster la largeur des modules autorises.
- Reinitialise les anciennes dispositions de modules via une cle `page_modules_v3`.
- Garde la sauvegarde par utilisateur et par page dans `user_dashboard_layouts`.

## 1.4.0

- Ajoute les controles qualite multi-etapes par sous-classe Produit.
- Permet de configurer le nom et l'ordre des etapes QC depuis les regles QC.
- Fait progresser le produit apres scan : affectation produit, etape QC courante, stock final ou Non conforme.
- Expose l'etape QC courante dans l'API mobile et adapte l'application Android.
- Ajoute la migration `database/upgrade_quality_steps_v1_4.sql`.

## 1.3.3

- Retire le dashboard personnalise separe et le lien "Dashboard perso".
- Garde la personnalisation application pour renommer les libelles et deplacer les modules autorises.
- Supprime le redimensionnement des modules qui creait des cartes trop petites avec barres de defilement.
- Retire la personnalisation de modules des pages Generer, Corbeille, Utilisateurs et Mot de passe.
- Ajoute un filtre par type de produit dans la liste des produits.

## 1.3.2

- Generalise le bouton `Personnalisation Application` aux modules de page.
- Ajoute le deplacement et le redimensionnement des modules sur les pages principales hors liste produits.
- Remplace la personnalisation separee du dashboard par le bouton global.
- Retire le lien vers la page de personnalisation separee.
- Ajuste le dashboard pour que le module des derniers produits ne prenne plus toute la largeur.

## 1.3.1

- Ajoute un mode superadmin "Personnalisation Application" directement sur la page courante.
- Permet de renommer les libelles visibles autorises sans page separee.
- Ajoute le deplacement des colonnes du tableau produits par glisser-deposer.
- Sauvegarde l'ordre des colonnes par utilisateur dans `user_dashboard_layouts`.
- Elargit la mise en page pour mieux occuper toute la largeur disponible.

## 1.3.0

- Ajoute un dashboard personnalisable par utilisateur sur `/dashboard`.
- Ajoute la sauvegarde JSON par utilisateur et par page dans `user_dashboard_layouts`.
- Ajoute les routes API `/api/dashboard-layout` et `/api/dashboard-layout/reset`.
- Ajoute un drag-and-drop/redimensionnement local sans dependance front externe.
- Ajoute un compose parallele port 9000 pour tester la version sans arreter la version 8000.

## 1.2.1

- Transforme le choix Article non cree en alerte admin/superadmin, sans controle qualite.
- Ajoute les alertes Article a creer sur le tableau de bord admin avec action de traitement.
- Rend les controles qualite existants modifiables/supprimables par sous-classe Produit.
- Remplace l'ajout global de controle QC par une edition par section Produit.
- Met a jour l'APK Android pour distinguer les scans enregistres, alertes et refuses.

## 1.2.0

- Ajoute les regles de controle qualite configurables par sous-classe Produit.
- Ajoute le workflow fabrication : affectation en Fin de fabrication, controle qualite dynamique, passage en Stock apres validation.
- Adapte l'API mobile et l'APK Android au scan contextuel.

## 1.1.1

- Corrige le rendu de la page superadmin `/settings/interface`.
- Evite le conflit Jinja entre la cle `items` du groupe et la methode Python `dict.items`.

## 1.1.0

- Ajoute un panneau superadmin de personnalisation de l'interface.
- Centralise les libelles principaux du site dans le parametre `ui_texts`.
- Permet de renommer les menus, boutons, titres et libelles des pages principales.
- Ajoute un lien de navigation vers la personnalisation depuis le tableau de bord superadmin.

## 1.0.0

- Version production APSYS QR / Controle Qualite.
- Ajoute le mode d'acces authentifie configurable par `.env`.
- Permet de desactiver l'acces public aux fiches QR et au formulaire SAV.
- Stabilise la tracabilite utilisateur, l'historique produit et les exports CSV.
- Supprime la partie web de scan en serie.
- Prepare Docker et Android pour un deploiement production plus strict.

## 0.2.0

- Ajoute un `docker-compose.yml` complet avec MariaDB 11.4.
- Utilise des volumes Docker nommes pour eviter les erreurs de permissions Synology.
- Corrige le healthcheck MariaDB pour utiliser `MYSQL_USER` et `MYSQL_PASSWORD`.
- Ajoute `itsdangerous` aux dependances requises par `SessionMiddleware`.
- Ajoute `.env.synology.example` et la documentation Synology.
- Expose la version FastAPI depuis `app.__version__`.

## 0.1.0

- Migration initiale PHP vers FastAPI/Jinja2/SQLAlchemy.
