# Quick Start Guide - Run Solar Power DB Backend

## Prerequisites ✅

```bash
# Check versions
python --version        # 3.10+
node --version         # 16+
npm --version          # 8+
```

## One-Time Setup (First Time Only)

### 1. Install Dependencies

```bash
# Install Prisma and Node dependencies
npm install

# Install Python dependencies
pip install -r requirements.txt
```

### 2. Generate Prisma Client

```bash
npm run prisma:generate
```

### 3. Apply Database Migrations

```bash
npm run prisma:deploy
```

### 4. Setup TimescaleDB (Optional but Recommended)

```bash
npm run setup:timescaledb
```

Or manually:
```bash
psql -U solar_user -d solar_db -f prisma/timescaledb-setup.sql
```

---

## Running the Backend 🚀

### Option 1: Run Backend Only

```bash
npm start
```

Or:
```bash
npm run backend
```

**Expected Output:**
```
================================================================================
Solar Power Database Backend - Initialization
================================================================================
Step 1: Validating configuration...
✓ Configuration valid
Step 2: Initializing Growatt API client...
✓ API client initialized
✓ Backend started successfully. Press Ctrl+C to stop.
```

### Option 2: View Database (Prisma Studio)

**In a separate terminal**, while backend is running:

```bash
npm run studio
```

Or:
```bash
npm run db:view
```

**Expected Output:**
```
Prisma Studio is running on http://localhost:5555
```

Open browser → http://localhost:5555

**You can now**:
- ✅ See all tables (users, plants, devices, inverter_telemetry, etc.)
- ✅ View records in real-time as they're added
- ✅ Search, filter, and edit data
- ✅ See relationship diagrams

---

## Complete Workflow 📋

### Terminal 1: Start Backend

```bash
npm start
```

Monitor logs to see data being fetched and stored.

### Terminal 2: View Database

```bash
npm run studio
```

Open http://localhost:5555 in your browser to watch data appear in real-time.

---

## Available npm Scripts

| Command | What It Does |
|---------|----------|
| `npm start` | Start the Python backend (fetch Growatt API data) |
| `npm run dev` | Same as start (development mode) |
| `npm run backend` | Explicitly run backend |
| `npm run studio` | Open Prisma Studio (database viewer) |
| `npm run db:view` | Same as studio |
| `npm run prisma:generate` | Generate Prisma client |
| `npm run prisma:migrate` | Create new database migration |
| `npm run prisma:deploy` | Apply pending migrations to database |
| `npm run prisma:reset` | ⚠️ Reset database (deletes all data!) |
| `npm run setup` | One-time setup (install + generate + migrate) |
| `npm run setup:timescaledb` | Setup TimescaleDB hypertables |
| `npm run help` | Show all available scripts |

---

## Database Tables (What Gets Created)

| Table | Purpose | Records | Access in Studio |
|-------|---------|---------|------------------|
| `users` | User accounts | Manual insert | ✓ |
| `plants` | Solar plants | Synced from API | ✓ |
| `devices` | Inverters/Dataloggers | Synced from API | ✓ |
| `inverter_specs` | Inverter firmware info | Synced from API | ✓ |
| `plant_summary` | Energy summaries | Auto-generated hourly | ✓ |
| `inverter_telemetry` | **Real-time data** (5 min) | Auto-populated | ✓ |
| `plant_power_ts` | Plant power time-series | Auto-populated | ✓ |
| `ftp_raw_files` | Audit trail | Manual/API uploads | ✓ |

---

## Real-Time Data Flow 🔄

```
┌─ Terminal 1 ─────────────────────────┐
│ npm start                             │
│ Python Backend Running                │
│ ✓ Fetches from Growatt API every 5min│
│ ✓ Stores in inverter_telemetry table │
│ ✓ Updates plant_summary hourly       │
└───────────────────────────────────────┘
                  ↓↓↓
        Database gets updated
                  ↓↓↓
┌─ Terminal 2 ─────────────────────────┐
│ npm run studio                        │
│ Prisma Studio Browser UI              │
│ http://localhost:5555                 │
│ ✓ See tables update in real-time      │
│ ✓ Search records                      │
│ ✓ View relationships                  │
└───────────────────────────────────────┘
```

---

## Troubleshooting

### "Command not found: npm"

```bash
# Install Node.js from https://nodejs.org/
# Or use package manager:
# Windows: choco install nodejs
# Linux: sudo apt-get install nodejs npm
# macOS: brew install node
```

### "Command not found: python"

```bash
# Install Python 3.10+ from https://www.python.org/
python --version  # should be 3.10+
```

### "Connection refused" to database

```bash
# Check PostgreSQL is running
# Windows: Services → PostgreSQL Database Server
# Linux: sudo systemctl status postgresql
# macOS: brew services list | grep postgres

# If not running, start it:
# Windows: Services → PostgreSQL Database Server → Start
# Linux: sudo systemctl start postgresql
# macOS: brew services start postgresql
```

### No data appearing in database?

1. Check backend logs (Terminal 1)
2. Verify Growatt credentials in `.env`
3. Check database connection: `psql -U solar_user -d solar_db -c '\dt'`
4. Logs: `tail -f logs/backend.log`

### "Prisma Studio timeout"

```bash
# Close any other instances
# Restart with specific port:
PORT=5556 npm run studio
```

---

## Configuration (.env)

View or edit your configuration:

```bash
cat .env
```

**Key settings**:
```dotenv
GROWATT_USERNAME="Infisol-Energy"
GROWATT_API_TOKEN="72b686777wrxr23hs523ro2tn5yws629"
DATABASE_URL="postgresql://postgres:postgres@localhost:5432/solar_db"
SCHEDULER_ENABLED="true"
INVERTER_DATA_INTERVAL_MINUTES="5"
LOG_LEVEL="INFO"
```

---

## Logs & Monitoring

### View Backend Logs

```bash
# Real-time logs
tail -f logs/backend.log

# Windows PowerShell:
Get-Content logs/backend.log -Wait
```

### View Database Stats

In Prisma Studio or via SQL:

```bash
psql -U solar_user -d solar_db

-- Count records
SELECT COUNT(*) FROM inverter_telemetry;
SELECT COUNT(*) FROM plants;
SELECT COUNT(*) FROM devices;
```

---

## Stop Everything

```bash
# Terminal 1 (backend):
Ctrl + C

# Terminal 2 (studio):
Ctrl + C
```

---

## Next Steps

1. ✅ Run `npm start` to fetch data
2. ✅ Open `npm run studio` to view it
3. ✅ Check logs: `tail -f logs/backend.log`
4. ✅ Verify data in database
5. ✅ Build dashboards/APIs on top

---

## Summary of Commands

```bash
# Setup (one time)
npm install
npm run setup

# Run backend (get data from Growatt)
npm start

# View database (in another terminal)
npm run studio

# View logs
tail -f logs/backend.log
```

**That's it!** 🎉

Your solar power data is now being fetched and stored every 5 minutes!
