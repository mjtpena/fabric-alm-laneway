"""Post-deploy steps Git cannot carry: load data, reframe the Direct Lake model, smoke-test it.

Data never travels through Git, so a fresh TEST/PROD lakehouse is empty until something runs.

    python scripts/post_deploy.py --env test
"""
import argparse
import sys
import time

import fabric_api as f

PBI_SCOPE = "https://analysis.windows.net/powerbi/api/.default"

ap = argparse.ArgumentParser()
ap.add_argument("--env", required=True)
ap.add_argument("--skip-load", action="store_true")
env = ap.parse_args().env
args = ap.parse_args()
ws = f.workspace_ids()[env]

# 1. Run the daily load pipeline and wait for it.
if not args.skip_load:
    pl = f.item(ws, "pl_daily_load", "DataPipeline")
    st, h, _ = f.call("POST", f"{f.FABRIC}/workspaces/{ws}/items/{pl['id']}/jobs/instances?jobType=Pipeline", {})
    loc = h.get("Location") or h.get("location")
    print(f"pl_daily_load started in {env.upper()}")
    while True:
        time.sleep(20)
        job = f.call("GET", loc)[2]
        print(f"  {time.strftime('%H:%M:%S')} {job.get('status')}")
        if job.get("status") in ("Completed", "Failed", "Cancelled", "Deduped"):
            break
    if job["status"] != "Completed":
        print(f"::error::pl_daily_load {job['status']}: {job.get('failureReason')}")
        sys.exit(1)

# 2. Reframe the Direct Lake model so it sees the new Delta versions.
sm = f.item(ws, "sm_laneway_sales", "SemanticModel")
st, _, body = f.call("POST", f"{f.PBI}/groups/{ws}/datasets/{sm['id']}/refreshes", {"type": "full"}, scope=PBI_SCOPE)
print(f"sm_laneway_sales refresh requested: {st}")
for _ in range(30):
    time.sleep(10)
    hist = f.call("GET", f"{f.PBI}/groups/{ws}/datasets/{sm['id']}/refreshes?$top=1", scope=PBI_SCOPE)[2].get("value", [{}])
    if hist and hist[0].get("status") in ("Completed", "Failed", "Disabled"):
        break
print(f"  refresh: {hist[0].get('status')}")

if hist and hist[0].get("status") != "Completed":
    print(f"::error::semantic model refresh {hist[0].get('status')}")
    sys.exit(1)

# 3. Smoke test the data through the SQL analytics endpoint (works for users and service principals).
lh = next(x for x in f.lakehouses(ws) if x["displayName"] == "lh_laneway")
sql = lh["properties"]["sqlEndpointProperties"]
st, h, _ = f.call("POST", f"{f.FABRIC}/workspaces/{ws}/sqlEndpoints/{sql['id']}/refreshMetadata", {})
if st == 202:
    f.wait_lro(h)
row = f.sql_query(sql["connectionString"], "lh_laneway",
                  "SELECT COUNT(*) AS rows_, MAX(env_label) AS env, SUM(revenue) AS revenue FROM dbo.sales_daily")
print(f"smoke (SQL endpoint): rows={row[0]} env={row[1]} revenue={row[2]:.0f}")
if not row[0]:
    print("::error::sales_daily is empty")
    sys.exit(1)

# 4. Best effort: the model answers DAX. executeQueries refuses service principals on SSO models,
#    and Direct Lake uses SSO by default (gap register #10), so a 401 here is a notice, not a failure.
dax = 'EVALUATE ROW("rows", COUNTROWS(sales_daily), "env", [Data Environment])'
st, _, res = f.call("POST", f"{f.PBI}/groups/{ws}/datasets/{sm['id']}/executeQueries",
                    {"queries": [{"query": dax}]}, scope=PBI_SCOPE)
if st == 200:
    r = res["results"][0]["tables"][0]["rows"][0]
    print(f"smoke (DAX): rows={r['[rows]']} env={r['[env]']}")
else:
    print(f"::notice::DAX smoke skipped ({st}): executeQueries does not accept service principals on SSO / Direct Lake models")
