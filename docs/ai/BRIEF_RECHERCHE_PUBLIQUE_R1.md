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

**Statut : livré, prêt pour revue.** Branche `feat/public-serial-lookup`
(worktree `D:\recherche-serie`), **non poussée**. Version **1.29.0**.

#### Fichiers

**Créés (5)**
- `app/domain/services/public_code.py` — primitive de dérivation (domaine pur,
  stdlib seule) : alphabet, `derive_verification_code`,
  `verify_verification_code`, `normalize_verification_*`, `is_pepper_configured`.
- `tests/test_public_code.py` — domaine pur (unit).
- `tests/test_public_serial_lookup.py` — contrat de la route publique (unit).
- `tests/test_public_mirror_token_by_serial.py` — lecteur miroir sur MariaDB
  réelle (integration, testcontainers).
- `tests/test_internal_verification_code.py` — fiche interne (unit, `slow`).

**Modifiés (14)**
- `app/core/config.py` — `public_code_pepper`, `public_serial_lookup_enabled`
  (défaut `true`), `public_serial_lookup_attempts_per_window`/`_window_seconds`,
  property `public_serial_lookup_active` (source unique de l'interrupteur).
- `app/domain/public_mirror.py` — `read_public_token_by_serial` (SELECT
  paramétré, ne renvoie QUE le jeton).
- `app/public_main.py` — `POST /lookup/verify`, `_render_home`, helpers CSRF
  double-soumission + log d'abus, limiteur dédié, `GET /` posant le cookie CSRF.
- `app/templates/public/home.html` — formulaire navy & or (série + code, encart
  d'aide étiquette, bouton doré, honeypot, CSRF, message générique).
- `app/web/routes/product.py` + `app/templates/product/show.html` — code de
  vérification sur la fiche **interne** uniquement.
- `.env.example`, `.env.production.example`, `.env.public.example`,
  `.env.public.production.example` — placeholders (aucune valeur réelle).
- `pyproject.toml`, `app/__init__.py`, `CHANGELOG.md` — bump 1.29.0.
  `uv.lock` : seule la version du projet change (zéro nouvelle dépendance).

#### Chiffres (résultats RÉELS)

- Tests ciblés R1 : **35 passed** (43 s).
- Boucle de dev `-m "unit and not slow"` : **1038 passed, 232 deselected** (6 min 11).
- **Suite complète EN AVANT-PLAN, Docker actif** (intégration + concurrence
  testcontainers réellement exécutées, aucun auto-skip) : **1270 passed,
  0 échec, 0 erreur — 1 h 05 min 16 s, exit code 0.**
- `ruff check app scripts tests` : **All checks passed**.
- `python -m compileall app scripts` : **OK**.
- Zéro migration Alembic, zéro nouvelle dépendance, aucun secret réel au dépôt.

#### Décisions / écarts au brief (aucun silencieux)

1. **Alphabet : 24 lettres + 8 chiffres, pas « 23 + 8 »** (§2). Le brief demandait
   32 signes tout en écrivant « 23 lettres + 8 chiffres » (= 31, contradictoire)
   et invitait explicitement à vérifier. `A-Z` moins `I` et `O` = **24** lettres ;
   + `2-9` = **32 signes** — indispensable pour un base32 propre (5 bits pleins
   par caractère). Alphabet figé et testé :
   `ABCDEFGHJKLMNPQRSTUVWXYZ23456789` (aucun `O/0/I/1`).
2. **CSRF : double-soumission par cookie, pas `verify_csrf` de `/sav`** (§3).
   `/sav` est servi par l'app **intranet**, qui a `SessionMiddleware` ; l'app
   publique **n'en a pas** — le CSRF de session y est impossible. J'ai repris la
   primitive du portail pour ses formulaires *avant session*
   (`portal_web.http.double_submit_ok`) avec un cookie dédié
   `apsys-lookup-csrf` (HttpOnly, `Secure` en production), pour ne pas mêler le
   cookie CSRF du portail. Le trio honeypot + rate-limit + CSRF est bien en place.
3. **Journalisation des abus : log structuré + compteur, pas de base** (§3, prévu
   par le brief). Vérifié : `/sav` écrit `sav_abuse` via `get_db` → base
   **principale**, à laquelle l'app publique n'a aucun accès (isolation F3).
   Rafales et honeypot sont donc journalisés par `logger.warning`
   (`public_serial_lookup abuse reason=… ip=… total=…`) + compteur de process,
   visibles dans les logs du conteneur. **Limite assumée** : compteur remis à
   zéro au redémarrage et non agrégé entre workers — cohérent avec les autres
   limiteurs publics, en mémoire de process (mono-worker).
4. **Échec CSRF → message distinct** (« Votre formulaire a expiré… », 400) et non
   le message générique. Ce n'est aucune des trois causes visées par
   l'invariant §6 (série inconnue / code faux / fiche non publiée), cela ne
   révèle rien sur l'existence d'une série, et cela évite de bloquer un client
   légitime au cookie périmé. Les **trois** causes réelles restent strictement
   indistinguables (test comparant les 3 réponses octet à octet).
5. **Honeypot → même rendu générique** qu'un échec (200), et non un 400 : un
   statut distinct signalerait au bot qu'il est détecté. L'abus est journalisé,
   HMAC et miroir ne sont pas sollicités.
6. **Tests de route en monkeypatch du lecteur miroir** plutôt qu'en MariaDB
   (§7 disait « intégration miroir, MariaDB »). Le miroir n'est pas configuré
   dans l'environnement de test et toute la suite publique existante suit cette
   convention (`test_public_app_cutover.py`) ; la **vérification HMAC y est
   réelle**. Le lecteur `read_public_token_by_serial` est, lui, couvert sur
   **MariaDB réelle** (`test_public_mirror_token_by_serial.py`, testcontainers) :
   les deux moitiés du chemin sont donc testées, sans rendre le contrat de route
   dépendant de Docker.
7. **Fiche interne** : le code n'est calculé que dans la branche **connectée** de
   `GET /product`. La branche anonyme « miroir » de cette même route rend la vue
   *publique* — elle ne reçoit donc pas `verification_code` (le gabarit
   `product/show.html` est partagé entre les deux surfaces).
8. `get_settings()` est relu **dans les handlers** (route publique et fiche
   interne) au lieu du `settings` capturé à l'import : sans cela l'interrupteur
   n'aurait pas été réellement débranchable à chaud ni testable.

#### Points d'attention pour la revue / le déploiement

- **`APSYS_PUBLIC_CODE_PEPPER` doit être STRICTEMENT IDENTIQUE** côté intranet
  (`.env`) et côté public (`.env.public`) : deux valeurs différentes ⇒ le code
  affiché au salarié ne serait jamais accepté sur la page publique. À générer
  hors dépôt et à provisionner sur le NAS comme les autres secrets.
- **Rotation du pepper = révocation nucléaire** : tous les codes déjà imprimés
  ou communiqués deviennent invalides d'un coup. Documenté dans le module.
- **Pas de plafond à 10 caractères ni d'étiquette L6008** : hors périmètre R1
  (= lot R2). Les étiquettes du parc existant n'ont pas encore le code imprimé —
  d'où l'affichage sur la fiche interne (communication par téléphone).
- Limiteur **en mémoire de process** : valable en mono-worker (déploiement public
  actuel). Passer à plusieurs workers exigerait un backend partagé (Redis), comme
  pour les limiteurs portail existants.
- Recette terrain à prévoir côté PO : saisie réelle sur la page publique avec un
  code lu sur une fiche interne (le rendu visuel navy & or suit la maquette
  validée, mais aucun device/impression n'a été exercé en session).

## 9. Revue coordinateur — ✅ VALIDÉE (2026-07-23)

Revue empirique sur `56679c2` :
- **Code de sécurité lu intégralement** : `public_code.py` (domaine pur, alphabet 32
  signes figé+testé, `compare_digest` sans court-circuit) ; route publique — ordre
  exact exigé : flag → rate-limit → honeypot → CSRF → normalisation bornée → HMAC
  temps constant → miroir EN DERNIER. Suppressions dans `public_main.py` = refactor
  du rendu accueil uniquement ; routes 410 et `/p`/`/b` INTACTES. Placeholders env
  sans valeur réelle (4 fichiers example). Zéro migration confirmé.
- **Preuves rejouées** : 35/35 ciblés (30 s), lecteur miroir 4/4 sur MariaDB réelle
  (126 s), boucle rapide 1038/1038 en 3 min 51 (les 6 min 11 exécuteur = charge
  machine ponctuelle), ruff propre, compileall OK, version 1.29.0, collecte 1270
  (= suite complète exécuteur 1270/0/0 en 1:05:16).
- **Écarts 1-8 : TOUS ACCEPTÉS.** Mentions : l'écart 1 corrige une erreur
  arithmétique du brief (24 lettres, pas 23 — bien vu) ; l'écart 2 (double-soumission
  cookie) est la SEULE solution correcte sur une app sans session ; l'écart 7
  (code jamais dans la branche anonyme du template partagé) évite une fuite subtile.
- Suivi (non bloquant) : dérive de la boucle rapide (2:28 → 3:51 à périmètre
  croissant) — à surveiller, matière T6.

Verdict : **GO intégration v1.29.0.** ⚠️ Déploiement : exige le NOUVEAU secret
`APSYS_PUBLIC_CODE_PEPPER`, STRICTEMENT IDENTIQUE dans `.env` (intranet) et
`.env.public` (public), généré sur le NAS, jamais dans le dépôt ni la conversation.
