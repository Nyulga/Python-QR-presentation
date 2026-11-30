# User Stories — Python QR (intranet de traçabilité innled)

> One story = one shippable slice, written to be executed by an agent.
> Id format: `s<number>-<short-slug>` — reused in every pipeline file and in the branch name.
>
> Découpage initial du périmètre de `docs/prd.md` (2026-11-30). Produit **existant** : chaque
> story corrige ou complète la boucle fabrication → étiquettes → contrôle qualité → expédition →
> comptes, pour qu'elle tienne en usage quotidien réel. Aucune refonte.
> Les constats ci-dessous ont été vérifiés dans le code à `d595026`, pas repris de notes.
> Ordre = risque pour l'intégrité de la chaîne d'abord, confort ensuite.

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
- Hors story (action PO) : créer les rôles métier atelier / qualité / logistique via `/admin/roles` (`app/web/routes/roles.py:67-176`). Par défaut il n'existe que `superadmin`, `admin`, `operateur` (`app/domain/permissions.py:227-231`) et `operateur` regroupe scan, `qc.effectuer` et `logistique.expedier`.

## Story s02-qc-ne-retrograde-pas-expedie — Un contrôle qualité ne fait jamais revenir un appareil expédié en arrière
Source: docs/prd.md

**As a** contrôleur qualité **I want** qu'un contrôle saisi sur un appareil déjà expédié soit refusé **so that** la chaîne d'un appareil parti chez le client ne soit jamais réécrite.

### Complexity
3 — logique métier, plusieurs statuts, deux résultats (OK / KO).

### Acceptance criteria
- [ ] AC1 — Enregistrer un contrôle OK sur une série au statut « Expédié » (ou en aval, `PUBLIC_MIRROR_STATUSES`) est refusé avec un message, et son statut, son emplacement et son contrôle existant restent inchangés.
- [ ] AC2 — Enregistrer un contrôle KO sur une série « Expédié » (ou en aval) est refusé de la même façon : elle ne passe pas en « Non conforme ».
- [ ] AC3 — Sur une série en amont d'« Expédié », un contrôle OK et un contrôle KO gardent leur comportement actuel.

### Dependencies
Aucune.

### Agentic notes
- Constat : `app/application/qualite/enregistrer_controles.py:188-190` passe en « Non conforme » sans condition sur KO ; `:200-205` remet le statut fiche de fabrication sur OK dès que le statut courant n'est ni fin de fab ni fiche — **y compris « Expédié »**. La vue ciblée `/quality?sn=` charge tout produit actif (`app/web/routes/quality.py:75-76`).
- Réutiliser la règle existante `refuse_product_change_when_delivered` / `PUBLIC_MIRROR_STATUSES` (`app/domain/product_save.py:91-116`) plutôt qu'une nouvelle liste de statuts.
- Vérifier si l'API mobile passe par le même service ; si oui, la règle couvre les deux canaux, sinon le signaler dans la recherche.
- Piège : migrations **additives** uniquement ; cette story ne doit en demander aucune.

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
- [ ] AC4 — Un contrôle KO retire aussi la série de son bundle.

