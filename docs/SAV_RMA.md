# Module SAV / RMA — mode d'emploi

Ce document décrit le module SAV (service après-vente) tel qu'il est **installé sur
`main` au 2026-07-30**. Il est écrit pour un collaborateur qui reprend le module sans
avoir participé à sa construction : il dit ce que le module fait, comment on s'en sert
geste par geste, ce qui est installé mais éteint, et ce qui n'a jamais été vérifié.

Ce n'est ni une documentation de développeur (le code porte ses propres commentaires),
ni un document destiné aux clients.

> **Les trois tableaux de référence de ce document sont vérifiés par un test**
> (`tests/test_documentation_sav_matrix.py`) : la matrice des transitions, la liste des
> résolutions et la carte des permissions. Si le code évolue sans que ce fichier soit
> mis à jour, la suite de tests échoue. Un tableau faux serait plus nuisible qu'un
> tableau absent — parce que quelqu'un s'y fierait.
>
> Ce que le test compare : les **valeurs techniques** (statuts, cibles, résolutions, clés
> de permission), les **libellés français** des statuts et résolutions, la nature
> terminal/actif, et les colonnes **oui/non** par rôle. Ce qu'il ne compare pas : les
> colonnes de description en français libre, et tout le texte hors tableaux — ceux-là
> peuvent vieillir sans que rien ne le signale.

---

## 1. Vocabulaire — trois objets à ne pas confondre

| Objet | Table | Ce que c'est |
|---|---|---|
| **Demande SAV** | `demandes_sav` | Un signalement brut arrivé de l'extérieur. Pas encore un dossier : ni client rattaché, ni numéro. |
| **Dossier SAV** (RMA) | `rma_cases` | Le dossier de travail, numéroté `RMA-AAAA-XXXXXX`, rattaché à un client, porteur d'un statut. |
| **Produit du dossier** | `rma_items` | Un produit pris en charge par le dossier (une ligne par numéro de série). Réception et diagnostic se font **par produit**. |

Une demande **devient** un dossier par une conversion manuelle (voir la section 8).
Les deux ne fusionnent jamais : la demande garde son propre statut de traitement.

Autour du dossier vivent trois annexes : le **journal** (`rma_events`, ajout seulement,
jamais modifié ni supprimé), les **commentaires** (`rma_comments`, internes ou visibles
par le client) et les **pièces jointes** (`rma_attachments`).

### Les valeurs techniques sont en anglais, les libellés en français

`rma_cases.status` stocke `UNDER_DIAGNOSIS`, l'écran affiche « En diagnostic ». La
correspondance vit dans `app/domain/rma/constants.py`. **Renommer une valeur technique
exigerait une migration de données** — ne jamais le faire à la légère.

⚠️ Ne pas confondre le **statut du dossier SAV** (anglais, 12 valeurs, ci-dessous) avec
le **statut du produit** (français, `« SAV »`, `« Réparé »`…, dans
`app/domain/constants.py`). Ce sont deux axes distincts. Leur seul point de contact est
le statut produit `« SAV »`, posé quand un produit entre dans un dossier.

---

## 2. Le cycle de vie d'un dossier

Chemin normal : la demande devient un dossier, le produit arrive à l'atelier, on
diagnostique, on répare, on renvoie, on clôture.

```mermaid
flowchart TD
    DRAFT["Brouillon"] --> OPEN["Ouvert"]
    OPEN --> WFR["En attente de réception"]
    OPEN --> RECEIVED["Reçu"]
    WFR --> RECEIVED
    RECEIVED --> DIAG["En diagnostic"]

    DIAG --> REPAIR["En réparation"]
    DIAG --> WFC["En attente du client"]
    DIAG --> WFP["En attente de pièce"]
    DIAG --> READY["Prêt à retourner"]

    REPAIR --> WFC
    REPAIR --> WFP
    REPAIR --> READY
    WFC --> DIAG
    WFC --> REPAIR
    WFP --> REPAIR

    READY --> SHIPPED["Expédié"]
    READY --> CLOSED["Clôturé"]
    SHIPPED --> CLOSED

    CLOSED -.->|"réouverture"| DIAG
    CANCELLED["Annulé"]

    classDef terminal fill:#e8e8e8,stroke:#666,stroke-width:2px
    class CLOSED,CANCELLED terminal
```

