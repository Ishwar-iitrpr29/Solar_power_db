"""
Data ingestion service for Solar Power Database
Handles fetching from Growatt API and storing in database
"""

from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any
import json
from logger import get_logger
from clients import GrowattAPIClient
from models import (
    InverterTelemetryCreate,
    PlantSummaryUpdate,
    PlantPowerTSCreate,
    DeviceCreate,
    InverterSpecsCreate,
    GrowattInverterData
)

logger = get_logger(__name__)


class DataIngestionService:
    """Service for ingesting Growatt API data into database"""
    
    def __init__(self, api_client: GrowattAPIClient, db_client):
        """
        Initialize ingestion service
        
        Args:
            api_client: Growatt API client
            db_client: Prisma database client
        """
        self.api = api_client
        self.db = db_client
        logger.info("Initialized Data Ingestion Service")
    
    # ========================================================================
    # PLANTS & DEVICES SYNC
    # ========================================================================
    
    async def _ensure_user_exists(self, user_id: int) -> bool:
        """
        Ensure user exists in database, create if not
        
        Args:
            user_id: User ID
            
        Returns:
            True if user exists or was created, False if error
        """
        try:
            existing_user = await self.db.user.find_unique(
                where={"user_id": user_id}
            )
            
            if existing_user:
                return True
            
            # Create default user if doesn't exist
            # Note: Don't specify user_id, it's auto-incremented
            await self.db.user.create(
                data={
                    "username": f"user_{user_id}",
                    "email": f"user_{user_id}@infisol.local",
                    "role": "user"
                }
            )
            logger.info(f"Created default user")
            return True
            
        except Exception as e:
            logger.error(f"Error ensuring user exists: {str(e)}")
            return False

    async def sync_plants_and_devices(self, user_id: int) -> Dict[str, Any]:
        """
        Sync all plants and devices for a user from Growatt API
        
        Args:
            user_id: User ID in database
            
        Returns:
            Dictionary with sync results
        """
        logger.info(f"Starting plant and device sync for user {user_id}")
        results = {
            "plants_created": 0,
            "plants_updated": 0,
            "devices_created": 0,
            "devices_updated": 0,
            "errors": []
        }
        
        try:
            # Ensure user exists in database
            if not await self._ensure_user_exists(user_id):
                error_msg = f"Failed to ensure user {user_id} exists"
                logger.error(error_msg)
                results["errors"].append(error_msg)
                return results
            # Fetch all plants from Growatt
            page = 1
            while True:
                response = self.api.get_plant_list(page=page)
                logger.info(f"Plant List API Response (Page {page}): {json.dumps(response, indent=2)}")
                
                if not response.get("data"):
                    break
                
                plants = response["data"].get("plants", [])
                if not plants:
                    break
                
                for plant_data in plants:
                    try:
                        plant_result = await self._sync_single_plant(user_id, plant_data)
                        results["plants_created"] += plant_result.get("created", 0)
                        results["plants_updated"] += plant_result.get("updated", 0)
                        
                        # Sync devices for this plant
                        device_result = await self._sync_plant_devices(plant_data["plant_id"])
                        results["devices_created"] += device_result.get("created", 0)
                        results["devices_updated"] += device_result.get("updated", 0)
                        
                    except Exception as e:
                        error_msg = f"Error syncing plant {plant_data.get('name')}: {str(e)}"
                        logger.error(error_msg)
                        results["errors"].append(error_msg)
                
                # Check if there's next page
                if not response["data"].get("nextPage"):
                    break
                
                page += 1
            
            logger.info(f"Plant and device sync completed: {results}")
            return results
            
        except Exception as e:
            error_msg = f"Critical error during plant/device sync: {str(e)}"
            logger.error(error_msg)
            results["errors"].append(error_msg)
            return results
    
    async def _sync_single_plant(self, user_id: int, plant_data: Dict[str, Any]) -> Dict[str, int]:
        """Sync a single plant"""
        results = {"created": 0, "updated": 0}
        
        try:
            plant_id_api = plant_data.get("plant_id")  # Fixed: use plant_id, not id
            
            # Check if plant exists
            existing = await self.db.plant.find_unique(
                where={
                    "plant_id": plant_id_api  # Note: Using API plant ID as unique identifier
                }
            )
            
            # Helper function to safely convert to float
            def get_float(value):
                if value is None:
                    return None
                try:
                    return float(value)
                except (ValueError, TypeError):
                    return None
            
            # Helper function to convert date string to ISO-8601 DateTime
            def get_datetime(date_str):
                if not date_str:
                    return None
                try:
                    # If it's just a date string (YYYY-MM-DD), add time
                    if isinstance(date_str, str) and len(date_str) == 10:
                        return f"{date_str}T00:00:00Z"
                    return date_str
                except (ValueError, TypeError):
                    return None
            
            plant_payload = {
                "user_id": user_id,
                "name": plant_data.get("name", "Unknown"),
                "country": plant_data.get("country"),
                "address": plant_data.get("address"),
                "city": plant_data.get("city"),
                "latitude": get_float(plant_data.get("latitude")),
                "longitude": get_float(plant_data.get("longitude")),
                "timezone": plant_data.get("timezone", "UTC"),
                "peak_power_kw": plant_data.get("peak_power"),
                "status": 1 if plant_data.get("status") != 0 else 0,
                "created_date": get_datetime(plant_data.get("create_date"))  # Convert to ISO-8601 DateTime
            }
            
            if existing:
                # Update existing plant
                await self.db.plant.update(
                    where={"plant_id": plant_id_api},
                    data=plant_payload
                )
                results["updated"] = 1
                logger.debug(f"Updated plant: {plant_data.get('name')}")
            else:
                # Create new plant
                await self.db.plant.create(data=plant_payload)
                results["created"] = 1
                logger.debug(f"Created plant: {plant_data.get('name')}")
                
        except Exception as e:
            logger.error(f"Error syncing plant: {str(e)}")
        
        return results
    
    async def _sync_plant_devices(self, plant_id: str) -> Dict[str, int]:
        """Sync devices for a plant"""
        results = {"created": 0, "updated": 0}
        
        try:
            # Get plant by API ID to get DB plant_id
            plant_db = await self.db.plant.find_unique(
                where={"plant_id": int(plant_id) if isinstance(plant_id, str) and plant_id.isdigit() else plant_id}
            )
            
            if not plant_db:
                logger.warning(f"Plant not found: {plant_id}")
                return results
            
            page = 1
            while True:
                response = self.api.get_device_list(plant_id, page=page)
                
                if not response.get("data"):
                    break
                
                devices = response["data"].get("devices", [])
                if not devices:
                    break
                
                for device_data in devices:
                    try:
                        device_sn = device_data.get("sn")
                        
                        existing = await self.db.device.find_unique(
                            where={"device_sn": device_sn}
                        )
                        
                        device_payload = {
                            "plant_id": plant_db.plant_id,
                            "device_sn": device_sn,
                            "datalogger_sn": device_data.get("datalogger_sn"),
                            "manufacturer": "Growatt",
                            "model": device_data.get("model"),
                            "device_type": device_data.get("dev_type", 1),
                            "nominal_power_w": device_data.get("nominal_power"),
                            "status": 1 if device_data.get("status") != 0 else 0,
                            "last_update_time": datetime.now()
                        }
                        
                        if existing:
                            await self.db.device.update(
                                where={"device_sn": device_sn},
                                data=device_payload
                            )
                            results["updated"] += 1
                        else:
                            await self.db.devices.create(data=device_payload)
                            results["created"] += 1
                        
                    except Exception as e:
                        logger.error(f"Error syncing device {device_data.get('sn')}: {str(e)}")
                
                if not response["data"].get("nextPage"):
                    break
                
                page += 1
                
        except Exception as e:
            logger.error(f"Error syncing plant devices: {str(e)}")
        
        return results
    
    # ========================================================================
    # INVERTER SPECIFICATIONS
    # ========================================================================
    
    async def sync_inverter_specs(self, device_sn: str) -> bool:
        """
        Sync inverter specifications from Growatt API
        
        Args:
            device_sn: Device serial number
            
        Returns:
            True if successful, False otherwise
        """
        try:
            response = self.api.get_inverter_data_info(device_sn)
            
            if not response.get("data"):
                logger.warning(f"No inverter specs data for {device_sn}")
                return False
            
            data = response["data"]
            
            # Check if exists
            existing = await self.db.inverterspecs.find_unique(
                where={"device_sn": device_sn}
            )
            
            specs_payload = {
                "device_sn": device_sn,
                "fw_version": data.get("firmware_version") or data.get("fw_version"),
                "communication_version": data.get("communication_version"),
                "nominal_power_w": data.get("nominal_power"),
                "max_strings": data.get("max_strings"),
                "created_at": datetime.now()
            }
            
            if existing:
                await self.db.inverterspecs.update(
                    where={"device_sn": device_sn},
                    data=specs_payload
                )
            else:
                await self.db.inverterspecs.create(data=specs_payload)
            
            logger.debug(f"Updated inverter specs for {device_sn}")
            return True
            
        except Exception as e:
            logger.error(f"Error syncing inverter specs for {device_sn}: {str(e)}")
            return False
    
    # ========================================================================
    # REAL-TIME TELEMETRY (5-minute ingestion)
    # ========================================================================
    
    async def ingest_latest_inverter_telemetry(self) -> Dict[str, Any]:
        """
        Fetch and ingest latest inverter telemetry data (real-time)
        Calls get_inverter_last_data for each inverter
        
        Returns:
            Dictionary with ingestion results
        """
        logger.info("Starting latest inverter telemetry ingestion")
        results = {
            "records_fetched": 0,
            "records_stored": 0,
            "errors": 0,
            "devices_processed": 0,
            "api_responses": []  # Store API responses for debugging
        }
        
        try:
            # Get all active devices
            devices = await self.db.device.find_many(
                where={"status": 1},
                include={"plant": True}
            )
            
            logger.info(f"Found {len(devices) if devices else 0} active devices in database")
            
            for device in devices:
                try:
                    response = self.api.get_inverter_last_data(device.device_sn)
                    
                    # Log the raw API response
                    logger.info(f"API Response for device {device.device_sn}: {json.dumps(response, indent=2)}")
                    
                    if response.get("data"):
                        data = response["data"]
                        
                        # Parse and store telemetry
                        telemetry = self._parse_inverter_data(
                            data,
                            device.device_sn,
                            device.plant_id
                        )
                        
                        if telemetry:
                            try:
                                await self.db.invertertelemetry.create(data=telemetry)
                                results["records_stored"] += 1
                            except Exception as e:
                                logger.warning(f"Duplicate or invalid telemetry for {device.device_sn}: {str(e)}")
                                results["errors"] += 1
                            
                            results["records_fetched"] += 1
                    
                    results["devices_processed"] += 1
                    
                except Exception as e:
                    logger.error(f"Error fetching telemetry for {device.device_sn}: {str(e)}")
                    results["errors"] += 1
                    
            logger.info(f"Latest telemetry ingestion completed: {results}")
            return results
            
        except Exception as e:
            error_msg = f"Critical error during telemetry ingestion: {str(e)}"
            logger.error(error_msg)
            return results
    
    # ========================================================================
    # HISTORICAL TELEMETRY (Backfill)
    # ========================================================================
    
    async def backfill_inverter_telemetry(self, device_sn: str, days: int = None) -> Dict[str, Any]:
        """
        Backfill historical inverter telemetry data
        
        Args:
            device_sn: Device serial number
            days: Number of days to backfill (default: from config)
            
        Returns:
            Dictionary with backfill results
        """
        logger.info(f"Starting telemetry backfill for {device_sn}, days={days or -1}")
        results = {
            "records_fetched": 0,
            "records_stored": 0,
            "errors": 0,
            "duplicates": 0
        }
        
        days = days or 7
        
        try:
            # Get device
            device = await self.db.device.find_unique(
                where={"device_sn": device_sn},
                include={"plant": True}
            )
            
            if not device:
                logger.warning(f"Device not found: {device_sn}")
                return results
            
            end_date = datetime.now()
            start_date = end_date - timedelta(days=days)
            
            page = 1
            while True:
                response = self.api.get_inverter_historical_data(
                    device_sn,
                    start_date.strftime("%Y-%m-%d"),
                    end_date.strftime("%Y-%m-%d"),
                    page=page
                )
                
                if not response.get("data"):
                    break
                
                data_list = response["data"].get("datas", [])
                if not data_list:
                    break
                
                for data in data_list:
                    try:
                        telemetry = self._parse_inverter_data(
                            data,
                            device_sn,
                            device.plant_id
                        )
                        
                        if telemetry:
                            try:
                                await self.db.invertertelemetry.create(data=telemetry)
                                results["records_stored"] += 1
                            except Exception as e:
                                # Likely a duplicate (same time + device_sn)
                                results["duplicates"] += 1
                            
                            results["records_fetched"] += 1
                    
                    except Exception as e:
                        logger.error(f"Error parsing historical data: {str(e)}")
                        results["errors"] += 1
                
                # Check pagination
                if not response["data"].get("nextPage") and response["data"].get("next_page_start_id") is None:
                    break
                
                page += 1
            
            logger.info(f"Telemetry backfill completed: {results}")
            return results
            
        except Exception as e:
            error_msg = f"Critical error during backfill: {str(e)}"
            logger.error(error_msg)
            results["errors"] += 1
            return results
    
    # ========================================================================
    # PLANT ENERGY SUMMARY
    # ========================================================================
    
    async def sync_plant_summary(self, plant_id: int, summary_date: str = None) -> bool:
        """
        Sync plant energy summary for a specific date
        
        Args:
            plant_id: Database plant ID
            summary_date: Date in YYYY-MM-DD format (default: today)
            
        Returns:
            True if successful
        """
        if not summary_date:
            summary_date = datetime.now().strftime("%Y-%m-%d")
        
        try:
            # Get plant's Growatt API ID
            plant = await self.db.plant.find_unique(
                where={"plant_id": plant_id}
            )
            
            if not plant:
                logger.warning(f"Plant not found: {plant_id}")
                return False
            
            # Fetch from API using plant ID (store original API plantId)
            response = self.api.get_plant_energy(str(plant_id))
            
            if not response.get("data"):
                logger.warning(f"No energy data for plant {plant_id}")
                return False
            
            data = response["data"]
            
            # Check if summary exists
            existing = await self.db.plantsummary.find_unique(
                where={
                    "plant_id_summary_date": {
                        "plant_id": plant_id,
                        "summary_date": summary_date
                    }
                }
            )
            
            summary_payload = {
                "plant_id": plant_id,
                "summary_date": summary_date,
                "today_energy_kwh": data.get("e_day") / 1000 if data.get("e_day") else None,
                "monthly_energy_kwh": data.get("e_month") / 1000 if data.get("e_month") else None,
                "yearly_energy_kwh": data.get("e_year") / 1000 if data.get("e_year") else None,
                "total_energy_kwh": data.get("e_total") / 1000 if data.get("e_total") else None,
                "peak_power_kw": data.get("p_max") / 1000 if data.get("p_max") else None,
                "last_update_time": datetime.now()
            }
            
            if existing:
                await self.db.plantsummary.update(
                    where={
                        "plant_id_summary_date": {
                            "plant_id": plant_id,
                            "summary_date": summary_date
                        }
                    },
                    data=summary_payload
                )
            else:
                await self.db.plantsummary.create(data=summary_payload)
            
            logger.debug(f"Updated plant summary for plant {plant_id} on {summary_date}")
            return True
            
        except Exception as e:
            logger.error(f"Error syncing plant summary: {str(e)}")
            return False
    
    # ========================================================================
    # HELPERS
    # ========================================================================
    
    def _parse_inverter_data(self, data: Dict[str, Any], device_sn: str, plant_id: int) -> Optional[Dict[str, Any]]:
        """
        Parse Growatt inverter data into database model
        
        Args:
            data: Raw data from Growatt API
            device_sn: Device serial number
            plant_id: Plant ID in database
            
        Returns:
            Dictionary suitable for InverterTelemetry creation, or None if invalid
        """
        try:
            # Parse timestamp
            if "time" in data:
                time_str = data["time"]
                # Assume format: "2026-02-02 13:02:34"
                time_obj = datetime.strptime(time_str, "%Y-%m-%d %H:%M:%S")
            elif "createTime" in data:
                # Unix timestamp in milliseconds
                time_obj = datetime.fromtimestamp(data["createTime"] / 1000)
            else:
                logger.warning("No timestamp in inverter data")
                return None
            
            # Get phase voltages with fallback to single-phase
            vacr = data.get("vacr") or data.get("vac")
            vacs = data.get("vacs") or data.get("vac")
            vact = data.get("vact") or data.get("vac")
            
            # Get phase currents with fallback
            iacr = data.get("iacr") or data.get("iac")
            iacs = data.get("iacs") or data.get("iac")
            iact = data.get("iact") or data.get("iac")
            
            # Energy is in Wh from API, convert to kWh
            energy_today = data.get("eacToday")
            energy_total = data.get("eacTotal")
            
            telemetry = {
                "time": time_obj,
                "device_sn": device_sn,
                "plant_id": plant_id,
                "power_w": data.get("pac"),
                "energy_today_kwh": energy_today / 1000 if energy_today else None,
                "energy_total_kwh": energy_total / 1000 if energy_total else None,
                "vacr": vacr,
                "vacs": vacs,
                "vact": vact,
                "iacr": iacr,
                "iacs": iacs,
                "iact": iact,
                "frequency_hz": data.get("fac"),
                "temperature_c": data.get("temperature"),
                "status": data.get("status")
            }
            
            return telemetry
            
        except Exception as e:
            logger.error(f"Error parsing inverter data: {str(e)}")
            return None
