-- Nexus AI Data Warehouse: dimension tables
-- Surrogate keys are deterministic SHA-256 values produced in the Gold layer.

DROP TABLE IF EXISTS analytics.dim_date CASCADE;
CREATE TABLE analytics.dim_date (
    date_sk          INTEGER      NOT NULL ENCODE az64,
    date             DATE         NOT NULL ENCODE az64,
    year             SMALLINT     NOT NULL ENCODE az64,
    quarter          SMALLINT     NOT NULL ENCODE az64,
    month            SMALLINT     NOT NULL ENCODE az64,
    month_name       VARCHAR(16)  NOT NULL ENCODE zstd,
    week_of_year     SMALLINT     NOT NULL ENCODE az64,
    day_of_week      SMALLINT     NOT NULL ENCODE az64,
    day_name         VARCHAR(16)  NOT NULL ENCODE zstd,
    is_weekend       BOOLEAN      NOT NULL ENCODE zstd,
    PRIMARY KEY (date_sk)
)
DISTSTYLE ALL
SORTKEY (date);

DROP TABLE IF EXISTS analytics.dim_store CASCADE;
CREATE TABLE analytics.dim_store (
    store_sk         VARCHAR(64)  NOT NULL ENCODE zstd,
    store_id         VARCHAR(16)  NOT NULL ENCODE zstd,
    store_name       VARCHAR(120) NOT NULL ENCODE zstd,
    region           VARCHAR(32)  NOT NULL ENCODE zstd,
    city             VARCHAR(100) ENCODE zstd,
    state            VARCHAR(2)   ENCODE zstd,
    country          VARCHAR(2)   NOT NULL ENCODE zstd,
    store_type       VARCHAR(20)  NOT NULL ENCODE zstd,
    square_feet      INTEGER      ENCODE az64,
    opened_date      DATE         ENCODE az64,
    PRIMARY KEY (store_sk)
)
DISTSTYLE ALL
SORTKEY (region, store_id);

DROP TABLE IF EXISTS analytics.dim_customer CASCADE;
CREATE TABLE analytics.dim_customer (
    customer_sk      VARCHAR(64)  NOT NULL ENCODE zstd,
    customer_id      VARCHAR(20)  NOT NULL ENCODE zstd,
    email            VARCHAR(254) ENCODE zstd,
    first_name       VARCHAR(80)  ENCODE zstd,
    last_name        VARCHAR(80)  ENCODE zstd,
    loyalty_tier     VARCHAR(16)  ENCODE zstd,
    city             VARCHAR(100) ENCODE zstd,
    state            VARCHAR(2)   ENCODE zstd,
    postal_code      VARCHAR(10)  ENCODE zstd,
    marketing_opt_in BOOLEAN      ENCODE zstd,
    signup_date      DATE         ENCODE az64,
    valid_from       DATE         NOT NULL ENCODE az64,
    valid_to         DATE         ENCODE az64,
    is_current       BOOLEAN      NOT NULL ENCODE zstd,
    attribute_hash   VARCHAR(64)  ENCODE zstd,
    _batch_id        VARCHAR(80)  ENCODE zstd,
    _updated_at      TIMESTAMP    ENCODE az64
)
DISTSTYLE AUTO
SORTKEY (customer_id, valid_from);

DROP TABLE IF EXISTS analytics.dim_product CASCADE;
CREATE TABLE analytics.dim_product (
    product_sk       VARCHAR(64)  NOT NULL ENCODE zstd,
    product_id       VARCHAR(20)  NOT NULL ENCODE zstd,
    sku              VARCHAR(40)  NOT NULL ENCODE zstd,
    product_name     VARCHAR(200) NOT NULL ENCODE zstd,
    category         VARCHAR(60)  NOT NULL ENCODE zstd,
    subcategory      VARCHAR(60)  NOT NULL ENCODE zstd,
    brand            VARCHAR(80)  NOT NULL ENCODE zstd,
    unit_cost        DECIMAL(18,2) ENCODE az64,
    list_price       DECIMAL(18,2) ENCODE az64,
    is_active        BOOLEAN      ENCODE zstd,
    valid_from       DATE         NOT NULL ENCODE az64,
    valid_to         DATE         ENCODE az64,
    is_current       BOOLEAN      NOT NULL ENCODE zstd,
    attribute_hash   VARCHAR(64)  ENCODE zstd,
    _batch_id        VARCHAR(80)  ENCODE zstd,
    _updated_at      TIMESTAMP    ENCODE az64
)
DISTSTYLE AUTO
SORTKEY (product_id, valid_from);