Trois règles ne se lisent pas sur ce schéma sans être dites :

1. **« Annulé » est atteignable depuis n'importe quel statut actif** (les dix premiers).
   Le schéma ne trace pas ces dix flèches, elles l'auraient rendu illisible. « Annulé »
   est un cul-de-sac définitif : rien n'en sort.
2. **« Clôturé » n'est pas immuable.** C'est le seul statut terminal dont on peut
   ressortir, et par une seule porte : la **réouverture**, qui ramène le dossier « En
   diagnostic ». C'est le point le plus neutre pour ré-instruire un dossier, et il est
   en amont de toutes les branches de traitement.
3. **On peut clôturer sans expédier** (`Prêt à retourner → Clôturé`) : le client vient
   parfois chercher son produit.

---

## 3. La matrice des transitions

Depuis chaque statut, voici **exactement** les statuts atteignables. Toute transition
absente de ce tableau est refusée par le serveur, quelle que soit la permission détenue.

« Nature » vaut `actif` (le dossier est en cours de traitement) ou `terminal` (le
dossier est sorti du flux).

<!-- RMA-MATRIX:BEGIN — tableau vérifié par tests/test_documentation_sav_matrix.py. Ne pas éditer à la main sans relancer ce test. -->

| Statut | Libellé | Nature | Statuts atteignables |
|---|---|---|---|
| `DRAFT` | Brouillon | actif | `CANCELLED`, `OPEN` |
| `OPEN` | Ouvert | actif | `CANCELLED`, `RECEIVED`, `WAITING_FOR_RECEPTION` |
| `WAITING_FOR_RECEPTION` | En attente de réception | actif | `CANCELLED`, `RECEIVED` |
| `RECEIVED` | Reçu | actif | `CANCELLED`, `UNDER_DIAGNOSIS` |
| `UNDER_DIAGNOSIS` | En diagnostic | actif | `CANCELLED`, `IN_REPAIR`, `READY_TO_RETURN`, `WAITING_FOR_CUSTOMER`, `WAITING_FOR_PART` |
| `IN_REPAIR` | En réparation | actif | `CANCELLED`, `READY_TO_RETURN`, `WAITING_FOR_CUSTOMER`, `WAITING_FOR_PART` |
| `WAITING_FOR_CUSTOMER` | En attente du client | actif | `CANCELLED`, `IN_REPAIR`, `UNDER_DIAGNOSIS` |
| `WAITING_FOR_PART` | En attente de pièce | actif | `CANCELLED`, `IN_REPAIR` |
| `READY_TO_RETURN` | Prêt à retourner | actif | `CANCELLED`, `CLOSED`, `SHIPPED` |
| `SHIPPED` | Expédié | actif | `CANCELLED`, `CLOSED` |
| `CLOSED` | Clôturé | terminal | `UNDER_DIAGNOSIS` |
| `CANCELLED` | Annulé | terminal | *(aucune)* |

<!-- RMA-MATRIX:END -->

⚠️ **Ce tableau décrit la structure du graphe, pas la totalité des conditions.** Une
seule condition s'y ajoute : `CLOSED` y figure comme cible de « Prêt à retourner » et
« Expédié », mais la transition est **refusée sans résolution** (section 4). Aucune autre
transition ne porte de condition supplémentaire.

### Quelle permission pour quelle transition

La machine à états ne connaît **pas** les permissions : elle dit si une transition est
structurellement légale, et rien d'autre. Le droit est vérifié par le geste employé, et
la règle est courte :

- aller vers **`CLOSED`** → `rma.close` (et une résolution est obligatoire) ;
- aller vers **`CANCELLED`** → `rma.cancel` ;
- **`CLOSED` → `UNDER_DIAGNOSIS`** (la réouverture) → `rma.reopen` ;
- **toutes les autres** transitions du tableau → `rma.transition`.

⚠️ Ces quatre gestes sont des écrans distincts, pas un seul menu déroulant. Le geste
générique de changement de statut **refuse** explicitement `CLOSED`, `CANCELLED` et la
réouverture : on ne clôture pas un dossier par inadvertance en choisissant une ligne
dans une liste.

---

## 4. Les résolutions de clôture

