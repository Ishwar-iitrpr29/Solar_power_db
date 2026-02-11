# Growatt API Mapping & Implementation Notes

## API Endpoints Mapping

### 1. PLANTS - Plant/Facility Management

| Table | Growatt API Endpoint | HTTP Method | Parameters | Notes |
|-------|-------------------|------|-----------|-------|
| PLANTS | `/v1/plant/list` | GET | `page`, `perpage` | List all accessible plants |
| PLANTS | `/v1/plant/details` | GET | `id` (plant_id) | Get detailed info for single plant |
| PLANT_SUMMARY | `/v1/plant/data` | GET | `id`, `date` | Get plant data for specific date |
| PLANT_SUMMARY | `/v1/plant/energy` | GET | `id` | Get cumulative energy stats |
| PLANT_POWER_TS | `/v1/plant/power` | GET | `id` | Get real-time plant power |

### 2. DEVICES - Inverters & Dataloggers

| Table | Growatt API Endpoint | HTTP Method | Parameters | Notes |
|-------|-------------------|------|-----------|-------|
| DEVICES | `/v1/device/list` | GET | `plant_id`, `page`, `perpage` | List devices in plant |
| INVERTER_SPECS | `/v1/device/inverter/inv_data_info` | GET | `sn` (device_sn) | Get inverter specs and firmware |

### 3. TELEMETRY - Real-time & Historical Data

| Table | Growatt API Endpoint | HTTP Method | Parameters | Frequency | Source |
|-------|-------------------|------|-----------|-----------|--------|
| INVERTER_TELEMETRY | `/v1/device/inverter/last_new_data` | GET | `sn` | Every 5 min | Real-time last value |
| INVERTER_TELEMETRY | `/v1/device/inverter/data` | GET | `device_sn`, `start_date`, `end_date`, `page` | On-demand | Historical backfill |
| PLANT_POWER_TS | `/v1/plant/power` | GET | `id` | Every 5 min | Aggregated plant power |

---

## Field Mapping Details

### PLANTS Table

**Growatt API → Database Mapping:**

```
/v1/plant/list response:
{
  "data": {
    "plants": [{
      "id": 123456,                    → plant_id (BigInt PK)
      "name": "Solar Plant A",         → name
      "country": "US",                 → country
      "city": "San Francisco",         → city
      "address": "123 Main St",        → address
      "latitude": 37.7749,             → latitude (Real)
      "longitude": -122.4194,          → longitude (Real)
      "timezone": "America/Los_Angeles"→ timezone
      "peak_power": 50000,             → peak_power_kw (divide by 1000)
      "status": 1                      → status (0=inactive, 1=active)
    }],
    "nextPage": true/false
  }
}
```

**Missing Fields:**
- `installed_dc_capacity_kw` - **NOT available in API** ⚠️
  - Workaround: Can be calculated from sum of device nominal powers
  - Set to NULL if unavailable
- `installed_ac_capacity_kw` - **NOT available in API** ⚠️
  - Similar to DC capacity
  - Set to NULL if unavailable
- `created_date` - **NOT in API response**
  - Use database insertion timestamp
  - Or extract from first plant data point if available

---

### DEVICES Table

**Growatt API → Database Mapping:**

```
/v1/device/list response:
{
  "data": {
    "devices": [{
      "sn": "DSD2902007",             → device_sn (String PK, Unique)
      "device_id": 456789,            → device_id (BigInt PK)
      "plant_id": 123456,             → plant_id FK
      "datalogger_sn": "DKD1902022",  → datalogger_sn
      "model": "SPH6000-US",          → model
      "dev_type": 1,                  → device_type (1=Inverter)
      "nominal_power": 6000.0,        → nominal_power_w
      "status": 1,                    → status (0=offline, 1=online)
      "last_update_time": 1705862554  → last_update_time (convert to timestamp)
    }],
    "dataloggers": [...]
  }
}
```

**Missing Fields:**
- `manufacturer` - **NOT in API response**
  - Hardcoded: "Growatt" for all devices
  - Could be extracted from model if available

---

### INVERTER_SPECS Table

**Growatt API → Database Mapping:**

```
/v1/device/inverter/inv_data_info response:
{
  "data": {
    "firmware_version": "3.72",      → fw_version
    "communication_version": "1.3",  → communication_version
    "nominal_power": 6000.0,         → nominal_power_w
    "max_strings": 2,                → max_strings
    "other_info": {...}
  }
}
```

**Notes:**
- Created timestamp: Current time (from API call)
- SN comes from request parameter

---

### INVERTER_TELEMETRY Table (⭐ CRITICAL)

