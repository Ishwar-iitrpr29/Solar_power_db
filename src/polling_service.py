
import time
import logging
import psycopg2
import psycopg2.extras
from datetime import datetime
from typing import Dict, Any, List, Optional

# Import existing configuration and client
# Assuming this script is run as "python src/polling_service.py", python path might need adjustment
# depending on where it's run from. If run from root as "python src/polling_service.py", 
# imports should be `from src.config` if __init__.py exists, or we might need to adjust sys.path.
# For simplicity, we'll try relative imports or assume running as module.
# BUT, easiest way for standalone script in src/ is to append parent dir to sys.path.

import sys
import os

# Add project root to sys.path to allow imports from src
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(current_dir)
if project_root not in sys.path:
    sys.path.append(project_root)

from src.config import Config
from src.clients import GrowattAPIClient

# Configure Logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(Config.LOG_FILE) if Config.LOG_FILE else logging.NullHandler()
    ]
)
logger = logging.getLogger("PollingService")

class PollingService:
    def __init__(self):
        self.api = GrowattAPIClient()
        self.db_url = Config.DATABASE_URL
        
    def get_db_connection(self):
        """Establish a new database connection."""
        try:
            conn = psycopg2.connect(self.db_url)
            return conn
        except Exception as e:
            logger.error(f"Failed to connect to database: {e}")
            raise

    def parse_api_time(self, time_str: Optional[str]) -> Optional[datetime]:
        """Parse time string from API, handling potential formats."""
        if not time_str:
            return None
        try:
            return datetime.strptime(time_str, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            try:
                return datetime.strptime(time_str, "%Y-%m-%d")
            except ValueError:
                logger.warning(f"Could not parse time: {time_str}")
                return None

    def upsert_plant(self, conn, plant_data: Dict[str, Any]):
        """Upsert plant data."""
        try:
            plant_id = int(plant_data["plant_id"])
            user_id = int(plant_data.get("user_id", Config.USER_ID))
            name = plant_data.get("name")
            country = plant_data.get("country")
            city = plant_data.get("city")
            address = plant_data.get("address")
            latitude = float(plant_data.get("latitude")) if plant_data.get("latitude") else None
            longitude = float(plant_data.get("longitude")) if plant_data.get("longitude") else None
            peak_power = float(plant_data.get("peak_power")) if plant_data.get("peak_power") else None
            status = int(plant_data.get("status", 1)) # Default 1 if missing?
            create_date = self.parse_api_time(plant_data.get("create_date"))

            # We need to fetch details for timezone if not in list, but let's stick to list for mass update efficiency first.
            # If details are needed, we can do it.

            with conn.cursor() as cur:
                query = """
                    INSERT INTO plants (
                        plant_id, user_id, name, country, city, address, 
                        latitude, longitude, peak_power_kw, status, created_date, last_update_time
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW()
                    )
                    ON CONFLICT (plant_id) DO UPDATE SET
                        name = EXCLUDED.name,
                        country = EXCLUDED.country,
                        city = EXCLUDED.city,
                        peak_power_kw = EXCLUDED.peak_power_kw,
                        status = EXCLUDED.status,
                        last_update_time = NOW();
                """
                cur.execute(query, (
                    plant_id, user_id, name, country, city, address,
                    latitude, longitude, peak_power, status, create_date
                ))
            logger.info(f"Upserted Plant: {plant_id} ({name})")
        except Exception as e:
            logger.error(f"Error upserting plant {plant_data.get('plant_id')}: {e}")
            raise

    def upsert_device(self, conn, device_data: Dict[str, Any], plant_id: int):
        """Upsert device data."""
        try:
            device_sn = device_data.get("device_sn")
            if not device_sn:
                return

            datalogger_sn = device_data.get("datalogger_sn")
            manufacturer = device_data.get("manufacturer")
            model = device_data.get("model")
            status = int(device_data.get("status", 0))
            
            # Note: device_id is autoincrement in DB schema, so we don't insert it manually.
            # We rely on device_sn as unique key for upsert.

            with conn.cursor() as cur:
                query = """
                    INSERT INTO devices (
                        device_sn, plant_id, datalogger_sn, manufacturer, model, status, last_update_time
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s, NOW()
                    )
                    ON CONFLICT (device_sn) DO UPDATE SET
                        plant_id = EXCLUDED.plant_id,
                        datalogger_sn = EXCLUDED.datalogger_sn,
                        status = EXCLUDED.status,
                        last_update_time = NOW();
                """
                cur.execute(query, (
                    device_sn, plant_id, datalogger_sn, manufacturer, model, status
                ))
            logger.info(f"Upserted Device: {device_sn} for Plant: {plant_id}")
        except Exception as e:
            logger.error(f"Error upserting device {device_data.get('device_sn')}: {e}")
            raise

    def ingest_static_data(self):
        """Fetch and update plants and devices."""
        logger.info("--- Starting Static Data Ingestion ---")
        conn = self.get_db_connection()
        try:
            # 1. Fetch Plants
            resp = self.api.get_plant_list()
            plants = resp.get("data", {}).get("plants", [])
            logger.info(f"Found {len(plants)} plants.")

            for p in plants:
                try:
                    # Transaction per plant hierarchy to ensure consistency
                    self.upsert_plant(conn, p)
                    
                    plant_id = int(p["plant_id"])
                    
                    # 2. Fetch Devices for Plant
                    dev_resp = self.api.get_device_list(plant_id)
                    devices = dev_resp.get("data", {}).get("devices", [])
                    
                    for d in devices:
                        self.upsert_device(conn, d, plant_id)
                    
                    conn.commit() # Commit after each plant is fully processed
                except Exception as e:
                    conn.rollback()
                    logger.error(f"Failed to process plant {p.get('plant_id')}: {e}")

        except Exception as e:
            logger.error(f"Static data ingestion fatal error: {e}")
        finally:
            conn.close()
        logger.info("--- Static Data Ingestion Complete ---")

    def insert_telemetry(self, conn, device_sn: str, plant_id: int, data: Dict[str, Any]):
        """Insert telemetry data."""
        try:
            time_str = data.get("time")
            if not time_str:
                return # No time, invalid data

            dt = self.parse_api_time(time_str)
            if not dt:
                return

            # Helper for safe float conversion
            def safefloat(val):
                if val is None or val == "": return 0.0
                try: return float(val)
                except: return 0.0

            # Helper for safe int conversion
            def safeint(val):
                if val is None or val == "": return 0
                try: return int(val)
                except: return 0

            params = (
                dt,
                device_sn,
                plant_id,
                safefloat(data.get("pac")),
                safefloat(data.get("eacToday") or data.get("powerToday")),
                safefloat(data.get("eacTotal") or data.get("powerTotal")),
                safefloat(data.get("vacr")),
                safefloat(data.get("vacs")),
                safefloat(data.get("vact")),
                safefloat(data.get("iacr")),
                safefloat(data.get("iacs")),
                safefloat(data.get("iact")),
                safefloat(data.get("fac")),
                safefloat(data.get("temperature")),
                safefloat(data.get("ipmTemperature")),
                safefloat(data.get("pf")),
                safeint(data.get("status"))
            )

            with conn.cursor() as cur:
                # TimescaleDB hypertable insert
                # Using ON CONFLICT DO NOTHING to simply skip duplicates
                query = """
                    INSERT INTO inverter_telemetry (
                        time, device_sn, plant_id, 
                        power_w, energy_today_kwh, energy_total_kwh,
                        vacr, vacs, vact,
                        iacr, iacs, iact,
                        frequency_hz, temperature_c, ipm_temperature_c,
                        power_factor, status
                    ) VALUES (
                        %s, %s, %s, 
                        %s, %s, %s, 
                        %s, %s, %s, 
                        %s, %s, %s, 
                        %s, %s, %s, 
                        %s, %s
                    )
                    ON CONFLICT (time, device_sn) DO NOTHING;
                """
                cur.execute(query, params)
                # We can check cur.rowcount to see if it was inserted or skipped
                if cur.rowcount > 0:
                    logger.debug(f"Inserted telemetry for {device_sn} at {dt}")
                else:
                    logger.debug(f"Skipped duplicate telemetry for {device_sn} at {dt}")

        except Exception as e:
            logger.error(f"Error inserting telemetry for {device_sn}: {e}")
            raise

    def run_telemetry_loop(self):
        """Main loop to fetch and store telemetry."""
        logger.info("--- Starting Telemetry Loop ---")
        
        while True:
            cycle_start = time.time()
            conn = self.get_db_connection()
            
            try:
                # 1. Get all devices
                # Ensure we only get devices that have a plant_id (which schema enforced, but good to be safe)
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute("SELECT device_sn, plant_id FROM devices WHERE status = 1 OR status = 0") # Active or wait
                    devices = cur.fetchall()
                
                logger.info(f"Fetching telemetry for {len(devices)} devices...")

                for dev in devices:
                    device_sn = dev['device_sn']
                    plant_id = dev['plant_id']
                    
                    try:
                        # Fetch Data
                        resp = self.api.get_inverter_last_data(device_sn)
                        data = resp.get("data")
                        
                        if data and isinstance(data, dict):
                            self.insert_telemetry(conn, device_sn, plant_id, data)
                            conn.commit() # Commit per device to save progress
                            
                    except Exception as e:
                        conn.rollback()
                        logger.error(f"Failed failure for device {device_sn}: {e}")

            except Exception as e:
                logger.error(f"Telemetry loop cycle error: {e}")
                
            finally:
                conn.close()

            # Sleep
            elapsed = time.time() - cycle_start
            sleep_time = max(0, Config.TELEMETRY_INTERVAL_SECONDS - elapsed)
            logger.info(f"Telemetry cycle finished in {elapsed:.2f}s. Sleeping for {sleep_time:.1f}s...")
            time.sleep(sleep_time)

    def run(self):
        """Main entry point."""
        logger.info("Starting Polling Service (Synchronous/Psycopg2)...")
        
        # 1. Initial Static Data Load
        self.ingest_static_data()
        
        # 2. Continuous Telemetry
        self.run_telemetry_loop()

if __name__ == "__main__":
    service = PollingService()
    try:
        service.run()
    except KeyboardInterrupt:
        logger.info("Stopping service...")
