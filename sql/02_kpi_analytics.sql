USE olist_sla;

-- 1. Executive SLA Attribution & Customer Review Impact
SELECT
    sla_attribution,
    COUNT(*) AS delivered_orders,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS order_share_pct,
    ROUND(AVG(delivery_days), 2) AS avg_delivery_days,
    ROUND(AVG(review_score), 2) AS avg_review_score,
    ROUND(100.0 * AVG(CASE WHEN review_score = 1 THEN 1 ELSE 0 END), 2) AS one_star_pct
FROM vw_delivered_orders
WHERE review_score IS NOT NULL
GROUP BY sla_attribution
ORDER BY delivered_orders DESC;

-- 2. State-Level SLA Breach & Freight Burden Ranking (states with >= 500 delivered orders)
WITH state_kpis AS (
    SELECT
        customer_state,
        COUNT(*) AS delivered_orders,
        ROUND(100.0 * AVG(is_late), 2) AS late_rate_pct,
        ROUND(100.0 * AVG(CASE WHEN sla_attribution = 'Carrier Transit Late' THEN 1 ELSE 0 END), 2) AS carrier_late_pct,
        ROUND(100.0 * AVG(CASE WHEN sla_attribution = 'Seller Handoff Late' THEN 1 ELSE 0 END), 2) AS seller_late_pct,
        ROUND(AVG(delivery_days), 2) AS avg_delivery_days,
        ROUND(100.0 * AVG(freight_to_price_ratio), 2) AS avg_freight_ratio_pct,
        ROUND(AVG(review_score), 2) AS avg_review_score
    FROM vw_delivered_orders
    GROUP BY customer_state
    HAVING COUNT(*) >= 500
)
SELECT
    DENSE_RANK() OVER (ORDER BY late_rate_pct DESC) AS sla_risk_rank,
    state_kpis.*
FROM state_kpis
ORDER BY sla_risk_rank;

-- 3. Top Product Categories by Volume: SLA Risk & Freight Economics (>= 1,000 orders)
SELECT
    primary_category,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(order_value), 2) AS gmv_brl,
    ROUND(100.0 * AVG(is_late), 2) AS late_rate_pct,
    ROUND(100.0 * AVG(freight_to_price_ratio), 2) AS avg_freight_ratio_pct,
    ROUND(AVG(review_score), 2) AS avg_review_score,
    ROUND(100.0 * AVG(CASE WHEN review_score = 1 THEN 1 ELSE 0 END), 2) AS one_star_pct
FROM vw_delivered_orders
WHERE primary_category IS NOT NULL AND primary_category <> 'unknown'
GROUP BY primary_category
HAVING COUNT(*) >= 1000
ORDER BY late_rate_pct DESC;

-- 4. Monthly Delivery Volume & MoM SLA Breach Trend (Jan 2017 - Aug 2018)
WITH monthly AS (
    SELECT
        order_month,
        COUNT(*) AS delivered_orders,
        ROUND(100.0 * AVG(is_late), 2) AS late_rate_pct,
        ROUND(AVG(delivery_days), 2) AS avg_delivery_days
    FROM vw_delivered_orders
    WHERE order_month BETWEEN '2017-01' AND '2018-08'
    GROUP BY order_month
)
SELECT
    order_month,
    delivered_orders,
    late_rate_pct,
    ROUND(late_rate_pct - LAG(late_rate_pct) OVER (ORDER BY order_month), 2) AS mom_late_pp_change,
    avg_delivery_days
FROM monthly
ORDER BY order_month;

-- 5. True Repeat-Buyer Rate & Impact of First-Order SLA Breach (using customer_unique_id)
WITH ordered_cust AS (
    SELECT
        customer_unique_id,
        order_id,
        is_late,
        ROW_NUMBER() OVER (PARTITION BY customer_unique_id ORDER BY order_purchase_timestamp) AS order_seq,
        COUNT(*) OVER (PARTITION BY customer_unique_id) AS total_orders
    FROM vw_delivered_orders
)
SELECT
    CASE WHEN is_late = 1 THEN 'First Order Late' ELSE 'First Order On-Time' END AS first_order_sla,
    COUNT(*) AS unique_customers,
    SUM(CASE WHEN total_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
    ROUND(100.0 * AVG(CASE WHEN total_orders >= 2 THEN 1 ELSE 0 END), 2) AS repeat_rate_pct
FROM ordered_cust
WHERE order_seq = 1
GROUP BY first_order_sla;
