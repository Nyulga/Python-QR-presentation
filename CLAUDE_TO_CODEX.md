# Notes Claude Code vers Codex — APSYS QR v2.3.0 (étiquettes L6008)

> Worktree de travail : `D:\New project\apsys-design-v2.0.2` (dossier où vit le
> code réellement modifié cette session — distinct du worktree historique
> `claude-ui-v1.24.1`, qui est d'une autre lignée de version).
> Réciproque attendue : `CODEX_TO_CLAUDE.md`. Détail versionné : `docs/SUIVI-MODIFS.md` §v2.3.0.

---

## ⚠️ À LIRE EN PREMIER — franchissement de périmètre assumé

Le partage de responsabilités acté en v1.24.1 réserve à **Codex** : `app/domain/**`,
`tests/**`, `Dockerfile`, `pyproject.toml`, `CHANGELOG.md`, `app/web/routes/**`.

**Cette mission « étiquettes L6008 » a modifié tout ce territoire back-end** (à la
demande explicite du client : recalibrage du générateur PDF, qui est par nature du
back-end). Ce document existe précisément pour que tu aies l'état exact de ces
changements back-end et puisses reprendre la main / la versioning. **Aucune
réécriture n'est demandée** : le code livré fonctionne ; il devient ta propriété
(libre de le refactorer).

Version portée à **2.3.0** dans `pyproject.toml` + `app/__init__.py`. Si ta lignée
de versioning diffère, **réaligne** : Codex pilote la release.

---

## Objet de la mission

Recalibrer la planche d'étiquettes inaltérables **Avery L6008** pour qu'elle soit
fidèle au gabarit de référence (`AveryL6008-Etiquettesinaltérables.pdf`), **sans
toucher à la logique métier** (génération de serials, construction d'URL, contrats
API, exports). Seules **3 données varient** : nom produit, numéro de série, URL
encodée dans le QR. Le serial **affiché** == serial **encodé** (même source).

Gain principal : **QR agrandi et vectorisé** — l'ancien QR faisait ~6,77 mm
(~0,23 mm/module, **sous le seuil de lisibilité 0,25 mm**) ; le nouveau fait
**10,80 mm** (~0,37 mm/module), vectoriel, ECC niveau M, zone de silence ≥ 4 modules.

---

## BACK-END — refactor `app/domain/labels.py` → paquet `app/domain/labels/`

L'ancien **fichier monolithe** `app/domain/labels.py` a été **supprimé** et remplacé
par un **paquet** découpé par responsabilité (SOLID, 1 responsabilité par fichier) :

| Fichier | Responsabilité | Dépend de reportlab ? |
|---|---|---|
| `app/domain/labels/geometry.py` | Constantes + calculs de coordonnées L6008 (mesurés sur le gabarit) | **Non** (pur → testable partout) |
| `app/domain/labels/qr.py` | QR **vectoriel** + garde-fou de lisibilité (`LabelDataError`) | Oui |
| `app/domain/labels/fonts.py` | Enregistrement police (Liberation Sans / repli Helvetica) | Oui |
| `app/domain/labels/serials.py` | Préparation des lignes d'étiquette (affiché == encodé) | Non |
| `app/domain/labels/renderer.py` | Rendu de la planche série L6008 | Oui |
| `app/domain/labels/documents.py` | Fiche fin de fabrication + étiquette bundle J8165 (déplacés **verbatim**) | Oui |
| `app/domain/labels/validation.py` | Contrôles de non-régression (grille / données) | Non |
| `app/domain/labels/__init__.py` | Ré-export **paresseux** (PEP 562) des fonctions publiques | Non |

**Compatibilité des imports — INCHANGÉE.** Les fonctions publiques historiques
restent importables à l'identique :
`from app.domain.labels import serial_labels_pdf, manufacturing_finish_sheet_pdf, bundle_label_pdf`.
L'`__init__.py` les charge **paresseusement** (`__getattr__`) → `geometry` et
`validation` restent importables **sans reportlab** (pour les tests de géométrie purs).

**Les 3 importeurs existants n'ont PAS été modifiés** (contrat préservé) :
`app/web/routes/serial.py`, `app/domain/.../logistique.py`, `.../manufacturing.py`.

### Détails back-end notables

- **`qr.py`** : QR construit via `QrCodeWidget(barLevel="M", barBorder=4)` puis
  `Drawing` avec transform d'échelle proportionnelle → **modules carrés, aucun
  étirement, jamais bitmap, jamais redimensionné après coup**.
  `validate_module_size()` lève `LabelDataError` (sous-classe de `ValueError`) si la
  taille d'un module passe sous **0,25 mm** : c'est un signal explicite que **l'URL
  encodée est trop longue pour ce gabarit** → la bonne réponse est une **route
  publique plus courte**, PAS de raccourcisseur externe. Le comptage de modules
  réutilise la lib `qrcode` déjà présente (cohérent avec reportlab : même niveau M,
  même bordure).
- **`serials.py`** : `build_label_rows(serials, url_for_serial)` — **n'invente aucun
  serial** ; reçoit une fonction de construction d'URL **injectée** (pas de
  duplication). Garantit `LabelRow(serial, qr_url)` issus du même serial.