**Real-time Data Source: `/v1/device/inverter/last_new_data`**

```
Response structure:
{
  "data": {
    "serialNum": "DSD2902007",                  → device_sn
    "createTime": 1707345754000,                → time (convert from ms to μs)
    "time": "2026-02-07 13:02:34",              → time (parse as alternative)
    
    // POWER & ENERGY (Wh, convert to kWh)
    "pac": 5284.6,                              → power_w (directly use)
    "eacToday": 34502.32,                       → energy_today_kwh (÷ 1000)
    "eacTotal": 821567000.0,                    → energy_total_kwh (÷ 1000)
    
    // VOLTAGES (Phase-wise, NEVER average)
    "vacr": 254.1,                              → vacr
    "vacs": 255.2,                              → vacs
    "vact": 254.9,                              → vact
    "vac": 254.7,                               → fallback if phase missing
    
    // CURRENTS (Phase-wise, NEVER average)
    "iacr": 7.2,                                → iacr
    "iacs": 7.5,                                → iacs
    "iact": 7.3,                                → iact
    "iac": 7.33,                                → fallback if phase missing
    
    // FREQUENCY & TEMPERATURE
    "fac": 50.01,                               → frequency_hz
    "temperature": 44.9,                        → temperature_c
    "temperature2": 33.7,                       → (store if available)
    "temperature3": 33.1,                       → (multiple temp sensors)
    
    // STATUS
    "status": 3,                                → status (3=Normal, 0=Offline)
    
    // ADDITIONAL FIELDS (store but not in telemetry table)
    "pid*": [...],                              → performance metrics (context only)
    "afci*": [...],                             → arc detection (context only)
    "debug*": [...]                             → debugging data (ignore)
  }
}
```

**Historical Data Source: `/v1/device/inverter/data`**

```
Same response structure but in array:
{
  "data": {
    "datas": [{...}, {...}, ...],
    "nextPage": true/false,
    "next_page_start_id": 21
  }
}
```

**CRITICAL RULES — Do NOT violate these:**

| ❌ **DO NOT** | ✅ **DO** |
|---|---|
| DO NOT average voltages | Store `vacr`, `vacs`, `vact` separately |
| DO NOT average currents | Store `iacr`, `iacs`, `iact` separately |
| DO NOT fake missing values | Set to NULL |
| DO NOT convert power values | Store `pac` as-is in Watts |
| DO NOT lose precision | Use REAL/Float for all numeric values |
| DO NOT skip timestamps | Always store precise UTC timestamps |
| DO NOT create duplicates | Use composite PK (time, device_sn) |

**Data Type Conversions:**

```python
# Energy conversion (Wh → kWh)
energy_today_kwh = eacToday / 1000

# Timestamp conversion
if isinstance(createTime, int) and createTime > 1e9:
    # milliseconds → seconds
    time_obj = datetime.fromtimestamp(createTime / 1000)
else:
    # Parse string: "2026-02-07 13:02:34"
    time_obj = datetime.strptime(time, "%Y-%m-%d %H:%M:%S")

# Phase values fallback logic
vacr = data.get("vacr") or data.get("vac")  # Use phase, fallback to single
```

---

### PLANT_SUMMARY Table

**Primary Source: `/v1/plant/energy`**

```
{
  "data": {
    "e_day": 34502.32,                → today_energy_kwh (÷ 1000)
    "e_month": 523450.1,              → monthly_energy_kwh (÷ 1000)
    "e_year": 6234501.5,              → yearly_energy_kwh (÷ 1000)
    "e_total": 821567000.0,           → total_energy_kwh (÷ 1000)
    "p_max": 6200.5,                  → peak_power_kw (÷ 1000)
    "status": 1
  }
}
```

**Alternative Source: `/v1/plant/data`** (Date-specific)

```
{
  "data": {
    "date": "2026-02-07",
    "e_day": 34502.32,                → daily energy for that date
    "p_aver": 2500.0,                 → average power
    "p_max": 6200.5,                  → peak power
    ...
  }
}
```

---

### PLANT_POWER_TS Table

**Source: `/v1/plant/power`**

```
{
  "data": {
    "power": 5284.6,                  → power_w (sum of all device PAC)
    "timestamp": 1707345754,          → time (convert to UTC)
    "update_time": "2026-02-07 13:02:34"
  }
}
```

---

## API Authentication

All Growatt API requests require **token-based authentication**:

### Request Headers

```
Content-Type: application/json
token: {GROWATT_API_TOKEN}
User-Agent: SolarPowerDB/1.0
```

### Request Parameters

All endpoints require the `user_name` parameter:

