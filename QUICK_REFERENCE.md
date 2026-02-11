# Quick Reference Card

## 🚀 Startup

```bash
# Activate environment
venv\Scripts\activate

# Start backend
python src/main.py

# Expected: ✓ Backend started, scheduler running
```

## 📊 View Data

```bash
# Prisma Studio (visual data explorer)
npx prisma studio

# Or SQL
psql -U solar_user -d solar_db
SELECT * FROM inverter_telemetry LIMIT 10;
\q
```

## 🔍 Monitor

```bash
# Logs
tail -f logs/backend.log

# Check tables
psql -U solar_user -d solar_db
SELECT COUNT(*) FROM inverter_telemetry;
SELECT COUNT(*) FROM devices;
\q
```

## ⚙️ Troubleshoot

| Issue | Solution |
|-------|----------|
| Connection refused | `psql -U postgres -c '\l'` → Start PostgreSQL |
| No data | Check logs: `tail -f logs/backend.log` |
| Extension missing | `psql -U solar_user -d solar_db -c "CREATE EXTENSION timescaledb;"` |
| Migrations pending | `npx prisma migrate deploy` |

## 🔧 Common Commands

```bash
# Generate Prisma client
npx prisma generate

# Apply migrations
npx prisma migrate deploy

# Reset database (CAREFUL!)
npx prisma migrate reset --force

# Setup hypertables
psql -U solar_user -d solar_db -f prisma/timescaledb-setup.sql

# View database size
psql -U solar_user -d solar_db
SELECT
  tablename,
  pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;
\q
```

## 📝 Configuration

**File**: `.env`

**Key Variables**:
```
GROWATT_API_KEY=xxx
GROWATT_API_SECRET=xxx
DATABASE_URL=postgresql://solar_user:password@localhost:5432/solar_db
SCHEDULER_ENABLED=true
LOG_LEVEL=INFO
```

## 📚 Documentation Map

```
Quick start?          → README.md
Setup help?           → SETUP.md
Architecture?         → ARCHITECTURE.md
API details?          → API_MAPPING.md
What's new?           → IMPLEMENTATION_NOTES.md
```

## 🎯 What Gets Collected (Every 5 Minutes)

```
From Growatt API (/v1/device/inverter/last_new_data):
├─ Power (W)
├─ Energy today (kWh)
├─ Energy total (kWh)
├─ Voltage (V, 3-phase)
├─ Current (A, 3-phase)
├─ Frequency (Hz)
├─ Temperature (°C)
└─ Status

Stored in: inverter_telemetry (hypertable)
Retention: 2 years
Compression: After 30 days
```

## 📈 Typical Data Volume

For 10 inverters:
- Records/day: 2,880
- Records/month: ~86,400
- Storage (uncompressed/year): ~1 GB
- Storage (compressed/year): ~100 MB
- Query latency: <20ms

## 🔐 Security Checklist

- [ ] `.env` not committed to git
- [ ] API credentials only in `.env`
- [ ] Database password strong
- [ ] Logs reviewed regularly
- [ ] Backups configured
- [ ] Network access restricted

## 🆘 Emergency

```bash
# Stop backend
Ctrl+C (while running)

# Kill stuck process
pkill -f "python src/main.py"

# Reset database (CAREFUL - loses all data!)
npx prisma migrate reset --force

# View error details
python -c "from config import Config; Config.validate()"
```

## 📞 Get Help

1. Check relevant doc (see map above)
2. Check logs: `tail -f logs/backend.log`
3. Test database: `psql -c "SELECT COUNT(*) FROM pg_tables;"`
4. Verify config: `cat .env | grep -E '^[^#]'`

---

**Last Updated**: 2026-02-09
**Version**: 1.0.0
**Status**: Production Ready ⚡
