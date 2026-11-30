# User Stories — Python QR (intranet de traçabilité innled)

> One story = one shippable slice, written to be executed by an agent.
> Id format: `s<number>-<short-slug>` — reused in every pipeline file and in the branch name.
>
> Découpage initial du périmètre de `docs/prd.md` (2026-11-30, corrigé après la revue
> `docs/reviews/stories.md`). Produit **existant** : chaque story corrige ou complète la boucle
> fabrication → étiquettes → contrôle qualité → expédition → comptes, pour qu'elle tienne en
> usage quotidien réel. Aucune refonte.
> Les constats ci-dessous ont été vérifiés dans le code à `5f483d5`, pas repris de notes.

## Couverture du périmètre (audit 2026-11-30)

| Fonction du PRD | Stories | Audité sans défaut (rien à livrer) |
|---|---|---|
| Fin de fabrication : fiche + génération des séries `IN-` | s10, s11, s12, s07 | Numéros de fiche FAB/PL/BDL issus d'un compteur verrouillé ; génération sans insertion partielle ; `IN-` ne peut pas croiser le legacy ; entrée en stock et en bundle exigent « Produit fabriqué » + date + ordre ; permissions et CSRF présents sur web et mobile. |
| Étiquettes QR / plaque L6008 imprimées | s13 | Série imprimée et QR issus de la même ligne ; pagination (189 par page) correcte ; permissions `series.generer` ; jeton posé à chaque création ; l'Android reconnaît `/p/<jeton>` et les anciens `?sn=`. Pas de plaque CE imprimable séparée : le CE est une image fixe de l'étiquette L6008. |
| Contrôle qualité par référence (web + mobile) | s02, s04, s05, s06 | — |
| Stock → bundle → bon de livraison / packing list → expédié | s03, s14, s15 | Documents figés (PDF reconstruit depuis `rows_json`, sans chemin de mise à jour) ; bundle non modifiable après expédition ; séries listées = séries contrôlées ; permissions `logistique.expedier` / `logistique.administrer`. |
| Comptes et rôles internes | s01 + actions PO (fin de fichier) | — |
| Critère de succès 3 (mesure de l'adoption) | s08 | — |
| Critère de succès 4 (restauration prouvée) | s09 | — |

Décisions PO du 2026-11-30, inscrites dans `docs/prd.md` (« Décisions PO ») :
- **s07** reste dans le périmètre : c'est l'import CSV de **produits** (entrée de séries en fabrication), distinct de l'import Legacy exclu.
- **s08** et **s09** sont des **exceptions explicites** à l'exclusion « aucune nouvelle fonction » : sans elles, les critères de succès 3 et 4 ne sont ni mesurables ni prouvables.
- **s13** ne touche le réglage de la fiche publique que pour un contrôle de longueur de l'URL.

**Ordre d'exécution conseillé** (risque pour l'intégrité de la chaîne d'abord, dépendances
respectées) : s02, s10, s03, s14, s15, s04, s11, s13, s12, s01, s05, s06, s07, s09, s08. Les dépendances déclarées dans chaque
story restent la règle.

## Story s01-compte-sans-ecrasement — Créer un compte n'écrase jamais un compte existant
Source: docs/prd.md

**As an** administrateur **I want** que la création d'un compte refuse un identifiant déjà pris **so that** je puisse ouvrir les ~10 comptes de l'équipe sans remplacer par erreur le mot de passe d'un collègue.

### Complexity
2 — formulaire + persistance, une règle.

### Acceptance criteria
- [ ] AC1 — Créer un compte avec un identifiant inexistant crée le compte avec le rôle choisi.
- [ ] AC2 — Créer un compte avec l'identifiant d'un compte existant est refusé avec un message explicite, et le mot de passe, le rôle et l'état du compte existant restent inchangés.
- [ ] AC3 — Changer le rôle ou réinitialiser le mot de passe d'un compte existant reste possible par les actions dédiées.

### Dependencies
Aucune.

