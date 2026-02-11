# Solar Power Database - Setup Instructions

## Overview

This guide provides step-by-step instructions to set up the Solar Power Database backend with Growatt API integration, PostgreSQL (TimescaleDB), and Prisma ORM.

## Architecture

```
┌─────────────────┐
│  Growatt API    │
│ (openapi...)    │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Python Backend │
│  - API Client   │
│  - Ingestion    │
│  - Scheduler    │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  PostgreSQL +   │
│  TimescaleDB    │
│  (Hypertables)  │
└─────────────────┘
```

## Prerequisites

- **Python**: 3.10+ (installed and in PATH)
- **PostgreSQL**: 13+ with TimescaleDB extension
- **Node.js**: 16+ (for Prisma CLI)
- **Git**: For version control
- **Growatt Account**: API credentials from Growatt Developer Portal

## Step 1: Setup PostgreSQL & TimescaleDB

### 1.1 Install PostgreSQL

**Windows:**
```bash
# Using Chocolatey (recommended)
choco install postgresql -y

# Or download installer from https://www.postgresql.org/download/windows/
```

**Linux (Ubuntu/Debian):**
```bash
sudo apt-get update
sudo apt-get install postgresql postgresql-contrib -y
```

**macOS:**
```bash
brew install postgresql
```

### 1.2 Verify PostgreSQL Installation

```bash
psql --version
# Expected: psql (PostgreSQL) 13.x or higher
```

### 1.3 Create Solar Database

```bash
# Connect to PostgreSQL
psql -U postgres

# Create database
CREATE DATABASE solar_db;
CREATE USER solar_user WITH PASSWORD 'secure_password_here';
ALTER ROLE solar_user SET client_encoding TO 'utf8';
ALTER ROLE solar_user SET default_transaction_isolation TO 'read committed';
ALTER ROLE solar_user SET default_transaction_deferrable TO on;
ALTER ROLE solar_user SET timezone TO 'UTC';
GRANT ALL PRIVILEGES ON DATABASE solar_db TO solar_user;

# Exit
\q
```

### 1.4 Install TimescaleDB Extension

```bash
# Windows: Download from https://www.timescaledb.com/
# Linux: sudo apt-get install timescaledb-postgresql-13 (adjust version)
# macOS: brew install timescaledb

# Connect to solar_db
psql -U solar_user -d solar_db

# Enable extension
CREATE EXTENSION IF NOT EXISTS timescaledb;

# Verify
SELECT * FROM pg_extension WHERE extname = 'timescaledb';

# Exit
\q
```

## Step 2: Setup Python Environment

### 2.1 Configure Python Virtual Environment

```bash
# Navigate to project directory
cd c:\Users\ishwa\Documents\Solar_Power_DB

# Create virtual environment
python -m venv venv

# Activate virtual environment
# Windows:
venv\Scripts\activate
# Linux/macOS:
source venv/bin/activate
```

### 2.2 Install Python Dependencies

```bash
# Upgrade pip
pip install --upgrade pip

# Install requirements
pip install -r requirements.txt
```

### 2.3 Verify Installation

```bash
python -c "import requests, pydantic, prisma, apscheduler; print('✓ All dependencies installed')"
```

## Step 3: Configure Environment Variables

### 3.1 Create .env File

```bash
# Copy template
cp .env.example .env

# Edit .env with your values
# Use your favorite editor (VS Code, Notepad++, vim, etc.)
```

### 3.2 Fill in Required Values

**Edit `./.env`:**

```dotenv
# Database
DATABASE_URL="postgresql://solar_user:secure_password_here@localhost:5432/solar_db"

# Growatt API (obtain from Growatt developer portal)
GROWATT_API_KEY="your_actual_api_key"
GROWATT_API_SECRET="your_actual_api_secret"

# Logging
LOG_LEVEL="INFO"
LOG_FILE="logs/backend.log"

# Scheduler
SCHEDULER_ENABLED="true"
INVERTER_DATA_INTERVAL_MINUTES="5"
PLANT_DATA_INTERVAL_HOURS="1"

# Other settings (optional, use defaults)
```

### 3.3 Verify Configuration

```bash
# Test database connection
psql postgresql://solar_user:secure_password_here@localhost:5432/solar_db -c "SELECT current_date;"
```

## Step 4: Setup Prisma

### 4.1 Generate Prisma Client

```bash
# Must be in project root (where package.json and schema.prisma are)
npx prisma generate

# Expected:
# ✓ Generated Prisma Client (v5.7.1)
```

### 4.2 Run Database Migrations

```bash
# Apply current migrations to database
npx prisma migrate deploy

# Expected:
# ✓ Migrations completed (or message about running migrations)

# Verify tables were created
npx prisma studio  # Opens web GUI at http://localhost:5555
```

