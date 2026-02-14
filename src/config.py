import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

class Config:
    # Growatt Credentials
    GROWATT_USERNAME = os.getenv("GROWATT_USERNAME")
    GROWATT_API_TOKEN = os.getenv("GROWATT_API_TOKEN")
    GROWATT_BASE_URL = os.getenv("GROWATT_BASE_URL", "https://openapi.growatt.com")

    # Database
    DATABASE_URL = os.getenv("DATABASE_URL")

    # App Settings
    USER_ID = 805630  # Hardcoded as per requirements
    TELEMETRY_INTERVAL_SECONDS = 300  # 5 minutes
    
    # Logging
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE = os.getenv("LOG_FILE", "logs/app.log")

    @classmethod
    def validate(cls):
        if not cls.GROWATT_USERNAME:
            raise ValueError("GROWATT_USERNAME is not set in .env")
        if not cls.GROWATT_API_TOKEN:
            raise ValueError("GROWATT_API_TOKEN is not set in .env")
        if not cls.DATABASE_URL:
            raise ValueError("DATABASE_URL is not set in .env")

# Validate config on import to fail fast
Config.validate()
