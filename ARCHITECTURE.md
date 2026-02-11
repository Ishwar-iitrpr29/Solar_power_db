# System Architecture & Design

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      Data Flow Diagram                           │
└─────────────────────────────────────────────────────────────────┘

                      ┌─────────────────────┐
                      │   Growatt OpenAPI   │
                      │ https://openapi...  │
                      └──────────┬──────────┘
                                 │
                                 │ HTTPS
                                 │
                      ┌──────────▼──────────┐
                      │  Python Backend     │
                      │  ┌──────────────┐   │
                      │  │ API Client   │   │ Fetch every 5 min
                      │  │ (with auth)  │   │
                      │  └──────┬───────┘   │
                      │         │           │
                      │  ┌──────▼───────┐   │
                      │  │ Ingestion    │   │ Parse & normalize
                      │  │ Service      │   │
                      │  └──────┬───────┘   │
                      │         │           │
                      │  ┌──────▼───────┐   │
                      │  │ Scheduler    │   │ Background jobs
                      │  │ (APScheduler)│   │
                      │  └──────┬───────┘   │
                      └─────────┼───────────┘
                                │
                                │ SQL/psycopg2
                                │
                      ┌─────────▼───────────┐
                      │    PostgreSQL       │
                      │   + TimescaleDB     │
                      │  ┌───────────────┐  │
                      │  │ Hypertables   │  │
                      │  │ - Telemetry   │  │
                      │  │ - Plant Power │  │
                      │  └───────────────┘  │
                      │  ┌───────────────┐  │
                      │  │ Regular Tables│  │
                      │  │ - Users/Plants│  │
                      │  │ - Devices     │  │
                      │  │ - Specs       │  │
                      │  └───────────────┘  │
                      └─────────────────────┘
                                │
                    ┌───────────┴───────────┐
                    │                       │
        ┌───────────▼──────────┐ ┌─────────▼────────┐
        │   Prisma Studio      │ │  pgAdmin 4       │
        │   (Data Viewer)      │ │ (Web UI)         │
        └──────────────────────┘ └──────────────────┘
```

---

## Component Architecture

### 1. **API Client** (`src/clients.py`)

**Purpose**: Communicate with Growatt OpenAPI

**Responsibilities**:
- HMAC-SHA256 request signing
- Error handling & retry logic
- Request parameter validation
- Rate limit awareness
- Timeout handling

**Methods**:
- `get_plant_list(page, per_page)` - List plants
- `get_plant_details(plant_id)` - Plant details
- `get_device_list(plant_id)` - Devices in plant  
- `get_inverter_last_data(device_sn)` - Latest telemetry
- `get_inverter_historical_data(sn, start, end)` - Backfill
- `get_inverter_data_info(device_sn)` - Inverter specs

**Technologies**:
- `requests` library for HTTP
- `hmac` + `hashlib` for signing
- Exponential backoff retry

### 2. **Data Models** (`src/models.py`)

**Purpose**: Data validation and type safety

**Model Groups**:
- **Growatt API Models**: Pydantic models for API responses
  - `GrowattInverterData`, `GrowattPlantData`, etc.
- **Database Models**: Models for database operations
  - `InverterTelemetryCreate`, `PlantSummaryUpdate`, etc.
- **Response Wrappers**: Generic API response models
  - `APIResponse`, `PaginatedResponse`

**Technologies**:
- Pydantic v2 for validation
- Type hints for IDE support

### 3. **Ingestion Service** (`src/ingestion.py`)

**Purpose**: Orchestrate data fetching and database storage

**Key Methods**:
- `sync_plants_and_devices(user_id)` - Initial plant/device sync
- `ingest_latest_inverter_telemetry()` - Real-time data
- `backfill_inverter_telemetry(device_sn, days)` - Historical data
- `sync_plant_summary(plant_id)` - Energy summaries
- `sync_inverter_specs(device_sn)` - Device specifications

**Features**:
- Idempotent operations (no duplicates)
- Error handling per record
- Progress tracking
- Data transformation (Wh→kWh, null handling, etc.)

### 4. **Scheduler** (`src/scheduler.py`)

**Purpose**: Execute recurring background jobs

**Jobs**:
1. **Inverter Telemetry** (every 5 min)
   - Calls `ingest_latest_inverter_telemetry()`
   - Fetches `last_new_data` for all devices
   
2. **Plant Summary** (every 1 hour)
   - Syncs energy summaries
   - Calls `/v1/plant/energy`
   
3. **Plant/Device Sync** (daily at 2 AM UTC)
   - Discovers new plants/devices
   - Updates inventory
   
4. **Inverter Specs** (daily at 3 AM UTC)
   - Refreshes firmware versions
   - Updates specifications
   
5. **Telemetry Backfill** (daily at 4 AM, optional)
   - Historical data fill gaps
   - Configured via `BACKFILL_DAYS`

**Technologies**:
- `APScheduler` for cron-like scheduling
- Background threads for non-blocking execution
- Configurable intervals

### 5. **Database Client** (Prisma)

**Purpose**: ORM for type-safe database operations

**Setup**:
```bash
npx prisma generate
npx prisma migrate deploy
```

**Key Tables**:
- Regular tables: `users`, `plants`, `devices`
- Hypertables: `inverter_telemetry`, `plant_power_ts`

---

## Data Flow

### Real-Time Ingestion (Every 5 Minutes)

```
1. Scheduler triggers job at T+0, T+5, T+10, ...

