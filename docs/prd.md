# PRD — Python QR (intranet de traçabilité innled)

> Cadrage d'un produit **existant**, validé section par section avec le PO le 2026-11-26.
> Objet : audit, recadrage et mise en service réelle — **pas de refonte, on repart de la base existante**.

## Idea validation
### Problem
La société **innled** fabrique des produits LED sous la marque **innled**. Elle doit pouvoir
retrouver toute la vie de chaque appareil à partir de son numéro de série : fabrication,
contrôle, expédition, SAV, et ce que voit le client final.

Avant l'outil : des fichiers **Excel** (37 157 séries legacy) et du **papier**.

Ce que ça coûte : une traçabilité perdue, des numéros de série en double qui passent sans
alerte, de la ressaisie, et aucune réponse fiable quand un client appelle pour un appareil.

### Target users
**Équipe interne innled — une dizaine de personnes** (pas toutes en même temps), sur
l'intranet en réseau local et l'application Android :
- **Atelier / fabrication** : fiches de fin de fabrication, scan des séries sur Android.
- **Contrôle qualité** : contrôles par référence, sur le web ou sur le mobile.
- **Logistique** : stock, bundles, bons de livraison, packing lists, expédition.
- **SAV** : dossiers RMA, photos, retours.
- **Administrateurs** : références, rôles, import/export, réglages.

