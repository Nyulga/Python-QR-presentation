---
paths:
  - "**/app/web/routes/**"
---
# Web routes — pages HTML Jinja2 de l'intranet

- Un module par domaine métier dans `app/web/routes/`, avec son `router = APIRouter()`, inclus dans `app/web/routes/__init__.py`. Ne pas grossir un module existant au-delà de son domaine : un nouveau domaine = un nouveau module.
- GET : commencer par `user = require_web_user(request, db, permission="<domaine>.<action>")` (`app/web/routes/access_control.py`), puis `if isinstance(user, RedirectResponse): return user`. Rendre avec `render(request, "<dir>/<page>.html", {...})`.
- POST : `form = await request.form()`, puis `verify_csrf(request, form)`, puis `require_web_user(...)` ; appeler **un seul** cas d'usage de `app/application/`, poser le message dans `request.session[...]` et renvoyer `redirect_to(...)` (redirection après POST).
- Jamais de `commit()` / `rollback()` ni de requête ORM dans une route : `tests/test_architecture_garde_fous.py` l'interdit. La logique va dans `app/application/`.
- Une permission manquante se déclare dans `app/domain/permissions.py`, jamais en dur dans la route.

Anchor: app/web/routes/quality.py