## Step 5: Enable TimescaleDB Hypertables

This step converts time-series tables for optimized time-series queries.

### 5.1 Run TimescaleDB Setup Script

```bash
# Using psql directly
psql -U solar_user -d solar_db -f prisma/timescaledb-setup.sql

# Or paste contents into pgAdmin GUI
```

### 5.2 Verify Hypertables

```bash
psql -U solar_user -d solar_db

-- Check hypertables
SELECT * FROM timescaledb_information.hypertables;

-- Check compression policies
SELECT * FROM timescaledb_information.compression_settings;

-- Expected output:
--  hypertable_name     | owner
-- ────────────────────┼────────
--  inverter_telemetry | solar_user
--  plant_power_ts     | solar_user

\q
```

## Step 6: Connection Verification

### 6.1 Test Database Connection from Python

```bash
# Create test_connection.py
cat > test_connection.py << 'EOF'
import psycopg2
from config import Config

try:
    conn = psycopg2.connect(Config.DATABASE_URL)
    print("✓ Database connection successful!")
    
    cur = conn.cursor()
    cur.execute("SELECT version();")
    db_version = cur.fetchone()
    print(f"  PostgreSQL: {db_version[0].split(',')[0]}")
    
    cur.execute("SELECT * FROM pg_extension WHERE extname='timescaledb';")
    if cur.fetchone():
        print("  TimescaleDB: ✓ Enabled")
    else:
        print("  TimescaleDB: ✗ Not enabled")
    
    cur.close()
    conn.close()
    
except Exception as e:
    print(f"✗ Connection failed: {e}")
EOF

# Run test
python test_connection.py
```

## Step 7: Start Backend

### 7.1 Run Backend Service

```bash
# Ensure virtual environment is activated
# Windows: venv\Scripts\activate
# Linux/macOS: source venv/bin/activate

# Start backend
python src/main.py

# Expected output:
# ================================================================================
# Solar Power Database Backend - Initialization
# ================================================================================
# Step 1: Validating configuration...
# ✓ Configuration valid
# Step 2: Initializing Growatt API client...
# ✓ API client initialized
# ...
# ✓ Backend started successfully. Press Ctrl+C to stop.
```

### 7.2 Verify Scheduler Started

Look for output like:
```
Scheduled 5 background jobs:
  - Inverter Telemetry Ingestion [inverter_telemetry_ingestion]: every 5 minute(s)
  - Plant Summary Ingestion [plant_summary_ingestion]: every 1 hour(s)
  - Plant & Device Sync [plant_device_sync]: daily at 02:00 UTC
  - ...
```

## Step 8: Monitor Data Ingestion

### 8.1 View Logs

```bash
# Follow logs in real-time
tail -f logs/backend.log

# On Windows (PowerShell):
Get-Content logs/backend.log -Wait
```

### 8.2 Check Database Tables

```bash
# Open Prisma Studio
npx prisma studio

# Or use psql
psql -U solar_user -d solar_db

-- Check records
SELECT COUNT(*) FROM users;
SELECT COUNT(*) FROM plants;
SELECT COUNT(*) FROM devices;
SELECT COUNT(*) FROM inverter_telemetry LIMIT 10;

\q
```

### 8.3 View in pgAdmin Web GUI

```bash
# Open pgAdmin (if installed)
# http://localhost:5050

# Or connect to database:
# Host: localhost
# User: solar_user
# Password: (from .env)
# Database: solar_db
```

## Step 9: Performance Monitoring

### 9.1 Check Table Sizes

```bash
psql -U solar_user -d solar_db

-- Check hypertable sizes
SELECT
  schemaname,
  tablename,
  pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) as size
FROM pg_tables
WHERE tablename IN ('inverter_telemetry', 'plant_power_ts', 'users', 'plants')
ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;

-- Check compression status
SELECT * FROM timescaledb_information.compression_policy_stats;

\q
```

### 9.2 Monitor Continuous Aggregates

```bash
psql -U solar_user -d solar_db

-- Check materialized views
SELECT * FROM timescaledb_information.continuous_aggregates;

-- Check refresh stats
SELECT * FROM timescaledb_information.continuous_aggregate_stats;

\q
```

## Troubleshooting

### Issue: "FATAL: database 'solar_db' does not exist"

**Solution:**
```bash
# Create the database
psql -U postgres -c "CREATE DATABASE solar_db;"
psql -U postgres -d solar_db -c "CREATE EXTENSION timescaledb;"
```

### Issue: "Connection refused" to PostgreSQL

