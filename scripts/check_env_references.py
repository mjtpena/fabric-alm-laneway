"""Pull-request guard: would any environment-specific id survive deployment unchanged?

Fabric Git integration serialises some references as portable logical ids and others as the
real GUIDs of the developer's workspace (notebook default lakehouse, Direct Lake endpoints,
cross-workspace references). This check finds every GUID and SQL endpoint host under
workspace/, ignores the portable ones, simulates deploy/parameter.yml for each target
environment, and fails the PR if anything would still point at DEV.

    python scripts/check_env_references.py
"""
import fnmatch
import pathlib
import re
import sys

import yaml

ROOT = pathlib.Path(__file__).parents[1]
WS = ROOT / "workspace"
PARAMS = yaml.safe_load((ROOT / "deploy" / "parameter.yml").read_text()) or {}
ENVS = ["test", "prod"]
ZERO = "00000000-0000-0000-0000-000000000000"
GUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
HOST = re.compile(r"[a-z0-9-]+\.datawarehouse\.fabric\.microsoft\.com", re.I)
IGNORE_LINE = re.compile(r"lineageTag|\"logicalId\"")
TEXT = {".py", ".json", ".tmdl", ".pbir", ".pbism", ".yml", ".yaml", ".sql", ".platform", ".schedules", ""}

logical_ids = {
    m.group(0).lower()
    for p in WS.rglob(".platform")
    for m in GUID.finditer(p.read_text(encoding="utf-8"))
}


def as_list(v):
    return v if isinstance(v, list) else ([v] if v else [])


def rule_applies(rule: dict, item_type: str, item_name: str, rel: str) -> bool:
    if rule.get("item_type") and item_type not in as_list(rule["item_type"]):
        return False
    if rule.get("item_name") and item_name not in as_list(rule["item_name"]):
        return False
    if rule.get("file_path"):
        pats = [p.strip("/").replace("\\", "/") for p in as_list(rule["file_path"])]
        if not any(fnmatch.fnmatch(rel, p) or rel.endswith(p) for p in pats):
            return False
    return True


def simulate(text: str, item_type: str, item_name: str, rel: str, env: str) -> str:
    for rule in PARAMS.get("find_replace", []) or []:
        rv = rule.get("replace_value", {}) or {}
        if env not in rv and "_ALL_" not in rv:
            continue
        if not rule_applies(rule, item_type, item_name, rel):
            continue
        find = str(rule["find_value"])
        if str(rule.get("is_regex", "")).lower() == "true":
            def sub(m):
                g = m.group(0)
                return g[: m.start(1) - m.start(0)] + "__REPLACED__" + g[m.end(1) - m.start(0):]
            text = re.sub(find, sub, text)
        else:
            text = text.replace(find, "__REPLACED__")
    return text


findings = []
for path in sorted(WS.rglob("*")):
    if not path.is_file() or path.suffix.lower() not in TEXT or path.name == ".platform":
        continue
    rel_to_ws = path.relative_to(WS).as_posix()
    folder = rel_to_ws.split("/")[0]
    if "." not in folder:
        continue
    item_name, item_type = folder.rsplit(".", 1)
    original = path.read_text(encoding="utf-8", errors="replace")
    for env in ENVS:
        after = simulate(original, item_type, item_name, rel_to_ws, env)
        for n, line in enumerate(after.splitlines(), 1):
            if IGNORE_LINE.search(line):
                continue
            for m in list(GUID.finditer(line)) + list(HOST.finditer(line)):
                v = m.group(0).lower()
                if v == ZERO or v in logical_ids:
                    continue
                findings.append((env, rel_to_ws, n, m.group(0)))

if findings:
    unique = {(r, n, v) for _, r, n, v in findings}
    print(f"::error::{len(unique)} environment-specific reference(s) would ship unchanged")
    seen = set()
    for env, rel, n, v in findings:
        key = (rel, n, v)
        envs = ",".join(e for e, r, nn, vv in findings if (r, nn, vv) == key)
        if key in seen:
            continue
        seen.add(key)
        print(f"::error file=workspace/{rel},line={n}::{v} reaches {envs.upper()} unchanged - add a rule to deploy/parameter.yml")
    sys.exit(1)
print(f"OK: no environment-specific references survive parameterisation for {', '.join(ENVS)}")
