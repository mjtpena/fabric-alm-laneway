"""Post-deploy steps Git cannot carry: load data and reframe the Direct Lake model.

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
args = ap.parse_args()
env = args.env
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

# 2. Make the SQL analytics endpoint see the new Delta tables. Direct Lake framing reads through it,
#    and its metadata sync lags a freshly written table (gap register #11).
lh = next(x for x in f.lakehouses(ws) if x["displayName"] == "lh_laneway")
sql_id = lh["properties"]["sqlEndpointProperties"]["id"]
st, h, _ = f.call("POST", f"{f.FABRIC}/workspaces/{ws}/sqlEndpoints/{sql_id}/refreshMetadata", {})
if st == 202:
    f.wait_lro(h)
print(f"SQL endpoint metadata refreshed ({st})")

# 3. Reframe the Direct Lake model so it sees the new Delta versions (one retry for sync lag).
sm = f.item(ws, "sm_laneway_sales", "SemanticModel")
for attempt in (1, 2):
    st, _, body = f.call("POST", f"{f.PBI}/groups/{ws}/datasets/{sm['id']}/refreshes", {"type": "full"}, scope=PBI_SCOPE)
    print(f"sm_laneway_sales refresh requested: {st}")
    status = None
    for _ in range(30):
        time.sleep(10)
        hist = f.call("GET", f"{f.PBI}/groups/{ws}/datasets/{sm['id']}/refreshes?$top=1", scope=PBI_SCOPE)[2].get("value", [{}])
        status = hist[0].get("status") if hist else None
        if status in ("Completed", "Failed", "Disabled"):
            break
    print(f"  refresh: {status}")
    if status == "Completed":
        break
    if attempt == 1:
        print("  retrying in 30 s (SQL endpoint sync lag)")
        time.sleep(30)

if status != "Completed":
    print(f"::error::semantic model refresh {status}: {(hist[0].get('serviceExceptionJson') or '')[:300]}")
    sys.exit(1)
