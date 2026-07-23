# BRIEF — Lot R1 : recherche publique par n° de série + code de vérification

- **Worktree** : `D:\recherche-serie` — branche `feat/public-serial-lookup` (base main `7c77c34`, v1.28.0).
- **Modèle conseillé** : Opus 4.8 · high (surface publique = niveau 3, anti-énumération).
- **Version cible** : **1.29.0** (bump `pyproject.toml` + `app/__init__.py` + `CHANGELOG.md`).
- **Livraison** : commit(s) sur la branche, PAS de push ; note de livraison §8 puis annonce.
- Mission mère (contexte + maquettes validées PO) : mémoire coordination — résumé complet ci-dessous, ce brief est autoportant.

## 1. Contexte et décisions PO (2026-07-23 — NE PAS RE-LITIGER)

Besoin : des clients finaux SANS compte portail et SANS scanner le QR doivent pouvoir
consulter la fiche publique de leur produit en tapant son n° de série. Les séries sont
SÉQUENTIELLES (préfixe + plage) → une recherche « série nue » serait énumérable et
annulerait le LOT 4 (routes `?sn=` fermées en 410). **Option retenue par le PO :
série + code de vérification court imprimé sur l'étiquette** (2e preuve de possession,
équivalent du scan QR). Décisions figées :

- Page publique sur l'accueil public (charte navy & or, maquette validée) : champ
  « Numéro de série » + champ « Code de vérification », encart d'aide « le code se
  trouve sous le numéro de série sur l'étiquette », bouton doré.
- Succès → **redirection vers `/p/{token}`** (la fiche publique normale — un seul rendu).
- Échec → **UN message générique identique quelle que soit la cause** (série inconnue,
  code faux, fiche non publiée) : « Numéro de série ou code non reconnus. Vérifiez
  l'étiquette de votre matériel. » AUCUNE confirmation d'existence.
- Code affiché sur la **fiche produit interne** (un salarié peut le communiquer par
  téléphone pour le parc déjà imprimé sans code).
- Le tout **débranchable par réglage** (exigence PO explicite : réversible sans refactor).
- HORS PÉRIMÈTRE R1 : l'étiquette L6008 et le plafond 10 caractères à la génération
  (= lot R2, brief séparé) ; les produits legacy (restent hors recherche, mission E).

## 2. Mécanisme du code de vérification (décision technique arbitrée coordination)

**Dérivation HMAC, zéro migration, zéro colonne** :

- `code = base32_custom(HMAC-SHA256(pepper, normalize_serial(serial)))[:6]` —
  **6 caractères**, alphabet SANS ambiguïté `A-Z` + `2-9` MOINS `O, I` (donc 32 signes :
  23 lettres + 8 chiffres — vérifie ton alphabet et fige-le dans une constante testée).
  Affichage/saisie insensibles à la casse (normalisation upper + strip).
- `pepper` = **nouvelle variable d'env `APSYS_PUBLIC_CODE_PEPPER`** (secret, JAMAIS de
  valeur réelle dans le dépôt — placeholder dans les `.env*.example` concernés, entrée
  dans la doc de provisioning). Partagée par l'app intranet ET l'app publique (les deux
  calculent le même code). S'inspirer de l'usage pepper existant
  (`app/domain/portal/rules.py::hash_fingerprint`).
- La primitive de dérivation vit dans le DOMAINE pur (ex.
  `app/domain/services/public_token.py` à côté de `generate_public_token`, ou module
  frère) — testable sans HTTP, réutilisée par les deux apps et plus tard par R2
  (impression étiquette).
- Pourquoi pas une colonne : deux migrations évitées (principale + miroir), pas de
  changement de synchro ; la « révocation » d'un code = rotation du pepper (nucléaire,
  documentée comme telle). Si un besoin de révocation PAR PRODUIT émerge un jour, une
  colonne d'override s'ajoutera par-dessus sans casser ce mécanisme.
- Sécurité : 32^6 ≈ 1,07 milliard de combinaisons ; avec le rate-limit c'est
  inattaquable en ligne. Comparaison du code en temps constant (`hmac.compare_digest`).

## 3. Côté app publique (`app/public_main.py` + lecteurs miroir)

- **Formulaire sur la page d'accueil publique** (`app/templates/public/home.html`) —
  visible UNIQUEMENT si la fonctionnalité est active (voir §5). Le CTA espace client
  existant reste (cf. pattern `portal_configured`).
