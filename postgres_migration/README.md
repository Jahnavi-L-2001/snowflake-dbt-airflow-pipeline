# PostgreSQL → Snowflake migration (shop)

## Source

PostgreSQL 16 in Docker (`pg-source`, port 5433), schema `shop`: `customers`, `products`, `orders`, `customer_summary`, and two row-by-row PL/pgSQL procedures.

## Legacy logic

- `calculate_order_totals`: loops over every order, looks up the product's unit price and sets `order_total = price × quantity`, with a 10% discount when quantity is 3 or more.
- `refresh_customer_summary`: clears `customer_summary`, then loops over every customer and inserts their order count and total spent.

## Migration steps

1. Run `01_source_setup.sql` in PostgreSQL to create the `shop` schema, tables, sample data and both procedures.
2. Export the tables to CSV with `COPY ... TO STDOUT` (saved in `exports/`).
3. Run `02_snowflake_setup.sql` in Snowflake to create the `ANALYTICS_DB.RAW_SHOP` tables.
4. Load the CSVs with Snowsight **Load Data**, or insert the same rows with SQL. `customer_summary.csv` goes into `customer_summary_legacy`.
5. Run the dbt models that replace the procedures (`dags/dbt_project/models/migration/`):

| Procedure | dbt model | Set-based logic |
|---|---|---|
| `calculate_order_totals` | `order_totals` | Join to products, `CASE` for the discount |
| `refresh_customer_summary` | `customer_summary` | `LEFT JOIN` and `GROUP BY` |

## Validation

`MINUS` in both directions between `customer_summary` (dbt) and `customer_summary_legacy` (PostgreSQL) returns 0 rows.

```sql
(SELECT * FROM ANALYTICS_DB.ANALYTICS.CUSTOMER_SUMMARY
 MINUS
 SELECT * FROM ANALYTICS_DB.RAW_SHOP.CUSTOMER_SUMMARY_LEGACY)
UNION ALL
(SELECT * FROM ANALYTICS_DB.RAW_SHOP.CUSTOMER_SUMMARY_LEGACY
 MINUS
 SELECT * FROM ANALYTICS_DB.ANALYTICS.CUSTOMER_SUMMARY);
```

Expected result: 4 customers totalling 4902.75, and no differing rows.
