# 2. Réconciliation des worktrees locaux

Contexte : lors de la mise au point de la procédure, un `git-filter-repo --force` a
réécrit l'historique **local** (toutes branches) au lieu d'un clone isolé.
**origin/GitHub est resté INTACT** (aucun push). `main` et la branche de travail ont
déjà été remis sur `origin/main`. Un seul dépôt, worktrees liés (`.git` partagé).

## À NE PAS TOUCHER (sains)
- `main` : descend d'`origin/main` (base saine) + vrais commits neufs par-dessus.
- Worktree sur `main` avec travail live non commité.
- Branche de travail temporaire : = `origin/main`.

## 1. `refactor/mobile-solid-m16-m21` — À RESTAURER
Branche locale = copies **réécrites** d'`origin/refactor`, **aucun** commit neuf. Le
seul vrai travail = fichiers **non commités** (README, docs, PDF/PPTX/PNG).

À lancer QUAND l'agent de ce worktree est au repos :
```powershell
git -C "<worktree refactor>" status          # 1) constater le travail non commité
git -C "<worktree refactor>" reset --mixed origin/refactor/mobile-solid-m16-m21
git -C "<worktree refactor>" status          # 2) travail préservé (à re-stager)
```
`reset --mixed` : remet branche + index sur l'état publié, **ne touche NI aux fichiers
modifiés NI aux untracked**. Rien de commité n'est perdu.

## 2. Worktrees local-only avec artefacts `mobile-android` (optionnel)
`feat/batch-specific-sheet-fields`, `feat/mobile-qc-overwrite-warning`,
`fix/mirror-0003-revision-id-length` : le HEAD réécrit (placeholder) diffère des
fichiers de travail → `git status` montre 3 fichiers `mobile-android`. Pour nettoyer
(adopter le placeholder du HEAD) :
```powershell
git -C "<worktree>" checkout -- mobile-android/
```

## 3. Branches local-only non checkoutées (feat/*, hardening/*, mobile-export…)
Réécrites, **jamais poussées**. Originaux prunés (irrécupérables) mais contenu identique
à l'octet près (IP → `192.168.0.10`).
- Deviennent **cohérentes automatiquement** une fois le scrub d'origin poussé (la
  réécriture déterministe produit les mêmes SHAs sur la ligne main).
- ⚠️ **Ne pas pousser** une de ces branches vers origin **avant** le scrub d'origin
  (sinon PR bruitée, bases divergentes). Rebaser après si besoin.
