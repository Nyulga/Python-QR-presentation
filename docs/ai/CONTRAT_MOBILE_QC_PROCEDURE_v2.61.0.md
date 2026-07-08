# Contrat mobile — Procédure QC (texte d'aide + PDF) — v2.61.0

Destiné à l'instance APK/Kotlin. Le backend web + API est livré et testé côté
serveur (v2.61.0, migration principale `0011`). Ce document décrit ce que l'APK
doit consommer pour afficher, à côté de chaque point de contrôle qualité, une
**info-bulle d'aide** et un accès à la **procédure PDF**.

## Données exposées (aucun nouveau champ à demander)

`GET /api/mobile/quality` (inchangé) renvoie déjà, dans `quality_rules_by_product`
et dans `quality_plan_by_serial[*].current_rules` / `.steps[*].rules`, chaque
règle QC avec **deux nouveaux champs** :

| Champ | Type | Sens |
|-------|------|------|
| `help_text` | string (peut être vide) | Texte d'aide à afficher en info-bulle / sous le libellé du contrôle. |
| `has_procedure_pdf` | bool | `true` s'il existe un PDF de procédure pour ce contrôle. |
| `procedure_pdf_filename` | string | Nom de fichier indicatif (facultatif à l'affichage). |

Le champ `id` de la règle est l'identifiant à utiliser pour récupérer le PDF.

## Récupération du PDF

`GET /api/mobile/quality/procedure/{rule_id}.pdf`

- Auth : session API mobile habituelle (rôle scan : superadmin / admin / operateur).
- Réponse : `200` avec `Content-Type: application/pdf` (corps = binaire PDF),
  `Content-Disposition: inline; filename="..."`.
- `404` si la règle n'existe pas ou n'a pas de PDF.

## UX suggérée (non imposée)

- Si `help_text` non vide : icône (i) ou texte secondaire sous le libellé du
  contrôle, avec le contenu de `help_text`.
- Si `has_procedure_pdf` : bouton / icône « Procédure » ouvrant le PDF via
  l'endpoint ci-dessus (viewer PDF natif ou téléchargement).
- Ne rien afficher quand les deux sont absents (comportement actuel inchangé).

## Rappels

- L'admin gère l'aide + le PDF côté intranet (`/settings/quality-controls`), pas
  côté mobile : l'APK est **lecture seule** sur la procédure.
- Aucun changement de contrat sur les endpoints QC existants (scan/check, save).
