-- Nexus AI Data Warehouse: fact tables

DROP TABLE IF EXISTS analytics.fact_sales CASCADE;
CREATE TABLE analytics.fact_sales (
    order_item_id    VARCHAR(32)   NOT NULL ENCODE zstd,
    order_id         VARCHAR(32)   NOT NULL ENCODE zstd,
    customer_sk      VARCHAR(64)   ENCODE zstd,
    product_sk       VARCHAR(64)   ENCODE zstd,
    store_sk         VARCHAR(64)   ENCODE zstd,
    date_sk          INTEGER       ENCODE az64,
    order_date       DATE          NOT NULL ENCODE az64,
    channel          VARCHAR(20)   NOT NULL ENCODE zstd,
    order_status     VARCHAR(20)   NOT NULL ENCODE zstd,
    product_id       VARCHAR(20)   NOT NULL ENCODE zstd,
    quantity         INTEGER       NOT NULL ENCODE az64,
    unit_price       DECIMAL(18,2) NOT NULL ENCODE az64,
    discount_amount  DECIMAL(18,2) NOT NULL ENCODE az64,
    line_total       DECIMAL(18,2) NOT NULL ENCODE az64,
    gross_margin     DECIMAL(18,2) ENCODE az64,
    _batch_id        VARCHAR(80)   ENCODE zstd,
    PRIMARY KEY (order_item_id)
)
DISTSTYLE KEY
DISTKEY (order_id)
COMPOUND SORTKEY (order_date, product_sk);

DROP TABLE IF EXISTS analytics.fact_returns CASCADE;
CREATE TABLE analytics.fact_returns (
    return_id        VARCHAR(32)   NOT NULL ENCODE zstd,
    order_id         VARCHAR(32)   NOT NULL ENCODE zstd,
    order_item_id    VARCHAR(32)   ENCODE zstd,
    customer_sk      VARCHAR(64)   ENCODE zstd,
    product_sk       VARCHAR(64)   ENCODE zstd,
    date_sk          INTEGER       ENCODE az64,
    return_date      DATE          NOT NULL ENCODE az64,
    reason_code      VARCHAR(32)   NOT NULL ENCODE zstd,
    quantity_returned INTEGER      NOT NULL ENCODE az64,
    refund_amount    DECIMAL(18,2) NOT NULL ENCODE az64,
    status           VARCHAR(20)   NOT NULL ENCODE zstd,
    _batch_id        VARCHAR(80)   ENCODE zstd,
    PRIMARY KEY (return_id)
)
DISTSTYLE KEY
DISTKEY (order_id)
COMPOUND SORTKEY (return_date, product_sk);