**Solution:**
```bash
# Check if PostgreSQL is running
# Windows: Services → PostgreSQL Database Server
# Linux: sudo systemctl status postgresql
# macOS: brew services list

# Start PostgreSQL if not running
# Windows: pg_ctl -D "C:\Program Files\PostgreSQL\data" start
# Linux: sudo systemctl start postgresql
# macOS: brew services start postgresql
```

### Issue: "ERROR: extension 'timescaledb' does not exist"

**Solution:**
```bash
# Install TimescaleDB extension package
# Windows: Download MSI from https://www.timescaledb.com/
# Linux: sudo apt-get install timescaledb-postgresql-VERSION
# macOS: brew install timescaledb

# Then run:
psql -U postgres -d solar_db -c "CREATE EXTENSION timescaledb;"
```

### Issue: "Prisma client not generated"

**Solution:**
```bash
# Generate Prisma client
npx prisma generate

# If still failing, verify Prisma installation
npm install @prisma/client@5.7.1 prisma@5.7.1
```

### Issue: No data appearing in database

**Check:**
1. Backend running? `python src/main.py`
2. Scheduler enabled? Check LOG_LEVEL in .env
3. Growatt API credentials valid? Check logs for auth errors
4. Database connection working? Run test_connection.py

## Advanced Configuration

### Adjust Scheduler Frequency

Edit `.env`:
```dotenv
# More frequent (careful with API rate limits!)
INVERTER_DATA_INTERVAL_MINUTES="2"

# Less frequent
INVERTER_DATA_INTERVAL_MINUTES="10"

# Restart backend for changes to take effect
```

### Enable Telemetry Backfill

Edit `.env`:
```dotenv
ENABLE_TELEMETRY_BACKFILL="true"
BACKFILL_DAYS="30"  # Backfill last 30 days
```

**Warning**: Backfill can take significant time depending on number of devices and days.

### Adjust Data Retention

Edit `prisma/timescaledb-setup.sql` and modify:
```sql
-- Change retention from 2 years to 1 year
SELECT add_retention_policy(
  'inverter_telemetry',
  INTERVAL '1 year',
  if_not_exists => TRUE
);
```

Then rerun the setup script.

## Production Deployment

For production, consider:

1. **Container**: Docker + Docker Compose
2. **Process Manager**: systemd, supervisor, or PM2
3. **Monitoring**: Prometheus + Grafana
4. **Logging**: ELK Stack (Elasticsearch, Logstash, Kibana)
5. **Database**: Managed PostgreSQL (- AWS RDS, Azure Database, etc.)
6. **Security**:
   - Use environment secrets (not .env files)
   - Restrict database network access
   - Regular backups
   - API rate limiting

## File Structure

```
Solar_Power_DB/
├── .env                          # Environment variables (NEVER commit)
├── .env.example                  # Example configuration
├── .gitignore                    # Git ignore rules
├── package.json                  # Node/Prisma dependencies
├── requirements.txt              # Python dependencies
├── README.md                     # Project overview
├── SETUP.md                      # This file
├── ARCHITECTURE.md               # Architecture documentation
├── API_MAPPING.md                # Growatt API mapping details
│
├── prisma/
│   ├── schema.prisma             # Database schema (Prisma)
│   ├── timescaledb-setup.sql     # TimescaleDB configuration
│   └── migrations/               # Database migrations
│       └── 20260209113228_init/
│           └── migration.sql
│
├── src/
│   ├── main.py                   # Entry point
│   ├── config.py                 # Configuration
│   ├── logger.py                 # Logging setup
│   ├── models.py                 # Pydantic data models
│   ├── clients.py                # Growatt API client
│   ├── ingestion.py              # Data ingestion service
│   ├── scheduler.py              # Background scheduler
│   └── __init__.py               # Package initialization
│
├── tests/
│   ├── test_api_client.py        # API client tests
│   ├── test_ingestion.py         # Ingestion tests
│   └── test_models.py            # Model tests
│
├── logs/
│   └── backend.log               # Application logs
│
└── docs/
    ├── API_ENDPOINTS.md         # Growatt API endpoints
    ├── ERROR_CODES.md           # Error handling guide
    └── MONITORING.md            # Monitoring & alerts
```

## Next Steps

1. **Initial Data Sync**: Run `python src/main.py --sync-plants` to fetch plants
2. **Monitor Logs**: `tail -f logs/backend.log`
3. **View Data**: Open `npx prisma studio`
4. **Setup Alerts**: Configure logging/monitoring for production
5. **Schedule Backups**: Set up PostgreSQL backups

## Support & Documentation

- **Growatt API**: https://openapi.growatt.com
- **Prisma Docs**: https://www.prisma.io/docs
- **TimescaleDB**: https://docs.timescaledb.com
- **PostgreSQL**: https://www.postgresql.org/docs

## License

[Your License Here]