- **POST de vérification** (nouvelle route publique, nom libre, ex.
  `POST /lookup/verify`) : normalise la série, calcule le HMAC, et SEULEMENT si le code
  correspond → résout `serial → public_token` dans le MIROIR (nouveau lecteur dans
  `app/domain/public_mirror.py`, requête paramétrée par série normalisée) → 303 vers
  `/p/{token}`. Toute autre issue → re-rendu du formulaire avec LE message générique.
  ⚠️ La vérification HMAC se fait AVANT toute requête miroir (pas d'oracle de timing
  base-de-données sur l'existence de la série).
- **Les routes 410 existantes (`?sn=`, LOT 4) ne bougent PAS** — le lookup par série
  n'existe qu'à travers ce POST vérifié.
- **Rate-limit sévère** : réutilise la primitive de rate-limit publique existante
  (cf. `/sav` : honeypot + rate-limit + CSRF — reprends le même trio). Dimensionnement
  proposé : ~10 tentatives/min/IP, burst court ; 429 au-delà.
- **Alerte sur rafale** : regarde comment `/sav` journalise les abus (`sav_abuse`) et
  DEPUIS QUELLE app cette route est réellement servie. Si l'app publique ne peut pas
  écrire dans la base principale (isolation F3), fais du log structuré + compteur
  (visible docker logs) et DOCUMENTE la limite dans ta note — ne casse JAMAIS
  l'isolation des bases pour journaliser.
- Corps de requête borné (plafond public 1 Mo largement suffisant), champs tronqués à
  des longueurs sûres avant tout traitement.

## 4. Côté intranet

- **Fiche produit interne** (`app/web/routes/product.py` + template) : afficher le
  « Code de vérification (recherche publique) » calculé à la volée — visible pour tout
  utilisateur ayant accès à la fiche, avec une aide courte (« à communiquer au client
  pour la consultation publique sans QR »). Si le pepper n'est pas configuré → ne rien
  afficher (pas de code vide/factice).

## 5. Interrupteur (exigence PO)

- La fonctionnalité est active si `APSYS_PUBLIC_CODE_PEPPER` est configuré ET
  `APSYS_PUBLIC_SERIAL_LOOKUP_ENABLED` (nouveau réglage env, défaut `true`) n'est pas
  à `false`. Débranché → formulaire absent de l'accueil, POST → 404, fiche interne sans
  code. Les deux états testés.

## 6. Interdits / invariants (peine de rejet en revue)

- Aucune confirmation d'existence d'une série (message unique, timing homogène).
- Aucune donnée nouvelle exposée au miroir ni à la fiche publique (le code n'apparaît
  JAMAIS sur la fiche publique).
- Pas de recherche partielle, pas de suggestion, pas de listing.
- Aucune valeur de pepper réelle nulle part dans le dépôt (exemples/tests = valeurs
  factices locales).
- Zéro migration Alembic, zéro nouvelle dépendance.
- Routes 410 anti-énumération intactes ; `/p/{token}` et `/b/{token}` inchangées.

## 7. Tests exigés

- Domaine pur : dérivation déterministe, alphabet exact (aucun O/0/I/1), insensibilité
  casse/espaces de la saisie, peppers différents → codes différents.
- Public (intégration miroir, MariaDB) : série+code corrects → 303 vers `/p/{token}` ;
  code faux / série inconnue / fiche non publiée → MÊME rendu générique (comparer les
  3 réponses) ; rate-limit → 429 ; flag off → 404 + formulaire absent ; 410 legacy
  inchangés.
- Intranet : fiche interne affiche le code (et rien sans pepper).
- **Workflow (règle T1)** : tests ciblés pendant le dev → `-m "unit and not slow"`
  (~2 min 30) avant commit → **suite complète EN AVANT-PLAN avant livraison** (~1 h 20,
  ne jamais conclure sans le résultat réel) → `ruff check app scripts tests` →
  `python -m compileall`.

## 8. Règles opérationnelles + note de livraison

- Rien hors de ce worktree ; jamais de `git switch` dans `D:\New project`.
- Docker : JAMAIS de `stop`/`rm` par filtre global (démon partagé, Ryuk nettoie).
- Écarts au brief : permis si documentés (section « Écarts »), jamais silencieux.
- Note de livraison à remplir CI-DESSOUS (commit, fichiers, chiffres, écarts, points
  d'attention), puis annonce « Livraison R1 prête pour revue ».

### Note de livraison (exécuteur)

_(à remplir)_