**Une clôture sans résolution est refusée par le serveur.** C'est la seule donnée
obligatoire du module : la question « qu'a-t-on fait de ce produit ? » doit avoir une
réponse.

<!-- RMA-RESOLUTIONS:BEGIN — tableau vérifié par tests/test_documentation_sav_matrix.py. -->

| Résolution | Libellé |
|---|---|
| `REPAIRED` | Réparé |
| `REPLACED` | Remplacé |
| `REFUNDED` | Remboursé |
| `NO_FAULT_FOUND` | Aucun défaut constaté |
| `OUT_OF_WARRANTY` | Hors garantie |
| `UNREPAIRABLE` | Irréparable |
| `RETURNED_WITHOUT_ACTION` | Retourné sans intervention |

<!-- RMA-RESOLUTIONS:END -->

À la **réouverture** d'un dossier, la résolution et la date de clôture sont **effacées** :
un dossier rouvert n'a plus de conclusion, et il faudra en fournir une nouvelle pour le
re-clôturer.

---

## 5. La carte des permissions `rma.*`

Quinze permissions. « opérateur » et « admin » sont les **rôles système** livrés avec
l'application ; le super-administrateur détient tout par construction et ne figure dans
aucune table de permissions.

<!-- RMA-PERMISSIONS:BEGIN — tableau vérifié par tests/test_documentation_sav_matrix.py. -->

| Permission | Ce qu'elle ouvre | opérateur | admin |
|---|---|---|---|
| `rma.view` | Voir la liste des dossiers, un dossier, la boîte des demandes | oui | oui |
| `rma.create` | Créer un dossier ; convertir une demande en dossier | non | oui |
| `rma.edit` | Modifier priorité / description / contact ; ajouter ou retirer un produit ; **régénérer ou révoquer le lien public** | non | oui |
| `rma.assign` | Affecter le dossier à un utilisateur | non | oui |
| `rma.transition` | Changer le statut (hors clôture, annulation, réouverture) | non | oui |
| `rma.receive` | Enregistrer la réception d'un produit | oui | oui |
| `rma.diagnose` | Renseigner diagnostic, intervention, résultat, technicien | oui | oui |
| `rma.close` | Clôturer un dossier (résolution obligatoire) | non | oui |
| `rma.cancel` | Annuler un dossier | non | oui |
| `rma.reopen` | Rouvrir un dossier clôturé | non | non |
| `rma.view_internal_comments` | Voir les commentaires internes | non | oui |
| `rma.add_comments` | Ajouter un commentaire ; **supprimer n'importe quel commentaire** (voir la note ci-dessous) | oui | oui |
| `rma.manage_attachments` | Ajouter, télécharger, supprimer une pièce jointe | non | oui |
| `rma.print_label` | Imprimer la planche d'étiquettes du dossier | non | oui |
| `rma.export` | Exporter les dossiers SAV | non | oui |

<!-- RMA-PERMISSIONS:END -->

Cinq points à connaître :

- **`rma.reopen` n'est accordée à personne par défaut**, pas même à l'admin. Rouvrir un
  dossier clôturé défait une clôture signée : c'est une décision rare. Le
  super-administrateur l'a par construction, et le responsable peut la déléguer à un
  rôle depuis `/admin/roles` sans toucher au code.
- **Sans `rma.view_internal_comments`, aucun commentaire interne n'est envoyé au
  navigateur.** Ce n'est pas un masquage à l'affichage : le serveur ne les met pas dans
  la page. Il n'y a donc rien à trouver dans le code source de la page.
- **`rma.add_comments` permet aussi de SUPPRIMER**, et pas seulement ses propres
  commentaires : il n'y a **aucun contrôle d'auteur**. Un porteur de cette permission peut
  effacer le commentaire de n'importe qui. Deux garde-fous seulement : un commentaire
  interne n'est pas supprimable sans `rma.view_internal_comments` (on n'efface pas un fil
  qu'on ne peut pas lire), et la suppression est **logique** — la ligne reste en base avec
  sa date de suppression, rien n'est perdu.
- **Toucher au lien public relève de `rma.edit`, pas de `rma.print_label`.** Imprimer
  est un geste d'atelier ; couper l'accès d'un client est une décision sur le dossier.