### Agentic notes
- `/users/save` est aujourd'hui un **upsert** : il remplace silencieusement le mot de passe d'un compte non-superadmin existant (`app/web/routes/users.py:84-100`). Les actions dédiées existent déjà dans le même fichier (`users.py:37-208`).
- Toutes ces routes exigent `utilisateurs.gerer` (superadmin) : ne pas affaiblir ce contrôle.
- La création des rôles métier n'est pas du code : voir « Actions PO » en fin de fichier.

## Story s02-qc-ne-retrograde-pas-expedie — Un contrôle qualité ne fait jamais revenir un appareil expédié en arrière
Source: docs/prd.md

**As a** contrôleur qualité **I want** qu'un contrôle saisi sur un appareil déjà expédié soit refusé, sur le web comme sur le mobile **so that** la chaîne d'un appareil parti chez le client ne soit jamais réécrite.

### Complexity
3 — logique métier, plusieurs statuts, deux résultats (OK / KO), deux canaux.

### Acceptance criteria
- [ ] AC1 — Sur le **web**, enregistrer un contrôle OK sur une série au statut « Expédié », « Vendu », « Installé », « SAV », « Réparé » ou « Réformé » est refusé avec un message, et son statut, son emplacement et son contrôle existant restent inchangés.
- [ ] AC2 — Sur le **web**, enregistrer un contrôle KO sur une série à l'un de ces statuts est refusé de la même façon : elle ne passe pas en « Non conforme ».
- [ ] AC3 — Sur le **mobile** (`/api/.../quality/save`), un contrôle OK ou KO sur une série à l'un de ces statuts est refusé avec un motif dans la réponse, et la série reste inchangée.
- [ ] AC4 — Sur une série en amont d'« Expédié », un contrôle OK et un contrôle KO gardent leur comportement actuel, sur le web et sur le mobile.

### Dependencies
Aucune.

### Agentic notes
- **Deux services distincts, même défaut** : web `app/application/qualite/enregistrer_controles.py:188-205`, mobile `app/application/qualite/enregistrer_controles_mobile.py:250-267`. Sur OK, les deux remettent « Fiche de fin de fab » dès que le statut n'est ni « Produit fabriqué » ni « Fiche de fin de fab » — **y compris « Expédié » et « SAV »**. Sur KO, les deux passent en « Non conforme » sans condition. Le mobile journalise la réécriture (`quality_overwrite_reason`) mais l'applique quand même.
- La liste des statuts d'aval existe : `PUBLIC_MIRROR_STATUSES` (`app/domain/constants.py:34-41`) ; la règle `refuse_product_change_when_delivered` (`app/domain/product_save.py:91-116`) s'appuie dessus. La réutiliser, ne pas créer de seconde liste ; poser la règle à un seul endroit appelé par les deux services.
- Piège SAV : si la recherche montre que le parcours SAV (hors périmètre) s'appuie sur un recontrôle QC d'un appareil « SAV » ou « Réparé », **s'arrêter et demander au PO** avant de le bloquer.
- Migrations **additives** uniquement ; cette story ne doit en demander aucune.

## Story s03-expedition-exige-qc-ok — On ne peut expédier qu'un appareil au contrôle qualité OK
Source: docs/prd.md

**As a** logisticien **I want** que l'expédition refuse tout appareil dont le contrôle qualité n'est pas OK **so that** aucun appareil non contrôlé ne parte chez un client.

### Complexity
2 — une règle ajoutée à un contrôle déjà centralisé.

### Acceptance criteria
- [ ] AC1 — Expédier une série en stock sans contrôle qualité est refusé avec un motif explicite.
- [ ] AC2 — Expédier une série en stock dont le contrôle est « en cours » ou KO est refusé avec un motif explicite.
- [ ] AC3 — Expédier un bundle contenant au moins une série sans contrôle OK est refusé en entier et nomme la ou les séries fautives.
- [ ] AC4 — Une série en stock au contrôle OK s'expédie comme aujourd'hui, sur le web et sur le mobile.

### Dependencies
Aucune.

