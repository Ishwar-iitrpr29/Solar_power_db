# 📊 How API Data Fetching Works

## System Overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                           SOLAR POWER BACKEND                           │
│                          (src/main.py starts)                           │
└────────────────────────────┬────────────────────────────────────────────┘
                             │
                             ▼
        ┌────────────────────────────────────────┐
        │  1. Initialize Components             │
        │  ├─ Config (credentials, settings)    │
        │  ├─ API Client (token auth)           │
        │  ├─ Database Client (Prisma)          │
        │  ├─ Ingestion Service                 │
        │  └─ Scheduler (APScheduler)           │
        └────────────────────────────────────────┘
                             │
                             ▼
        ┌────────────────────────────────────────┐
        │  2. Start Scheduler with 4 Jobs       │
        │  ├─ Every 5 min  : Telemetry ⭐     │
        │  ├─ Every 1 hour : Plant Summary     │
        │  ├─ Daily @ 2 AM : Plants/Devices   │
        │  └─ Daily @ 3 AM : Inverter Specs   │
        └────────────────────────────────────────┘
                             │
                             ▼
        ┌────────────────────────────────────────┐
        │  3. Background Jobs Run on Schedule   │
        └────────────────────────────────────────┘
```

---

## 📍 **File Structure**

```
src/
├── main.py              ← Entry point, initializes everything
├── config.py            ← Loads credentials from .env
├── clients.py           ← Makes API calls to Growatt
├── ingestion.py         ← Parses & stores data to database
└── scheduler.py         ← Triggers jobs every 5 min, hourly, daily
```

---

## 🔄 **Real-Time Data Flow (Every 5 Minutes)**

### Step 1: **Scheduler Triggers Job** (`scheduler.py`)
```python
# Every 5 minutes, APScheduler calls:
scheduler.add_job(
    self._job_inverter_telemetry,
    IntervalTrigger(minutes=5),  # ← Every 5 minutes
    id="inverter_telemetry_ingestion"
)
```

### Step 2: **Job Calls Ingestion Service** (`scheduler.py` → `ingestion.py`)
```python
def _job_inverter_telemetry(self):
    """Job: Ingest latest inverter telemetry"""
    logger.info("=== Starting inverter telemetry ingestion job ===")
    
    # Call ingestion service
    results = self.ingestion_service.ingest_latest_inverter_telemetry()
    
    logger.info(f"Stored {results['records_stored']} telemetry records")
```

### Step 3: **Ingestion Service Fetches from All Devices** (`ingestion.py`)
```python
def ingest_latest_inverter_telemetry(self) -> Dict[str, Any]:
    """Fetch latest telemetry for all active devices"""
    
    # Get all active devices from database
    devices = self.db.devices.find_many(
        where={"status": 1},  # Only online devices
        include={"plant": True}
    )
    
    # For each device, fetch latest data from API
    for device in devices:
        # ↓ Call API Client (next step)
        response = self.api.get_inverter_last_data(device.device_sn)
```

### Step 4: **API Client Makes HTTP Request** (`clients.py`)
```python
def get_inverter_last_data(self, device_sn: str) -> Dict[str, Any]:
    """Get latest inverter data from Growatt API"""
    
    params = {
        "device_sn": device_sn,
        "user_name": self.username  # Auto-added
    }
    
    # Make authenticated request
    return self._make_request(
        "GET",
        "/v1/device/inverter/last_new_data",
        params=params
    )
```

### Step 5: **HTTP Request with Token Auth** (`clients.py`)
```python
def _make_request(self, method, endpoint, params):
    """Make API request with retry logic"""
    
    url = f"{self.base_url}{endpoint}"
    # URL = "https://openapi.growatt.com/v1/device/inverter/last_new_data"
    
    # Build headers with API token
    headers = {
        "Content-Type": "application/json",
        "token": self.api_token,  # ← From .env GROWATT_API_TOKEN
        "User-Agent": "SolarPowerDB/1.0"
    }
    
    # Send request with retry logic (max 3 attempts)
    for attempt in range(3):  # Retry up to 3 times
        try:
            response = self.session.get(
                url,
                params=params,
                headers=headers,
                timeout=30  # seconds
            )
            
            if response.status_code == 200:
                result = response.json()
                
                # Check error_code from API
                if result.get("error_code") == 0:
                    return result  # ← Success!
                else:
                    logger.warning(f"API error: {result.get('error_msg')}")
                    
        except Exception as e:
            logger.warning(f"Attempt {attempt + 1} failed: {e}")
            time.sleep(5)  # Wait before retry
```

### Step 6: **Ingestion Service Parses Data** (`ingestion.py`)
```python
# API returns:
response = {
    "error_code": 0,
    "data": {
        "serialNum": "DSD2902007",
        "pac": 5284600,           # Power: Wh (must convert to W)
        "eacToday": 34502320,     # Energy today: Wh
        "eacTotal": 6234501500,   # Total energy: Wh
        "vacr": 254.3,            # Voltage phase R
        "vacs": 253.1,            # Voltage phase S
        "vact": 252.8,            # Voltage phase T
        "iacr": 6.9,              # Current phase R
        "iacs": 7.1,              # Current phase S
        "iact": 6.8,              # Current phase T
        "temperature": 44.9,      # Temperature
        "createTime": 1739103000000,  # Timestamp (milliseconds)
        "status": 1,              # Online
        ...more fields...
    }
}

