"""Post-deploy guard: fail if anything deployed to an environment still points at another environment.

Needs read access to every workspace in deploy/config.yml (the pipeline identity is Contributor on
DEV, TEST and PROD); any lookup that isn't 200 fails the step rather than passing vacuously.

A green deployment only proves the items were accepted. This proves they are wired to their own
workspace: no notebook bound to the DEV lakehouse, no Direct Lake model reading the DEV SQL endpoint,
no pipeline calling a DEV notebook.

    python scripts/verify_bindings.py --env test
"""
import argparse
import sys

import fabric_api as f

ap = argparse.ArgumentParser()
ap.add_argument("--env", required=True)
env = ap.parse_args().env

ws_ids = f.workspace_ids()
target = ws_ids[env]

# Everything that identifies *another* environment: its workspace id, its item ids, its SQL endpoints.
foreign: dict[str, str] = {}
for other, ws in ws_ids.items():
    if other == env:
        continue
    foreign[ws] = f"{other} workspace"
    for it in f.items(ws):
        foreign[it["id"]] = f"{other} {it['type']} '{it['displayName']}'"
    for lh in f.lakehouses(ws):
        sql = (lh.get("properties") or {}).get("sqlEndpointProperties") or {}
        if sql.get("id"):
            foreign[sql["id"]] = f"{other} SQL endpoint of '{lh['displayName']}'"
        if sql.get("connectionString"):
            foreign[sql["connectionString"].lower()] = f"{other} SQL endpoint host"

CHECK = ("Notebook", "SemanticModel", "DataPipeline", "Report", "VariableLibrary")
problems = []
for it in f.items(target):
    if it["type"] not in CHECK:
        continue
    for path, text in f.definition(target, it["id"]).items():
        low = text.lower()
        for needle, what in foreign.items():
            if needle.lower() in low:
                problems.append((f"{it['displayName']}.{it['type']}", path, what))

if problems:
    print(f"::error::{len(problems)} cross-environment reference(s) in {env.upper()}")
    for item, path, what in problems:
        print(f"  {item:40} {path:45} -> {what}")
    sys.exit(1)
print(f"OK: every deployed item in {env.upper()} is bound to its own workspace ({len(foreign)} foreign ids checked)")
