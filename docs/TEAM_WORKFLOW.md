# Team Workflow

## Branches

| Member | Role | Branch |
|---|---|---|
| M1 | Data Collection & Source Tracking | `m1/data-collection` |
| M2 | Data Engineering | `m2/data-engineering` |
| M3 | Model Fine-Tuning | `m3/model-training` |
| M4 | Evaluation & QA | `m4/evaluation` |
| M5 | Quantization & Hugging Face | `m5/quantization` |
| M6 | FastAPI Backend | `m6/backend` |
| M7 | Codespaces & Frontend | `m7/frontend` |

`main` is protected: no direct pushes, no force pushes, no deletion. Every change arrives through a pull request with **1 approval** and all conversations resolved.

## First-time setup

```bash
git clone https://github.com/<OWNER>/Talk-Like-Elon.git
cd Talk-Like-Elon
git switch <your-branch>          # e.g. git switch m2/data-engineering
```

## Before starting any new work

```bash
git switch main
git pull origin main
git switch <your-branch>
git merge main
```

## Saving and sharing work

```bash
git add <files>
git commit -m "feat(data): add source manifest"
git push origin <your-branch>
```
Then open a pull request `<your-branch> → main` on GitHub.

## Commit messages (Conventional Commits)

`<type>(<scope>): <summary>`

- types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`
- scopes: `data`, `model`, `eval`, `export`, `api`, `ui`, `devops`, `docs`

## Pull requests

- Keep PRs small and focused on one task.
- Fill in the PR template (what, how to run, how it was tested).
- Reviewer: preferably the member who **receives** your output (e.g. M2 reviews M1).
- Only edit files you own; for others' files, ask the owner or tag them in the PR.

## Changing a contract

Any change to `docs/*_CONTRACT.md` needs a PR approved by **every member listed on that contract**, and must be announced in the team chat.

## "Done" means accepted

A task is done only when the receiving member has run your output and accepted it — not when you say it is finished.
