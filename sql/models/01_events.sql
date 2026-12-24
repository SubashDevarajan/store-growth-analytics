-- One clean row per store event.
-- The public CSV was joined from parts, so 31 header lines sit inside the data.
CREATE OR REPLACE TABLE events AS
SELECT
    strptime(event_date, '%Y%m%d')::DATE        AS event_date,
    make_timestamp(event_timestamp::BIGINT)     AS event_at,
    event_name,
    user_pseudo_id,
    ga_session_id,
    ga_session_number::INTEGER                  AS session_number,
    device_category                             AS device,
    country,
    traffic_source,
    traffic_medium,
    ecom_transaction_id                         AS transaction_id,
    ecom_revenue_usd::DOUBLE                    AS revenue
FROM read_csv(getvariable('store_csv'), all_varchar = true, header = true)
WHERE event_date <> 'event_date';
