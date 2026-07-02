# Rapport de recette — APK Innled QR Mobile (prod-candidate)

Mission : `MISSION_PROD_APK_SOLID_CODEX_CLAUDE.md` §9 (Lot C17, mise à jour du 2026-07-01).
Responsable : Claude (checklist + critères d'acceptation). Exécution terrain : PO / atelier.

- **APK cible** : `versionName 0.9.48`, `versionCode 58` (dernière APK Codex ; c'est la version du pack de recette terrain). Refactors 0.9.47/0.9.48 = extraction de dialogues, **déclarés neutres côté contrat** — voir §Audit régression ci-dessous.
- **Backend cible** : avertissement réécriture QC **committé par l'instance socle** (branche `feat/mobile-qc-overwrite-warning`, à merger dans `main`). La numérotation de version est gérée par le socle depuis `main`. Aucune migration Alembic pour ce lot.
- **Périmètre** : parcours atelier critiques, contrat API mobile (audité Lot A), garde-fou « avertissement réécriture QC » livré des deux côtés (serveur socle + dialogue natif APK depuis v0.9.45, refactoré presenter en 0.9.47).

### 🔎 Audit régression — refactors APK 0.9.46 → 0.9.48 (Lot C17)

Deux lots SOLID Codex sont passés **après** la 0.9.46, sans changement d'endpoint ni de
payload (déclaration Codex, `CODEX_TO_CLAUDE.md`). Ce sont des extractions de **dialogues** :
le risque de régression n'est pas dans les données mais dans le **déclenchement / le texte /
les boutons** de ces dialogues. À vérifier en priorité pendant la recette :

| Refactor | Ce qui a bougé | Scénario recette à re-jouer |
|---|---|---|
| 0.9.47 — `QualityOverwriteWarningPresenter` | dialogue d'avertissement réécriture QC sorti de `MainActivity` | **Scénario 6** (dialogue QC : bon texte, bons boutons, se déclenche sur produit avancé, PAS sur produit vierge, agrégation par lot) |
| 0.9.48 — `ActionDialogPresenter` | confirmations : passage stock après QC OK, action secondaire de lot, quitter le lot, vider la liste de scans | **Scénarios 6, 8, 9** (confirmations : chaque dialogue apparaît, le bon libellé, Annuler annule bien, Confirmer exécute la bonne action) |

Aucun de ces refactors ne doit être un NO-GO **a priori** ; ils deviennent NO-GO seulement
si un dialogue ne s'affiche plus, affiche le mauvais texte, ou déclenche la mauvaise action.

> Ce document est une checklist d'exécution. Chaque scénario a : étapes, résultat
> attendu (aligné sur le contrat serveur vérifié dans le code), points de
> vigilance issus de l'audit, et une case Go/No-Go à cocher pendant la recette.
> Un NO-GO sur un scénario **critique** (marqué 🔴) bloque la RC.

---

## 0. Prérequis avant recette

- [ ] APK installée = version documentée ci-dessus (vérifier `Réglages > Applications > Innled QR Mobile`).
- [ ] Backend cible migré à jour (`alembic current` = head) et démarré.
- [ ] Au moins 1 compte `operateur` et 1 compte `admin` de test disponibles.
- [ ] Au moins 5 numéros de série de test disponibles : 1 vierge, 1 avec étiquette QR opaque (`/p/<token>`), 1 avec ancienne étiquette (`?sn=`), 1 déjà en stock, 1 déjà expédié.
- [ ] Téléphone de test sur le même réseau que le NAS (pour les variantes `debug`/`intranetRelease`).

---

## 1. 🔴 Installation APK par-dessus l'ancienne

**Étapes** : installer la nouvelle APK sans désinstaller l'ancienne (mise à jour standard).

**Attendu** :
- Installation réussie, aucune perte de session forcée obligatoire (mais un logout est acceptable si `session_version` a changé côté serveur).
- Icône, nom et `versionCode` mis à jour visibles dans les paramètres Android.
- Aucune donnée locale corrompue ne bloque le démarrage de l'app.

**Vigilance** : si l'installation échoue (signatures incompatibles), c'est un **No-Go immédiat** — noter le message d'erreur exact Android.

- [ ] GO / [ ] NO-GO — Commentaire : ___

---

## 2. 🔴 Login intranet

**Étapes** : ouvrir l'app, saisir identifiant/mot de passe d'un compte `operateur` valide.

**Attendu** :
- Connexion réussie → écran d'accueil atelier.
- Identifiants incorrects → message d'erreur (401 `"Identifiants incorrects."`), pas de détail sur l'existence du compte.
- Après **5 tentatives échouées rapprochées** (ou seuil configuré), un blocage temporaire apparaît (429 `"Trop de tentatives..."`).
- Un compte de rôle `client`/autre rôle non autorisé au mobile est refusé (403 `"Acces refuse."`) — seuls `superadmin`/`admin`/`operateur` peuvent se connecter.

**Vigilance** : le rate-limit est **partagé par IP** (spray multi-comptes) et **par IP+compte** (force brute) — un test avec plusieurs comptes depuis le même Wi-Fi peut déclencher un blocage croisé ; c'est le comportement voulu, pas un bug.

- [ ] GO / [ ] NO-GO — Commentaire : ___

---

## 3. 🔴 Scan QR opaque `/p/<token>` (LOT 4)

**Étapes** : scanner une étiquette produit générée récemment (QR encode `/p/<token>`, pas le numéro de série en clair).

**Attendu** :
- L'app résout le jeton et retrouve le bon numéro de série, puis enchaîne sur l'écran de scan habituel (même comportement qu'un scan `?sn=`).
- Jeton d'une étiquette **inconnue/supprimée** → message clair « jeton inconnu », pas de crash.
- Le numéro de série reste lisible/imprimé sous le QR (vérifier visuellement sur l'étiquette physique).

**Vigilance** : c'est le scénario du LOT 4 (anti-énumération). L'accès est authentifié — si le compte n'est pas connecté, l'app doit forcer le login avant de résoudre le jeton, jamais un accès anonyme.

- [ ] GO / [ ] NO-GO — Commentaire : ___

---

## 4. Scan ancienne URL `?sn=` (rétrocompatibilité)

**Étapes** : scanner une étiquette encore en circulation avec l'ancien format `?sn=NUMSERIE`.

**Attendu** :
- Toujours lisible et fonctionnel côté APK (rétrocompatibilité **volontaire**, contrairement au site public qui renvoie 410 sur ce format).
- Enchaîne sur le même flux que le scan par jeton.

- [ ] GO / [ ] NO-GO — Commentaire : ___

---

## 5. Saisie manuelle du numéro de série

**Étapes** : sans scanner, saisir un numéro de série au clavier (QR abîmé/illisible).

**Attendu** :
- Numéro inconnu → statut « nouveau » proposé, pas d'erreur bloquante.
- Numéro connu → même comportement qu'un scan réussi.
- Espaces/minuscules tolérés (normalisation serveur automatique en majuscules).

- [ ] GO / [ ] NO-GO — Commentaire : ___

---

## 6. 🔴 Scan production par lot

**Étapes** : scanner successivement 3 à 5 produits en mode **Production**.

**Attendu** :
- La liste du lot s'affiche avec le statut de chacun.
- Un produit **non affecté** (jamais catégorisé) propose l'affectation du sous-ensemble avant de continuer.
- Un numéro **inconnu** est écarté de la validation du lot et signalé à l'opérateur (pas silencieusement ignoré).
- L'app route chaque produit vers l'étape suivante pertinente **décidée par le serveur** (`next_action`) : contrôle qualité, fin de fabrication, mise en stock ou non-conforme — jamais une règle calculée localement dans l'app.

**⚠️ v2.29.0 — à vérifier explicitement** : rescanner en Production un produit **déjà contrôlé ou avancé** (QC ok/ko déjà enregistré, ou statut Fiche de fin de fab / Produit fabriqué / Expédié / Non conforme, ou déjà en Stock/chez le Client) doit afficher un dialogue de confirmation *« Attention, vous allez modifier les QC de ce/ces produit(s), êtes-vous sûr ? »* avant de rouvrir l'écran de contrôle. Sur un produit vierge ou en cours de QC seulement, **pas** de dialogue.
Dialogue natif **livré côté APK depuis v0.9.45** (scan simple + agrégation par lot, cf `CODEX_TO_CLAUDE.md`). Il ne se déclenchera réellement en recette que si le backend testé est bien v2.29.0 (le champ `warn_quality_overwrite` n'existe pas avant) — vérifier la version backend déployée avant de conclure à une régression.

- [ ] GO / [ ] NO-GO — Commentaire : ___
- [ ] Dialogue d'avertissement réécriture QC vérifié : ___ (OK / backend testé < v2.29.0 / KO)

---

## 7. 🔴 Fin de fabrication — champs globaux ET spécifiques

**Étapes** : sur un produit avec contrôle qualité **OK**, remplir la fiche de fin de fabrication (date de fabrication, ordre de fabrication, champs personnalisés globaux ET champs spécifiques au sous-ensemble s'il y en a).

**Attendu** :
- Date de fabrication et ordre de fabrication **obligatoires** (message clair si vides).
- Les champs **spécifiques au sous-ensemble** du produit scanné sont affichés (pas seulement les champs globaux) — c'est le point corrigé en v2.23.4/v2.27.1, à vérifier en priorité sur un sous-ensemble qui a des champs spécifiques définis.
- Un champ obligatoire (global ou spécifique) manquant bloque la validation avec un message listant les champs manquants.
- Sans contrôle qualité OK préalable, la fiche est refusée avec un message explicite (« contrôle qualité OK obligatoire »).
- Succès → le produit passe au statut « Produit fabriqué », une fiche `FAB-xxxxxx` est créée côté serveur (visible dans l'historique produit / recherche de fiches sur le site intranet).
- **Scan par lot** : une erreur sur une ligne (date manquante, etc.) n'empêche PAS les autres lignes valides d'être validées — vérifier que l'app affiche bien la liste des erreurs ET le nombre de succès, pas un échec global trompeur.

- [ ] GO / [ ] NO-GO — Commentaire : ___
- [ ] Champs spécifiques sous-ensemble affichés et enregistrés : ___

---

## 8. Mise en stock

**Étapes** : sur un produit « Produit fabriqué », valider la mise en stock.

**Attendu** :
- Refusé si le statut n'est pas « Produit fabriqué » (message explicite).
- Refusé si la fiche de fin de fabrication est incomplète (date/ordre manquants).
- Les champs logistique **ne sont pas exigés à cette étape** (ils le seront à l'expédition/bundle) — s'assurer que l'app ne bloque pas prématurément dessus.
- Succès → emplacement passe à « Stock », produit visible dans la logistique.

- [ ] GO / [ ] NO-GO — Commentaire : ___

---

## 9. 🔴 Contrôle qualité

**Étapes** : réaliser un contrôle qualité complet (toutes les étapes/règles actives du sous-ensemble) sur un produit fraîchement affecté.

**Attendu** :
- Les étapes de contrôle s'affichent dans l'ordre attendu, avec les libellés configurés.
- Un contrôle **KO** (bloquant) fait passer le produit en « Non conforme » et route vers l'écran dédié.
- Un contrôle **partiel** (étape suivante restante) fait passer le produit en « Contrôle qualité en cours étape N ».
- Un contrôle **OK complet** fait passer le produit à « Fiche de fin de fab » (sauf s'il est déjà à un statut de fabrication ultérieur).
- Cas produit **non affecté** au moment du contrôle : le serveur refuse et demande d'abord de choisir le sous-ensemble — vérifier que le message est compréhensible pour l'opérateur.

- [ ] GO / [ ] NO-GO — Commentaire : ___

---

## 10. 🔴 Scan logistique

**Étapes** : scanner un lot de produits en mode **Logistique**.

**Attendu** :
- Seuls les produits à l'emplacement **Stock** sont acceptés ; les autres sont clairement rejetés/signalés (pas silencieusement écartés).
- Les champs logistique (fixes + personnalisés + spécifiques sous-ensemble) sont proposés à la saisie.
- Le champ **Client** est systématiquement demandé (obligatoire, y compris pour un lot mono-client).

- [ ] GO / [ ] NO-GO — Commentaire : ___

---

## 11. 🔴 Création de bundle

**Étapes** : depuis un lot logistique valide, créer un bundle (numéro de commande).

**Attendu** :
- Numéro de commande obligatoire (message clair si vide).
- Si un champ logistique obligatoire manque sur au moins un produit du lot → message listant les champs et les numéros de série concernés, **et le bundle n'est pas créé**.
- **⚠️ Piège connu (vérifié Lot A)** : ce refus revient en HTTP 200 avec un statut d'erreur dans le corps — s'assurer que l'app affiche bien le message d'erreur au lieu d'interpréter à tort un « succès » technique.
- Succès → bundle créé, tous les produits du lot passent automatiquement à « Expédié », une URL publique de bundle est disponible.

- [ ] GO / [ ] NO-GO — Commentaire : ___

---

## 12. 🔴 Expédition sans bundle

**Étapes** : depuis un lot logistique valide, expédier directement sans créer de bundle.

**Attendu** :
- Mêmes règles de champs obligatoires que le bundle (numéro de commande + tous les champs logistique affichés).
- Succès → produits passent à « Expédié », emplacement « Client ».
- Même piège HTTP 200/erreur que le bundle (cf. §11) — à vérifier aussi ici.

- [ ] GO / [ ] NO-GO — Commentaire : ___

---

## 13. Mode ultra-debug sans NAS

**Étapes** : installer la variante `ultraDebug`, l'ouvrir sans connexion réseau/NAS.

**Attendu** :
- Démarrage direct en session locale `demo`, sans écran de login.
- Écrans natifs accessibles (accueil, listes produits demo, QC demo, logistique demo) avec données simulées.
- Scanner production/logistique : lot de démonstration préchargé, utilisable sans QR réel.
- **Aucun appel réseau réel** ne doit partir (vérifiable via les logs Android/Logcat ou un moniteur réseau) — ce mode ne doit jamais toucher un vrai NAS.

- [ ] GO / [ ] NO-GO — Commentaire : ___

---

## 14. 🔴 Erreurs réseau / session expirée

**Étapes** : (a) couper le Wi-Fi pendant une action (ex. validation fin de fab) ; (b) laisser la session expirer (déconnexion forcée côté serveur, ou changement de mot de passe du compte pendant que l'app est ouverte) puis retenter une action.

**Attendu** :
- **Coupure réseau** : message d'erreur compréhensible, pas de crash, pas de perte silencieuse de la saisie en cours (si possible, proposer de réessayer).
- **Session expirée** (401 `"Non connecte."`) : l'app détecte le 401 et **renvoie vers l'écran de login**, sans boucle infinie ni écran blanc.
- **Jeton CSRF expiré/invalide** sur une action d'écriture (419) : message clair, l'app doit pouvoir réessayer après un rafraîchissement (pas de blocage définitif nécessitant de tuer l'app).

- [ ] GO / [ ] NO-GO — Commentaire : ___

---

## Synthèse finale

| # | Scénario | Statut |
|---|---|---|
| 1 | Installation par-dessus | |
| 2 | Login intranet | |
| 3 | Scan QR opaque `/p/token` | |
| 4 | Scan ancienne URL `?sn=` | |
| 5 | Saisie manuelle | |
| 6 | Scan production par lot (+ avertissement réécriture QC) | |
| 7 | Fin de fabrication (globaux + spécifiques) | |
| 8 | Mise en stock | |
| 9 | Contrôle qualité | |
| 10 | Scan logistique | |
| 11 | Création bundle | |
| 12 | Expédition sans bundle | |
| 13 | Ultra-debug sans NAS | |
| 14 | Erreurs réseau / session expirée | |

**Verdict global** : ⬜ GO ⬜ NO-GO ⬜ GO avec réserves (préciser lesquelles)

**Réserves / points bloquants relevés** : ___

**Date de recette** : ___  **Exécuté par** : ___  **APK testée** : versionName ___ / versionCode ___ (cible : 0.9.48 / 58)
**Backend testé** : ___ (doit inclure l'avertissement réécriture QC mergé par le socle — sinon le dialogue du scénario 6 reste inactif, ce n'est PAS une régression APK)