- **`rma.export` ne garde aucune fonction aujourd'hui** : la permission existe et est
  accordée à l'admin, mais aucun écran d'export de dossiers SAV n'est installé. Voir la
  section 11.

### ⚠️ Les permissions sont des données, pas du code

Modifier les valeurs par défaut dans le code ne change **rien** à une installation
existante : les permissions des rôles ont été écrites en base au moment de la migration
qui les a semées. Sur une installation en service, une permission nouvellement voulue
doit être **cochée à la main** dans `/admin/roles`. C'est le cas aujourd'hui pour
`rma.view_internal_comments` sur le rôle opérateur (voir la section 11).

---

## 6. Les procédures

Toutes se passent dans **SAV → Dossiers** (`/sav/dossiers`), sauf mention contraire.

### 6.1 Créer un dossier

1. Ouvrir **SAV → Dossiers** (`/sav/dossiers`), cliquer sur **Nouveau dossier**.
2. Choisir le **client** (obligatoire — le dossier est toujours rattaché à un client
   du référentiel).
3. Choisir la **priorité** (Normale par défaut) et saisir la description du problème.
4. Cliquer sur **Créer le dossier**. Le numéro `RMA-AAAA-XXXXXX` est attribué
   automatiquement, l'année est celle
   de l'horloge de l'application, et le compteur repart à 1 chaque année.
5. Ajouter les produits concernés (section 6.2).

### 6.2 Ajouter un produit au dossier

1. Sur la page du dossier, bloc **Produits**, saisir le **numéro de série** (ou choisir
   le produit).
2. Renseigner la **panne déclarée** par le client.
3. Cliquer sur **Ajouter un produit**. Le statut du produit passe à `« SAV »` et son
   statut précédent est mémorisé
   pour être restauré si le produit est retiré du dossier.

⚠️ Un même numéro de série ne peut pas figurer **deux fois dans le même dossier**. En
revanche, **rien n'empêche le même produit d'être dans deux dossiers actifs
différents** : le module le tolère et sait retrouver son vrai statut d'origine dans
l'autre dossier. Il n'y a **aucun garde-fou** à ce sujet — à savoir avant d'ouvrir un
second dossier sur une machine déjà en SAV.

Un produit ne peut pas être ajouté à un dossier **clôturé ou annulé** : il faut le
rouvrir d'abord.

### 6.3 Réceptionner un retour

La réception se fait **produit par produit** : c'est le colis qui arrive, pas le dossier.

1. Sur la page du dossier, ouvrir le bloc du produit reçu.
2. Renseigner la **date de réception** (laisser vide = maintenant), l'**état esthétique**
   constaté et les **accessoires** présents dans le colis.
3. Cliquer sur **Enregistrer la réception**. Le journal enregistre le geste.
4. **Séparément**, faire passer le **dossier** au statut « Reçu » avec **Changer le
   statut**. Les
   deux gestes sont distincts et volontairement : un dossier de cinq produits n'est pas
   « Reçu » parce que le premier colis est arrivé.

*Permission : `rma.receive` pour l'étape 3, `rma.transition` pour l'étape 4.*

### 6.4 Diagnostiquer