**Externes** :
- **Clients professionnels** : portail client (en ligne, inutilisé, ils ne savent pas qu'il existe).
- **Client final / installateur** : scan du QR de la plaque → fiche publique, sans compte.

**État réel au 2026-11-26** : l'application est en production mais **personne ne l'utilise** —
l'équipe ne saisit pas ses fabrications dedans, donc le portail n'a rien à montrer.

### Hypothesis to verify
**Hypothèse** : l'équipe interne innled (~10 personnes) saisira chaque appareil à chaque étape —
fabrication → contrôle → expédition — à la place d'Excel et du papier.

**Signal mesurable** : pendant **2 mois consécutifs**, **100 %** des appareils expédiés ont leur
chaîne complète dans l'application (fiche de fabrication, contrôle qualité, expédition), sans
aucun suivi Excel en parallèle.

**Vérifiée avant de construire ?** **Non.** L'application a été construite avant d'être utilisée.

## Starting point
- Situation: existing codebase — application déjà développée et déployée sur le NAS (v1.2.1), qui fonctionne mais n'est pas utilisée. On réutilise toute la base existante.
- Product type: internal tool — application web (intranet en réseau local, FastAPI + MariaDB), application mobile Android (scan atelier), petite surface publique (fiche produit consultable par QR).

## Reference
**L'application actuelle (v1.2.1)** fait foi : c'est elle la spécification vivante, et le
cadrage se mesure par rapport à son comportement.

Historique : elle provient de la migration vers Python de l'ancien site « Innled QR V3.2 »
(**arrêté, ne tourne plus**) et des fichiers Excel de séries.

Ce dont on n'a **pas** besoin : de l'ancien site V3.2 (entièrement remplacé) ; de continuer à
tenir les Excel — ils ne servent **que** de source d'import pour la base legacy.

## Perimeter
### In scope (core loop)
La boucle que suit une série dans l'usine. Toutes ces fonctions **existent déjà** : le cycle
consiste à les auditer, les corriger et les rendre prêtes pour un usage quotidien réel.

| Feature | Complexity (1-5) | Why this score |
|---|---|---|
| Fin de fabrication : fiche + génération des séries `IN-` | 3 | Plusieurs statuts, préfixes, canaux mobile + web |
| Étiquettes QR / plaque L6008 imprimées | 2 | Gabarit PDF fixe |
| Contrôle qualité par référence (web + mobile) | 3 | Règles par référence, conforme / non conforme / re-contrôle |
| Stock → bundle → bon de livraison / packing list → expédié | 3 | Plusieurs états, documents figés |
| Comptes et rôles internes | 2 | Déjà en place, à distribuer aux ~10 personnes |

### Out of scope
« Hors périmètre » ne veut pas dire supprimé : le code reste en place et continue de
fonctionner. On n'y écrit simplement **aucune story pendant ce cycle**.

**Existant, mais on n'y touche pas pendant ce cycle** :
- SAV / RMA (web + mobile).
- Portail client et rattachement des clients — reviendra après l'adoption interne.
- Fiche publique, plaque CE publique, miroir public et Sync SQL.
- Import et corrections Legacy (37 157 séries Excel).
- Hub d'intégrations, CMS / textes personnalisables.
- Traduction FR/EN de la surface publique.

**Exclu par principe** :
- Toute grosse refonte : découpage de `MainActivity.kt` ou de `mirror_sync.py`, changement d'architecture.
- Toute nouvelle fonction qui n'aide pas directement l'équipe à saisir fabrication, contrôle et expédition.
- La publication de l'APK signée sur un store (reste dans les mains du propriétaire).

**Décisions PO du 2026-11-30** (arbitrages après la revue des stories) :
- **Exception — page de mesure de la chaîne complète** : nouvelle fonction acceptée, parce que sans elle le critère de succès 3 n'est pas mesurable.
- **Exception — commande de test de restauration** : nouvel outil accepté, parce que sans lui le critère de succès 4 n'est pas prouvable.
- **Import CSV de produits** : dans le périmètre, rattaché à la fin de fabrication (entrée des séries). Il est distinct de l'import Legacy, qui reste exclu.
- **Réglage de l'URL publique** : la seule modification admise sur la fiche publique est un contrôle de longueur, pour que le QR des étiquettes reste imprimable. Rien d'autre ne change sur cet écran.

### Differentiation
Par rapport à Excel et au papier :
- **Numéro de série unique garanti** : un doublon est refusé à la saisie, au lieu de passer en silence dans un tableur.
- **Scan sur le poste de travail** (Android) au lieu d'une ressaisie au bureau.
- **Contrôle qualité imposé par référence** : la bonne liste de points pour chaque produit, et un non-conforme ne peut pas partir.
- **Documents produits à partir des données** : étiquettes, bons de livraison et packing lists, sans les retaper.
- **Historique conservé** : qui a fait quoi, quand, sur quelle série.

## Constraints
- **Hébergement** : NAS Synology, Docker.
- **Réseau** : intranet strictement en réseau local, jamais exposé sur Internet.
- **Base de production** : MariaDB avec archive. Toute migration doit être **additive** ; un
  changement de type de colonne a déjà bloqué la prod une fois.
- **Mobile** : la version signée de l'APK est construite et publiée par le propriétaire seul.
- **Équipe** : un seul pilote non-développeur, qui fait développer par l'IA ; un seul agent
  qui code à la fois sur le backend.
- **Tests** : suite complète d'environ 1 h 15, obligatoire avant toute livraison.
- **Méthode** : principes SOLID, pas de god files ni de god routes, aucun secret dans un fichier versionné.
- **Conservation des données** : **à vie**. Aucune donnée d'appareil n'est purgée, ce qui rend les sauvegardes critiques.
- **Délai / budget** : aucun pour l'instant.
- **Réglementaire** : **à vérifier** (marquage CE notamment), non déterminé à ce jour.

## Success criteria
1. **Comptes** : les ~10 personnes de l'équipe innled ont un compte avec le bon rôle, et chacune s'est connectée au moins une fois.
2. **Boucle en production** : sur le NAS, un appareil réel passe toute la boucle de bout en
   bout, sur le web et sur le mobile, sans contournement : fiche de fabrication → étiquette
   imprimée et scannée → contrôle qualité → bundle / bon de livraison → expédié.
3. **Adoption (signal de l'hypothèse)** : pendant 2 mois consécutifs, 100 % des appareils expédiés ont leur chaîne complète dans l'application, sans aucun suivi Excel en parallèle.
4. **Données à vie** : la sauvegarde quotidienne est prouvée par une restauration test réussie.