# Parse and transform
telemetry = {
    "time": datetime(2026, 2, 9, 14, 30, 0),  # From createTime
    "device_sn": "DSD2902007",
    "plant_id": 1,
    "power_w": 5284.6,        # ← Converted from 5284600 Wh
    "energy_today_kwh": 34.50,      # ← Converted from 34502320 Wh
    "energy_total_kwh": 6234.50,    # ← Converted from 6234501500 Wh
    "vacr": 254.3,
    "vacs": 253.1,
    "vact": 252.8,
    "iacr": 6.9,
    "iacs": 7.1,
    "iact": 6.8,
    "frequency_hz": 50.0,
    "temperature_c": 44.9,
    "status": 1
}
```

### Step 7: **Store in Database** (`ingestion.py`)
```python
# Stored in PostgreSQL inverter_telemetry table
self.db.inverter_telemetry.create(data=telemetry)

# Duplicate check: If same (time + device_sn) exists, it's silently ignored
# (Composite primary key prevents duplicates automatically)
```

---

## 📋 **Complete Data Flow Sequence**

```
TIME: 14:30:00
├─ APScheduler triggers _job_inverter_telemetry()
├─ Calls: ingestion_service.ingest_latest_inverter_telemetry()
├─ Gets all devices: devices = db.devices.find_many(where={"status": 1})
│  └─ Returns: [Device(sn="DSD2902007"), Device(sn="DSD2902008"), ...]
├─ For each device, call API:
│  ├─ api.get_inverter_last_data("DSD2902007")
│  │  └─ Makes HTTP GET to Growatt API with token auth
│  │     └─ Growatt API returns: {error_code: 0, data: {...}}
│  │        └─ Parse inverter data: convert Wh→W/kWh
│  │           └─ Store in DB: inverter_telemetry table
│  │
│  ├─ api.get_inverter_last_data("DSD2902008")
│  │  └─ [Same process as above]
│  │
│  └─ [Continue for all devices...]
│
├─ Log results:
│  └─ "Telemetry ingestion completed: fetched=2, stored=2"
│
└─ Next run at 14:35:00 (5 minutes later)
```

---

## 🔑 **Authentication Flow**

### Where Credentials Come From:

```
.env file:
├─ GROWATT_USERNAME="Infisol-Energy"
├─ GROWATT_API_TOKEN="72b686777wrxr23hs523ro2tn5yws629"
└─ DATABASE_URL="postgresql://postgres:postgres@localhost:5432/solar_db"

↓ Loaded by config.py ↓

Config object:
├─ GROWATT_USERNAME
├─ GROWATT_API_TOKEN
└─ GROWATT_BASE_URL="https://openapi.growatt.com"

↓ Passed to API Client ↓

GrowattAPIClient.__init__():
├─ self.username = "Infisol-Energy"
├─ self.api_token = "72b686777wrxr23hs523ro2tn5yws629"
├─ self.base_url = "https://openapi.growatt.com"
└─ self.session = requests.Session()

↓ Used in every API request ↓

Request headers:
├─ Content-Type: application/json
├─ token: 72b686777wrxr23hs523ro2tn5yws629  ← API authentication
└─ User-Agent: SolarPowerDB/1.0

Request params (auto-added):
└─ user_name: Infisol-Energy  ← Growatt requires this
```

---

## 🛡️ **Retry Logic**

If API request fails:

```
Attempt 1: Try request
  ├─ Timeout? → Wait 5 sec → Try again
  ├─ Connection error? → Wait 5 sec → Try again
  ├─ HTTP error (e.g., 500)? → Wait 5 sec → Try again
  ├─ API error (error_code != 0)? → Wait 5 sec → Try again
  └─ Success? → Return data
     
Attempt 2: Try request (same as above)
Attempt 3: Try request (same as above)

If all 3 fail:
└─ Log error and skip this device
   (Will try again in 5 minutes)
```

---

## 📊 **All Scheduled Jobs**

| Job | Trigger | What it does | Data collected |
|-----|---------|-------------|-----------------|
| **Inverter Telemetry** ⭐ | Every 5 min | Fetch latest power/voltage for ALL devices | `inverter_telemetry` table |
| **Plant Summary** | Every 1 hour | Fetch energy totals per plant | `plant_power_ts` table |
| **Plant/Device Sync** | Daily @ 2 AM | Sync plant list and device list from API | `plants`, `devices` tables |
| **Inverter Specs** | Daily @ 3 AM | Fetch firmware version & specs for all inverters | `inverter_specs` table |

---

## 💾 **Database State After 5 Minutes**

```
BEFORE (14:30:00):
inverter_telemetry table:
  (empty or only older records)

