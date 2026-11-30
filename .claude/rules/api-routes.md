---
paths:
  - "**/app/api/routes/**"
---
# API routes — JSON pour l'application Android et le site

- Ordre fixe : `data = await request_data(request)`, `verify_api_csrf(request, data)`, puis `user = require_api_user(request, db, permission="...")` (`app/core/auth.py`, 401 ou 403). Authentification par le même cookie de session que le web.
- Erreur = `raise ApiError(status, message, error_code=...)` ; `main.py` la rend en `{"error": ..., "error_code": ...}`. Les routes mobiles historiques qui renvoient un refus métier en 200 (`status=error`, `ok: False`) gardent cette forme.
- Le JSON est un **contrat avec l'APK déjà installée** : on ajoute des champs, on n'en renomme ni n'en supprime jamais.
- Une écriture rejouable passe par `execute_idempotent(db, user=, endpoint=, idempotency_key=request.headers.get("Idempotency-Key"), request_payload=, operation=lambda: ...)` ; l'`operation` ne commite pas.
- Pas de `commit()` ni de logique métier dans la route : un appel à un cas d'usage `app/application/..._mobile`.

Anchor: app/api/routes/quality.py
