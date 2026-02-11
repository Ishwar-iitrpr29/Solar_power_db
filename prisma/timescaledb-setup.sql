-- ============================================================================
-- TimescaleDB Setup for Solar Power Database
-- ============================================================================
-- This script:
-- 1. Enables TimescaleDB extension
-- 2. Converts time-series tables to hypertables
-- 3. Creates compression policies for old data
-- 4. Creates continuous aggregates for efficient queries
--
-- Run this AFTER running: prisma migrate deploy
-- ============================================================================

-- 1. Enable TimescaleDB Extension
-- ============================================================================
CREATE EXTENSION IF NOT EXISTS timescaledb VERSION CASCADE;

-- 2. Convert INVERTER_TELEMETRY to Hypertable
-- ============================================================================
-- Primary time column: 'time'
-- Partitioning: 1 week chunks (optimal for inverter telemetry frequency)
SELECT create_hypertable(
  'inverter_telemetry',
  by_range('time', INTERVAL '1 week'),
  if_not_exists => TRUE
);

-- Create index for efficient lookups by device
CREATE INDEX IF NOT EXISTS idx_inverter_telemetry_device_time 
  ON inverter_telemetry (device_sn, time DESC);

CREATE INDEX IF NOT EXISTS idx_inverter_telemetry_plant_time 
  ON inverter_telemetry (plant_id, time DESC);

-- 3. Convert PLANT_POWER_TS to Hypertable
-- ============================================================================
-- Primary time column: 'time'
-- Partitioning: 1 week chunks
SELECT create_hypertable(
  'plant_power_ts',
  by_range('time', INTERVAL '1 week'),
  if_not_exists => TRUE
);

-- Create index for efficient lookups by plant
CREATE INDEX IF NOT EXISTS idx_plant_power_ts_plant_time 
  ON plant_power_ts (plant_id, time DESC);

-- 4. Compression Policies (Compress data older than 30 days)
-- ============================================================================
-- INVERTER_TELEMETRY: Compress after 30 days (reduces storage by ~80-90%)
SELECT add_compression_policy(
  'inverter_telemetry',
  INTERVAL '30 days',
  if_not_exists => TRUE
);

-- PLANT_POWER_TS: Compress after 30 days
SELECT add_compression_policy(
  'plant_power_ts',
  INTERVAL '30 days',
  if_not_exists => TRUE
);

-- 5. Retention Policies (Keep data for 2 years)
-- ============================================================================
-- INVERTER_TELEMETRY: Keep for 2 years
SELECT add_retention_policy(
  'inverter_telemetry',
  INTERVAL '2 years',
  if_not_exists => TRUE
);

-- PLANT_POWER_TS: Keep for 2 years
SELECT add_retention_policy(
  'plant_power_ts',
  INTERVAL '2 years',
  if_not_exists => TRUE
);

-- 6. Continuous Aggregates for Real-time Power Summary (Optional but Recommended)
-- ============================================================================
-- Creates hourly power averages - useful for dashboards & analytics

-- Drop if exists (for re-runs)
DROP MATERIALIZED VIEW IF NOT EXISTS mv_hourly_inverter_power CASCADE;

-- Create: Hourly average power per inverter
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_hourly_inverter_power
WITH (timescaledb.continuous) AS
SELECT
  time_bucket('1 hour', time) AS hour,
  device_sn,
  plant_id,
  AVG(power_w) AS avg_power_w,
  MAX(power_w) AS max_power_w,
  MIN(power_w) AS min_power_w,
  COUNT(*) AS data_points
FROM inverter_telemetry
GROUP BY hour, device_sn, plant_id
WITH NO DATA;

-- Create real-time aggregate for last hour
SELECT add_continuous_aggregate_policy(
  'mv_hourly_inverter_power',
  start_offset => INTERVAL '2 hours',
  end_offset => INTERVAL '1 hour',
  schedule_interval => INTERVAL '1 hour',
  if_not_exists => TRUE
);

-- Drop if exists (for re-runs)
DROP MATERIALIZED VIEW IF NOT EXISTS mv_hourly_plant_power CASCADE;

-- Create: Hourly aggregated power per plant
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_hourly_plant_power
WITH (timescaledb.continuous) AS
SELECT
  time_bucket('1 hour', time) AS hour,
  plant_id,
  AVG(power_w) AS avg_power_w,
  MAX(power_w) AS max_power_w,
  MIN(power_w) AS min_power_w,
  COUNT(*) AS data_points
FROM plant_power_ts
GROUP BY hour, plant_id
WITH NO DATA;

-- Create real-time aggregate for last hour
SELECT add_continuous_aggregate_policy(
  'mv_hourly_plant_power',
  start_offset => INTERVAL '2 hours',
  end_offset => INTERVAL '1 hour',
  schedule_interval => INTERVAL '1 hour',
  if_not_exists => TRUE
);

-- 7. Maintenance Jobs (TimescaleDB automatically manages these)
-- ============================================================================
-- These run automatically - no configuration needed
-- - compress_chunks_job: Compresses old data according to policy
-- - retention_job: Deletes old data according to policy
-- - continuous_agg_job: Refreshes materialized views

-- View scheduled jobs:
-- SELECT * FROM timescaledb_information.jobs;
-- SELECT * FROM timescaledb_information.continuous_aggregates;

-- ============================================================================
-- Verification Queries
-- ============================================================================
-- Run these to verify setup:
-- SELECT * FROM timescaledb_information.hypertables;
-- SELECT * FROM timescaledb_information.compression_settings;
-- SELECT * FROM timescaledb_information.jobs;

-- ============================================================================
-- Performance Tuning Notes
-- ============================================================================
-- 1. Chunk size (1 week):
--    - Optimal for 5-minute data collection (2016 data points/chunk)
--    - Trades memory usage for query performance
--
-- 2. Compression (30 days):
--    - Keeps 1 month of uncompressed data for real-time queries
--    - Automatically compresses older data
--    - Significantly reduces disk space usage
--
-- 3. Retention (2 years):
--    - Keeps 2 years of historical data
--    - Adjust based on compliance requirements
--
-- 4. Continuous Aggregates:
--    - Pre-aggregated hourly data for dashboards
--    - Reduces query latency for historical analysis
--    - Can add more aggregates (daily, weekly) as needed
--
-- ============================================================================
