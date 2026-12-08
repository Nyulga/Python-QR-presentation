# Corrective work — s17-fix-double-soumission

Source: ticket:#99 (Nyulga/Python-QR-Code#99 — « [UX] ERR-01 — Double soumission possible et resoumission automatique après échec réseau »)
Source revision: 2026-12-08T12:56:42Z
Retrieved at: 2026-12-08

> Execution brief for a defect, not product perimeter and not an intent.
> The tracker remains authoritative. Missing or conflicting requirements need human triage.

## Defect
**Observé (code, audit UI/UX du 2026-12-08)** :
- Aucun bouton n'est désactivé pendant l'envoi d'un formulaire POST : un double clic (ou Entrée répété) envoie deux requêtes. Aucun verrou dans `app/static/js/app.js` ni `app/static/js/live-forms.js`.
- `app/static/js/live-forms.js:82-86` : en cas d'échec réseau **ou** de réponse HTTP non-OK (`:75`), le `.catch` exécute `trigger.submit()`, ce qui renvoie le POST même si le serveur l'a déjà traité.

**Attendu** : une action envoyée une fois n'est enregistrée qu'une fois ; un échec est signalé à l'utilisateur au lieu d'être rejoué en silence.

**Voie décidée par le PO le 2026-12-08** : pipeline complet (ajout d'un outil de test navigateur — Playwright pour Python — en dépendance de dev, tracé par ADR ; profil `E2E tool` mis à jour dans `AGENTS.local.md` sur cette branche).

## Acceptance criteria
- [ ] AC1 — Pendant l'envoi d'un formulaire POST, un second clic ou une seconde validation n'émet pas de seconde requête.
- [ ] AC2 — Un formulaire `data-live` dont la requête échoue (réseau ou HTTP) n'est pas renvoyé automatiquement : un message d'échec s'affiche et le formulaire redevient utilisable.
- [ ] AC3 — Une confirmation `data-confirm` annulée ne verrouille pas le formulaire : une confirmation acceptée ensuite, même suivie d'un double clic, envoie exactement une requête.
- [ ] AC4 — Un double clic sur un bouton de soumission nommé envoie exactement une requête, et elle porte la paire `name`/`value` de ce bouton.

> AC3 et AC4 précisés au plan (2026-12-08) : formulés comme non-régressions pures, ils seraient verts avant la correction et ne pourraient pas être prouvés rouges. À valider avec le plan.

## Complexity
3 — correctif JS local, mais ajoute un outil de test (dépendance de dev) et une décision d'outillage ; voie `full` imposée par le signal « dependency added ».

## Dependencies
None. Voisine sans recouvrement : `s14-expedition-sans-double` (garde serveur sur l'expédition).

## Agentic notes
- Hors périmètre : jeton anti-rejeu côté serveur (suggestion « à envisager » du ticket) ; contrats API mobiles ; `app/domain/constants.py`.
- Rapport d'audit : constat ERR-01 (hors dépôt).
