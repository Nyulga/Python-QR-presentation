# 3. Resync après le force-push (prod NAS + Codex)

> IP réelle masquée en `192.168.X.X` (substituer localement pour les vérifications).

À faire APRÈS le push du scrub (main + refactor, `--force`, PAS `--mirror`).

## Règle d'or
Après une réécriture d'historique, **JAMAIS `git pull` / `git merge`** sur les clones
existants (fusionne ancien + nouvel historique → doublons/conflits). On **`fetch` +
`reset --hard`** une seule fois ; ensuite les `git pull` normaux reprennent.

Rassurant : l'arbre au sommet de `main` contient DÉJÀ le placeholder ; la réécriture
ne touche que des blobs d'ANCÊTRES. **Le contenu déployé est INCHANGÉ** — le resync
n'est que de l'hygiène git (rebuild Docker non requis pour la fonctionnalité).

## A. Clone de PRODUCTION sur le NAS (critique — cf. `docs/OPS_DEPLOY.md`)
Le déploiement fait `git pull origin main` → il **cassera** au 1er run (non-fast-forward).
Resync une fois :
```bash
cd <dossier du clone prod, cf. OPS_DEPLOY.md>
git fetch origin --prune
git stash -u                       # s'il y a des modifs locales (normalement non)
git checkout main
git reset --hard origin/main
git reflog expire --expire=now --all && git gc --prune=now   # purge l'ancienne IP en local
```
Rebuild optionnel : `sudo docker compose build --no-cache apsys-qr && sudo docker compose up -d --force-recreate apsys-qr`.

⚠️ `scripts/deploy_release.py` (~ligne 244) fait aussi `git pull origin main` : il
cassera tant que le hard reset ci-dessus n'est pas fait. Option durable (changement de
code, à décider séparément) : le rendre *rewrite-safe* (`git fetch` + `git reset --hard
origin/main` au lieu de `git pull`).

## B. Clone(s) de Codex (si copie de travail SÉPARÉE)
Même procédure, pour chaque branche suivie :
```bash
git fetch origin --prune
git stash -u
git checkout main && git reset --hard origin/main
git checkout refactor/mobile-solid-m16-m21 && git reset --hard origin/refactor/mobile-solid-m16-m21
git reflog expire --expire=now --all && git gc --prune=now
```
Toute branche locale de Codex basée sur l'ancien main/refactor → rebaser :
`git rebase --onto origin/main <ancienne-base> <branche>`.
> À CONFIRMER : Codex sur le tronc partagé (déjà couvert par le fichier 2) ou clone
> séparé ? Si tronc partagé → rien de plus ici.

## C. NON concernés
- Base miroir publique **FreePro/Gandi** : réplication **BDD**, pas git.
- Tronc local + worktrees → voir [`2-reconciliation-worktrees.md`](2-reconciliation-worktrees.md).

## Vérification finale (par clone)
```bash
git log --all --oneline -S "192.168.X.X"   # (avec l'IP réelle) doit être VIDE
git rev-parse HEAD                          # == nouveau origin/main
```
