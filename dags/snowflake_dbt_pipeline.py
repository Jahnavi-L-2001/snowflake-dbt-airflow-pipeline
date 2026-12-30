import csv
import json
import os
import logging
import urllib.request
from datetime import datetime, timedelta


try:
    from airflow.sdk import DAG
except ImportError:
    from airflow import DAG


try:
    from airflow.providers.standard.operators.bash import BashOperator
    from airflow.providers.standard.operators.python import PythonOperator
except ImportError:
    from airflow.operators.bash import BashOperator
    from airflow.operators.python import PythonOperator


DBT_DIR = "/usr/local/airflow/dags/dbt_project"
DATA_DIR = "/usr/local/airflow/include/data"
KEY_FILE = "/usr/local/airflow/include/keys/rsa_key.p8"
START_DATE = "2026-09-01"


# --------------------------------------------------
# STEP 1: Fetch exchange rates from API
# --------------------------------------------------

def fetch_exchange_rates():

    url = f"https://api.frankfurter.dev/v1/{START_DATE}..?from=INR&to=USD"

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0"}
    )

    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.load(resp)

    base = data["base"]

    with open(
        f"{DATA_DIR}/exchange_rates.csv",
        "w",
        newline=""
    ) as f:

        writer = csv.writer(f)

        writer.writerow([
            "rate_date",
            "base_currency",
            "target_currency",
            "rate"
        ])

        for rate_date, rates in sorted(data["rates"].items()):
            for target, rate in rates.items():
                writer.writerow([
                    rate_date,
                    base,
                    target,
                    rate
                ])


# --------------------------------------------------
# STEP 2: Safely load orders using MERGE
# --------------------------------------------------

def load_orders(cur):

    # Temporary table for incoming CSV orders
    cur.execute("""
        CREATE OR REPLACE TEMPORARY TABLE orders_stage (
            order_id INT,
            customer_name STRING,
            order_date DATE,
            category STRING,
            amount FLOAT
        )
    """)

    # Load CSV data into temporary table
    cur.execute("""
        COPY INTO orders_stage
        FROM @internal_stage/orders.csv
        FILE_FORMAT=(FORMAT_NAME=csv_format)
        FORCE=TRUE
    """)

    # Insert new orders and update changed orders
    cur.execute("""
        MERGE INTO orders t
        USING orders_stage s
        ON t.order_id = s.order_id

        WHEN MATCHED AND (
               t.customer_name IS DISTINCT FROM s.customer_name
            OR t.order_date IS DISTINCT FROM s.order_date
            OR t.category IS DISTINCT FROM s.category
            OR t.amount IS DISTINCT FROM s.amount
        )

        THEN UPDATE SET
            customer_name = s.customer_name,
            order_date = s.order_date,
            category = s.category,
            amount = s.amount,
            loaded_at = CURRENT_TIMESTAMP()

        WHEN NOT MATCHED THEN INSERT (
            order_id,
            customer_name,
            order_date,
            category,
            amount,
            loaded_at
        )

        VALUES (
            s.order_id,
            s.customer_name,
            s.order_date,
            s.category,
            s.amount,
            CURRENT_TIMESTAMP()
        )
    """)


# --------------------------------------------------
# STEP 3: Load CSV files into Snowflake
# --------------------------------------------------

def load_raw_data():

    import snowflake.connector

    conn = snowflake.connector.connect(
        account=os.environ["SNOWFLAKE_ACCOUNT"],
        user=os.environ["SNOWFLAKE_USER"],
        private_key_file=KEY_FILE,
        role="ACCOUNTADMIN",
        warehouse="DBT_WH",
        database="ANALYTICS_DB",
        schema="RAW",
    )

    cur = conn.cursor()

    try:

        cur.execute(
            "CREATE STAGE IF NOT EXISTS internal_stage"
        )

        for table in [
            "employee",
            "family",
            "orders",
            "exchange_rates"
        ]:

            # Upload CSV file to Snowflake stage
            cur.execute(
                f"PUT file://{DATA_DIR}/{table}.csv @internal_stage "
                "AUTO_COMPRESS=FALSE OVERWRITE=TRUE"
            )

            # Orders use MERGE instead of TRUNCATE
            if table == "orders":
                load_orders(cur)
                continue

            # Other tables continue using full refresh
            cur.execute(
                f"TRUNCATE TABLE {table}"
            )

            cur.execute(
                f"COPY INTO {table} "
                f"FROM @internal_stage/{table}.csv "
                "FILE_FORMAT=(FORMAT_NAME=csv_format) "
                "FORCE=TRUE"
            )

    finally:
        cur.close()
        conn.close()


# --------------------------------------------------
# STEP 4: dbt command helper
# --------------------------------------------------

def dbt_cmd(command):
    return (
        f"cd {DBT_DIR} && "
        f"dbt {command} --profiles-dir ."
    )


# --------------------------------------------------
# STEP 5: Failure alert callback (NEW)
# --------------------------------------------------

def alert_on_failure(context):

    ti = context["task_instance"]

    logging.error(
        "PIPELINE ALERT: task=%s run=%s error=%s",
        ti.task_id,
        context["run_id"],
        context.get("exception")
    )


# --------------------------------------------------
# STEP 6: Airflow configuration 
# --------------------------------------------------

default_args = {
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
    "on_failure_callback": alert_on_failure,
}


# --------------------------------------------------
# STEP 7: Define Airflow DAG
# --------------------------------------------------

with DAG(
    dag_id="snowflake_dbt_pipeline",
    start_date=datetime(2026, 10, 1),
    schedule="@daily",
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["snowflake", "dbt"],
) as dag:

    fetch_rates = PythonOperator(
        task_id="fetch_exchange_rates",
        python_callable=fetch_exchange_rates
    )

    load_raw = PythonOperator(
        task_id="load_raw_data",
        python_callable=load_raw_data
    )

    dbt_deps = BashOperator(
        task_id="dbt_deps",
        bash_command=dbt_cmd("deps")
    )

    dbt_seed = BashOperator(
        task_id="dbt_seed",
        bash_command=dbt_cmd("seed")
    )

    dbt_snapshot = BashOperator(
        task_id="dbt_snapshot",
        bash_command=dbt_cmd("snapshot")
    )

    dbt_run = BashOperator(
        task_id="dbt_run",
        bash_command=dbt_cmd("run")
    )

    dbt_test = BashOperator(
        task_id="dbt_test",
        bash_command=dbt_cmd("test")
    )

    # Pipeline execution order
    (
        fetch_rates
        >> load_raw
        >> dbt_deps
        >> dbt_seed
        >> dbt_snapshot
        >> dbt_run
        >> dbt_test
    )