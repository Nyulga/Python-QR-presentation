# 1. Réécriture de l'historique (scrub de l'IP NAS)

> IP réelle masquée en `192.168.X.X`. Substituer la vraie valeur **localement** avant
> exécution ; ne jamais committer la version renseignée.

## Principe
Remplacer l'ancienne IP interne (`192.168.X.X`) par le placeholder `192.168.0.10`
dans **tout** l'historique (toutes branches + tags), avec `git-filter-repo`, sur un
**clone `--mirror` isolé** (jamais dans le dépôt vivant / un worktree lié : la
réécriture touche tout le graphe d'objets et corromprait les worktrees partagés).

`git-filter-repo` 2.47.0 est installable via `python -m pip install --user
git-filter-repo` et s'invoque `python -m git_filter_repo` (pas forcément sur le PATH
comme sous-commande `git`).

## Fichier de remplacement (hors dépôt)
Créer `nas-ip-replacements.txt` **en local** (contient l'IP réelle → jamais versionné) :
```
192.168.X.X==>192.168.0.10
```

## Script durci (copie assainie — mettre la vraie IP dans $OldIp et le fichier ci-dessus)
Garde-fous : abandonne si le clone échoue ; **refuse de tourner ailleurs que dans un
miroir bare sans worktree** ; ne pousse RIEN sans `-Push`.
```powershell
param(
  [string]$RepoUrl      = "https://github.com/Nyulga/Python-QR-Code.git",
  [string]$WorkDir      = (Join-Path $env:TEMP ("nas-ip-scrub-" + (Get-Date -Format "yyyyMMdd-HHmmss"))),
  [string]$Replacements = (Join-Path $PSScriptRoot "nas-ip-replacements.txt"),
  [switch]$Push
)
$ErrorActionPreference = "Stop"
$OldIp = "192.168.X.X"   # <-- substituer l'IP réelle en local (ne pas committer)

# 1. git-filter-repo dispo (via module, robuste vs PATH)
try { python -m git_filter_repo --version *> $null } catch {}
if ($LASTEXITCODE -ne 0) { python -m pip install --user git-filter-repo; python -m git_filter_repo --version }

if (-not (Test-Path $Replacements)) { throw "Fichier de remplacement introuvable: $Replacements" }

# 2. Clone miroir isolé + GARDE-FOU
if (Test-Path $WorkDir) { throw "WorkDir existe déjà: $WorkDir" }
git clone --mirror $RepoUrl $WorkDir
if ($LASTEXITCODE -ne 0 -or -not (Test-Path (Join-Path $WorkDir "HEAD"))) { throw "Clone miroir ÉCHOUÉ. Abandon avant toute réécriture." }
Set-Location $WorkDir
if ((git rev-parse --is-bare-repository).Trim() -ne "true") { throw "SÉCURITÉ: pas un dépôt bare. Refus." }
if ((git worktree list).Count -gt 1) { throw "SÉCURITÉ: worktrees liés détectés. Refus." }

git log --all --oneline -S $OldIp    # avant : doit lister des commits

# 3. Réécriture
python -m git_filter_repo --replace-text $Replacements --force

# 4. Vérification (autoritaire : le pickaxe -S détecte tout blob résiduel)
if (git log --all --oneline -S $OldIp) { throw "Échec : l'IP subsiste. NE PAS pousser." }
Write-Host "OK: plus aucun commit n'introduit l'IP." -ForegroundColor Green

# 5. Push (seulement avec -Push)
if (-not $Push) { Write-Host "DRY RUN terminé. Rien poussé. Historique réécrit dans $WorkDir" -ForegroundColor Yellow; return }
# main + refactor UNIQUEMENT (pas --mirror : évite de publier les branches locales)
git push --force $RepoUrl main refactor/mobile-solid-m16-m21
```

## Notes
- Validé en dry-run contre origin : ~10 commits contenaient l'IP → 0 après.
- `--mirror` au **push** publierait toutes les branches locales et supprimerait les
  refs distantes absentes en local → on pousse explicitement `main` + `refactor`.
- Après le push : voir [`3-resync-prod-codex.md`](3-resync-prod-codex.md).
