"""
Configuration and environment loading for Solar Power Database Backend
"""

import os
from dotenv import load_dotenv
from typing import Optional

# Load environment variables from .env file
load_dotenv()


class Config:
    """Application configuration"""
    
    # Database
    DATABASE_URL: str = os.getenv("DATABASE_URL", 
                                  "postgresql://postgres:postgres@localhost:5432/solar_db")
    
    # Growatt API
    GROWATT_BASE_URL: str = os.getenv("GROWATT_BASE_URL", 
                                      "https://openapi.growatt.com")
    GROWATT_USERNAME: str = os.getenv("GROWATT_USERNAME", "")
    GROWATT_API_TOKEN: str = os.getenv("GROWATT_API_TOKEN", "")
    
    # Logging
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE: str = os.getenv("LOG_FILE", "logs/backend.log")
    
    # Scheduler
    SCHEDULER_ENABLED: bool = os.getenv("SCHEDULER_ENABLED", "true").lower() == "true"
    INVERTER_DATA_INTERVAL_MINUTES: int = int(os.getenv("INVERTER_DATA_INTERVAL_MINUTES", "5"))
    PLANT_DATA_INTERVAL_HOURS: int = int(os.getenv("PLANT_DATA_INTERVAL_HOURS", "1"))
    
    # Retry settings
    MAX_RETRIES: int = int(os.getenv("MAX_RETRIES", "3"))
    RETRY_DELAY_SECONDS: int = int(os.getenv("RETRY_DELAY_SECONDS", "5"))
    REQUEST_TIMEOUT_SECONDS: int = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "30"))
    
    # Pagination
    DEFAULT_PAGE_SIZE: int = int(os.getenv("DEFAULT_PAGE_SIZE", "20"))
    MAX_PAGE_SIZE: int = int(os.getenv("MAX_PAGE_SIZE", "100"))
    
    # Features
    ENABLE_TELEMETRY_BACKFILL: bool = os.getenv("ENABLE_TELEMETRY_BACKFILL", "false").lower() == "true"
    BACKFILL_DAYS: int = int(os.getenv("BACKFILL_DAYS", "7"))
    
    @classmethod
    def validate(cls) -> bool:
        """Validate required configuration"""
        if not cls.GROWATT_USERNAME:
            print("WARNING: GROWATT_USERNAME not set")
            return False
        if not cls.GROWATT_API_TOKEN:
            print("WARNING: GROWATT_API_TOKEN not set")
            return False
        return True


def get_config() -> Config:
    """Get configuration instance"""
    return Config()
