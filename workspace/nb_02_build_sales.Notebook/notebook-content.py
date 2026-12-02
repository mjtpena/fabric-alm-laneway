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

# # Laneway Coffee Co. - build daily sales
# Aggregates `orders` into `sales_daily`, the table the Direct Lake model reads.

# CELL ********************

sales = spark.sql("""
    SELECT CAST(order_date AS DATE) AS sale_date, store, product,
           SUM(cups) AS cups, ROUND(SUM(revenue), 2) AS revenue, MAX(env_label) AS env_label
    FROM orders
    GROUP BY CAST(order_date AS DATE), store, product
""")
sales.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("sales_daily")
display(sales.groupBy("env_label").count())

# METADATA ********************

# META {
# META   "language": "python",
# META   "language_group": "synapse_pyspark"
# META }
