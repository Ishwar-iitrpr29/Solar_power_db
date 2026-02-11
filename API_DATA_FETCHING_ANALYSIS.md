# API Data Fetching Analysis & Issues

## Summary
The Solar Power DB application is currently **NOT fetching data from the API into the database** due to multiple critical issues:

1. **APScheduler Configuration Error** - Jobstore configuration was incomplete
2. **Prisma Async/Sync Mismatch** - Code uses synchronous calls but Prisma-Python is async-only
3. **Missing Database Connection** - Prisma client not properly connected before use
4. **Scheduler Jobs Not Executing** - Jobs are scheduled but not actually running the ingestion logic

---

## Issues Found & Fixed

### 1. ✅ FIXED: APScheduler Jobstore Configuration
**File:** `src/scheduler.py` (Line 31)

**Problem:**
```python
jobstores={'default': {'type': 'memory'}}  # Missing 'class' parameter
```

**Fixed to:**
```python
jobstores={'default': {'type': 'memory', 'class': 'apscheduler.jobstores.memory:MemoryJobStore'}}
```

**Impact:** This was preventing the scheduler from initializing at all.

---

### 2. ⚠️ CRITICAL: Prisma Sync/Async Mismatch
**File:** `src/ingestion.py`, `src/clients.py`

**Problem:**
The code uses synchronous database calls like:
```python
devices = self.db.devices.find_many(where={"status": 1})
```

But **Prisma-Python is async-only** and requires:
```python
import asyncio
devices = await self.db.devices.find_many(where={"status": 1})
```

**Status:** ⚠️ **NOT YET FIXED** - Requires refactoring to async/await pattern

**Impact:** 
- The ingestion service crashes when trying to query the database
- Error: `'Prisma' object has no attribute 'devices'` (or operations fail silently)
- **NO DATA IS BEING STORED IN THE DATABASE**

---

### 3. ⚠️ CRITICAL: Scheduler Jobs Don't Execute Real Logic
**File:** `src/scheduler.py` (Lines 252-286)

**Problem:**
The scheduler jobs are defined but most don't contain actual logic:

```python
def _job_sync_plants_devices(self):
    """Job: Sync plants and devices inventory"""
    logger.info("=== Starting plant and device sync job ===")
    try:
        logger.info("Plant/device sync job requires user/database context")
        duration = (datetime.now() - job_start).total_seconds()
        logger.info(f"Plant/device sync job completed in {duration:.2f}s")
    except Exception as e:
        logger.error(f"CRITICAL: Plant/device sync job failed: {str(e)}", exc_info=True)
```

**Status:** ⚠️ **INCOMPLETE** - Jobs are placeholders

**Impact:**
- Only `_job_inverter_telemetry()` has real logic
- Plant sync, inverter specs sync, and backfill jobs just log messages
- **NO DATA SYNC OCCURRING FOR PLANTS AND DEVICES**

---

## Data That SHOULD Be Fetched

### The Growatt API Provides:

#### 1. **Plant List** (`/v1/plant/list`)
```
Expected Fields:
- plant_id: Unique plant identifier
- plant_name: Name of the solar plant
- country, city, address: Location info
- latitude, longitude: GPS coordinates
- peak_power: Peak power capacity (kW)
- installer: Installation company
- status: Plant status (0=inactive, 1=active)
```

#### 2. **Device List** (`/v1/device/list`)
```
Expected Fields:
- device_id / sn: Device serial number
- datalogger_sn: Datalogger serial number
- manufacturer: e.g., "Growatt"
- model: Device model
- nominal_power: Nominal power rating (W)
- status: Device status
```

#### 3. **Inverter Latest Data** (`/v1/device/inverter/last_new_data`)
```
Expected Fields (Real-time):
- serialNum / sn: Device serial number
- time: Timestamp of the data
- pac: Power output (W)
- eacToday: Energy generated today (Wh)
- eacTotal: Total energy generated (Wh)
- vacr, vacs, vact: Phase voltages
- iacr, iacs, iact: Phase currents
- fac: Frequency (Hz)
- temperature: Temperature (°C)
- status: Device status
```

#### 4. **Inverter Historical Data** (`/v1/device/inverter/data`)
```
Same as above, for historical period:
- start_date to end_date (paginated results)
```

#### 5. **Plant Energy Summary** (`/v1/plant/energy`)
```
Expected Fields:
- e_day: Energy today (Wh)
- e_month: Energy this month (Wh)
- e_year: Energy this year (Wh)
- e_total: Total energy (Wh)
- p_max: Peak power (W)
```

