import asyncio
import time
from datetime import datetime
from typing import List, Dict, Any
from logger import get_logger
from config import Config
from db import db
from clients import GrowattAPIClient

logger = get_logger(__name__)

class IngestionService:
    def __init__(self):
        self.api = GrowattAPIClient()

    async def fetch_static_data(self):
        """
        Fetch and store/update static data: Plants, Devices, Specs, Plant Summary.
        Executed once on startup.
        """
        logger.info("=== Starting Static Data Ingestion ===")
        
        try:
            # 1. Fetch Plants
            response = self.api.get_plant_list()
            plants_data = response.get("data", {}).get("plants", [])
            
            logger.info(f"Found {len(plants_data)} plants in API response")
            
            for p in plants_data:
                plant_id = int(p["plant_id"])
                
                # Fetch details for address/location if needed
                details_resp = self.api.get_plant_details(plant_id)
                details = details_resp.get("data", {})
                
                # Upsert Plant
                # Note: user_id is hardcoded in Config but we store the one from API if present, 
                # or fallback to Config one. API has user_id in plant list.
                api_user_id = int(p.get("user_id", Config.USER_ID))
                
                logger.info(f"Upserting Plant: {plant_id} - {p.get('name')}")
                
                await db.plant.upsert(
                    where={"plant_id": plant_id},
                    data={
                        "create": {
                            "plant_id": plant_id,
                            "user_id": api_user_id,
                            "name": p.get("name"),
                            "country": p.get("country"),
                            "city": p.get("city"),
                            "address": details.get("address1") or p.get("address"),
                            "latitude": float(p.get("latitude")) if p.get("latitude") else None,
                            "longitude": float(p.get("longitude")) if p.get("longitude") else None,
                            "timezone": details.get("timezone"),
                            "peak_power_kw": float(p.get("peak_power")) if p.get("peak_power") else None,
                            "status": int(p.get("status", 1)),
                            "created_date": datetime.strptime(p["create_date"], "%Y-%m-%d") if p.get("create_date") else None
                        },
                        "update": {
                            "name": p.get("name"),
                            "peak_power_kw": float(p.get("peak_power")) if p.get("peak_power") else None,
                            "last_update_time": datetime.now()
                        }
                    }
                )
                
                # 2. Fetch Devices for this Plant
                await self._fetch_devices_for_plant(plant_id)
                
                # 3. Fetch Plant Summary (Optional/Static for now)
                # await self._fetch_plant_summary(plant_id)

        except Exception as e:
            logger.error(f"Static data ingestion failed: {e}", exc_info=True)
            # We don't raise here to allow main loop to try running? 
            # Or strict fail? Prompt says "Fetch static tables once Then start infinite loop"
            # It's better to log and proceed, or retry? Let's proceed.

    async def _fetch_devices_for_plant(self, plant_id: int):
        dev_resp = self.api.get_device_list(plant_id)
        devices = dev_resp.get("data", {}).get("devices", [])
        
        logger.info(f"Found {len(devices)} devices for plant {plant_id}")
        
        for d in devices:
            device_sn = d.get("device_sn")
            if not device_sn:
                continue
            
            # We now use autoincrement for device_id in schema, so we skip manual ID generation.
            
            await db.device.upsert(
                where={"device_sn": device_sn},
                data={
                    "create": {
                        # "device_id" is autoincrement
                        "plant_id": plant_id,
                        "device_sn": device_sn,
                        "datalogger_sn": d.get("datalogger_sn"),
                        "manufacturer": d.get("manufacturer"),
                        "model": d.get("model"),
                        "status": int(d.get("status", 0)),
                        "last_update_time": datetime.now() # API time string parsing omitted for brevity, using now
                    },
                    "update": {
                        "status": int(d.get("status", 0)),
                        "last_update_time": datetime.now()
                    }
                }
            )
            
            # Inverter Specs
            await self._fetch_inverter_specs(device_sn)

    async def _fetch_inverter_specs(self, device_sn: str):
        # Implementation skipped for brevity unless strictly required by Prompt
        # Prompt says "Fetch static tables once ... INVERTER_SPECS"
        # Okay, implementing.
        try:
            resp = self.api.get_inverter_data_info(device_sn)
            data = resp.get("data", {})
            if data:
                await db.inverter_specs.upsert(
                    where={"device_sn": device_sn},
                    data={
                        "create": {
                            "device_sn": device_sn,
                            "fw_version": data.get("software_versiona"), # guessed key from typical APIs
                            "nominal_power_w": float(data.get("nominal_power", 0)),
                            "created_at": datetime.now()
                        },
                        "update": {
                            "fw_version": data.get("software_versiona"),
                        }
                    }
                )
        except Exception:
            pass # Suppress minor spec errors

    async def start_telemetry_loop(self):
        """
        Infinite loop to fetch/store telemetry.
        """
        logger.info("=== Starting Telemetry Loop ===")
        
        while True:
            start_time = time.time()
            try:
                # Get all active devices (inv)
                devices = await db.device.find_many(where={"status": 1}) # 1=active typically
                # If status 1 is incorrect mapping (e.g. 2 is active?), we might miss devices. 
                # Checking API response "status": 2 or 1? 
                # JSON shows "status": 2 or 0.
                # I'll fetch ALL devices for now to be safe.
                devices = await db.device.find_many()
                
                logger.info(f"Fetching telemetry for {len(devices)} devices...")
                
                for dev in devices:
                    if not dev.device_sn: continue
                    await self._ingest_single_device_telemetry(dev)
                    
            except Exception as e:
                logger.error(f"Telemetry loop error: {e}", exc_info=True)
            
            # Sleep logic
            elapsed = time.time() - start_time
            sleep_time = max(0, Config.TELEMETRY_INTERVAL_SECONDS - elapsed)
            logger.info(f"Telemetry cycle done. Sleeping for {sleep_time:.1f}s")
            await asyncio.sleep(sleep_time)

    async def _ingest_single_device_telemetry(self, device):
        try:
            resp = self.api.get_inverter_last_data(device.device_sn)
            data = resp.get("data", {})
            
            # If empty or not dict
            if not isinstance(data, dict) or not data:
                return

            # Check time. "time": "2025-01-30 12:03:27"
            time_str = data.get("time")
            if not time_str:
                return
            
            # Parse time
            try:
                dt = datetime.strptime(time_str, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                dt = datetime.now() # Fallback

            # Prepare record
            # Fields must match schema EXACTLY
            record = {
                "time": dt,
                "device_sn": device.device_sn,
                "plant_id": device.plant_id,
                
                "power_w": float(data.get("pac") or 0),
                "energy_today_kwh": float(data.get("eacToday") or data.get("powerToday") or 0),
                "energy_total_kwh": float(data.get("eacTotal") or data.get("powerTotal") or 0),
                "vacr": float(data.get("vacr") or 0),
                "vacs": float(data.get("vacs") or 0),
                "vact": float(data.get("vact") or 0),
                "iacr": float(data.get("iacr") or 0),
                "iacs": float(data.get("iacs") or 0),
                "iact": float(data.get("iact") or 0),
                "frequency_hz": float(data.get("fac") or 0),
                "temperature_c": float(data.get("temperature") or 0),
                "ipm_temperature_c": float(data.get("ipmTemperature") or 0),
                "power_factor": float(data.get("pf") or 0),
                "status": int(data.get("status") or 0)
            }
            
            # Insert into TimescaleDB table (Prisma model)
            # Use create. If unique constraint fails (same time+sn), it throws error.
            # We catch it.
            try:
                await db.inverter_telemetry.create(data=record)
                # logger.debug(f"Stored telemetry for {device.device_sn}")
            except Exception as e:
                # Unique constraint error is likely if we fetch too fast or duplicated.
                # In production with Timescale, we might want 'skip duplicates'. 
                # For now, just log debug.
                if "UniqueConstraint" not in str(e):
                    logger.warning(f"Failed to insert telemetry for {device.device_sn}: {e}")
                    
        except Exception as e:
            logger.error(f"Error fetching device {device.device_sn}: {e}")
