# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {
# META     "lakehouse": {
# META       "default_lakehouse": "4d75fea4-30cd-4c8c-90a2-d4065b6e884c",
# META       "default_lakehouse_name": "lh_laneway",
# META       "default_lakehouse_workspace_id": "3ef3500d-5fe6-4881-9204-2e7fcb92e615",
# META       "known_lakehouses": [
# META         {
# META           "id": "4d75fea4-30cd-4c8c-90a2-d4065b6e884c"
# META         }
# META       ]
# META     }
# META   }
# META }

# MARKDOWN ********************

# # Laneway Coffee Co. - ingest orders
# Generates synthetic point-of-sale orders for the stores in scope.
# Everything environment-specific comes from the `vl_laneway` variable library, never from this code.

# CELL ********************

vl = notebookutils.variableLibrary.getLibrary("vl_laneway")
env_label = vl.env_label
order_days = int(vl.order_days)
stores = [s.strip() for s in vl.stores_in_scope.split(",")]
seed = int(vl.seed)
print(f"env={env_label} days={order_days} stores={stores}")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }

# CELL ********************

import random, datetime
from pyspark.sql import Row

random.seed(seed)
menu = {"Flat White": 5.2, "Long Black": 4.6, "Magic": 5.4, "Batch Brew": 4.2, "Piccolo": 4.8, "Chai Latte": 5.6}
today = datetime.date.today()
rows = []
for d in range(order_days):
    day = today - datetime.timedelta(days=d)
    for store in stores:
        for _ in range(random.randint(140, 260)):
            product = random.choice(list(menu))
            qty = random.choice([1, 1, 1, 2, 2, 3])
            rows.append(Row(order_date=day, store=store, product=product, cups=qty,
                            revenue=round(qty * menu[product], 2), env_label=env_label))

df = spark.createDataFrame(rows)
df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("orders")
print(f"wrote {df.count()} orders for {env_label}")

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