- **URL QR — PAS de duplication.** Le renderer reçoit `url_for_serial` ; la route
  l'alimente via `build_serial_url` (`app/domain/services.py`), inchangé. Le domaine
  public n'est **jamais** codé en dur dans le générateur PDF.
- **`geometry.py`** : valeurs **mesurées au niveau des opérateurs PDF** du gabarit,
  pas approximées :
  - page A4 portrait (595,2756 × 841,8898 pt) ;
  - grille **7 colonnes × 27 rangées = 189** étiquettes/page ;
  - pas horizontal **79,2 pt** (⚠️ **PAS** 28 mm arrondis) ; pas vertical 28,34646 pt ;
  - cellule 72 × 28,34646 pt (= 25,40 × 10,00 mm) ; col 0 à x=24 pt ; marge haute 38,36 pt ;
  - **boîte QR 30,625 pt (10,80 mm)** placée à (41,5 ; −1,35) repère bas-gauche cellule.
    Elle **déborde volontairement** la cellule (10 mm) par le bas : c'est le **cadre
    blanc PNG, transparent à l'impression** (confirmé client) → **PAS un bug de
    chevauchement**.
  - `L6008_CONTENT_X_SHIFT_PT = 4.0` : décalage horizontal global du contenu (recentrage
    fin dans l'étiquette physique, plus large que la zone de contenu). **À confirmer
    par un test d'impression réel** ; ajustable sans toucher à la grille.
  - `L6008_FIXED_ART` : pictos fixes (logo innled, CE, DEEE) restés **PNG**
    (`app/static/labels/*.png`), boîtes (x,y,largeur,hauteur) mesurées, remplies à
    l'identique. Seul le **QR** est vectoriel.
- **`renderer.py`** : `_with_trademark` ajoute `®` de façon **idempotente** ;
  `_fit_product_name` réduit la police (6,0 → 4,5 pt) puis tronque avec ellipse —
  **contrainte dure : le nom produit ne mord jamais sur le QR**.

---

## BACK-END — `Dockerfile`

Ajout du paquet apt **`fonts-liberation`** (Liberation Sans = clone métriquement
identique à Arial, libre) avant le `WORKDIR /app` :

```dockerfile
RUN apt-get update \
  && apt-get install -y --no-install-recommends fonts-liberation \
  && rm -rf /var/lib/apt/lists/*
```

La référence est en Arial. `fonts.py` cherche Liberation Sans (chemins Linux +
bundled + `C:/Windows/Fonts/arial.ttf` en dev Windows) et **retombe automatiquement
sur Helvetica** si rien n'est trouvé (pas de téléchargement de police).

➡️ **CONSÉQUENCE DÉPLOIEMENT : rebuild image OBLIGATOIRE**, et **les DEUX services**
(intranet `apsys-qr` ET public `apsys-qr-public`, même Dockerfile `build: .`).
Le code n'étant pas monté en volume, un simple `up -d` ne suffit pas → `--build`.

---

## BACK-END — `app/web/routes/serial.py`

Une **seule** addition, non invasive, dans le GET de la page « Générer des numéros »
(`serials_generate`) :

```python
product_families = [
    row["name"] for row in CategoryRepository(db).family_rows() if row.get("name")
]
# ... ajouté au contexte de rendu :
"product_families": product_families,
```

- Alimente le `<datalist>` du template (familles produit, type Muza / Eve / K2…).
- **Aucun renommage** de route ni de variable. L'endpoint
  `GET /serials/export-last-labels?produit=…` et la signature `serial_labels_pdf`
  sont **inchangés** (contrat API préservé).

---

## FRONT-END — `app/templates/serial/generate.html`

La **saisie libre** du nom produit devient **liste des familles OU saisie libre**,
via un `<datalist>` (CSP-safe, aucun JS inline) :

```html
<input type="text" name="produit" list="productFamilyOptions"
       placeholder="…" maxlength="40" autocomplete="off">
<datalist id="productFamilyOptions">
  {% for family in product_families %}<option value="{{ family }}"></option>{% endfor %}
</datalist>
```

Contrat Jinja **ajouté** : `product_families` (liste de chaînes), fourni par la route
ci-dessus. C'est la **seule nouvelle variable de contexte**.

---

## TESTS — `tests/test_labels_geometry.py` (territoire Codex)

- Tests **purs** (toujours actifs, sans reportlab) : grille 7×27=189, pas X/Y,
  première/dernière origine QR, absence de dérive cumulée, QR > 10 mm.
- Tests **rendu/QR** gardés par `pytest.importorskip("reportlab"/"qrcode")`.
- Lancer : `python -m pytest tests/test_labels_geometry.py -q`.
- (Pas de MySQL/MariaDB local → seuls les tests géométrie/données tournent en local ;
  rendu PDF vérifié via venv jetable avec reportlab+qrcode+pymupdf+pillow.)

---

## DOC & VERSION (territoire Codex)

- `pyproject.toml` + `app/__init__.py` : **2.2.0 → 2.3.0**.
- `CHANGELOG.md` + `docs/SUIVI-MODIFS.md` : section **§v2.3.0** ajoutée (QR agrandi,
  géométrie mesurée, fonts, dropdown familles, découpage en paquet, tests).

---

## LIVRABLES & DÉPLOIEMENT

- Tarball : **`D:\New project\apsys-update-v2.3.0.tar.gz`** (contient `app/`, `docs/`,
  `pyproject.toml`, `CHANGELOG.md`, **`Dockerfile`**, `tests/` ; sans `__pycache__`).
- PDF de démonstration : `D:\New project\apsys-qr-etiquettes-L6008-demo-v2.3.0.pdf`.

Procédure NAS (`/volume1/docker/apsys-qr-code`, 192.168.0.10) :
```bash
scp -O "apsys-update-v2.3.0.tar.gz" user@192.168.0.10:/tmp/
sudo tar -xzf /tmp/apsys-update-v2.3.0.tar.gz -C /volume1/docker/apsys-qr-code
sudo docker compose up -d --build apsys-qr
sudo docker compose -f docker-compose.public.yml up -d --build apsys-qr-public
```

---

## POINTS OUVERTS / À VALIDER CÔTÉ CODEX

1. **Versioning** : confirmer / réaligner 2.3.0 selon ta lignée (Codex pilote la release).
2. **`L6008_CONTENT_X_SHIFT_PT = 4.0`** : calibré à l'œil sur le rendu, **non encore
   validé par une impression physique** A4 100 % sur planche L6008 réelle. C'est le
   seul moyen de confirmer le décalage horizontal et la taille QR 10,80 mm sur papier.
3. **Garde-fou QR (`LabelDataError`)** : si une URL publique devient trop longue, le
   générateur **lèvera une erreur explicite** au lieu d'imprimer un QR illisible. Si
   tu raccourcis la route publique côté back-end, le garde-fou s'auto-satisfait.
4. **Besoin back-end éventuel** : aucun ticket en attente — tout le back-end requis a
   été écrit dans cette session (et te revient).

— Claude
