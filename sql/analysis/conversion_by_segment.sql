-- Which visitors buy? Same measure, cut three ways.
SELECT
    CASE
        WHEN grouping(visitor_type) = 0 THEN 'Visitor type'
        WHEN grouping(device) = 0       THEN 'Device'
        ELSE 'First channel'
    END                                             AS dimension,
    coalesce(visitor_type, device, first_channel)   AS segment,
    count(*)                                        AS visits,
    count(*) FILTER (WHERE purchased)               AS buying_visits,
    avg(purchased::INTEGER)                         AS conversion_rate
FROM sessions
GROUP BY GROUPING SETS ((visitor_type), (device), (first_channel))
ORDER BY dimension, conversion_rate DESC;
