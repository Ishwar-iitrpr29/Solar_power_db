import time
import requests
from typing import Optional, Dict, Any, List
from datetime import datetime
from config import Config
from logger import get_logger

logger = get_logger(__name__)

class GrowattAPIClient:
    """Client for Growatt OpenAPI (Token-based authentication)"""
    
    def __init__(self):
        self.username = Config.GROWATT_USERNAME
        self.api_token = Config.GROWATT_API_TOKEN
        self.base_url = Config.GROWATT_BASE_URL
        self.session = requests.Session()
        
        # Configure session
        adapter = requests.adapters.HTTPAdapter(max_retries=3)
        self.session.mount('https://', adapter)
        self.session.mount('http://', adapter)
        
        logger.info(f"Initialized Growatt API client for user: {self.username}")
    
    def _build_headers(self) -> Dict[str, str]:
        return {
            "Content-Type": "application/json",
            "token": self.api_token,
            "User-Agent": "SolarPowerDB/2.0"
        }
    
    def _make_request(self, method: str, endpoint: str, params: Optional[Dict[str, Any]] = None, data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        headers = self._build_headers()
        
        # Ensure user_name is in params for GET requests
        request_params = params or {}
        if "user_name" not in request_params:
            request_params["user_name"] = self.username
            
        try:
            response = self.session.request(
                method=method,
                url=url,
                params=request_params,
                json=data,
                headers=headers,
                timeout=30
            )
            
            response.raise_for_status()
            result = response.json()
            
            # Application-level error check
            if isinstance(result, dict) and result.get("error_code") != 0:
                logger.warning(f"API Error {result.get('error_code')}: {result.get('error_msg')} | Endpoint: {endpoint}")
                # We return the result anyway so caller can handle or log specific codes
            
            return result
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Request failed: {method} {url} - {str(e)}")
            raise

    # -------------------------------------------------------------------------
    # API Methods
    # -------------------------------------------------------------------------

    def get_plant_list(self, page: int = 1) -> Dict[str, Any]:
        """Fetch list of plants"""
        return self._make_request("GET", "/v1/plant/list", params={"page": page, "perpage": 100})

    def get_plant_details(self, plant_id: int) -> Dict[str, Any]:
        """Fetch specific plant details"""
        return self._make_request("GET", "/v1/plant/details", params={"plant_id": plant_id})

    def get_device_list(self, plant_id: int, page: int = 1) -> Dict[str, Any]:
        """Fetch devices for a plant"""
        return self._make_request("GET", "/v1/device/list", params={"plant_id": plant_id, "page": page, "perpage": 100})

    def get_inverter_data_info(self, device_sn: str) -> Dict[str, Any]:
        """Fetch inverter static specs"""
        return self._make_request("GET", "/v1/device/inverter/inv_data_info", params={"device_sn": device_sn})

    def get_inverter_last_data(self, device_sn: str) -> Dict[str, Any]:
        """Fetch real-time inverter telemetry"""
        # API parameter mapping from docs/JSON
        return self._make_request("GET", "/v1/device/inverter/last_new_data", params={"device_sn": device_sn})

    def get_plant_energy(self, plant_id: int) -> Dict[str, Any]:
        """Get plant energy summary"""
        return self._make_request("GET", "/v1/plant/energy", params={"plant_id": plant_id})
