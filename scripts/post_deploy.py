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

# 3. Smoke test: the model answers, has rows, and says which environment produced them.
dax = 'EVALUATE ROW("rows", COUNTROWS(sales_daily), "env", [Data Environment], "revenue", [Total Revenue])'
st, _, res = f.call("POST", f"{f.PBI}/groups/{ws}/datasets/{sm['id']}/executeQueries",
                    {"queries": [{"query": dax}]}, scope=PBI_SCOPE)
if st != 200:
    print(f"::error::DAX smoke test failed: {st} {res}")
    sys.exit(1)
row = res["results"][0]["tables"][0]["rows"][0]
print(f"smoke: rows={row['[rows]']} env={row['[env]']} revenue={row['[revenue]']:.0f}")
if not row["[rows]"]:
    print("::error::sales_daily is empty")
    sys.exit(1)