### Dependencies
s02-qc-ne-retrograde-pas-expedie (même règle « en amont d'Expédié »).

### Agentic notes
- Constat : `app/domain/repositories/product_write.py:266-286` et `app/application/qualite/historique.py:83` remettent le statut à « en cours » sans toucher emplacement ni bundle ; la remise en masse n'a **aucun filtre de statut**.
- La sortie de bundle existe déjà côté `persist` : `app/domain/product_save.py:285-293` (`BundleRepository.remove_product`) — la réutiliser.
- Décision PO (2026-07-28, ANO-7) : un élément qui change d'état sort automatiquement du bundle, on ne refuse pas le changement.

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
Source: docs/prd.md

**As an** administrateur **I want** que l'import CSV refuse une ligne dont le statut n'est pas un statut d'entrée autorisé **so that** aucun appareil n'apparaisse « Expédié » sans être passé par la chaîne.

### Complexity
2 — validation d'un champ à l'import, rapport de lignes refusées existant.

### Acceptance criteria
- [ ] AC1 — Une ligne CSV dont le statut est « Expédié » (ou un statut en aval, ou un texte inconnu) est refusée avec un motif dans le rapport d'import, et rien n'est écrit pour elle.
- [ ] AC2 — Une ligne avec un statut d'entrée autorisé, ou sans statut, s'importe comme aujourd'hui.
- [ ] AC3 — Les autres lignes du même fichier ne sont pas affectées par une ligne refusée.

### Dependencies
Aucune.

### Agentic notes
- Constat : la colonne `statut` est en texte libre ; seul « fin de fab » est réécrit (`app/domain/services/product_import_service.py:226-228`). Le reste de l'import est déjà protégé (identité, QC : `:120-193`, `:280-281`).
- La liste des statuts d'entrée autorisés est à établir en recherche à partir des constantes existantes (`app/domain/constants.py`), pas à inventer.

## Story s08-rapport-chaine-complete — Mesurer les appareils expédiés à chaîne incomplète
Source: docs/prd.md

**As a** responsable (PO) **I want** une page qui liste, pour une période, les appareils expédiés et ceux dont la chaîne est incomplète **so that** je mesure le signal d'adoption du PRD (100 % pendant 2 mois).

### Complexity
3 — une requête sur plusieurs tables, une période, un calcul de pourcentage.

### Acceptance criteria
- [ ] AC1 — Pour une période donnée, la page affiche le nombre d'appareils passés à « Expédié » et le pourcentage à chaîne complète.
- [ ] AC2 — Un appareil est « à chaîne complète » s'il a une fiche de fin de fabrication, un contrôle qualité OK et une expédition enregistrés ; sinon il est listé avec l'étape manquante.
- [ ] AC3 — Une période sans expédition affiche 0 appareil, sans erreur ni pourcentage trompeur.
- [ ] AC4 — La page est réservée aux rôles qui ont la permission de lecture des journaux ou d'administration.

### Dependencies
s02-qc-ne-retrograde-pas-expedie, s03-expedition-exige-qc-ok (sans elles, la mesure compterait des chaînes réécrites ou non contrôlées).

### Agentic notes
- La date de passage à « Expédié » se lit dans le journal des changements de statut (`logger.log(... "status_changed" ...)`) — à confirmer en recherche, ne pas supposer une colonne dédiée.
- Lecture seule, aucune migration. Pas de nouvelle god route : un module de route dédié.

## Story s09-preuve-restauration — Prouver que la dernière sauvegarde se restaure
Source: docs/prd.md

**As a** responsable (PO) **I want** une commande qui restaure la dernière sauvegarde dans une base temporaire, la compare à la production et garde la trace du test **so that** la conservation des données à vie soit prouvée, pas supposée.

### Complexity
3 — plusieurs bases (5 dumps), intégration Docker, comparaison de comptes.

### Acceptance criteria
- [ ] AC1 — La commande restaure le dernier dump dans une base temporaire, jamais dans la base principale.
- [ ] AC2 — Elle vérifie l'empreinte SHA-256 du dump et échoue explicitement si elle ne correspond pas.
- [ ] AC3 — Elle compare le nombre de séries (et de contrôles qualité) entre la base restaurée et la production et affiche l'écart.
- [ ] AC4 — Chaque exécution, réussie ou non, écrit une ligne datée de résultat dans un journal de tests de restauration.
- [ ] AC5 — La base temporaire est supprimée à la fin, même en cas d'échec.

### Dependencies
Aucune.

### Agentic notes
- Existant : service `apsys-backup` (`docker-compose.yml:291+`, 5 bases, SHA-256, rétention 7 j local / 30 j offsite) et `scripts/restore_from_archive.py`, qui reconstruit déjà dans une base cible et **refuse d'écraser la base principale**. Procédure manuelle actuelle : `docs/PROD_CHECKLIST.md:507-530` (§15), `docs/OPS_DEPLOY.md:191-204`.
- Pièges NAS connus : pas de `$(...)` dans le shell NAS, `sudo` obligatoire pour docker, sonder depuis l'intérieur du conteneur.
- Ne jamais écrire d'IP ni de domaine réel dans un fichier versionné.
