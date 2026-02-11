# Complete Workflow - Running the Solar Power DB System

## 🎯 Your Goal

**Fetch Growatt solar inverter data every 5 minutes → Store in PostgreSQL → View in real-time**

---

## 📊 System Architecture

```
┌──────────────────────────┐
│ Growatt OpenAPI          │
│ (Cloud: growatt.com)     │
└────────────┬─────────────┘
             │ HTTPS (every 5 min)
             │ Fetches: Power, Voltage, Temperature, Energy
             │
             ▼
┌──────────────────────────────────────────────────┐
│ npm start                                        │
│ Python Backend (src/main.py)                    │
│ ✓ Validates credentials                        │
│ ✓ Connects to APIs                             │
│ ✓ Scheduler runs background jobs               │
│ ✓ Fetches data every 5 minutes                 │
│ ✓ Stores in database                           │
└────────────┬─────────────────────────────────────┘
             │ SQL
             │
             ▼
┌──────────────────────────────────────────────────┐
│ PostgreSQL + TimescaleDB                         │
│ Database: solar_db                              │
│                                                 │
│ Tables (Real-time updating):                   │
│  └─ inverter_telemetry  (every 5 min) ⭐       │
│  └─ plant_power_ts      (every 5 min) ⭐       │
│  └─ plant_summary       (every 1 hour)        │
│  └─ devices, plants, users (synced daily)     │
└────────────┬─────────────────────────────────────┘
             │ Reads
             │
             ▼
┌──────────────────────────────────────────────────┐
│ npm run studio                                   │
│ Prisma Studio (Web Browser)                    │
│ http://localhost:5555                          │
│                                                 │
│ ✓ View all tables                             │
│ ✓ See data update in real-time               │
│ ✓ Relationships, filtering, search            │
└──────────────────────────────────────────────────┘
```

---

## 🚀 Step-by-Step Execution

### **STEP 1: ONE-TIME SETUP** (⏱️ ~5 minutes)

```bash
cd c:\Users\ishwa\Documents\Solar_Power_DB

# Install all dependencies
npm install
pip install -r requirements.txt

# Generate Prisma client
npm run prisma:generate

# Apply database migrations
npm run prisma:deploy

# Setup TimescaleDB (for time-series optimization)
npm run setup:timescaledb

echo "✓ Setup complete!"
```

---

### **STEP 2: START BACKEND** (Terminal 1)

```bash
npm start
```

**Keep this running.** You should see:

```
================================================================================
Solar Power Database Backend - Initialization
================================================================================
Step 1: Validating configuration...
✓ Configuration valid
Step 2: Initializing Growatt API client...
✓ API client initialized
Step 3: Initializing database client...
✓ Database client initialized
Step 4: Initializing ingestion service...
✓ Ingestion service initialized
Step 5: Initializing scheduler...
✓ Scheduler initialized
================================================================================
✓ All components initialized successfully
================================================================================

Scheduled 5 background jobs:
  - Inverter Telemetry Ingestion [inverter_telemetry_ingestion]: every 5 minute(s)
  - Plant Summary Ingestion [plant_summary_ingestion]: every 1 hour(s)
  - Plant & Device Sync [plant_device_sync]: daily at 02:00 UTC
  - Inverter Specs Sync [inverter_specs_sync]: daily at 03:00 UTC

✓ Backend started successfully. Press Ctrl+C to stop.
```

**Data will start appearing in the database automatically!**

---

### **STEP 3: VIEW DATABASE** (Terminal 2)

```bash
npm run studio
```

**Your browser will open:**

```
✓ Prisma Studio is running on http://localhost:5555
```

**If it doesn't open automatically:**

1. Open browser → http://localhost:5555
2. You'll see all 8 tables
3. Click on `inverter_telemetry` table
4. **Watch data appear every 5 minutes** ⌚

---

### **STEP 4: CHECK LOGS** (Terminal 3 - Optional)

```bash
tail -f logs/backend.log
```

**See real-time activity:**

```
[2026-02-09 14:35:00] INFO - Starting latest inverter telemetry ingestion
[2026-02-09 14:35:00] DEBUG - [Attempt 1] GET /v1/device/inverter/last_new_data
[2026-02-09 14:35:05] INFO - Latest telemetry ingestion completed: records_fetched=10, records_stored=10, errors=0
[2026-02-09 14:40:00] INFO - Starting latest inverter telemetry ingestion
```

---

## 📋 What Each npm Command Does

| Command | Purpose | Where to use |
|---------|---------|--------------|
| `npm start` | **Fetches data from Growatt API** | Terminal 1 (keep running) |
| `npm run studio` | **View database in browser** | Terminal 2 (keep running) |
| `npm run prisma:migrate` | Create database migration | One-time setup |
| `npm run prisma:deploy` | Apply migrations to database | One-time setup |
| `npm run setup:timescaledb` | Setup time-series optimization | One-time setup |

---

## 🔄 Data Flow Timeline

```
Time    Terminal 1 (Backend)           Terminal 2 (Studio)
────────────────────────────────────────────────────────────
00:00   Starts, validates config
00:05   ✓ Fetches from API          →  [Auto-refresh] NEW RECORDS!
00:10   ✓ Fetches from API          →  [Auto-refresh] NEW RECORDS!
00:15   ✓ Fetches from API          →  [Auto-refresh] NEW RECORDS!
01:00   ✓ Fetches + Updates summary →  [Auto-refresh] SUMMARY UPDATED
...
(continues until you Ctrl+C)
```