### Agentic notes
- Le contrôle est déjà centralisé et appelé par les 3 routes d'expédition : `app/domain/shipping_eligibility.py:84-100` (`motif_de_refus`), via `app/web/routes/logistique.py:203,271` et `app/api/routes/mobile/logistique.py:113`. Il ne teste que corbeille, « Non conforme » et emplacement « Stock », **jamais le QC**.
- `motif_de_refus` est une fonction pure sur `Product` : il faudra lui fournir l'état du QC sans casser sa pureté (paramètre ou pré-chargement).
- L'AC3 couvre aussi le cas d'une série passée KO alors qu'elle était déjà dans un bundle : le bundle ne peut plus partir.
- Piège : données de production possiblement déjà en « Stock » sans QC OK — la story ne les corrige pas, elle bloque seulement leur expédition.

## Story s04-reset-qc-sort-du-stock — Effacer l'historique QC sort l'appareil du stock et de son bundle
Source: docs/prd.md

**As a** contrôleur qualité **I want** qu'une remise à zéro du contrôle retire l'appareil du stock et de son bundle, et ne touche jamais un appareil expédié **so that** un appareil à recontrôler ne reste pas expédiable.

### Complexity
3 — plusieurs états (statut, emplacement, bundle), action unitaire et en masse.

### Acceptance criteria
- [ ] AC1 — Remettre à zéro le QC d'une série en stock la passe en « Contrôle qualité en cours », vide son emplacement « Stock » et la retire de son bundle (le bundle est conservé).
- [ ] AC2 — Remettre à zéro le QC d'une série « Expédié » (ou en aval) est refusé, en unitaire comme en masse.
- [ ] AC3 — Une remise à zéro en masse ne touche que les séries en amont d'« Expédié » et indique combien ont été ignorées.

