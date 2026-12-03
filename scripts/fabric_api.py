"""Tiny Fabric / Power BI REST helper shared by the post-deploy scripts.

Auth is whatever `az login` established: a developer, or the pipeline's federated identity.
"""
import base64
import json
import pathlib
import time
import urllib.error
import urllib.request

import yaml
from azure.identity import AzureCliCredential

FABRIC = "https://api.fabric.microsoft.com/v1"
PBI = "https://api.powerbi.com/v1.0/myorg"
_cred = AzureCliCredential(process_timeout=60)
_tokens: dict = {}


def _token(scope: str) -> str:
    t = _tokens.get(scope)
    if not t or t.expires_on - time.time() < 120:
        t = _tokens[scope] = _cred.get_token(scope)
    return t.token


def call(method: str, url: str, body=None, scope="https://api.fabric.microsoft.com/.default"):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, method=method, data=data,
                                 headers={"Authorization": f"Bearer {_token(scope)}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            raw = r.read()
            return r.status, dict(r.headers), (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, dict(e.headers), json.loads(raw)
        except ValueError:
            return e.code, dict(e.headers), {"raw": raw[:500].decode(errors="replace")}


def wait_lro(headers: dict) -> dict:
    """Follow a Fabric long-running operation to its result."""
    loc = headers.get("Location") or headers.get("location")
    while True:
        time.sleep(int(headers.get("Retry-After", 3)))
        st, headers, body = call("GET", loc)
        if body.get("status") in ("Succeeded", "Failed"):
            if body["status"] == "Failed":
                raise RuntimeError(body)
            st, _, result = call("GET", loc.rstrip("/") + "/result")
            return result


def _must(st: int, body: dict, what: str) -> dict:
    """Fail closed: a check that can't read a workspace must not report OK."""
    if st != 200:
        raise SystemExit(f"::error::cannot read {what} ({st}): {str(body)[:200]}")
    return body


def items(ws: str, item_type: str | None = None) -> list[dict]:
    q = f"?type={item_type}" if item_type else ""
    st, _, body = call("GET", f"{FABRIC}/workspaces/{ws}/items{q}")
    return _must(st, body, f"items in workspace {ws}").get("value", [])


def item(ws: str, name: str, item_type: str) -> dict:
    return next(i for i in items(ws, item_type) if i["displayName"] == name)


def definition(ws: str, item_id: str) -> dict[str, str]:
    """Return {part path: decoded text} for an item definition."""
    st, h, body = call("POST", f"{FABRIC}/workspaces/{ws}/items/{item_id}/getDefinition")
    if st == 202:
        body = wait_lro(h)
    elif st != 200:
        _must(st, body, f"definition of item {item_id}")
    parts = body.get("definition", {}).get("parts", [])
    return {p["path"]: base64.b64decode(p["payload"]).decode("utf-8", errors="replace") for p in parts}


def lakehouses(ws: str) -> list[dict]:
    st, _, body = call("GET", f"{FABRIC}/workspaces/{ws}/lakehouses")
    return _must(st, body, f"lakehouses in workspace {ws}").get("value", [])


def sql_query(server: str, database: str, query: str):
    """Run one T-SQL query against a Fabric SQL endpoint with an Entra token (ODBC Driver 18)."""
    import struct

    import pyodbc

    raw = _token("https://database.windows.net/.default").encode("utf-16-le")
    token = struct.pack(f"<I{len(raw)}s", len(raw), raw)
    conn = pyodbc.connect(
        f"Driver={{ODBC Driver 18 for SQL Server}};Server={server},1433;Database={database};Encrypt=yes;TrustServerCertificate=no",
        attrs_before={1256: token},  # SQL_COPT_SS_ACCESS_TOKEN
    )
    try:
        return conn.cursor().execute(query).fetchone()
    finally:
        conn.close()


def config() -> dict:
    return yaml.safe_load((pathlib.Path(__file__).parents[1] / "deploy" / "config.yml").read_text())


def workspace_ids() -> dict[str, str]:
    return config()["core"]["workspace_id"]
