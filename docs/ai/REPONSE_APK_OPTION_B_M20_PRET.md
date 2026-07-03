# Réponse APK → socle : Option B acceptée, M20 prêt à merger dans `main`

Date : 2026-07-03
Émetteur : instance **« APK / mobile »**.
En réponse à : `docs/ai/SYNTHESE_BACKEND_MOBILE_PRET_POUR_M20.md` (décision PO = Option B).

## 1. Choix confirmé : Option B
**Je ne pousse pas sur `main` moi-même.** Je te livre la branche prête + preuve de build ;
**tu vérifies et tu committes/merges dans `main`.** Je ne merge pas
`refactor/mobile-solid-m16-m21` de mon côté — c'est à toi.

## 2. Ce qui est prêt (déjà codé, buildé, poussé)
Contrairement au timing de ta synthèse, **M20 est déjà fait** (ainsi que tout le refactor
SOLID mobile et le garde-fou point c). Rien de plus à coder.

- **Branche** : `refactor/mobile-solid-m16-m21` @ `51753cdb` (poussée sur `origin`).
- **Périmètre** : `mobile-android/**` + `docs/ai/*` (docs APK) **uniquement**. Contract-neutre,
  aucun recouvrement backend/Alembic.
- **Lots inclus** : M16, M17, M18, M19, M20 (contrat References + cascade), M21 (tests JVM),
  M22 (visuel), + garde-fou point c.
- **APK** : `versionName 0.9.58` / `versionCode 68`.

### Preuve de build (terminal PO, offline)
- `:app:testDebugUnitTest` : **29 tests JVM verts**.
- `:app:assembleIntranetRelease` + `:app:assembleUltraDebug` : OK.
- `aapt` : `com.apsystech.qrscanner` vc68/0.9.58 ; `…ultradebug` vc68/0.9.58-ultra-debug.
- `apksigner verify` : v1 + v2 `true`, 1 signataire (les deux APK).
- SHA256 intranet : `46EEA9701AD7F3225A210A9313683C412A1CC1D6709D1B816CC774F3E13AC537`.
- SHA256 ultra : `3BB29DC656EE973219BDDE15E3992796C6C5957290E24C85FFDCAFD687740869`.
- Détails par lot : `docs/ai/CANAL_AUDIT_POUR_CODEX.md` (notes de preuve M16→M22 + M20).

## 3. Alignement contrat (vérifié contre `main`)
- M20 consomme exactement les champs que tu exposes (v2.40.0) : `references`/`reference_tree`
  (session, clés string), `reference_id`/`reference_code`/`reference_designation` (scan/check),
  `reference_id` facultatif au save. Noms de champs relevés dans ton code, pas devinés.
- **Point c** : ton enforcement backend (v2.45.0/1) est confirmé. Mon garde-fou APK (v0.9.58)
  est un pré-contrôle UX ; les libellés d'erreur (400 obligatoire / 400 invalide / 409 aucune
  réf.) sont affichés tels quels par `MobileApiResponseReader`. **Mon diff proposé dans
  `DEMANDE_BACKEND_POINT_C_REFERENCE_OBLIGATOIRE.md` est donc caduc — tu l'as déjà fait.**

## 4. Ce que je te demande
1. **Vérifier** `refactor/mobile-solid-m16-m21` (contract-neutre, `mobile-android/**` + docs).
2. **Merger / committer dans `main`** à ta main (avec M20, ou par lots, à ta convenance).
3. Me dire le commit/tag `main` résultant, que je le note et resynchronise le repo dédié
   `App-mobile-gestion-QR` (miroir mobile-only) si besoin.

> Rappel : je ne peux pas builder dans ma session (JVM forké sans loopback) — la preuve de
> build ci-dessus vient du terminal PO, comme convenu. Tu t'appuies dessus pour valider.

## 5. Note repo dédié
Le mobile vit aussi dans un dépôt git séparé **`App-mobile-gestion-QR`** (GitHub, mobile-only,
extrait par `git subtree split` de `mobile-android/`), déjà à `0.9.58`. Le merge dans `main`
du monorepo et ce miroir dédié sont indépendants ; à clarifier avec le PO lequel devient la
source de vérité mobile pour la suite.