2. Ingestion.ingest_latest_inverter_telemetry():
   ├─ Query all active devices
   ├─ For each device:
   │  ├─ API.get_inverter_last_data(device_sn)
   │  ├─ Parse response (timestamp, voltages, currents, power, etc.)
   │  ├─ Transform data (Wh→kWh, nulls, fallbacks)
   │  └─ Insert into inverter_telemetry table
   └─ Return {records_fetched, records_stored, errors}

3. Database stores in hypertable with automatic:
   ├─ Time-based partitioning (1-week chunks)
   ├─ Compression policy (compress after 30 days)
   └─ Retention policy (keep 2 years)
```

### Plant Sync (Daily at 2 AM)

```
1. Scheduler triggers at 02:00 UTC

2. Ingestion.sync_plants_and_devices(user_id=1):
   ├─ API.get_plant_list(page=1):
   │  ├─ Iterate pages
   │  ├─ For each plant:
   │  │  ├─ Check if exists by API ID
   │  │  ├─ Create or update in plants table
   │  │  ├─ Sync related devices:
   │  │  │  ├─ API.get_device_list(plant_id)
   │  │  │  └─ Create/update devices
   │  └─ Check nextPage
   └─ Return {plants_created, plants_updated, devices_*}
```

### Backfill (Daily at 4 AM, if enabled)

```
1. Scheduler triggers at 04:00 UTC (if ENABLE_TELEMETRY_BACKFILL=true)

