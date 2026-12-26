CREATE DATABASE IF NOT EXISTS olist_sla;
USE olist_sla;

DROP TABLE IF EXISTS orders_master;
CREATE TABLE orders_master (
    order_id VARCHAR(40) PRIMARY KEY,
    customer_id VARCHAR(40),
    order_status VARCHAR(20),
    order_purchase_timestamp DATETIME NULL,
    order_approved_at DATETIME NULL,
    order_delivered_carrier_date DATETIME NULL,
    order_delivered_customer_date DATETIME NULL,
    order_estimated_delivery_date DATETIME NULL,
    customer_unique_id VARCHAR(40),
    customer_city VARCHAR(100),
    customer_state CHAR(2),
    item_count INT NULL,
    seller_count INT NULL,
    order_value DECIMAL(12,2) NULL,
    freight_value DECIMAL(12,2) NULL,
    total_weight_g DECIMAL(12,2) NULL,
    max_shipping_limit_date DATETIME NULL,
    primary_category VARCHAR(80),
    review_score DECIMAL(3,1) NULL,
    review_creation_date DATETIME NULL,
    total_order_value DECIMAL(12,2) NULL,
    freight_to_price_ratio DECIMAL(10,4) NULL,
    approval_hours DECIMAL(10,2) NULL,
    delivery_days DECIMAL(10,2) NULL,
    estimated_days DECIMAL(10,2) NULL,
    delay_days DECIMAL(10,2) NULL,
    seller_handoff_days DECIMAL(10,2) NULL,
    carrier_transit_days DECIMAL(10,2) NULL,
    is_valid_delivered TINYINT,
    is_late TINYINT NULL,
    seller_missed_limit TINYINT NULL,
    sla_attribution VARCHAR(30),
    order_month CHAR(7),
    INDEX idx_state (customer_state),
    INDEX idx_month (order_month),
    INDEX idx_unique_cust (customer_unique_id),
    INDEX idx_category (primary_category)
);

-- Update the path below if running LOAD DATA LOCAL INFILE in MySQL Workbench/CLI
-- SET GLOBAL local_infile = 1;
/*
LOAD DATA LOCAL INFILE 'E:/Desktop/projects/data analyst/olist-delivery-sla-analytics/data/processed/olist_orders_master.csv'
INTO TABLE orders_master
FIELDS TERMINATED BY ',' OPTIONALLY ENCLOSED BY '"'
LINES TERMINATED BY '\n'
IGNORE 1 ROWS
(
    order_id, customer_id, order_status,
    @ts_purch, @ts_appr, @ts_carr, @ts_cust, @ts_est,
    customer_unique_id, customer_city, customer_state,
    @item_cnt, @seller_cnt, @ord_val, @frt_val, @wt, @ts_lim, primary_category,
    @rev_score, @ts_rev, @tot_val, @frt_ratio, @appr_hrs,
    @del_days, @est_days, @dly_days, @sh_days, @ct_days,
    is_valid_delivered, @late, @sml, sla_attribution, order_month
)
SET
    order_purchase_timestamp      = NULLIF(@ts_purch, ''),
    order_approved_at             = NULLIF(@ts_appr, ''),
    order_delivered_carrier_date  = NULLIF(@ts_carr, ''),
    order_delivered_customer_date = NULLIF(@ts_cust, ''),
    order_estimated_delivery_date = NULLIF(@ts_est, ''),
    item_count                    = NULLIF(@item_cnt, ''),
    seller_count                  = NULLIF(@seller_cnt, ''),
    order_value                   = NULLIF(@ord_val, ''),
    freight_value                 = NULLIF(@frt_val, ''),
    total_weight_g                = NULLIF(@wt, ''),
    max_shipping_limit_date       = NULLIF(@ts_lim, ''),
    review_score                  = NULLIF(@rev_score, ''),
    review_creation_date          = NULLIF(@ts_rev, ''),
    total_order_value             = NULLIF(@tot_val, ''),
    freight_to_price_ratio        = NULLIF(@frt_ratio, ''),
    approval_hours                = NULLIF(@appr_hrs, ''),
    delivery_days                 = NULLIF(@del_days, ''),
    estimated_days                = NULLIF(@est_days, ''),
    delay_days                    = NULLIF(@dly_days, ''),
    seller_handoff_days           = NULLIF(@sh_days, ''),
    carrier_transit_days          = NULLIF(@ct_days, ''),
    is_late                       = NULLIF(@late, ''),
    seller_missed_limit           = NULLIF(@sml, '');
*/

CREATE OR REPLACE VIEW vw_delivered_orders AS
SELECT *
FROM orders_master
WHERE is_valid_delivered = 1;
