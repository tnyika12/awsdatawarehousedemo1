-- Nexus AI Data Warehouse: Redshift schemas
-- Run as the namespace admin or a role with CREATE SCHEMA privileges.

CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS analytics;
CREATE SCHEMA IF NOT EXISTS semantic;

COMMENT ON SCHEMA analytics IS 'Governed star schema consumed by BI and the NL2SQL assistant';
COMMENT ON SCHEMA staging IS 'Transient landing tables for COPY and MERGE; truncated after each load';
COMMENT ON SCHEMA semantic IS 'Business-facing views, metric definitions, and row-level security';
