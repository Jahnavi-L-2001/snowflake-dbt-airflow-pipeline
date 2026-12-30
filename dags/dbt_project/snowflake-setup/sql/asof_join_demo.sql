-- Latest exchange rate on or before each order date (compared with fct_orders)
SELECT f.order_id, f.order_date, r.rate_date,
       r.rate, f.inr_to_usd_rate,
       r.rate = f.inr_to_usd_rate AS same_rate
FROM ANALYTICS_DB.ANALYTICS.FCT_ORDERS f
ASOF JOIN ANALYTICS_DB.RAW.EXCHANGE_RATES r
  MATCH_CONDITION (f.order_date >= r.rate_date)
ORDER BY f.order_id;