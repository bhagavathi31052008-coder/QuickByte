-- QuickBite (Project 2) tables. Works in MySQL 8 and SQLite.
-- Import: p2_customers.csv -> customers, p2_restaurants.csv -> restaurants, p2_riders.csv -> riders,
--         YOUR cleaned file from Part A (quickbite_orders_clean.csv) -> orders.
-- Empty cells must load as NULL (in MySQL Workbench's import wizard, tick "empty as NULL" or fix with UPDATE ... SET col = NULL WHERE col = '').

DROP TABLE IF EXISTS orders;
DROP TABLE IF EXISTS riders;
DROP TABLE IF EXISTS restaurants;
DROP TABLE IF EXISTS customers;

CREATE TABLE customers (
  customer_id  VARCHAR(10) PRIMARY KEY,
  name         VARCHAR(100),
  city         VARCHAR(30),
  signup_date  DATE,
  age_group    VARCHAR(10)
);

CREATE TABLE restaurants (
  restaurant_id    VARCHAR(10) PRIMARY KEY,
  restaurant_name  VARCHAR(100),
  city             VARCHAR(30),
  cuisine          VARCHAR(30),
  price_band       VARCHAR(5),
  is_cloud_kitchen VARCHAR(3)
);

CREATE TABLE riders (
  rider_id     VARCHAR(10) PRIMARY KEY,
  city         VARCHAR(30),
  vehicle_type VARCHAR(20),
  joined_date  DATE
);

CREATE TABLE orders (
  order_id          VARCHAR(10) PRIMARY KEY,
  customer_id       VARCHAR(10),
  restaurant_id     VARCHAR(10),
  rider_id          VARCHAR(10),       -- NULL when no rider was assigned
  order_time        DATETIME,
  order_month       VARCHAR(7),        -- YYYY-MM   (added in Part A)
  order_hour        INT,               -- 0-23      (added in Part A)
  promised_minutes  INT,
  delivered_time    DATETIME,          -- NULL for cancelled orders
  delivery_minutes  DECIMAL(6,1),      -- NULL when cancelled or the timestamps are bad (Part A)
  is_late           INT,               -- 1 late, 0 on time, NULL when not measurable (Part A)
  status            VARCHAR(12),       -- Delivered or Cancelled
  cancel_reason     VARCHAR(40),
  items_count       INT,
  order_value       DECIMAL(10,2),
  discount          DECIMAL(10,2),
  delivery_fee      DECIMAL(10,2),
  net_revenue       DECIMAL(10,2),     -- order_value - discount + delivery_fee, 0 if cancelled (Part A)
  coupon_code       VARCHAR(20),
  payment_mode      VARCHAR(10),
  rating            INT                -- 1-5, NULL when not rated
);
