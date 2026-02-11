"""
Growatt OpenAPI Client
Handles token-based authentication, requests, pagination, and retry logic
"""

import time
from typing import Optional, Dict, Any, List
import requests
from datetime import datetime, timedelta
from logger import get_logger
from config import Config

logger = get_logger(__name__)


class GrowattAPIClient:
    """Client for Growatt OpenAPI (Token-based authentication)"""
    
    def __init__(self, username: str, api_token: str, base_url: str = None):
        """
        Initialize Growatt API client
        
        Args:
            username: Growatt username
            api_token: Growatt API token
            base_url: Base URL for API (default: from config)
        """
        self.username = username
        self.api_token = api_token
        self.base_url = base_url or Config.GROWATT_BASE_URL
        self.session = requests.Session()
        self.session.timeout = Config.REQUEST_TIMEOUT_SECONDS
        
        logger.info(f"Initialized Growatt API client: {self.base_url}")
    
    def _build_headers(self) -> Dict[str, str]:
        """
        Build request headers with token authentication
        
        Returns:
            Headers dictionary
        """
        return {
            "Content-Type": "application/json",
            "token": self.api_token,
            "User-Agent": "SolarPowerDB/1.0"
        }
    
    def _make_request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Make API request with retry logic
        
        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint (without base URL)
            params: Query parameters for GET
            data: Request body for POST
            
        Returns:
            Response JSON
            
        Raises:
            requests.RequestException: On persistent failures
        """
        url = f"{self.base_url}{endpoint}"
        headers = self._build_headers()
        
        # Add username to params (required by Growatt API)
        request_params = params or {}
        if "user_name" not in request_params:
            request_params["user_name"] = self.username
        
        for attempt in range(Config.MAX_RETRIES):
            try:
                logger.debug(f"[Attempt {attempt + 1}] {method} {endpoint}")
                
                if method.upper() == "GET":
                    response = self.session.get(
                        url,
                        params=request_params,
                        headers=headers,
                        timeout=Config.REQUEST_TIMEOUT_SECONDS
                    )
                elif method.upper() == "POST":
                    response = self.session.post(
                        url,
                        json=data or request_params,
                        headers=headers,
                        timeout=Config.REQUEST_TIMEOUT_SECONDS
                    )
                else:
                    raise ValueError(f"Unsupported HTTP method: {method}")
                
                response.raise_for_status()
                result = response.json()
                
                # Check Growatt API error response
                if isinstance(result, dict):
                    error_code = result.get("error_code")
                    if error_code != 0:
                        error_msg = result.get("error_msg", f"Error code: {error_code}")
                        logger.warning(f"API error response: {error_msg}")
                        if attempt < Config.MAX_RETRIES - 1:
                            time.sleep(Config.RETRY_DELAY_SECONDS)
                            continue
                
                logger.debug(f"Request successful: {endpoint}")
                return result
                
            except requests.exceptions.Timeout:
                logger.warning(f"Timeout on attempt {attempt + 1}: {endpoint}")
                if attempt < Config.MAX_RETRIES - 1:
                    time.sleep(Config.RETRY_DELAY_SECONDS)
                    
            except requests.exceptions.ConnectionError:
                logger.warning(f"Connection error on attempt {attempt + 1}: {endpoint}")
                if attempt < Config.MAX_RETRIES - 1:
                    time.sleep(Config.RETRY_DELAY_SECONDS)
                    
            except requests.exceptions.HTTPError as e:
                logger.error(f"HTTP error {e.response.status_code}: {endpoint}")
                if attempt < Config.MAX_RETRIES - 1:
                    time.sleep(Config.RETRY_DELAY_SECONDS)
                    
            except Exception as e:
                logger.error(f"Unexpected error: {str(e)}")
                if attempt < Config.MAX_RETRIES - 1:
                    time.sleep(Config.RETRY_DELAY_SECONDS)
        
        raise requests.RequestException(f"Failed after {Config.MAX_RETRIES} retries: {endpoint}")
    
    def get_plant_list(self, page: int = 1, per_page: int = None) -> Dict[str, Any]:
        """
        Get list of plants
        
        Args:
            page: Page number (1-indexed)
            per_page: Items per page
            
        Returns:
            API response with plant list
        """
        per_page = per_page or Config.DEFAULT_PAGE_SIZE
        params = {
            "page": page,
            "perpage": min(per_page, Config.MAX_PAGE_SIZE)
        }
        return self._make_request("GET", "/v1/plant/list", params=params)
    
    def get_plant_details(self, plant_id: str) -> Dict[str, Any]:
        """
        Get plant details
        
        Args:
            plant_id: Plant ID from Growatt
            
        Returns:
            API response with plant details
        """
        params = {"plant_id": plant_id}
        return self._make_request("GET", "/v1/plant/details", params=params)
    
    def get_plant_data(self, plant_id: str, date: str = None) -> Dict[str, Any]:
        """
        Get plant energy data for specific date
        
        Args:
            plant_id: Plant ID
            date: Date in format YYYY-MM-DD (default: today)
            
        Returns:
            API response with plant data
        """
        if not date:
            date = datetime.now().strftime("%Y-%m-%d")
        
        params = {"plant_id": plant_id, "date": date}
        return self._make_request("GET", "/v1/plant/data", params=params)
    
    def get_plant_energy(self, plant_id: str) -> Dict[str, Any]:
        """
        Get plant energy summary
        
        Args:
            plant_id: Plant ID
            
        Returns:
            API response with energy summary
        """
        params = {"plant_id": plant_id}
        return self._make_request("GET", "/v1/plant/energy", params=params)
    
    def get_plant_power(self, plant_id: str) -> Dict[str, Any]:
        """
        Get real-time plant power
        
        Args:
            plant_id: Plant ID
            
        Returns:
            API response with real-time power
        """
        params = {"plant_id": plant_id}
        return self._make_request("GET", "/v1/plant/power", params=params)
    
    def get_device_list(self, plant_id: str, page: int = 1, per_page: int = None) -> Dict[str, Any]:
        """
        Get list of devices in a plant
        
        Args:
            plant_id: Plant ID
            page: Page number
            per_page: Items per page
            
        Returns:
            API response with device list
        """
        per_page = per_page or Config.DEFAULT_PAGE_SIZE
        params = {
            "plant_id": plant_id,
            "page": page,
            "perpage": min(per_page, Config.MAX_PAGE_SIZE)
        }
        return self._make_request("GET", "/v1/device/list", params=params)
    
    def get_inverter_data_info(self, device_sn: str) -> Dict[str, Any]:
        """
        Get inverter specifications/info
        
        Args:
            device_sn: Device serial number
            
        Returns:
            API response with inverter specs
        """
        params = {"sn": device_sn}
        return self._make_request("GET", "/v1/device/inverter/inv_data_info", params=params)
    
    def get_inverter_last_data(self, device_sn: str) -> Dict[str, Any]:
        """
        Get latest inverter telemetry data (real-time)
        
        Args:
            device_sn: Device serial number
            
        Returns:
            API response with latest inverter data
        """
        params = {"sn": device_sn}
        return self._make_request("GET", "/v1/device/inverter/last_new_data", params=params)
    
    def get_inverter_historical_data(
        self,
        device_sn: str,
        start_date: str,
        end_date: str,
        page: int = 1,
        per_page: int = None
    ) -> Dict[str, Any]:
        """
        Get historical inverter data (for backfill)
        
        Args:
            device_sn: Device serial number
            start_date: Start date (YYYY-MM-DD format)
            end_date: End date (YYYY-MM-DD format)
            page: Page number for pagination
            per_page: Items per page
            
        Returns:
            API response with historical data
            
        Note:
            - API returns up to 20 records per page by default
            - Respects Growatt API rate limits
        """
        per_page = per_page or Config.DEFAULT_PAGE_SIZE
        params = {
            "device_sn": device_sn,
            "start_date": start_date,
            "end_date": end_date,
            "page": page,
            "perpage": min(per_page, Config.MAX_PAGE_SIZE)
        }
        return self._make_request("GET", "/v1/device/inverter/data", params=params)