```python
params = {
    "user_name": GROWATT_USERNAME,
    "plant_id": 123456,
    # ... other endpoint-specific params
}
```

**Headers Implementation**:
```python
headers = {
    "Content-Type": "application/json",
    "token": api_token,
    "User-Agent": "SolarPowerDB/1.0"
}
response = requests.get(url, params=params, headers=headers)
```

### Error Responses

```json
{
  "error_code": 1,           // Non-zero = error
  "error_msg": "Invalid token",
  "data": null
}
```

**Error Code Meanings**:
- `0`: Success
- `1`: Parameter error
- `3`: Invalid token/authentication failed
- `4`: Device offline
- `5`: Data not found
- ... (other codes for various errors)

---

## Pagination

### For `/v1/plant/list`

```python
page = 1
while True:
    response = api.get_plant_list(page=page, perpage=20)
    
    if not response["data"]["plants"]:
        break
    
    # Process plants...
    
    if not response["data"].get("nextPage"):
        break
    
    page += 1
```

### For `/v1/device/inverter/data` (Historical)

```python
page = 1
while True:
    response = api.get_inverter_historical_data(
        device_sn="DSD2902007",
        start_date="2025-01-01",
        end_date="2025-01-31",
        page=page
    )
    
    if not response["data"]["datas"]:
        break
    
    # Process data points...
    
    # Check for next page (different from plant list!)
    if not response["data"].get("nextPage") and \
       response["data"].get("next_page_start_id") is None:
        break
    
    page += 1
```

---

## Rate Limiting

⚠️ **Growatt API Rate Limits:**

- Typical: 100-600 requests per minute (varies by account)
- Burst limit: Usually 10-20 requests per second
- Daily limit: May apply

**Recommendations:**

1. **Inverter Telemetry**: Fetch every 5 minutes
   - 1 request/inverter × 288 times/day = ~288 requests/device
   - For 10 devices: ~2,880 requests/day ✓

2. **Plant Summary**: Fetch hourly
   - 1 request/plant × 24 times/day = ~24 requests/day ✓

3. **Backfill**: Run off-peak hours (weekends, nights)
   - Can consume many requests quickly
   - Use pagination with delays

---

## Error Handling

### API Response Errors

```python
{
  "error_msg": "Device offline",  # Non-empty = error
  "data": null,
  "error_code": 4001            # Optional error code
}
```

### HTTP Status Codes

| Code | Meaning | Action |
|------|---------|--------|
| 200 | Success | Process response |
| 401 | Invalid API key | Check credentials |
| 403 | Forbidden (rate limit) | Wait & retry |
| 404 | Not found | Skip/skip device |
| 500 | Server error | Retry with backoff |
| 529 | Throttled | Wait 60s+ before retry |

---

## Data Quality Notes

### Known Issues & Workarounds

1. **Timestamp Precision**
   - Issue: API sometimes returns local time instead of UTC
   - Workaround: Store with timezone context, normalize in queries

2. **Phase Data Missing**
   - Issue: Single-phase inverters may not return sub-phase data
   - Workaround: Use single-phase value for all phases if needed

3. **Offline Devices**
   - Issue: No recent data point
   - Workaround: Check `status` field, null values are expected

4. **Energy Wraparound**
   - Issue: Counter resets at year/month change
   - Workaround: Detect jumps, use time-series diffs for analytics

5. **Stale Data**
   - Issue: Datalogger offline, returns old data
   - Workaround: Check createTime vs current time

---

## Performance Optimization

### Batch Operations

```python
# Instead of:
for device in devices:
    api.get_inverter_last_data(device)  # N requests

# Consider:
# Fetch all in parallel with connection pooling
import concurrent.futures
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
    futures = [executor.submit(api.get_inverter_last_data, d) for d in devices]
    results = [f.result() for f in concurrent.futures.as_completed(futures)]
```

### Caching Strategy

- Cache inverter specs for 24 hours (rarely change)
- Cache plant list for 1 hour
- Fresh telemetry data every 5 minutes (no caching)

---

## Migration Path

### Initial Setup

1. Sync plants from `/v1/plant/list`
2. Sync devices from `/v1/device/list`
3. Get inverter specs from `/v1/device/inverter/inv_data_info`
4. Fetch live telemetry from `/v1/device/inverter/last_new_data`

### Optional Backfill

1. For each inverter, call `/v1/device/inverter/data`
2. Use date range based on `data_retention_days`
3. Store with pagination handling

---

## References

- **Growatt API Docs**: https://openapi.growatt.com
- **API Authentication**: See client implementation in `src/clients.py`
- **Field Units**: All API values are in SI units (W, V, A, Hz, °C)
