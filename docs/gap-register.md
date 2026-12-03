# Fabric ALM gap register

Every workaround in this repo exists because of a platform gap. Each one is listed here with the
evidence that will let us delete it. A workaround with no exit criterion is technical debt; a
workaround with one is a dated decision.

Platform state checked: **3 December 2026** (fabric-cicd 1.5.0, Fabric CLI 1.9.0). Re-check monthly
against the Fabric feature summary and the fabric-cicd changelog.

| # | Gap | What breaks | Our workaround (where it lives) | Delete the workaround when | Review |
|---|-----|-------------|---------------------------------|----------------------------|--------|
| 1 | Notebook default lakehouse is serialised as the DEV lakehouse GUID and DEV workspace GUID | A deployed notebook in TEST/PROD reads and writes the DEV lakehouse. The pipeline still goes green | `deploy/parameter.yml` regex rules using `$items.Lakehouse.lh_laneway.$id` and `$workspace.$id`; `scripts/verify_bindings.py` fails the deploy if any DEV id survives | Lakehouse auto-binding in Git is on by default for every notebook and fabric-cicd honours it, or notebooks reference the lakehouse by logical id | Monthly |
| 2 | Direct Lake semantic models hold the SQL endpoint host and id in TMDL; nothing rebinds them | TEST report shows DEV data with no error | `deploy/parameter.yml` rules using `$sqlendpoint` / `$sqlendpointid`; verify step | Direct Lake models reference the lakehouse by logical id, or deployment rebinds them like autobinding does for reports | Monthly |
| 3 | Data never travels through Git (tables, files, views) | A fresh TEST/PROD lakehouse is empty; Direct Lake model has nothing to frame | `scripts/post_deploy.py` runs `pl_daily_load` and reframes the model; `scripts/smoke_test.py` checks the rows with T-SQL | Never: data is not source. Keep this step, but make it a deployment plan post-action once deployment plans are GA and supported by fabric-cicd | Quarterly |
| 4 | Variable library active value set is item state, not in Git | TEST quietly runs on the default (DEV) values | fabric-cicd sets the active value set to the environment name; value sets are named `test` and `prod` to match `deploy/config.yml` | Already acceptable. Keep the naming convention | Quarterly |
| 5 | Deployment Pipelines don't delete items removed from the source stage | Orphaned items accumulate in PROD (nb_99_scratch) | Git-based promotion with fabric-cicd `unpublish` enabled for test/prod | Deployment Pipelines gain a delete/prune option, if we ever move back to them | Quarterly |
| 6 | Connections and gateways are not in Git and don't auto-bind | Pipelines/dataflows using a connection fail after first deploy | None needed for this solution (no external connections). Pattern: connection-reference variables (notebooks/UDFs) or fabric-cicd `semantic_model_binding` | Connection references are consumable by pipelines and dataflows | Monthly |
| 7 | GitHub Git integration has no SPN/OIDC identity; automation needs a PAT-backed connection | Can't automate `updateFromGit` on a GitHub-connected workspace without a long-lived PAT | Only DEV is Git-connected and humans sync it; TEST/PROD are deployed by CI through the item APIs (OIDC, no secret) | Fabric supports GitHub App or OIDC for Git connections | Quarterly |
| 8 | Workspace settings, permissions, Spark pools, capacity assignment are not in Git | Environments drift | Out of scope for item deployment; manage with Fabric REST/Terraform separately and keep the list in this file | Fabric workspace-as-code is supported | Quarterly |
| 9 | REST export (getDefinition) is not the Git format: zero logical ids, real GUIDs in pipeline references | Exporting with the API and committing creates a repo that can't be promoted | Only Fabric Git sync writes to `workspace/`; scripts never commit exported definitions | Export API returns logical ids | On change |
| 10 | Semantic model `executeQueries` refuses service principals on SSO models; Direct Lake uses SSO by default | CI can't DAX-test the model it just deployed | `scripts/smoke_test.py` tests through the SQL analytics endpoint (T-SQL with the pipeline's token); the DAX check is best effort | executeQueries supports service principals on Direct Lake / SSO models, or a fixed-identity connection is bound at deploy | Monthly |
| 11 | SQL analytics endpoint metadata lags freshly written Delta tables | Direct Lake refresh right after a load fails: "source Delta table does not exist" | `scripts/post_deploy.py` calls the endpoint's `refreshMetadata` API, then reframes with one retry | Endpoint sync becomes synchronous with the write, or framing triggers it | Quarterly |

## Rules for adding a workaround

1. It goes in this table before it goes in the pipeline.
2. It names the platform change that removes it.
3. It is enforced by a check (`check_env_references.py`, `verify_bindings.py`), not by a wiki page.
4. It lives in `deploy/` or `scripts/`, never inside a Fabric item.