---

## 📊 Database Tables

### **Automatically Populated:**

| Table | Interval | Records from |
|-------|----------|--------------|
| `inverter_telemetry` ⭐ | Every 5 min | Growatt API → inverter power/voltage/temp |
| `plant_power_ts` | Every 5 min | Growatt API → plant total power |
| `plant_summary` | Every 1 hour | Growatt API → plant energy summary |
| `devices` | Daily 2 AM | Growatt API → inverter/datalogger list |
| `inverter_specs` | Daily 3 AM | Growatt API → firmware versions |

### **Manual Required:**

| Table | How to populate |
|-------|-----------------|
| `users` | Insert via Prisma Studio or SQL |
| `plants` | Synced from API (if user_id matched) |

---

## 🎯 Real Example: Viewing Your Data

### **In Prisma Studio (http://localhost:5555):**

1. **Click table: `inverter_telemetry`**
   - Shows power readings: 5284.6 W, 5301.2 W, 5298.8 W, ...
   - Each with timestamp, voltage (vacr/vacs/vact), temperature
   - **Updates every 5 minutes** ⏱️

2. **Click table: `plants`**
   - Your solar plant(s) from Growatt account
   - Location, capacity, timezone

3. **Click table: `devices`**
   - All inverters in each plant
   - Status (online/offline), model, firmware

4. **Click table: `plant_summary`**
   - Daily energy generation
   - Peak power, total energy today, this month, this year

---

## 🛑 Stopping Everything

### **Terminal 1 (Backend):**

```bash
Ctrl + C

# Output:
# Keyboard interrupt received
# Stopping backend...
# Backend stopped
```

### **Terminal 2 (Studio):**

```bash
Ctrl + C

# Output will close Prisma Studio
```

---

## ✅ Verification Checklist

After running everything, verify:

- [ ] Backend running (Terminal 1 shows "Background jobs" message)
- [ ] Prisma Studio open (http://localhost:5555)
- [ ] Can see `inverter_telemetry` table
- [ ] New records appear every 5 minutes
- [ ] Logs show "records_stored" increasing
- [ ] No error messages in logs

---

## 📈 Example Data You'll See

### **inverter_telemetry table:**

```
time                      | device_sn    | power_w | vacr | vacs | vact | temperature_c
────────────────────────────────────────────────────────────────────────────────────────
2026-02-09 14:35:00+00:00 | DSD2902007   | 5284.6  | 254  | 255  | 254  | 44.9
2026-02-09 14:40:00+00:00 | DSD2902007   | 5301.2  | 253  | 252  | 251  | 45.1
2026-02-09 14:45:00+00:00 | DSD2902007   | 5298.8  | 254  | 254  | 253  | 44.8
```

### **plant_summary table:**

```
summary_date | today_energy_kwh | monthly_energy_kwh | yearly_energy_kwh | peak_power_kw
──────────────────────────────────────────────────────────────────────────────────────
2026-02-09   | 34502.32         | 523450.1           | 6234501.5         | 6.2
```

---

## 🐛 Troubleshooting

### No data appearing?

```bash
# 1. Check backend is running (Terminal 1 should show "Background jobs")
# 2. Check logs:
tail -f logs/backend.log

# 3. Check database connection:
psql -U postgres -d solar_db -c "SELECT COUNT(*) FROM inverter_telemetry;"

# 4. Check Growatt API token is valid:
# Open .env and verify GROWATT_API_TOKEN
```

### Backend won't start?

```bash
# 1. Check Python installed:
python --version  # should be 3.10+

# 2. Check dependencies:
pip install -r requirements.txt

# 3. Check PostgreSQL running:
psql -U postgres -c "\l"

# 4. Check Prisma generated:
npm run prisma:generate
```

### Database connection failed?

```bash
# 1. Check DATABASE_URL in .env
cat .env | grep DATABASE_URL

# 2. Test connection:
psql -U postgres -d solar_db -c "SELECT version();"

# 3. If failed, start PostgreSQL:
# Windows: Services → PostgreSQL Database Server → Start
# Linux: sudo systemctl start postgresql
```

---

## ⚡ Quick Reference Commands

```bash
# View data
npm run studio

# Start backend
npm start

# Stop everything
# Terminal: Ctrl + C

# View logs
tail -f logs/backend.log

# Check database
psql -U postgres -d solar_db
SELECT COUNT(*) FROM inverter_telemetry;

# Reset everything (DANGER!)
npm run prisma:reset

# Migrate database
npm run prisma:deploy
```

---

## 📚 Documentation

- **QUICK_START.md** - Simple step-by-step (this file)
- **SETUP.md** - Detailed installation walkthrough
- **ARCHITECTURE.md** - System design & performance
- **API_MAPPING.md** - Growatt API endpoints
- **IMPLEMENTATION_NOTES.md** - Technical details

---

## 🎯 Summary

**3 simple terminal commands get you everything:**

```bash
# Terminal 1: Fetch data from Growatt
npm start

# Terminal 2: View in browser
npm run studio

# Terminal 3 (optional): Monitor logs
tail -f logs/backend.log
```

**That's it!** Data starts being collected every 5 minutes and you can see it live in Prisma Studio. 🎉
