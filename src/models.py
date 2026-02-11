"""
Data models and schemas for Solar Power Database
"""

from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional, List


# ============================================================================
# Growatt API Response Models
# ============================================================================

class GrowattInverterData(BaseModel):
    """Model for Growatt inverter telemetry data"""
    
    # Required fields
    serialNum: str = Field(..., description="Device serial number")
    createTime: int = Field(..., description="Unix timestamp in milliseconds")
    time: str = Field(..., description="Formatted time string")
    
    # Power and Energy (stored as Wh in API, convert to kWh)
    pac: Optional[float] = Field(None, description="AC Power (W)")
    eacToday: Optional[float] = Field(None, description="Energy today (Wh)")
    eacTotal: Optional[float] = Field(None, description="Total energy (Wh)")
    
    # Voltages (Phase values)
    vacr: Optional[float] = Field(None, description="AC voltage phase R")
    vacs: Optional[float] = Field(None, description="AC voltage phase S")
    vact: Optional[float] = Field(None, description="AC voltage phase T")
    vac: Optional[float] = Field(None, description="AC voltage (single phase fallback)")
    
    # Currents (Phase values)
    iacr: Optional[float] = Field(None, description="AC current phase R")
    iacs: Optional[float] = Field(None, description="AC current phase S")
    iact: Optional[float] = Field(None, description="AC current phase T")
    iac: Optional[float] = Field(None, description="AC current (single phase fallback)")
    
    # Frequency and Temperature
    fac: Optional[float] = Field(None, description="Frequency (Hz)")
    temperature: Optional[float] = Field(None, description="Temperature (°C)")
    temperature2: Optional[float] = Field(None, description="Temperature 2 (°C)")
    temperature3: Optional[float] = Field(None, description="Temperature 3 (°C)")
    temperature4: Optional[float] = Field(None, description="Temperature 4 (°C)")
    temperature5: Optional[float] = Field(None, description="Temperature 5 (°C)")
    
    # Status
    status: Optional[int] = Field(None, description="Device status")
    
    class Config:
        extra = "allow"  # Allow extra fields from API


class GrowattPlantData(BaseModel):
    """Model for Growatt plant data"""
    
    plant_id: str = Field(..., description="Plant ID from API")
    plant_name: Optional[str] = Field(None)
    country: Optional[str] = Field(None)
    city: Optional[str] = Field(None)
    address: Optional[str] = Field(None)
    latitude: Optional[float] = Field(None)
    longitude: Optional[float] = Field(None)
    peak_power: Optional[float] = Field(None)
    installer: Optional[str] = Field(None)
    
    class Config:
        extra = "allow"


class GrowattDeviceList(BaseModel):
    """Model for Growatt device list response"""
    
    id: Optional[str] = Field(None, alias="device_id")
    sn: Optional[str] = Field(None, description="Serial number")
    device_sn: Optional[str] = Field(None)
    pl_id: Optional[str] = Field(None, description="Plant ID")
    plant_id: Optional[str] = Field(None)
    dev_type: Optional[int] = Field(None, description="Device type")
    nominal_power: Optional[float] = Field(None)
    status: Optional[int] = Field(None)
    datalogs: Optional[List] = Field(None)
    
    class Config:
        extra = "allow"


# ============================================================================
# Database Models (mapped to Prisma schema)
# ============================================================================

class InverterTelemetryCreate(BaseModel):
    """Model for creating inverter telemetry records"""
    
    time: datetime
    device_sn: str
    plant_id: int
    power_w: Optional[float] = None
    energy_today_kwh: Optional[float] = None
    energy_total_kwh: Optional[float] = None
    vacr: Optional[float] = None
    vacs: Optional[float] = None
    vact: Optional[float] = None
    iacr: Optional[float] = None
    iacs: Optional[float] = None
    iact: Optional[float] = None
    frequency_hz: Optional[float] = None
    temperature_c: Optional[float] = None
    status: Optional[int] = None


class PlantSummaryUpdate(BaseModel):
    """Model for updating plant summary"""
    
    plant_id: int
    summary_date: str  # ISO format date
    today_energy_kwh: Optional[float] = None
    monthly_energy_kwh: Optional[float] = None
    yearly_energy_kwh: Optional[float] = None
    total_energy_kwh: Optional[float] = None
    peak_power_kw: Optional[float] = None


class PlantPowerTSCreate(BaseModel):
    """Model for creating plant power time series"""
    
    time: datetime
    plant_id: int
    power_w: Optional[float] = None


class DeviceCreate(BaseModel):
    """Model for creating device records"""
    
    plant_id: int
    device_sn: str
    datalogger_sn: Optional[str] = None
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    device_type: Optional[int] = None
    nominal_power_w: Optional[float] = None
    status: int = 1


class InverterSpecsCreate(BaseModel):
    """Model for creating inverter specs"""
    
    device_sn: str
    fw_version: Optional[str] = None
    communication_version: Optional[str] = None
    nominal_power_w: Optional[float] = None
    max_strings: Optional[int] = None


# ============================================================================
# API Response Wrappers
# ============================================================================

class APIResponse(BaseModel):
    """Generic API response wrapper"""
    
    error_msg: str = ""
    data: Optional[dict] = None
    
    def is_success(self) -> bool:
        return not self.error_msg or self.error_msg == ""


class PaginatedResponse(APIResponse):
    """Paginated API response"""
    
    data: Optional[dict] = Field(None)
    
    @property
    def has_next_page(self) -> bool:
        if not self.data:
            return False
        return self.data.get("nextPage") or self.data.get("next_page_start_id")