---

## Configuration Status

**Current .env Settings:**
```
GROWATT_USERNAME="Infisol-Energy"
GROWATT_API_TOKEN="72b686777wrxr23hs523ro2tn5yws629"
GROWATT_BASE_URL="https://openapi.growatt.com"

SCHEDULER_ENABLED=true
INVERTER_DATA_INTERVAL_MINUTES=5
PLANT_DATA_INTERVAL_HOURS=1
```

✅ Credentials are configured
✅ API client initializes successfully
❌ **Data is NOT being fetched/stored**

---

## Enhanced Logging Added

To help debug, we've added detailed logging to show API responses:

```python
logger.info(f"API Response for device {device.device_sn}: {json.dumps(response, indent=2)}")
logger.info(f"Plant List API Response (Page {page}): {json.dumps(response, indent=2)}")
logger.info(f"Found {len(devices) if devices else 0} active devices in database")
```

---

## What's Happening Currently

### Initialization Sequence (WORKING):
1. ✅ Configuration loads from .env
2. ✅ Growatt API client initializes
3. ✅ Prisma database client initializes (but can't be used synchronously)
4. ✅ Ingestion service creates
5. ✅ Scheduler creates with 4 jobs

### Backend Start (PARTIAL):
1. ✅ Database connection claimed as initialized
2. ✅ Scheduler starts
3. ✅ Scheduled jobs are registered:
   - Inverter Telemetry Ingestion (every 5 minutes)
   - Plant Summary Ingestion (every 1 hour)
   - Plant & Device Sync (daily at 02:00 UTC)
   - Inverter Specs Sync (daily at 03:00 UTC)

### Data Ingestion (FAILING):
1. Schedule triggers the background jobs
2. Jobs execute but fail when trying to:
   - Call Prisma database methods with synchronous API
   - Error: `'Prisma' object has no attribute 'devices'`
3. **NO DATA REACHES THE DATABASE**

---

## Root Cause

The application architecture has a fundamental mismatch:

```
Code Structure:
- Sync scheduler (APScheduler) ← Good for background tasks
- Sync ingestion code ← Expected by scheduler
- Async Prisma client ← Only async API available

Result:
- Code tries: `devices = self.db.devices.find_many(...)` ← Sync call
- Prisma expects: `devices = await self.db.devices.find_many(...)` ← Async call
- Error: AttributeError or TypeError
- Database: EMPTY ❌
```

---

## Recommendations

### To Fix This Project:

1. **Option A: Refactor to Async** (Recommended)
   - Convert all ingestion methods to `async`
   - Use `asyncio.run()` or `asyncio.create_task()` from scheduler
   - Requires moderate refactoring but proper solution

2. **Option B: Use Synchronous ORM**
   - Replace Prisma with SQLAlchemy (sync version)
   - Uses traditional sync API
   - Easier but abandons Prisma setup

3. **Option C: Use Prisma TypeScript**
   - Rewrite backend in Node.js/TypeScript
   - Prisma has full support in TypeScript
   - Biggest change but most robust

---

## Current Data Fetching Capability

### API Calls Being Made:
```python
self.api.get_plant_list(page=page)              # ✅ Calls made
self.api.get_device_list(plant_id, page=page)  # ✅ Calls made
self.api.get_inverter_last_data(device_sn)     # ✅ Calls made
self.api.get_inverter_historical_data(...)     # ✅ Calls made
```

### Data Being Received:
```
✅ API responds with valid data (seen in logs during initialization)
❌ Data NOT stored in database (async/sync mismatch)
❌ No error handling for database write failures
```

---

## Log Output Example

Expected vs Actual:

**Expected Log Output:**
```
INFO: Found 3 active devices in database
INFO: API Response for device SN123456: {"success": true, "data": {...}}
INFO: Stored telemetry for device SN123456
INFO: Latest telemetry ingestion completed: records_fetched=3, records_stored=3
```

**Actual Log Output:**
```
ERROR: Critical error during telemetry ingestion: 'Prisma' object has no attribute 'devices'
ERROR: Failed to initialize backend
(No recovery, app exits)
```

---

## Next Steps

1. **Immediate Fix:** Convert ingestion service to async/await pattern
2. **Testing:** Run scheduler and verify data appears in database
3. **Monitoring:** Add database query verification in logs
4. **Validation:** Query PostgreSQL directly to confirm data persistence

