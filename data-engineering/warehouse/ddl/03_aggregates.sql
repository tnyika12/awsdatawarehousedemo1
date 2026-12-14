-- Nexus AI Data Warehouse: pre-aggregated marts

DROP TABLE IF EXISTS analytics.agg_revenue_daily CASCADE;
CREATE TABLE analytics.agg_revenue_daily (
    order_date       DATE          NOT NULL ENCODE az64,
    channel          VARCHAR(20)   NOT NULL ENCODE zstd,
    orders           BIGINT        NOT NULL ENCODE az64,
    revenue          DECIMAL(18,2) NOT NULL ENCODE az64,
    units            BIGINT        NOT NULL ENCODE az64,
    gross_margin     DECIMAL(18,2) ENCODE az64,
    PRIMARY KEY (order_date, channel)
)
DISTSTYLE ALL
COMPOUND SORTKEY (order_date, channel);

DROP TABLE IF EXISTS analytics.agg_customer_segment CASCADE;
CREATE TABLE analytics.agg_customer_segment (
    customer_sk      VARCHAR(64)   NOT NULL ENCODE zstd,
    customer_id      VARCHAR(20)   NOT NULL ENCODE zstd,
    loyalty_tier     VARCHAR(16)   ENCODE zstd,
    orders           BIGINT        NOT NULL ENCODE az64,
    revenue          DECIMAL(18,2) NOT NULL ENCODE az64,
    last_order_date  DATE          ENCODE az64,
    PRIMARY KEY (customer_sk)
)
DISTSTYLE AUTO
SORTKEY (loyalty_tier, customer_id);
