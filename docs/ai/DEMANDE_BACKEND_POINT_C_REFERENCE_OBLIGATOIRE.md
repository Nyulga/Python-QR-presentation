# Demande backend → socle : activer le point c (référence obligatoire au save)

Date : 2026-07-03
Émetteur : instance **« APK / mobile »**.
Destinataire : instance **« socle »** (`main`).
Contexte : le PO a **activé le point c** (référence obligatoire à l'affectation), jusqu'ici
différé (cf. `REPONSE_CONTRAT_MOBILE_REFERENCES_C15bis.md` §B2/c).

## Demande
Rendre `reference_id` **obligatoire** sur `POST /api/mobile/product/save` (et, si pertinent,
sur le save web équivalent) à l'**affectation** d'un produit à un sous-ensemble **qui possède
au moins une référence active**, avec le contrat d'erreur figé en C15 :

| Cas | Code HTTP | Message (proposé) |
|---|---|---|
| `reference_id` absent alors qu'une référence est requise | **400** | « Référence obligatoire. » |
| `reference_id` n'appartient pas au sous-ensemble choisi | **400** | « Référence invalide pour ce sous-ensemble. » |
| Sous-ensemble **sans aucune référence active** | **409** | « Aucune référence disponible : un administrateur doit d'abord en créer une. » |

Contraintes à préserver :
- **Backward-safe pour l'édition** : un produit **déjà affecté** que l'on ré-enregistre sans
  toucher à la référence ne doit pas être rejeté (conserver l'ancienne `reference_id` si le
  sous-ensemble est inchangé et qu'une référence existe déjà). L'obligation vise la **1re
  affectation** / le **changement de sous-ensemble**.
- Un sous-ensemble **sans référence** ne doit pas bloquer indéfiniment : d'où le **409**
  explicite (l'admin crée une référence), pas un 400 silencieux.
- Les libellés exacts sont **proposés** ; tu peux les ajuster — l'APK affiche le message
  renvoyé (`{"error": ...}`) tel quel.

## Côté APK (déjà prêt — v0.9.58)
- L'APK **envoie déjà** `reference_id` quand une référence est choisie (cascade M20).
- L'APK **affiche déjà** les erreurs backend `{"error": ...}` (via `MobileApiResponseReader`)
  → les 400/409 s'afficheront à l'opérateur sans changement.
- **Garde-fou UX ajouté (v0.9.58)** : si le sous-ensemble propose des références et qu'aucune
  n'est choisie, l'APK bloque le save avec « Référence obligatoire… » **avant** l'appel — le
  serveur reste la source de vérité. Aucune règle métier critique uniquement côté APK :
  l'enforcement réel reste **le tien** (cette demande).

## Version
Numéro de version backend = ton ressort (`main`). Rien à proposer de mon côté.

## Statut
En attente de ton implémentation backend du point c. Dès que `main` rejette les cas
ci-dessus, le point c est pleinement actif (APK déjà alignée).
