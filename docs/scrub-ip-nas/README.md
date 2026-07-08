# Scrub de l'IP NAS de l'historique public — dossier de procédure

> Convention dépôt : l'IP interne réelle du NAS n'est **jamais** versionnée. Elle est
> masquée ici en `192.168.X.X` (comme dans le reste des docs). À chaque endroit où
> une commande a besoin de la vraie valeur, substituer localement (fichier hors dépôt).

## Contexte
L'IP interne du NAS avait fuité dans le dépôt PUBLIC (`Nyulga/Python-QR-Code`),
fichiers `mobile-android/`. L'**arbre courant est déjà remédié et poussé** :
`origin/main` (commit d'anonymisation) utilise le placeholder `192.168.0.10`, route
la variante debug via la propriété Gradle `APSYS_INTRANET_API_BASE_URL`, et documente
la substitution locale. **Reste** : nettoyer l'IP de l'**historique** public déjà
publié (~10 commits). C'est une IP RFC1918 (non routable Internet).

## Fichiers de ce dossier
1. [`1-reecriture-historique.md`](1-reecriture-historique.md) — procédure `git-filter-repo`
   sur un clone-miroir isolé, + script durci (validé en dry-run).
2. [`2-reconciliation-worktrees.md`](2-reconciliation-worktrees.md) — remise en état des
   worktrees locaux après un incident de réécriture locale (déjà récupéré).
3. [`3-resync-prod-codex.md`](3-resync-prod-codex.md) — resync du clone de PRODUCTION
   (NAS) et de Codex après le force-push.

## Fichiers gardés HORS dépôt (contiennent l'IP réelle)
- `rewrite-history-nas-ip.ps1` (runnable) et `nas-ip-replacements.txt` : conservés en
  local (dossier de travail temporaire). Le script embarqué dans le fichier 1 est une
  copie **assainie** (IP masquée) ; y substituer la vraie valeur avant de l'exécuter,
  et ne jamais committer la version renseignée.

## Enchaînement recommandé
1. Réécriture + force-push (fichier 1) — **main + refactor uniquement**, `--force`,
   PAS `--mirror`.
2. Resync prod NAS + Codex (fichier 3).
3. Réconciliation des worktrees locaux (fichier 2).
