-- Fails if raw and fact don't match
WITH r AS (
    SELECT COUNT(*) AS cnt, SUM(amount) AS total
    FROM {{ source('raw', 'orders') }}
),
f AS (
    SELECT COUNT(*) AS cnt, SUM(amount_inr) AS total
    FROM {{ ref('fct_orders') }}
)
SELECT r.cnt AS raw_count, f.cnt AS fact_count,
       r.total AS raw_total, f.total AS fact_total
FROM r CROSS JOIN f
WHERE r.cnt <> f.cnt
   OR ABS(r.total - f.total) > 0.01