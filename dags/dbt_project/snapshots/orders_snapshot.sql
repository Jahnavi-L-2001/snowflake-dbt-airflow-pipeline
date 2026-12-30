{% snapshot orders_snapshot %}

{{ config(
    target_schema='snapshots',
    unique_key='order_id',
    strategy='timestamp',
    updated_at='loaded_at'
) }}

SELECT * FROM {{ source('raw', 'orders') }}

{% endsnapshot %}