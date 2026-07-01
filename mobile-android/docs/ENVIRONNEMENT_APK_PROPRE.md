# Environnement APK propre - Innled QR Mobile

Date : 2026-06-30
Version APK cible : 0.9.48 / versionCode 58
Perimetre : `mobile-android/` uniquement.

## Objectif

Ce document fixe une procedure reproductible pour auditer et builder l'APK sans melanger :

- les changements backend Python / Alembic ;
- les scripts de deploiement NAS ;
- les artefacts Gradle locaux ;
- les secrets de signature Android.

L'application reste native Kotlin. Elle ne doit pas devenir une WebView du site Python.

## Etat propre attendu

Avant un lot APK :

1. Lire `SKILL.md`, `docs/ai/PROJECT_MEMORY.md` et `docs/ai/CANAL_AUDIT_POUR_CODEX.md`.
2. Verifier `git status --short`.
3. Ne stager que les fichiers du perimetre Android et les docs de coordination liees.
4. Ne jamais stager `local.properties`, keystores, fichiers Gradle locaux, APK generes ou chemins NAS.
5. Builder depuis `D:\New project\mobile-android` avec Gradle, de preference en `--offline` si le cache est deja present.

## Commande propre recommandee

```powershell
cd "D:\New project\mobile-android"
.\scripts\build-clean-apk.ps1 -Variant intranetRelease -Offline
```

Variantes disponibles :

- `debug` : test connecte au serveur de developpement configure au build.
- `ultraDebug` : demo locale sans NAS/API/login.
- `intranetRelease` : APK atelier non debuggable, signee debug, HTTP intranet autorise.
- `release` : release HTTPS, minification active.
- `all` : debug + ultraDebug + intranetRelease + release.

Pour surcharger l'URL intranet sans modifier le code :

```powershell
.\scripts\build-clean-apk.ps1 -Variant intranetRelease -Offline -IntranetApiBaseUrl "http://votre-hote-intranet.example/"
```

Ne pas inscrire d'IP NAS ou de domaine reel dans une documentation versionnee.

## Artefacts attendus

Les APKs restent des artefacts locaux non versionnes :

- `app/build/outputs/apk/debug/app-debug.apk`
- `app/build/outputs/apk/ultraDebug/app-ultraDebug.apk`
- `app/build/outputs/apk/intranetRelease/app-intranetRelease.apk`
- `app/build/outputs/apk/release/app-release-unsigned.apk`

## Contrats fonctionnels a conserver

- Scan production : lot atelier, affectation, fin de fabrication, entree en stock, controle qualite, avertissement natif avant reecriture QC quand le serveur le demande.
- Scan logistique : uniquement produits au statut fabrique attendu et emplacement stock attendu, puis bundle ou expedition.
- Champs specifiques par sous-ensemble : affichage par carte produit et envoi dans `items[].custom_fields`.
- Statuts v2.23+ : `Produit fabrique`, `Controle qualite en cours`, `Expedie`, emplacement `Stock` / `Client`.
- Ultra-debug : aucune connexion API, donnees simulees uniquement.

## Plan de retour arriere

Si un build APK regresse :

1. Reinstaller la derniere APK valide connue.
2. Revenir au dernier commit mobile valide.
3. Verifier d'abord `compileIntranetReleaseKotlin`, puis `assembleIntranetRelease`.
4. Ne pas corriger en modifiant les validations serveur : l'APK ne doit pas devenir source unique des regles metier.