### Dependencies
s02-qc-ne-retrograde-pas-expedie (même règle « en amont d'Expédié »).

### Agentic notes
- Constat : `app/domain/repositories/product_write.py:266-286` et `app/application/qualite/historique.py:83` remettent le statut à « en cours » sans toucher emplacement ni bundle ; la remise en masse n'a **aucun filtre de statut**.
- La sortie de bundle existe déjà côté `persist` : `app/domain/product_save.py:285-293` (`BundleRepository.remove_product`) — la réutiliser.
- Décision PO (2026-07-28, ANO-7) : un élément qui change d'état sort automatiquement du bundle, on ne refuse pas le changement.
- Le cas « contrôle KO sur une série déjà en bundle » n'est pas traité ici : s03 AC3 empêche ce bundle de partir.

## Story s05-qc-web-avertit-reecriture — Le contrôle web prévient avant d'écraser un contrôle existant
Source: docs/prd.md

**As a** contrôleur qualité **I want** être prévenu sur le web avant d'écraser un contrôle déjà saisi **so that** je ne perde pas sans le savoir le contrôle d'un collègue.

### Complexity
2 — un avertissement + une confirmation, logique déjà écrite pour le mobile.

### Acceptance criteria
- [ ] AC1 — Ouvrir le contrôle web d'une série qui a déjà un contrôle affiche un avertissement avec la raison (même texte que le mobile).
- [ ] AC2 — Enregistrer sans confirmer n'écrase pas le contrôle existant.
- [ ] AC3 — Enregistrer après confirmation écrase le contrôle et l'historique garde l'ancien.
- [ ] AC4 — Une série sans contrôle existant s'enregistre sans avertissement.

### Dependencies
s02-qc-ne-retrograde-pas-expedie (même service `enregistrer_controles.py`, à ne pas modifier en parallèle).

### Agentic notes
- Le mobile prévient déjà : `app/api/routes/product.py:144-156` (`warn_quality_overwrite`) via `quality_overwrite_reason` (`app/domain/quality_details.py:45-68`). Le web (`enregistrer_controles.py:129-168`, gabarit `app/templates/quality/index.html`) ne l'appelle jamais.
- Réutiliser `quality_overwrite_reason`, ne pas dupliquer la règle.

## Story s06-recontroler-depuis-conformes — Recontrôler un appareil depuis la liste des conformes
Source: docs/prd.md

**As a** contrôleur qualité **I want** un lien « Recontrôler » sur chaque ligne de la liste des contrôles conformes **so that** je puisse reprendre un contrôle sans retaper la série.

### Complexity
1 — un lien dans un gabarit.

### Acceptance criteria
- [ ] AC1 — Chaque ligne de la liste des conformes affiche un lien « Recontrôler » qui ouvre le contrôle ciblé de cette série.
- [ ] AC2 — Le lien n'apparaît pas pour une série « Expédié » ou en aval.

### Dependencies
s05-qc-web-avertit-reecriture (le recontrôle doit d'abord prévenir avant d'écraser).

### Agentic notes
- `app/templates/quality/passed.html:94-112` n'a que le lien série et « Historique ». Modèle à suivre : `app/templates/quality/failed.html:91-93` (lien « Contrôler » vers `/quality?sn=`).

## Story s07-import-csv-statut-controle — L'import CSV n'accepte que des statuts d'entrée valides
Source: docs/prd.md — fonction « Fin de fabrication » (entrée des séries). Décision PO 2026-11-30 : dans le périmètre, distinct de l'import Legacy.

**As an** administrateur **I want** que l'import CSV de produits refuse une ligne dont le statut n'est pas un statut d'entrée autorisé **so that** aucun appareil n'apparaisse « Expédié » sans être passé par la chaîne.

### Complexity
2 — validation d'un champ à l'import, rapport de lignes refusées existant.

### Acceptance criteria
- [ ] AC1 — Une ligne CSV dont le statut est « Expédié » (ou un statut en aval, ou un texte inconnu) est refusée avec un motif dans le rapport d'import, et rien n'est écrit pour elle.
- [ ] AC2 — Une ligne avec un statut d'entrée autorisé, ou sans statut, s'importe comme aujourd'hui.
- [ ] AC3 — Les autres lignes du même fichier ne sont pas affectées par une ligne refusée.

### Dependencies
Aucune.

### Agentic notes
- C'est l'import du catalogue produits (`produits.importer`, `app/domain/services/product_import_service.py`), pas l'import Legacy (`app/.../legacy`, hors périmètre) : ne pas toucher au second.
- Constat : la colonne `statut` est en texte libre ; seul « fin de fab » est réécrit (`product_import_service.py:226-228`). Le reste de l'import est déjà protégé (identité, QC : `:120-193`, `:280-281`).
- La liste des statuts d'entrée autorisés est à établir en recherche à partir des constantes existantes (`app/domain/constants.py`), pas à inventer.

## Story s08-rapport-chaine-complete — Mesurer les appareils expédiés à chaîne incomplète
Source: docs/prd.md — critère de succès 3. Décision PO 2026-11-30 : exception explicite à l'exclusion « aucune nouvelle fonction ».

**As a** responsable (PO) **I want** une page qui liste, pour une période, les appareils expédiés et ceux dont la chaîne est incomplète **so that** je mesure le signal d'adoption du PRD (100 % pendant 2 mois).

### Complexity
3 — une requête sur plusieurs tables, une période, un calcul de pourcentage.

### Acceptance criteria
- [ ] AC1 — Pour une période donnée, la page affiche le nombre d'appareils passés à « Expédié » et le pourcentage à chaîne complète.
- [ ] AC2 — Un appareil est « à chaîne complète » s'il a une fiche de fin de fabrication, un contrôle qualité OK et une expédition enregistrés ; sinon il est listé avec l'étape manquante.
- [ ] AC3 — Une période sans expédition affiche « 0 appareil expédié » et « — » à la place du pourcentage, sans erreur.
- [ ] AC4 — Un utilisateur sans la permission `journal.consulter` reçoit un refus d'accès (403) ; un utilisateur qui l'a voit la page.

### Dependencies
s02-qc-ne-retrograde-pas-expedie, s03-expedition-exige-qc-ok (sans elles, la mesure compterait des chaînes réécrites ou non contrôlées).

### Agentic notes
- La date de passage à « Expédié » se lit dans le journal des changements de statut (`logger.log(... "status_changed" ...)`) — à confirmer en recherche, ne pas supposer une colonne dédiée.
- Permission réutilisée (`journal.consulter`, `app/domain/permissions.py:102`) : aucune permission nouvelle.
- Lecture seule, aucune migration. Pas de nouvelle god route : un module de route dédié.

## Story s09-preuve-restauration — Prouver que la dernière sauvegarde se restaure
Source: docs/prd.md — critère de succès 4.

**As a** responsable (PO) **I want** une commande qui restaure la dernière sauvegarde des bases de traçabilité dans des bases temporaires, la compare à la production et garde la trace du test **so that** la conservation des données à vie soit prouvée, pas supposée.

### Complexity
3 — deux bases, intégration Docker, comparaison de comptes.

### Acceptance criteria
- [ ] AC1 — La commande restaure le dernier dump de la **base principale** (`main-*.sql.gz`) et le dernier dump de la **base archive** (`archive-*.sql.gz`), chacun dans une base temporaire, jamais dans les bases de production.
- [ ] AC2 — Elle vérifie l'empreinte SHA-256 de chaque dump et échoue explicitement si l'une ne correspond pas.
- [ ] AC3 — Elle compte les séries de la base principale restaurée et les séries de production **créées avant l'horodatage du dump** : le test **réussit si les deux nombres sont égaux** et **échoue** sinon, en listant les séries en écart.
- [ ] AC4 — Chaque exécution, réussie ou non, écrit une ligne datée (dump testé, comptes, verdict RÉUSSI / ÉCHEC) dans un journal de tests de restauration.
- [ ] AC5 — Les bases temporaires sont supprimées à la fin, même en cas d'échec.

### Dependencies
Aucune.

### Agentic notes
- Existant : service `apsys-backup` (`docker-compose.yml:291+`) qui produit jusqu'à 5 dumps (`main`, `archive`, `mirror`, `portal`, `legacy`) avec SHA-256 (rétention 7 j local / 30 j offsite), et `scripts/restore_from_archive.py`, qui reconstruit déjà dans une base cible et **refuse d'écraser la base principale**. Procédure manuelle actuelle : `docs/PROD_CHECKLIST.md:507-530` (§15), `docs/OPS_DEPLOY.md:191-204`.
- Miroir, portail et Legacy sont hors périmètre de ce cycle : ne pas les restaurer ici.
- AC3 suppose une date de création par série : à confirmer en recherche. Si elle n'existe pas, **s'arrêter et demander au PO** le critère de remplacement — ne pas en inventer un. Une purge de corbeille faite après le dump fera échouer le test : c'est voulu, l'écart est listé.
- Pièges NAS connus : pas de `$(...)` dans le shell NAS, `sudo` obligatoire pour docker, sonder depuis l'intérieur du conteneur.
- Ne jamais écrire d'IP ni de domaine réel dans un fichier versionné.

## Story s10-fin-fab-refuse-aval — Une fiche de fin de fabrication ne réécrit jamais un appareil déjà avancé
Source: docs/prd.md — fonction « Fin de fabrication ».

**As an** opérateur d'atelier **I want** que la validation d'une fiche de fin de fabrication n'accepte que des séries à « Fiche de fin de fab », et une seule fois chacune **so that** un appareil en stock, expédié ou en SAV ne retombe jamais en « Produit fabriqué » et ne reçoive pas une seconde fiche.

### Complexity
3 — deux canaux (web, mobile), règle de statut + dédoublonnage.

### Acceptance criteria
- [ ] AC1 — Sur le **web**, valider une fiche contenant une série qui n'est pas au statut « Fiche de fin de fab » (par exemple « Expédié », « SAV » ou en stock) refuse cette série avec un motif : son statut, sa date de fabrication et son ordre de fabrication restent inchangés, et elle n'apparaît pas sur la fiche FAB créée.
- [ ] AC2 — Sur le **mobile** (`/mobile/manufacturing/save`), la même série est refusée de la même façon, avec un motif dans la réponse.
- [ ] AC3 — Sur le mobile, une même série envoyée deux fois dans un envoi n'est validée qu'une fois : le compteur renvoyé vaut 1 et la fiche FAB n'a qu'une ligne pour elle.
- [ ] AC4 — Une série au statut « Fiche de fin de fab » avec un contrôle OK se valide comme aujourd'hui, sur le web et sur le mobile.

### Dependencies
s02-qc-ne-retrograde-pas-expedie (s02 empêche un expédié de revenir à « Fiche de fin de fab » ; sans elle, la règle de s10 se contournerait par un contrôle OK).

### Agentic notes
- Constat : `finalize_manufacturing_sheet` (`app/domain/repositories/product_write.py:248-263`) ne filtre que série, corbeille et QC OK — **jamais le statut**. L'écran ne liste que les « Fiche de fin de fab » (`app/domain/repositories/product_query_quality_lists.py:301,333`), mais les POST acceptent toute série : web `app/application/manufacturing/valider_fiches.py:144`, mobile `app/application/manufacturing/fin_fabrication_mobile.py:133`.
- Dédoublonnage : le web le fait déjà (`_selected_serials`, `app/web/routes/manufacturing.py:39-41`) ; le mobile boucle sur `items` sans dédoublonner (`fin_fabrication_mobile.py:99-155`). Réutiliser la même règle, ne pas en écrire une seconde.
- Hors story, à faire trancher par le PO en recherche : les routes de validation n'exigent que `scan.utiliser`, alors que `fabrication.valider` existe et ne garde que la suppression (`manufacturing.py:249`). Ne pas changer la permission sans décision.

## Story s11-plancher-legacy-tous-prefixes — La génération refuse tout numéro réservé au legacy, quel que soit le découpage
Source: docs/prd.md — fonction « Génération des séries » (différenciation : numéro unique garanti).

**As an** administrateur **I want** que la génération refuse une plage dont un numéro complet tombe dans une plage legacy réservée, quelle que soit la façon de répartir préfixe et départ **so that** aucun numéro neuf ne double une série des fichiers Excel, absente de la base.

### Complexity
2 — une règle de validation, deux canaux qui partagent le service.

### Acceptance criteria
- [ ] AC1 — Générer avec le préfixe `A0` et le départ `00001` (soit `A000001`) est refusé avec le même message que `A` + `000001`.
- [ ] AC2 — Générer avec le préfixe `P` et le départ `E0001` (soit `PE0001`, sous le plancher `PE`) est refusé.
- [ ] AC3 — Une plage dont tous les numéros complets sont au-dessus du plancher de leur famille legacy est acceptée comme aujourd'hui.
- [ ] AC4 — Le refus s'applique aussi à la génération depuis le mobile.

### Dependencies
Aucune.

### Agentic notes
- Constat : `app/domain/services/serial_service.py:191-202` cherche le plancher par préfixe **exact** (`LEGACY_SERIAL_FLOORS.get(normalize_serial(prefix))`) et abandonne le contrôle dès que le départ commence par des lettres (`if start_static: return None`). Appelé par `app/application/serials/generation.py:95` (web) et `:186` (mobile).
- La règle doit porter sur le **numéro complet** (préfixe + départ), pas sur le préfixe saisi. Garder l'effet de bord documenté dans la docstring (`A0000001` refusé, voulu).
- Les séries legacy ne sont pas en base (37 157 dans Excel) : le contrôle de doublon ne peut pas les voir, seul le plancher protège.

## Story s12-generation-concurrente — Deux opérateurs qui génèrent en même temps reçoivent un message clair
Source: docs/prd.md — fonction « Génération des séries » (usage quotidien par ~10 personnes).

**As an** opérateur **I want** que la génération, si un collègue vient de prendre les mêmes numéros, m'affiche un message clair au lieu d'une erreur serveur **so that** je sache quoi faire sans appeler l'administrateur.

### Complexity
2 — capter une erreur de contrainte unique, un message, deux canaux.

### Acceptance criteria
- [ ] AC1 — Quand l'insertion d'une plage échoue sur la contrainte d'unicité des séries, le web affiche un message « ces numéros viennent d'être pris, relancez la génération » (pas d'erreur 500), et aucune série de la plage n'est enregistrée.
- [ ] AC2 — Dans le même cas, le mobile reçoit une réponse 409 avec ce motif.
- [ ] AC3 — Une génération sans conflit se déroule comme aujourd'hui.

### Dependencies
Aucune.

### Agentic notes
- Constat : `app/application/serials/generation.py:81` et `:110` calculent le prochain numéro et vérifient les doublons sans verrou ; le perdant de la course tombe sur la contrainte unique dans `insert_generated`, et l'`IntegrityError` remonte en 500 générique (`main.py:469`). Aucun doublon n'est stocké : seul le message manque.
- Ne pas ajouter de verrou global ni de migration : capter l'erreur, annuler la transaction, renvoyer le motif.
- Test : simuler le conflit en insérant la série juste avant l'appel, pas avec deux threads.

## Story s13-etiquettes-sans-qr-mort — Une planche d'étiquettes s'imprime toujours, et jamais avec un QR mort
Source: docs/prd.md — fonction « Étiquettes QR / plaque L6008 imprimées », critère de succès 2.

**As an** opérateur **I want** que la planche L6008 refuse clairement ce qu'elle ne peut pas imprimer correctement au lieu de planter ou d'imprimer un QR qui ne mène nulle part **so that** chaque étiquette collée sur un appareil se scanne.

### Complexity
2 — deux contrôles de données avant le rendu, un réglage validé.

### Acceptance criteria
- [ ] AC1 — Enregistrer une URL publique de base trop longue pour tenir dans le QR de l'étiquette est refusé dans le réglage, avec un message qui donne la longueur maximale.
- [ ] AC2 — Si l'URL déjà enregistrée est trop longue, demander la planche affiche ce même message au lieu d'une erreur 500.
- [ ] AC3 — Une série de la génération sans jeton public (par exemple purgée de la corbeille) n'est pas imprimée : la planche sort sans elle et un message nomme la ou les séries ignorées.
- [ ] AC4 — Une génération dont toutes les séries ont un jeton s'imprime comme aujourd'hui.

### Dependencies
Aucune.

### Agentic notes
- Constat 1 : `app/domain/labels/qr.py:56` lève `LabelDataError` si le module QR passe sous `QR_MIN_MODULE_PT` ; ni `renderer.py:140` ni la route `app/web/routes/serial.py:579` ne la captent. Avec la case QR de 30,625 pt (`geometry.py:120`), l'URL tient en ~62 octets (QR version 4, niveau M), soit une base d'environ 45 caractères — **calcul à confirmer en recherche**, puis déduire la limite du code plutôt que la coder en dur. Le réglage est enregistré tel quel (`app/application/settings/fiche_publique.py:31-32`).
- Constat 2 : `app/domain/services/public_token.py:75-85` construit `{mirror}/p/` même avec un jeton vide. Cas réel : vider la corbeille (`product_trash.py:101`) supprime le produit mais laisse la ligne de `serial_generation_items` (`models.py:732`). L'Android (`ScanInputResolver.kt:86`) prend alors l'URL entière pour un numéro de série.
- Le réglage de l'URL publique relève de la fiche publique (hors périmètre) : n'ajouter que la validation de longueur, ne rien changer d'autre à cet écran.
- Hors story (constaté, non bloquant) : l'intranet web n'a pas de route `/p/{jeton}` ; un scan au poste web ouvre la fiche publique. Le scan atelier se fait sur Android, qui résout bien le jeton.

## Story s14-expedition-sans-double — Une série ne peut pas être expédiée deux fois
Source: docs/prd.md — fonction « Stock → bundle → bon de livraison / packing list → expédié ».

**As a** logisticien **I want** que l'expédition revérifie au moment d'écrire que les séries ne sont pas déjà expédiées **so that** un double-clic ou une expédition simultanée web + mobile ne crée jamais deux packing lists pour les mêmes appareils.

### Complexity
3 — concurrence, écriture conditionnelle, document figé à ne créer qu'une fois.

### Acceptance criteria
- [ ] AC1 — Expédier des séries déjà au statut « Expédié » est refusé : aucune nouvelle packing list n'est créée et leur numéro de commande reste celui de la première expédition.
- [ ] AC2 — Si, au moment d'écrire, une partie des séries a été expédiée entre-temps, toute l'expédition est annulée avec un motif qui nomme ces séries, et aucune packing list n'est créée.
- [ ] AC3 — Une expédition normale crée une seule packing list, comme aujourd'hui, sur le web et sur le mobile.
- [ ] AC4 — Le libellé de chaque bundle figé sur la packing list est le bon, quel que soit le nombre de bundles en stock (au-delà de 500 compris).

### Dependencies
s03-expedition-exige-qc-ok (même chaîne d'éligibilité ; ne pas les modifier en parallèle).

### Agentic notes
- Constat : l'éligibilité est vérifiée dans `preparer_expedition` (`app/domain/shipping_eligibility.py:146-152`), mais l'écriture (`app/domain/repositories/product_write.py:118-121`) ne filtre que série + corbeille, sans `statut != "Expédié"` ni verrou. `create_from_entries` (`app/application/logistique/bons_livraison.py:66-73`) crée la note même si `ship` n'a mis à jour aucune ligne.
- Piste : écriture conditionnelle sur le statut et comparaison du nombre de lignes mises à jour au nombre attendu, dans la même transaction que la création de la note. Pas de migration.
- AC4 : le libellé vient de `stock_bundles(500)` (`app/web/routes/logistique.py:330-332`, `app/api/routes/mobile/logistique.py:173`) — le lire pour les bundles expédiés eux-mêmes, pas dans une liste tronquée.
- Test AC2 : simuler l'expédition concurrente en changeant le statut entre la préparation et l'écriture, pas avec deux threads.

## Story s15-serie-un-seul-bundle — Une série n'appartient qu'à un seul bundle
Source: docs/prd.md — fonction « Stock → bundle → bon de livraison / packing list → expédié ».

**As a** logisticien **I want** que la création d'un bundle refuse une série déjà rangée dans un autre bundle **so that** la packing list d'un bundle corresponde toujours au carton physique.

### Complexity
2 — une règle à la création, deux canaux qui partagent le service.

### Acceptance criteria
- [ ] AC1 — Créer un bundle avec une série déjà présente dans un autre bundle est refusé avec un motif qui nomme la série et son bundle actuel ; aucun bundle n'est créé.
- [ ] AC2 — Le refus s'applique aussi à la création de bundle depuis le mobile.
- [ ] AC3 — Une série retirée de son bundle (règle ANO-7) peut être mise dans un nouveau bundle.
- [ ] AC4 — Un bundle de séries libres se crée comme aujourd'hui.

### Dependencies
Aucune.

### Agentic notes
- Constat : `create_bundle` (`app/domain/repositories/bundle.py:30-58`) ajoute les `BundleItem` sans chercher d'appartenance existante ; `creer_bundle_fin_fab` (`app/application/manufacturing/entree_stock.py:130`) n'exige que « Produit fabriqué », et la mise en bundle ne change que l'emplacement (`:159`), donc la série reste éligible à un second bundle.
- Piège : des séries peuvent déjà être dans deux bundles en production. La story ne les corrige pas ; la recherche compte combien, pour décision PO.

## Actions PO hors stories (à suivre, pas du code)

- [ ] **Rôles métier** — créer les rôles atelier / qualité / logistique dans `/admin/roles`. Par défaut, seuls `superadmin`, `admin` et `operateur` existent (`app/domain/permissions.py:227-231`), et `operateur` regroupe le scan, `qc.effectuer` et `logistique.expedier`. Critère de succès 1.
- [ ] **Comptes** — ouvrir les ~10 comptes avec le bon rôle (après s01), et vérifier que chacun s'est connecté au moins une fois. Critère de succès 1.
- [ ] **Recette de bout en bout en production** — après livraison des stories, faire passer un appareil réel par toute la boucle sur le NAS, sur le web et sur le mobile : fiche de fin de fabrication → étiquette imprimée et scannée → contrôle qualité → bundle / packing list → expédié. Noter le résultat. Critère de succès 2.
- [ ] **Début de la mesure** — une fois la recette verte, lancer les 2 mois de mesure avec la page de s08. Critère de succès 3.
