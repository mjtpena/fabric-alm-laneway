# Branching model

Trunk-based with short-lived feature branches and one workspace per feature.

```
main ─────●──────────────●──────────────●────────▶   (protected; PRs only)
           \            /                \
            feature/... ●──●            fix/... ●
                ▲                           ▲
     Laneway [FEAT <name>] workspace    branched out from DEV
```

| Branch | Connected workspace | Who writes | How it reaches TEST/PROD |
|--------|--------------------|------------|--------------------------|
| `main` | Laneway [DEV] (Update only) | Pull requests | Push to `main` triggers the deploy workflow |
| `feature/<name>` | Laneway [FEAT <name>], created with **Branch out to new workspace** | One developer or pair | PR into `main` |
| `hotfix/<name>` | Branched out from DEV | On-call | PR into `main`, same pipeline |

Why this shape for Fabric:

- **DEV tracks `main` and never commits.** If `main` is protected (it should be), Fabric can't commit to it anyway. DEV is where the integrated build lives, refreshed with *Update all*.
- **One workspace per branch.** Two people committing from one workspace overwrite each other; a Fabric workspace is a single working copy, not a shared folder.
- **No long-lived environment branches.** TEST and PROD are not branches; they are deployments of the same commit. Per-stage branches (Microsoft's CI/CD option 1) duplicate merges and drift.
- **Merge conflicts happen in text, not in the portal.** PBIR splits a report into one file per visual and TMDL one file per table, so two people changing different visuals merge cleanly. Resolve anything else in VS Code, then *Update* the feature workspace.
- **Delete the feature workspace when the PR merges.** Branched workspaces cost capacity and confuse search.
