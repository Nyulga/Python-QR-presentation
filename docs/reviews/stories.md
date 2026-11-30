# Revue des stories — Python QR (intranet de traçabilité innled)

> Revue à froid de `docs/stories.md` par rapport à `docs/prd.md`, faite le 2026-11-30 par le
> sous-agent `stories-reviewer` (contexte neuf, lecture seule), après correction du découpage.
> Rapport reproduit tel quel. Remplace la revue précédente (critical, Stories ready: no).

**Sources lues :**
- `docs/prd.md`, commit `d595026`.
- `docs/stories.md`, version non commitée de la copie de travail sur `main`. Elle a été corrigée après la revue précédente : 15 stories, de s01 à s15.
- `templates/stories-review-checklist.md`.
- Pour comparaison, la revue précédente `docs/reviews/stories.md`.

Aucune intention liée : chaque story a pour source `docs/prd.md`. Aucune source n'est inaccessible. Une seule vérification a été faite dans le code : la liste de statuts de l'AC1 de s02 correspond bien à `PUBLIC_MIRROR_STATUSES` (`app/domain/constants.py:34-41`).

## Couverture du périmètre
| Fonction du PRD, ou intention acceptée | Couverte par | OK ? |
|---|---|---|
| Fin de fabrication : fiche + génération des séries `IN-` (web + mobile) | s10, s11, s12, s07 | ✅ |
| Étiquettes QR / plaque L6008 imprimées | s13. Le reste est audité sans défaut. | ✅ |
| Contrôle qualité par référence (web + mobile) | s02 (avec un critère mobile explicite), s04, s05, s06 | ✅ |
| Stock → bundle → bon de livraison / packing list → expédié | s03, s14, s15. Les documents figés sont audités sans défaut. | ✅ |
| Comptes et rôles internes | s01 et les actions PO suivies : rôles, comptes | ✅ |
| Critère 2 (boucle complète en prod) | Action PO « Recette de bout en bout » | ✅ |
| Critère 3 (adoption) | s08 | ✅ |
| Critère 4 (restauration prouvée) | s09 | ✅ |

- [x] Chaque fonction du tableau « In scope » est livrée par au moins une story, ou auditée sans défaut avec une trace.
- [x] Intentions liées acceptées et couvertes : sans objet, aucune intention liée.

Les deux critical de la revue précédente (fin de fabrication et étiquettes sans story) sont levés.

## Périmètre
- [ ] Toute exception à une exclusion du PRD a une décision approuvée : **partiel**. L'arbitrage sur s08 n'est écrit que dans `stories.md`, pas dans la source approuvée (voir les constats).
- [x] Aucune story ne rouvre SAV, portail, Legacy, hub, CMS, i18n, une refonte ou l'APK store. s13 touche l'écran de réglage de la fiche publique de façon bornée (constat minor).

## Qualité des stories
- [x] Chaque story est une tranche livrable de bout en bout, pas une couche technique.
- [x] Chaque critère d'acceptation peut devenir un test, avec deux réserves minor : s07 et s09.
- [x] Notes agentiques présentes et utiles : fichiers, lignes, pièges, points d'arrêt PO.
- [x] Complexité notée : aucun 5, aucun 4.

## La liste dans son ensemble
- [ ] Ordre des dépendances exécutable : **le graphe déclaré est sain, mais l'ordre conseillé le contredit**. Dépendances déclarées : s04→s02, s05→s02, s06→s05, s08→s02+s03, s10→s02, s14→s03. Aucun cycle, aucune référence en avant dans l'ordre des numéros.
- [x] Ids bien formés (`s<nombre>-<slug>`), uniques et stables, de s01 à s15.
- [x] Pas de vrai chevauchement. s14 regroupe deux valeurs (constat minor).

## Constats
- **major — liste (ordre conseillé)** — L'ordre conseillé (« s02, s10, s14, s15, s03, … ») place s14 avant s03. Or s14 déclare dépendre de s03 : même chaîne d'éligibilité, à ne pas modifier en parallèle. La phrase « les dépendances déclarées restent la règle » ne suffit pas : quiconque suit l'ordre conseillé lance s14 avant s03. Il faut mettre s03 avant s14 dans cet ordre.
- **major — s08 (périmètre)** — Le PRD exclut « toute nouvelle fonction qui n'aide pas directement l'équipe à saisir… ». L'exception accordée à s08 est datée du 2026-11-30 et reliée au critère de succès 3, ce qui la rend plausible. Mais elle n'est écrite que dans `docs/stories.md`, un document produit par le découpage, et pas dans la source approuvée. Il faut la reporter dans `docs/prd.md`, dans les exclusions ou à côté du critère 3, pour que le périmètre approuvé la porte. Si ce n'est pas une décision humaine réelle, le constat devient critical.
- **minor — s09 (périmètre)** — La commande de preuve de restauration est elle aussi un outil nouveau, justifié par le critère 4. Elle n'a pas d'arbitrage écrit comme s08. Il faut le même traitement pour rester cohérent.
- **minor — s09** — « les deux derniers dumps de la base principale et de la base archive » se lit comme deux dumps par base. Le sens voulu semble être le dernier dump de chacune. De plus, la base archive est restaurée, mais aucun critère ne vérifie son contenu : seule l'empreinte SHA-256 est contrôlée. Enfin, la note qui déclare « voulu » l'échec après une purge de corbeille rend le test sensible à une opération normale. Ce point est à assumer explicitement pour le critère 4.
- **minor — s07** — La liste des « statuts d'entrée autorisés », dont dépendent l'AC1 et l'AC2, est renvoyée à la recherche. C'est un choix métier : la faire valider par le PO plutôt que la déduire des constantes. Autre flou : la note parle d'« import du catalogue produits » alors que l'histoire parle d'entrée de séries. Il faut une seule formulation.
- **minor — s13 (périmètre)** — L'AC1 ajoute une validation dans le réglage de l'URL publique, qui relève de la fiche publique, hors périmètre. La note borne ce changement et il sert les étiquettes, qui sont dans le périmètre. Une mention PO comme pour s07 suffirait.
- **minor — s14** — L'AC4 (libellé de bundle faux au-delà de 500 bundles) est une valeur distincte de l'interdiction de double expédition. Ce sont deux valeurs regroupées, sur le même document figé. C'est acceptable, mais une story séparée serait plus nette.

## Verdict
Max severity: major
Stories ready: yes
