
CREATE SCHEMA IF NOT EXISTS ANALYTICS_DB.RAW_SHOP;
USE SCHEMA ANALYTICS_DB.RAW_SHOP;

CREATE TABLE IF NOT EXISTS customers (
    customer_id INT, customer_name STRING, city STRING);

CREATE TABLE IF NOT EXISTS products (
    product_id INT, product_name STRING, category STRING,
    unit_price NUMBER(10,2));

CREATE TABLE IF NOT EXISTS orders (
    order_id INT, customer_id INT, product_id INT, quantity INT,
    order_date DATE, status STRING, order_total NUMBER(12,2));

CREATE TABLE IF NOT EXISTS customer_summary_legacy (
    customer_id INT, total_orders INT, total_spent NUMBER(12,2));