API CALL (14:30:00):
  └─ Growatt API → Returns latest power/voltage for each device

PROCESSING (14:30:02):
  └─ Parse data
  └─ Transform units (Wh → kWh)
  └─ Insert into database

AFTER (14:30:05):
inverter_telemetry table:
  ┌─────────────┬──────────┬───────────┬──────────────────────────┐
  │ time        │device_sn │ power_w   │ temperature_c            │
  ├─────────────┼──────────┼───────────┼──────────────────────────┤
  │ 14:30:00+00 │DSD2902007│ 5284.6    │ 44.9                     │
  │ 14:30:00+00 │DSD2902008│ 3120.2    │ 42.1                     │
  └─────────────┴──────────┴───────────┴──────────────────────────┘

NEXT (14:35:00):
  └─ Scheduler triggers again
  └─ Same process repeats
  └─ New rows inserted
```

---

## 🔍 **Where Each Function Is Called**

```
main.py
  ├─ app.initialize()
  │  ├─ Create GrowattAPIClient(username, api_token)
  │  └─ Create DataIngestionService(api_client, db_client)
  │
  └─ app.start()
     └─ scheduler.start()
        └─ Add job: _job_inverter_telemetry
           └─ ingestion_service.ingest_latest_inverter_telemetry()
              ├─ db.devices.find_many()  ← Get all devices
              └─ For each device:
                 ├─ api.get_inverter_last_data(device_sn)
                 │  └─ _make_request("GET", "/v1/device/inverter/last_new_data", ...)
                 │     └─ requests.get(url, params, headers, timeout)  ← HTTP call
                 ├─ _parse_inverter_data(data)
                 │  └─ Convert units (Wh → kWh)
                 └─ db.inverter_telemetry.create(telemetry)  ← Store in DB
```

---

## 📈 **Example: Complete 5-Minute Cycle**

### Time: 14:30:00
**Log Output:**
```
[2026-02-09 14:30:00] INFO - === Starting inverter telemetry ingestion job ===
[2026-02-09 14:30:00] DEBUG - [Attempt 1] GET /v1/device/inverter/last_new_data
[2026-02-09 14:30:02] DEBUG - Request successful: /v1/device/inverter/last_new_data
[2026-02-09 14:30:02] DEBUG - Parsed inverter data for DSD2902007: 5284.6 W
[2026-02-09 14:30:02] DEBUG - Stored telemetry for DSD2902007
[2026-02-09 14:30:03] DEBUG - [Attempt 1] GET /v1/device/inverter/last_new_data
[2026-02-09 14:30:04] DEBUG - Request successful: /v1/device/inverter/last_new_data
[2026-02-09 14:30:04] DEBUG - Parsed inverter data for DSD2902008: 3120.2 W
[2026-02-09 14:30:04] DEBUG - Stored telemetry for DSD2902008
[2026-02-09 14:30:04] INFO - Inverter telemetry job completed in 4.23s: fetched=2, stored=2, errors=0
```

### Database After Job:
```
SELECT * FROM inverter_telemetry ORDER BY time DESC LIMIT 2;

         time         │  device_sn  │ power_w │ vacr  │ temperature_c │
─────────────────────┼─────────────┼─────────┼───────┼───────────────┤
 2026-02-09 14:30:00 │ DSD2902007  │ 5284.60 │ 254.3 │ 44.9          │
 2026-02-09 14:30:00 │ DSD2902008  │ 3120.20 │ 253.1 │ 42.1          │
```

### Time: 14:35:00
**Process repeats** → Fetches new data → Stores new rows

---

## 🔧 **Configuration Controls**

In `.env`:
```bash
# How often to fetch telemetry
INVERTER_DATA_INTERVAL_MINUTES=5  # ← Controls frequency

# Retry settings
MAX_RETRIES=3                     # ← How many times to retry
RETRY_DELAY_SECONDS=5             # ← Wait time between retries

# Timeout
REQUEST_TIMEOUT_SECONDS=30        # ← How long to wait for response

# Pagination
DEFAULT_PAGE_SIZE=20              # ← Records per API page
MAX_PAGE_SIZE=100                 # ← Maximum allowed

# Enable/disable scheduler
SCHEDULER_ENABLED=true            # ← Turn scheduler on/off
```

---

## 🎯 **Summary: Data Fetching Steps**

1. **Initialize** (`main.py`) → Load config, create API client, create scheduler
2. **Schedule** (`scheduler.py`) → Register 4 background jobs
3. **Trigger** (APScheduler) → Every 5 min calls `_job_inverter_telemetry()`
4. **Fetch Devices** (`ingestion.py`) → Query DB for all active devices
5. **API Call** (`clients.py`) → Call Growatt API for each device with token auth
6. **Parse** (`ingestion.py`) → Transform API response (Wh → W/kWh)
7. **Store** (`ingestion.py`) → Insert telemetry records into `inverter_telemetry` table
8. **Repeat** → Next run in 5 minutes

**Result:** Database gets updated with fresh power/voltage data every 5 minutes automatically! 📊