2. Ingestion.backfill_inverter_telemetry(device_sn, days=7):
   ├─ Calculate date range (now - 7 days to now)
   ├─ API.get_inverter_historical_data(device_sn, date_range):
   │  ├─ Pagination loop (page 1, 2, 3, ...)
   │  ├─ For each data point:
   │  │  ├─ Parse & transform
   │  │  ├─ Try INSERT (on conflict = skip, it's idempotent)
   │  │  └─ Count records_stored
   │  └─ Check nextPage
   └─ Return {records_fetched, records_stored, duplicates, errors}
```

---

## Database Schema Design

### Normalization

**Normal Form**: 3NF (mostly), with time-series optimizations

**Design Decisions**:

1. **BigInt PKs**: Use auto-increment `BigInt` instead of UUID
   - Faster indexing
   - Time-series friendly
   - Smaller storage

2. **Composite Keys for Time-Series**:
   - `inverter_telemetry`: `(time, device_sn)`
   - `plant_power_ts`: `(time, plant_id)`
   - Enables efficient range queries

3. **Foreign Keys with Cascade**:
   - Delete device → deletes all telemetry
   - Delete plant → deletes all devices
   - Maintains referential integrity

4. **Indexes for Query Performance**:
   ```sql
   -- Time-series optimizations
   (device_sn, time DESC)  -- Find latest by device
   (plant_id, time DESC)   -- Find latest by plant
   (summary_date)          -- Range queries
   ```

### TimescaleDB Hypertables

**Inverter Telemetry Hypertable**:
```sql
SELECT create_hypertable(
  'inverter_telemetry',
  by_range('time', INTERVAL '1 week')  -- 1-week chunks
);
```

**Benefits**:
- Automatic partitioning by time
- 80-90% compression after 30 days
- Efficient range queries
- Automatic retention cleanup

**Compression**:
```sql
-- After 30 days, compress data
-- Reduces storage, increases query latency slightly
SELECT add_compression_policy('inverter_telemetry', INTERVAL '30 days');
```

### Storage Estimates

**For 10 inverters, 5-min frequency:**

```
Daily records: 288 × 10 = 2,880
Monthly: ~86,400 records
Annual: ~1,051,200 records

Per record (raw): ~500 bytes
Per record (compressed): ~50 bytes (after compression)

Storage needed (2 years, uncompressed): ~1 GB
Storage after compression: ~100 MB

With time-series query indexes: ~150 MB
```

---

## Error Handling Strategy

### Levels

**1. Network Level**:
```python
try:
    response = requests.get(url)
except requests.Timeout:
    # Retry with exponential backoff
    time.sleep(2 ** attempt)  # 1s, 2s, 4s, 8s, 16s
except requests.ConnectionError:
    # Temporary network issue, retry
```

**2. API Response Level**:
```python
response = api.get_inverter_last_data(device_sn)
if response.get("error_msg"):
    # Growatt API error
    logger.warning(f"API error: {response['error_msg']}")
    # Specific handling per error_code
```

**3. Data Validation Level**:
```python
try:
    telemetry = InverterTelemetryCreate(**parsed_data)
except ValidationError as e:
    logger.error(f"Invalid data: {e}")
    # Skip that record, continue
```

**4. Database Level**:
```python
try:
    db.inverter_telemetry.create(data=telemetry)
except UniqueKeyError:
    # Duplicate record (same time + device_sn)
    # Idempotent - just skip
except Exception as e:
    logger.error(f"Database error: {e}")
    # Retry transaction
```

### Retry Logic

**Automatic Retries** (with backoff):
```
Attempt 1: Immediate
Attempt 2: Wait 5 seconds
Attempt 3: Wait 10 seconds
Attempt 4: Give up
```

**Manual Retries** (for backfill):
- Run off-peak hours (2-6 AM UTC)
- Slower page-by-page processing
- Resume from last successful point if interrupted

---

## Concurrency & Thread Safety

### Scheduler Threads

**Configuration**:
```python
executors={'default': {'type': 'threadpool', 'max_workers': 3}}
```

**Meaning**:
- Up to 3 concurrent jobs
- If 4th job triggers, it waits in queue
- Prevents database connection exhaustion

### Job Coalescing

```python
job_defaults={'coalesce': True, 'max_instances': 1}
```

**Meaning**:
- If a job takes longer than interval, skip  queued runs
- Only 1 instance of each job at a time
- Prevents "backlog" accumulation

### Database Connections

**Prisma Client**:
- Connection pooling built-in
- Default pool size: 5-10 connections
- Auto-retry on connection loss

---

## Performance Optimization

### Query Examples

**Get latest power for device**:
```sql
SELECT * FROM inverter_telemetry
WHERE device_sn = 'DSD2902007'
ORDER BY time DESC
LIMIT 1;
-- Uses index: (device_sn, time DESC)
-- ~1ms response
```

**Get hourly average power**:
```sql
SELECT
  time_bucket('1 hour', time) as hour,
  AVG(power_w) as avg_power
FROM inverter_telemetry
WHERE device_sn = 'DSD2902007'
  AND time > now() - INTERVAL '30 days'
GROUP BY hour
ORDER BY hour DESC;
-- Uses continuous aggregate (pre-computed)
-- ~10ms response
```

**Get all devices offline**:
```sql
SELECT d.device_sn, d.plant_id, MAX(i.time) as last_seen
FROM devices d
LEFT JOIN inverter_telemetry i ON d.device_sn = i.device_sn
WHERE d.status = 1
GROUP BY d.device_sn, d.plant_id
HAVING MAX(i.time) < now() - INTERVAL '15 minutes';
-- Identifies offline devices
```

### Caching Strategy

- **Short-term (5 min)**: Device list, plant list
- **Medium-term (1 hour)**: Plant energy summaries
- **Long-term (24 hours)**: Inverter specifications
- **No cache**: Real-time telemetry data

---

## Monitoring & Observability

### Metrics to Track

1. **Data Ingestion**:
   - Records fetched per run
   - Records stored per run
   - Error rate per device
   - Average latency

2. **APIHealth**:
   - Success rate
   - Failed requests
   - Retry count
   - Response time

3. **Database**:
   - Connection count
   - Query latency
   - Table sizes
   - Hypertable compression status

4. **System**:
   - CPU usage
   - Memory usage
   - Disk space
   - Network bandwidth

### Logging Strategy

**Log Levels**:
- `DEBUG`: Detailed API calls, parsed data, etc.
- `INFO`: Job start/completion, results summary
- `WARNING`: API errors, data anomalies
- `ERROR`: Failed operations, unhandled exceptions
- `CRITICAL`: System-level failures

**Log Locations**:
- Console: INFO and above
- File: DEBUG and above (rotation at 10MB)

---

## Deployment Considerations

### Development

```bash
SCHEDULER_ENABLED=true
LOG_LEVEL=DEBUG
ENABLE_TELEMETRY_BACKFILL=false
```

### Production

```bash
SCHEDULER_ENABLED=true
LOG_LEVEL=INFO
ENABLE_TELEMETRY_BACKFILL=false
# Use secrets manager for credentials
# Use managed PostgreSQL
# Use process supervisor (systemd, docker, etc.)
```

### High Availability

1. **Database**: Use managed PostgreSQL (AWS RDS, Azure, etc.)
2. **Backend**: Run multiple instances with load balancer
3. **Monitoring**: Prometheus + Grafana
4. **Alerts**: PagerDuty/Slack on failures

---

## Future Enhancements

1. **GraphQL API** for dashboard
2. **Real-time WebSocket** for live updates
3. **Predictive analytics** (solar forecasting)
4. **Multi-site aggregation**
5. **Mobile app** for monitoring
6. **Advanced CQA** (continuous aggregate) queries
7. **Automated performance tuning**

