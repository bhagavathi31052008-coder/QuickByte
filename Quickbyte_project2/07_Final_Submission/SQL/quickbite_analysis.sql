-- QUERY: cancellation_by_city_reason
SELECT
    r.city AS restaurant_city,
    o.cancel_reason,
    COUNT(*) AS cancelled_orders
FROM orders o
JOIN restaurants r ON o.restaurant_id = r.restaurant_id
WHERE o.status = 'Cancelled'
GROUP BY r.city, o.cancel_reason
ORDER BY cancelled_orders DESC;

-- QUERY: delivery_time_by_city
SELECT
    r.city AS restaurant_city,
    COUNT(*) AS measurable_deliveries,
    ROUND(AVG(o.delivery_minutes), 2) AS avg_delivery_minutes,
    MIN(o.delivery_minutes) AS min_delivery_minutes,
    MAX(o.delivery_minutes) AS max_delivery_minutes
FROM orders o
JOIN restaurants r ON o.restaurant_id = r.restaurant_id
WHERE o.status = 'Delivered'
  AND o.delivery_minutes IS NOT NULL
GROUP BY r.city
ORDER BY avg_delivery_minutes DESC;

-- QUERY: late_rate_by_vehicle
SELECT
    d.vehicle_type,
    COUNT(*) AS measurable_deliveries,
    SUM(CASE WHEN o.is_late = 1 THEN 1 ELSE 0 END) AS late_deliveries,
    ROUND(
        100.0 * SUM(CASE WHEN o.is_late = 1 THEN 1 ELSE 0 END)
        / COUNT(*), 2
    ) AS late_rate_percent
FROM orders o
JOIN riders d ON o.rider_id = d.rider_id
WHERE o.status = 'Delivered'
  AND o.is_late IS NOT NULL
GROUP BY d.vehicle_type
ORDER BY late_rate_percent DESC;

-- QUERY: restaurant_performance
SELECT
    r.restaurant_id,
    r.restaurant_name,
    r.city,
    COUNT(o.order_id) AS total_orders,
    SUM(CASE WHEN o.status = 'Delivered' THEN 1 ELSE 0 END) AS delivered_orders,
    SUM(CASE WHEN o.status = 'Cancelled' THEN 1 ELSE 0 END) AS cancelled_orders,
    ROUND(
        100.0 * SUM(CASE WHEN o.status = 'Cancelled' THEN 1 ELSE 0 END)
        / NULLIF(COUNT(o.order_id), 0), 2
    ) AS cancellation_rate_percent,
    ROUND(AVG(
        CASE WHEN o.status = 'Delivered'
             THEN o.delivery_minutes END
    ), 2) AS avg_delivery_minutes,
    ROUND(SUM(
        CASE WHEN o.status = 'Delivered'
             THEN o.net_revenue ELSE 0 END
    ), 2) AS delivered_net_revenue
FROM restaurants r
LEFT JOIN orders o ON r.restaurant_id = o.restaurant_id
GROUP BY r.restaurant_id, r.restaurant_name, r.city
ORDER BY delivered_orders DESC;

-- QUERY: repeat_customers_by_city
WITH customer_orders AS (
    SELECT
        customer_id,
        COUNT(*) AS delivered_order_count
    FROM orders
    WHERE status = 'Delivered'
    GROUP BY customer_id
)
SELECT
    c.city AS customer_city,
    COUNT(*) AS customers_with_delivered_orders,
    SUM(CASE WHEN co.delivered_order_count >= 2 THEN 1 ELSE 0 END)
        AS repeat_customers,
    ROUND(
        100.0 * SUM(
            CASE WHEN co.delivered_order_count >= 2 THEN 1 ELSE 0 END
        ) / COUNT(*), 2
    ) AS repeat_customer_rate_percent
FROM customer_orders co
JOIN customers c ON co.customer_id = c.customer_id
GROUP BY c.city
ORDER BY repeat_customer_rate_percent DESC;

-- QUERY: quick50_first_order_cohort
WITH delivered_orders AS (
    SELECT
        customer_id,
        order_id,
        order_time,
        coupon_code,
        ROW_NUMBER() OVER (
            PARTITION BY customer_id
            ORDER BY order_time, order_id
        ) AS order_rank,
        COUNT(*) OVER (
            PARTITION BY customer_id
        ) AS delivered_order_count
    FROM orders
    WHERE status = 'Delivered'
),
first_orders AS (
    SELECT
        customer_id,
        coupon_code,
        delivered_order_count
    FROM delivered_orders
    WHERE order_rank = 1
)
SELECT
    CASE
        WHEN coupon_code = 'QUICK50' THEN 'QUICK50'
        ELSE 'No QUICK50'
    END AS first_order_coupon_group,
    COUNT(*) AS customers,
    SUM(CASE WHEN delivered_order_count >= 2 THEN 1 ELSE 0 END)
        AS repeat_customers,
    ROUND(
        100.0 * SUM(
            CASE WHEN delivered_order_count >= 2 THEN 1 ELSE 0 END
        ) / COUNT(*), 2
    ) AS repeat_rate_percent
FROM first_orders
GROUP BY first_order_coupon_group
ORDER BY first_order_coupon_group;
