# Mission #9 — Photos d'emballage à l'expédition (app mobile)

Feature #9 de la roadmap PO. **Le back-end est livré** (v2.69.0, branche
`feat/photos-emballage`). Cette fiche décrit le **contrat d'API** que l'app mobile
(Kotlin) doit implémenter. Le back-end (endpoints, stockage, affichage web) est
fait côté Python ; l'app mobile fait la **capture + l'upload**.

## Principe
À l'expédition, l'opérateur photographie le **colis** et attache les photos au
**bon de livraison** (BL, ex. `BL000123`). Traçabilité **INTERNE** : les photos
sont visibles sur la fiche du BL côté intranet, **jamais publiées** (ni miroir, ni
page publique QR).

## Authentification
Identique à `/api/mobile/ship` : session mobile, rôles **SCAN**. Le `csrf_token`
est obtenu au login (`POST /api/mobile/login` → `{ "csrf_token": "…" }`) et doit
être renvoyé dans chaque écriture.

## Endpoints

### 1) Ajouter une photo
`POST /api/mobile/delivery-note/{serial}/photo`

- `{serial}` = numéro du BL (ex. `BL000123`).
- Corps **multipart/form-data** :
  - `photo` : le fichier image — **JPEG, PNG, WEBP ou HEIC**, **≤ 8 Mo**.
  - `csrf_token` : le jeton CSRF.
- Réponse **HTTP 200** :
  ```json
  { "ok": true, "message": "Photo ajoutée.", "photo_id": 12, "count": 3 }
  ```
  ou en cas de refus (format, taille, quota, BL inconnu) :
  ```json
  { "ok": false, "error": "Format non supporté (JPEG, PNG, WEBP ou HEIC)." }
  ```
- Contraintes : **max 8 Mo/photo**, **max 30 photos/BL**. **Recommandé : redimensionner
  la photo sur l'appareil** (ex. ≤ 1600 px de côté, JPEG qualité ~80) avant l'envoi.

### 2) Lister les photos d'un BL
`GET /api/mobile/delivery-note/{serial}/photos`

- Réponse :
  ```json
  {
    "ok": true,
    "delivery_note": "BL000123",
    "count": 3,
    "photos": [
      { "id": 12, "content_type": "image/jpeg", "uploaded_by": "atelier",
        "url": "/logistique/delivery-note/photo/12" }
    ]
  }
  ```
- `url` = chemin du binaire côté **intranet** (accès authentifié). L'app peut
  l'afficher en vignette si elle partage la session intranet ; sinon elle se
  contente du `count` pour indiquer « 3 photos déjà prises ».

## Flux app recommandé
1. Après création/scan d'un BL (`/api/mobile/ship` renvoie le n° de BL), proposer
   un écran **« Photos d'emballage »**.
2. Bouton **appareil photo** (capture) et/ou **galerie** (multi-sélection).
3. Pour chaque photo : redimensionner → `POST …/photo` (multipart) → afficher le
   `count` renvoyé. Gérer `ok:false` (message d'erreur à l'utilisateur).
4. Optionnel : afficher les vignettes via `GET …/photos`.

## Ce qui est déjà fait côté back-end (ne pas refaire)
- Table `delivery_note_photos` (migration **0015**, contenu en LONGBLOB).
- Endpoints ci-dessus + service du binaire (`GET /logistique/delivery-note/photo/{id}`).
- Affichage + upload + suppression **web** sur la fiche du BL
  (`/logistique/delivery-note/{serial}`) — utile pour tester sans l'app.
- Validation (type/taille/quota), journal d'audit, tests.

## Intégration
Suivre le circuit habituel : l'instance mobile prépare l'écran + l'appel réseau,
et envoie une demande d'intégration si un ajustement back-end est nécessaire (le
contrat ci-dessus devrait suffire).
