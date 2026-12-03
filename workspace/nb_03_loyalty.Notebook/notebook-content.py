# Fabric notebook source

# METADATA ********************

# META {
# META   "kernel_info": {
# META     "name": "synapse_pyspark"
# META   },
# META   "dependencies": {}
# META }

# MARKDOWN ********************

# # Laneway Coffee Co. - loyalty candidates
# Customers' favourite store by cups. Path copied from the lakehouse Properties pane.

# CELL ********************

orders = spark.read.format("delta").load(
    "abfss://3ef3500d-5fe6-4881-9204-2e7fcb92e615@onelake.dfs.fabric.microsoft.com/4d75fea4-30cd-4c8c-90a2-d4065b6e884c/Tables/orders"
)
display(orders.groupBy("store").sum("cups").orderBy("sum(cups)", ascending=False))

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
