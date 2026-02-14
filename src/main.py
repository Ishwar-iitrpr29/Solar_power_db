import asyncio
from db import connect_db, disconnect_db
from ingestion import IngestionService
from logger import get_logger
import time # Added import for time module
import platform # Added import for platform module

logger = get_logger(__name__)

async def main():
    logger.info("Starting Solar Power DB Backend...")
    
    # 1. Connect Database
    await connect_db()
    logger.info("Database connected.")
    
    service = IngestionService()
    
    # 2. Fetch Static Data (Plants, Devices, etc.)
    await service.fetch_static_data()
    logger.info("Static data synchronization complete.")
    
    # 3. Start Telemetry Loop
    await service.start_telemetry_loop()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Stopping backend...")
        # (Handling async disconnect on kill is tricky in simple script, relying on event loop close)
