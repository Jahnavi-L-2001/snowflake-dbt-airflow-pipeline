-- Time Travel recovery 
USE SCHEMA ANALYTICS_DB.RAW;
CREATE OR REPLACE TABLE orders_demo CLONE orders;
DELETE FROM orders_demo;
SET bad_query = LAST_QUERY_ID();
INSERT OVERWRITE INTO orders_demo
  SELECT * FROM orders_demo BEFORE (STATEMENT => $bad_query);
SELECT COUNT(*), COUNT(DISTINCT order_id) FROM orders_demo;  
DROP TABLE orders_demo;