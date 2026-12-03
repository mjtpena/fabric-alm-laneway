"""Smoke test after deploy + load: does the environment's OWN lakehouse hold data, and from which environment?

Runs as the pipeline identity, so it reads through the SQL analytics endpoint (T-SQL with an Entra token).
DAX is attempted too, but executeQueries refuses service principals on SSO / Direct Lake models
(gap register #10), so a 401 there is a notice, not a failure.

    python scripts/smoke_test.py --env test
"""
import argparse
import sys

import fabric_api as f

PBI_SCOPE = "https://analysis.windows.net/powerbi/api/.default"

ap = argparse.ArgumentParser()
ap.add_argument("--env", required=True)
env = ap.parse_args().env
ws = f.workspace_ids()[env]

lh = next(x for x in f.lakehouses(ws) if x["displayName"] == "lh_laneway")
sql = lh["properties"]["sqlEndpointProperties"]
st, h, _ = f.call("POST", f"{f.FABRIC}/workspaces/{ws}/sqlEndpoints/{sql['id']}/refreshMetadata", {})
if st == 202:
    f.wait_lro(h)
try:
    row = f.sql_query(sql["connectionString"], "lh_laneway",
                      "SELECT COUNT(*) AS rows_, MAX(env_label) AS env, SUM(revenue) AS revenue, "
                      "COUNT(DISTINCT env_label) AS labels FROM dbo.sales_daily")
except Exception as e:  # missing table = nothing was loaded into THIS lakehouse
    print(f"::error::sales_daily not readable in the {env.upper()} lakehouse: {str(e)[:200]}")
    sys.exit(1)
print(f"smoke (SQL endpoint): rows={row[0]} env={row[1]} labels={row[3]} revenue={(row[2] or 0):.0f}")
if not row[0]:
    print(f"::error::sales_daily is empty in {env.upper()}")
    sys.exit(1)
if row[3] != 1:  # MAX() alone would pass a mix of environments
    print(f"::error::{env.upper()} lakehouse holds rows from {row[3]} environments")
    sys.exit(1)
if str(row[1]).lower() != env.lower():
    print(f"::error::{env.upper()} lakehouse holds data labelled {row[1]}")
    sys.exit(1)

sm = f.item(ws, "sm_laneway_sales", "SemanticModel")
dax = 'EVALUATE ROW("rows", COUNTROWS(sales_daily), "env", [Data Environment])'
st, _, res = f.call("POST", f"{f.PBI}/groups/{ws}/datasets/{sm['id']}/executeQueries",
                    {"queries": [{"query": dax}]}, scope=PBI_SCOPE)
if st == 200:
    r = res["results"][0]["tables"][0]["rows"][0]
    print(f"smoke (DAX): rows={r['[rows]']} env={r['[env]']}")
else:
    print(f"::notice::DAX smoke skipped ({st}): executeQueries does not accept service principals on SSO / Direct Lake models")
