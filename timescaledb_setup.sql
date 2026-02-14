-- Enable TimescaleDB extension
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- Convert inverter_telemetry to a hypertable
-- Partition by 'time' column
SELECT create_hypertable('inverter_telemetry', 'time', if_not_exists => TRUE);

-- Verify creation
SELECT * FROM timescaledb_information.hypertables WHERE hypertable_name = 'inverter_telemetry';