1. Faire passer le dossier « En diagnostic » (**Changer le statut**).
2. Ouvrir le bloc du produit à diagnostiquer.
3. Renseigner le **diagnostic** (ce qu'on a trouvé), l'**intervention** (ce qu'on a
   fait) et le **résultat**.
4. Désigner le **technicien** si ce n'est pas soi.
5. Cliquer sur **Enregistrer le diagnostic**.
6. Orienter le dossier : « En réparation », « En attente de pièce », « En attente du
   client » ou directement « Prêt à retourner ».

*Permission : `rma.diagnose` pour l'étape 5, `rma.transition` pour les étapes 1 et 6.*

### 6.5 Clôturer un dossier

1. Amener le dossier à « Prêt à retourner » ou « Expédié ».
2. Bloc **Clôturer — résolution**, choisir une **résolution** dans la liste de la
   section 4 (le champ est obligatoire).
3. Cliquer sur **Clôturer**.

La date de clôture est posée automatiquement. **Sans résolution, la clôture est
refusée** — ce n'est pas une validation d'écran, c'est le serveur qui refuse.

*Permission : `rma.close`.*

### 6.6 Rouvrir un dossier clôturé

1. Ouvrir le dossier clôturé.
2. Cliquer sur **Rouvrir**.
3. Le dossier repasse « En diagnostic ». **La résolution et la date de clôture sont
   effacées.**
4. Reprendre l'instruction, puis re-clôturer avec une nouvelle résolution.

*Permission : `rma.reopen` — accordée à personne par défaut, à cocher dans
`/admin/roles`.*

Un dossier **annulé** ne se rouvre pas. C'est définitif.

### 6.7 Imprimer la planche d'étiquettes

L'étiquette porte le numéro de dossier, le nom du client, les numéros de série et un
**QR code** vers la page de suivi client.

1. Sur la page du dossier, renseigner **Étiquettes à imprimer (planche Avery J8165, 8 par
   page)** : de 1 à 8 exemplaires.
2. Cliquer sur **Étiquette PDF (J8165)**.
3. Le PDF se télécharge. L'impression est enregistrée au journal du dossier.

⚠️ **Si le lien public a été révoqué, l'impression est refusée** avec un message
demandant de le régénérer d'abord. C'est volontaire : un QR mort imprimé sur un carton
est pire que pas de QR — et une étiquette collée ne se ré-imprime pas.

⚠️ **Aujourd'hui ce QR mène à une page en 404.** Voir la section 9 : ce n'est pas une
panne, la consultation client est installée mais éteinte. **Ne pas coller d'étiquettes
de production sur des colis clients avant que l'interrupteur ne soit allumé.**

*Permission : `rma.print_label`.*

### 6.8 Régénérer ou révoquer le lien public

Le dossier porte un **jeton opaque** ; l'adresse de suivi client est
`<domaine public>/r/<jeton>`. Le lien complet ne s'affiche que sur la page du dossier.

**Régénérer** (le client a transmis son lien à un tiers, ou l'étiquette est perdue) :

1. Page du dossier, bloc du lien public → **Régénérer**.
2. Un nouveau jeton est tiré. **L'ancienne adresse cesse immédiatement de fonctionner :
   toutes les étiquettes déjà imprimées sont périmées.**
3. Réimprimer la planche d'étiquettes (section 6.7).

**Révoquer** (couper tout accès client à ce dossier) :

1. Page du dossier, bloc du lien public → **Révoquer**.
2. Le jeton est supprimé : plus aucune adresse ne mène à ce dossier, et le dossier
   **disparaît de la base miroir** à la synchronisation suivante.
3. L'impression d'étiquette est désormais refusée pour ce dossier jusqu'à régénération.

Le geste et son auteur sont journalisés ; **la valeur du jeton ne l'est jamais** — le
journal d'un dossier est lisible par tout porteur de `rma.view`, il ne doit pas contenir
la clé d'accès publique.

*Permission : `rma.edit` pour les deux gestes.*

---

## 7. Ce que le client peut voir, et ce qu'il ne verra jamais

La page de suivi client ne lit **jamais** la base de travail : elle lit une **base
miroir** séparée, alimentée par recopie. Ce qui n'a pas été recopié est hors d'atteinte,
même en cas de faille sur la page publique.

**Jamais recopié, sans case à cocher, par construction** : le diagnostic,
l'intervention, le résultat, le technicien, l'état esthétique, les accessoires, les
commentaires **internes**, **toutes** les pièces jointes, **tout** le journal
d'événements, le contact, la priorité, l'affectataire et les identifiants internes.

**Toujours recopié** quand la consultation est active : le numéro de dossier, le statut
(en libellé français) et la date d'ouverture.

**Recopié seulement si la case est cochée** dans les réglages, et décoché par défaut :
date de réception, date de clôture, résolution, nom du client, numéros de série,
désignations, panne déclarée, et les commentaires marqués « visible par le client »
(l'auteur y est réduit au libellé neutre « Service SAV »).

La liste des champs cochables est **en dur dans le code** et le chargeur des réglages
filtre ce qu'il lit : un champ absent du code ne peut pas être publié, même par une
écriture directe en base.

⚠️ **Aucun filtre de statut sur la consultation client** : un dossier clôturé ou annulé
reste consultable — c'est même le moment où le client regarde. À ne pas confondre avec
`PUBLIC_MIRROR_STATUSES`, qui restreint la publication des **fiches produit** et ne
joue aucun rôle ici.

---

<!-- =========================================================================
     SECTION REMPLAÇABLE — bornes conservées (test : le coordinateur garde le repère).
     Remplacée au merge de S8 (v1.50.0, 2026-07-30) par le coordinateur, comme
     prévu par la note de livraison du lot G. Elle décrit désormais les DEUX
     canaux d'alimentation de la boîte « Demandes SAV ».
     ========================================================================= -->

## 8. Comment une demande arrive dans la boîte « Demandes SAV »

Deux canaux alimentent la boîte. Dans les deux cas, la règle est la même et elle est
verrouillée par test : **une demande ne devient JAMAIS un dossier toute seule** — le
numéro RMA n'est attribué qu'au clic humain de conversion.

### Canal 1 — l'espace client du portail (depuis v1.50.0)

Le client **connecté à son espace portail** ouvre l'onglet SAV (`/client/sav`) et dépose
une demande sur **un produit de son organisation** (le rattachement est vérifié côté
serveur, à partir de sa session — jamais du formulaire).

- il peut joindre **jusqu'à 4 photos de 8 Mo** ; le format est vérifié sur le contenu
  réel du fichier, pas sur son extension ;
- il est plafonné à **5 demandes par 24 heures** ;
- après dépôt, il voit **« Demande reçue » et rien d'autre** : ni numéro, ni statut,
  ni avancement (décision PO).

La demande est d'abord écrite dans la **base portail** (boîte aux lettres). L'intranet
la **relève** — automatiquement toutes les 5 minutes, et à chaque ouverture de l'écran
« Demandes SAV » — puis la recopie dans la boîte principale avec ses photos. Aucune
requête ne va du public vers l'intranet : c'est l'intranet qui vient chercher. Une
demande relevée ne peut ni se perdre ni se dupliquer (relève verrouillée, reprise sur
panne).

Le canal peut être fermé par l'exploitant (`APSYS_PORTAL_SAV_ENABLED=false` : l'onglet
disparaît et la page répond 404).

### Canal 2 — le formulaire public `/sav` (historique)

1. Le visiteur ouvre `/sav` (éventuellement pré-rempli via `/sav?sn=...`).
2. Il saisit numéro de série, nom, e-mail, téléphone (optionnel) et description du
   problème (10 caractères minimum).
3. Le serveur vérifie que le **numéro de série existe** — sinon la demande est refusée.
4. La demande est enregistrée dans la boîte au statut **« Nouvelle »**.

Plafond de **5 demandes par tranche de 10 minutes et par adresse IP**, champ piège
invisible contre les robots. ⚠️ **Ce formulaire n'est pas forcément ouvert au public** :
son accès sans connexion dépend de l'interrupteur décrit en section 10. Fermé, `/sav`
renvoie le visiteur anonyme vers l'accueil (et refuse la soumission avec un code 401).

### Relever la boîte et convertir

1. Ouvrir **SAV → Demandes** (`/sav/demandes`). La liste est paginée par 50 et filtrable
   par statut : **Nouvelle**, **En cours**, **Terminée**, **Annulée**. L'entrée de menu
   porte un **compteur** des demandes non traitées.
2. Sur la demande à traiter, cliquer sur **Convertir**.
3. Choisir le **client** du référentiel auquel rattacher la demande. C'est un choix
   humain et il est obligatoire : une demande ne porte qu'un nom et un e-mail libres,
   jamais un client identifié.
4. Choisir la **priorité** du futur dossier.
5. Cliquer sur **Convertir en dossier SAV**. En un seul geste indivisible : le dossier SAV
   est créé, le produit du numéro de série y est attaché, et la demande d'origine bascule
   en **« En cours »**. Deux conversions simultanées de la même demande donnent **un
   seul** dossier — la seconde est refusée proprement.
6. On arrive directement sur le dossier créé.

Le dossier garde un lien vers la demande dont il est issu ; la demande n'est jamais
supprimée.

*Permissions : `rma.view` pour relever la boîte, `rma.create` pour convertir.*

### Ce qui n'existe pas

- Aucune **notification** (mail ou autre) : le compteur du menu est le seul signal.
  L'envoi de mail est un lot ultérieur, décidé mais non commencé.
- Aucune **conversion automatique** : toute demande devient un dossier par décision
  humaine, jamais autrement.

<!-- FIN DE LA SECTION REMPLAÇABLE (section 8) -->

---

## 9. Installé mais éteint : la consultation client par QR

**C'est la première question qu'on pose en découvrant le module :** on imprime une
étiquette, on scanne le QR, et on obtient un **404**. Ce n'est pas une panne.

### Pourquoi le QR renvoie 404 aujourd'hui

La page de suivi client ne lit pas la base de travail, elle lit la **base miroir**. La
recopie des dossiers vers ce miroir est commandée par un interrupteur, **`rma_public_enabled`,
éteint par défaut**. Le lot a été livré volontairement inactif : c'est la première fois
qu'une donnée de dossier SAV franchit la cloison vers l'extérieur.

Éteint, les tables miroir du SAV sont **vides**. La page publique ne trouve donc aucun
dossier derrière le jeton et répond 404 — le comportement correct pour un jeton qui ne
désigne rien.

### Comment l'allumer

1. Aller dans **Réglages SAV** (entrée de navigation sous SAV, permission
   `reglages.systeme` — écran créé au lot P5, les réglages y ont déménagé depuis
   l'écran Sync SQL qui ne porte plus que la mécanique de synchronisation).
2. Dans le bloc de consultation client SAV, cocher l'interrupteur maître.
3. Cocher les champs optionnels que l'on accepte de publier (tous décochés par défaut ;
   voir la section 7 pour ce qui est publiable et ce qui ne l'est jamais).
4. Enregistrer, puis lancer une synchronisation (écran **Sync SQL**,
   « Synchroniser maintenant »).
5. Vérifier qu'un dossier apparaît bien en scannant le QR d'une étiquette.

**Prérequis technique** : la migration de la base miroir doit avoir été jouée. Sans
elle, la recopie des dossiers SAV est ignorée en silence — sans faire échouer la
synchronisation des fiches produit.

### Ce que garantit l'extinction

**Éteint, les tables miroir du SAV sont vides.** L'interrupteur gouverne la **copie**,
pas l'affichage : l'éteindre après l'avoir allumé **purge** les tables miroir à la
synchronisation suivante. Ce n'est pas une page qu'on masque en laissant les données
derrière — il n'y a plus de données de l'autre côté de la cloison.

Un dossier dont le lien a été **révoqué** disparaît du miroir de la même façon.

---

## 10. L'interrupteur de la surface publique SAV

Distinct du précédent, et souvent confondu avec lui : **`public_sav_enabled`** commande
l'accès **sans connexion** au formulaire public `/sav` (section 8).

| | `public_sav_enabled` (section 10) | `rma_public_enabled` (section 9) |
|---|---|---|
| Ce qu'il commande | l'accès anonyme au **formulaire de demande** `/sav` | la **recopie des dossiers** vers la base miroir |
| Éteint, alors… | `/sav` exige une connexion (401 en soumission) | les tables miroir du SAV sont **vides**, le QR client renvoie 404 |
| Où le régler | **Réglages SAV**, bloc « Surface publique SAV » | **Réglages SAV**, bloc consultation client SAV |

Les deux sont **éteints par défaut** et exigent la permission `reglages.systeme`.

⚠️ **Un troisième réglage passe devant les deux.** Le verrou global
`require_authentication` (variable d'environnement, **actif par défaut**) impose la
connexion sur **toutes** les surfaces publiques. Tant qu'il est actif, cocher la case
ci-dessus ne suffit pas à ouvrir `/sav` : la connexion reste exigée. Autrement dit,
ouvrir le formulaire au public demande **deux** décisions, dont une seule est dans
l'interface.

### Deux sources de vérité, une règle écrite

`public_sav_enabled` existe à la fois comme **variable d'environnement**
(`APSYS_PUBLIC_SAV_ENABLED`) et comme **réglage en base**. La règle est la même que
pour l'URL publique de base :

> **La valeur en base gagne dès qu'elle a été écrite une fois.** La variable
> d'environnement ne sert que de valeur **initiale**, tant qu'aucun enregistrement n'a
> eu lieu depuis les Réglages.

Conséquences à connaître :

- Au premier démarrage d'une installation neuve, aucune valeur n'existe en base : c'est
  l'environnement qui décide, et son défaut est **fermé**.
- **Dès le premier enregistrement de la page Réglages SAV**, une valeur existe en base et
  c'est elle qui décide pour toujours. Modifier le `.env` ensuite n'a plus d'effet sur
  cette surface. La case affichée reflète toujours l'état **effectif**, donc enregistrer
  la page sans y toucher conserve le comportement en cours.
- Le contrôle de configuration au démarrage (qui exige une base miroir configurée quand
  une surface publique est active) lit la **variable d'environnement** : il s'exécute
  avant tout accès à la base. Une installation qui n'active la surface qu'en base
  échappe donc à ce contrôle de démarrage.

---

## 11. Ce qui n'a jamais été vérifié, et ce qui reste à faire

Cette section est délibérément sans détour : ce qui suit est **écrit, testé
automatiquement, mais jamais constaté par un humain**.

### Jamais vérifié en conditions réelles

- **L'impression de la planche J8165 du SAV n'a jamais été faite.** Le PDF est produit
  et ses tests passent, mais aucune planche n'a jamais été imprimée puis mesurée sur une
  vraie feuille Avery J8165. Une dérive verticale d'impression a déjà été constatée sur
  ce format dans un autre contexte du projet : **contrôler l'alignement sur une planche
  d'essai avant tout usage de production.**
- **Le rendu de la page client SAV n'a jamais été regardé dans un navigateur.** La
  consultation étant restée éteinte depuis sa livraison, personne n'a vu la page réelle.
  Sa mise en page, son rendu mobile et sa lisibilité sont **inconnus**. À regarder au
  moment d'allumer l'interrupteur de la section 9, avant d'y envoyer un client.
- **La recette fonctionnelle du module n'est pas soldée.** Ce que révélera le passage en
  recette doit revenir dans ce document.

### Écarts entre ce qui est déclaré et ce qui fonctionne

- **`rma.export` ne garde aucune fonction.** La permission est déclarée et accordée à
  l'admin, mais aucun écran ni aucune route d'export de dossiers SAV n'existe. La cocher
  ou la décocher ne change rien aujourd'hui.
- **Rien n'empêche d'ouvrir deux dossiers actifs sur le même produit.** Le cadrage
  évoquait une règle « ce produit est-il déjà dans un autre dossier actif ? », mais aucun
  refus n'est implémenté : le module tolère la situation et sait retrouver le vrai statut
  d'origine du produit. À surveiller à l'usage (section 6.2).
- **`rma.add_comments` permet de supprimer le commentaire de n'importe qui**, sans
  contrôle d'auteur (section 5). La suppression est logique, donc réversible en base.

### À la main du responsable

- **Cocher `rma.view_internal_comments` sur le rôle opérateur**, dans `/admin/roles`, sur
  l'installation en service. Il a été décidé au cadrage que l'atelier voit les
  commentaires internes, mais les permissions des rôles sont des **données** semées à la
  migration : aucun changement du code ne les modifie rétroactivement. Cette case est
  donc à cocher une fois, à la main, sur chaque installation existante.
- **Distribuer `rma.reopen`** au rôle qui doit pouvoir rouvrir un dossier clôturé
  (personne ne l'a par défaut).

---

## 12. Où vit quoi, si vous devez ouvrir le code

| Ce que vous cherchez | Fichier |
|---|---|
| Les 12 statuts, les 7 résolutions, les libellés français | `app/domain/rma/constants.py` |
| La matrice des transitions (`ALLOWED_TRANSITIONS`) | `app/domain/rma/state_machine.py` |
| Les 15 permissions et leurs défauts par rôle | `app/domain/permissions.py` |
| Les gestes métier (créer, réceptionner, clôturer, rouvrir…) | `app/application/rma/` |
| Les écrans et leurs gardes de permission | `app/web/routes/rma.py` |
| Le formulaire public de demande | `app/web/routes/sav.py` |
| La recopie vers la base miroir | `app/domain/mirror_sync.py` |
| Le test qui vérifie les tableaux de ce document | `tests/test_documentation_sav_matrix.py` |

Voir aussi `docs/ARCHITECTURE.md` pour les couches de l'application et
`docs/DEPLOY_MIGRATIONS.md` pour la conduite des migrations.
