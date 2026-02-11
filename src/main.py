"""
Main entry point for Solar Power Database Backend
Initializes all services and starts the scheduler
"""

import sys
import signal
import time
import asyncio
from typing import Optional
from logger import get_logger
from config import Config, get_config
from clients import GrowattAPIClient
from ingestion import DataIngestionService
from scheduler import create_scheduler

logger = get_logger(__name__)


class SolarPowerBackend:
    """Main backend application"""
    
    def __init__(self):
        """Initialize backend components"""
        self.config = get_config()
        self.api_client: Optional[GrowattAPIClient] = None
        self.ingestion_service: Optional[DataIngestionService] = None
        self.scheduler: Optional[SchedulerManager] = None
        self.running = False
    
    def initialize(self) -> bool:
        """
        Initialize all backend components
        
        Returns:
            True if successful, False otherwise
        """
        logger.info("=" * 80)
        logger.info("Solar Power Database Backend - Initialization")
        logger.info("=" * 80)
        
        try:
            # 1. Validate configuration
            logger.info("Step 1: Validating configuration...")
            if not self.config.validate():
                logger.error("Configuration validation failed")
                return False
            logger.info("[OK] Configuration valid")
            
            # 2. Initialize Growatt API client
            logger.info("Step 2: Initializing Growatt API client...")
            self.api_client = GrowattAPIClient(
                username=self.config.GROWATT_USERNAME,
                api_token=self.config.GROWATT_API_TOKEN,
                base_url=self.config.GROWATT_BASE_URL
            )
            logger.info("[OK] API client initialized")
            
            # 3. Initialize database client (Prisma)
            logger.info("Step 3: Initializing database client...")
            try:
                # Import Prisma client - will be generated after running prisma generate
                from prisma import Prisma
                self.db_client = Prisma()
                logger.info("[OK] Database client created (will connect on first use)")
            except ImportError:
                logger.error(
                    "Prisma client not found. Run: cd .. && prisma generate"
                )
                return False
            
            # 4. Initialize ingestion service
            logger.info("Step 4: Initializing ingestion service...")
            self.ingestion_service = DataIngestionService(
                self.api_client,
                self.db_client
            )
            logger.info("[OK] Ingestion service initialized")
            
            # 5. Initialize scheduler
            if self.config.SCHEDULER_ENABLED:
                logger.info("Step 5: Initializing scheduler...")
                self.scheduler = create_scheduler(self.ingestion_service, self.db_client)
                logger.info("[OK] Scheduler initialized")
            else:
                logger.info("Step 5: Scheduler disabled (set SCHEDULER_ENABLED=true to enable)")
            
            logger.info("=" * 80)
            logger.info("[OK] All components initialized successfully")
            logger.info("=" * 80)
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize backend: {str(e)}", exc_info=True)
            return False
    
    def start(self) -> bool:
        """
        Start the backend
        
        Returns:
            True if successful
        """
        logger.info("Starting Solar Power Backend...")
        
        try:
            # Connect database (Prisma is async, but we manage it in scheduler)
            if self.db_client:
                logger.info("Database client ready (connections managed by async handlers)")
                logger.info("[OK] Database ready for async operations")
            
            # Start scheduler
            if self.scheduler and self.config.SCHEDULER_ENABLED:
                logger.info("Starting scheduler...")
                if self.scheduler.start():
                    logger.info("[OK] Scheduler started")
                    self._list_scheduled_jobs()
                else:
                    logger.warning("Failed to start scheduler")
            
            self.running = True
            logger.info("=" * 80)
            logger.info("Backend started successfully. Press Ctrl+C to stop.")
            logger.info("=" * 80)
            return True
            
        except Exception as e:
            logger.error(f"Failed to start backend: {str(e)}", exc_info=True)
            return False
    
    def stop(self):
        """Stop the backend gracefully"""
        logger.info("Stopping backend...")
        
        try:
            if self.scheduler:
                self.scheduler.stop()
            
            self.running = False
            logger.info("Backend stopped")
            
        except Exception as e:
            logger.error(f"Error stopping backend: {str(e)}")
    
    def _list_scheduled_jobs(self):
        """List all scheduled jobs"""
        if not self.scheduler:
            return
        
        jobs = self.scheduler.get_job_list()
        logger.info(f"Scheduled {len(jobs)} background jobs:")
        for job in jobs:
            logger.info(f"  - {job.name} [{job.id}]: {job.trigger}")
    
    def run_one_time_tasks(self):
        """
        Run one-time setup tasks
        Useful for initial data sync
        """
        logger.info("=" * 80)
        logger.info("Running one-time tasks...")
        logger.info("=" * 80)
        
        async def async_tasks():
            # Example: Sync plants and devices for user ID 1
            # In production, would iterate all users
            try:
                logger.info("Task 1: Syncing plants and devices...")
                results = await self.ingestion_service.sync_plants_and_devices(user_id=1)
                logger.info(f"Results: {results}")
                
                logger.info("Task 2: Fetching latest inverter telemetry...")
                results = await self.ingestion_service.ingest_latest_inverter_telemetry()
                logger.info(f"Results: {results}")
                
            except Exception as e:
                logger.error(f"Error running one-time tasks: {str(e)}", exc_info=True)
        
        # Run async tasks
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(async_tasks())
        finally:
            loop.close()


def signal_handler(signum, frame):
    """Handle shutdown signals gracefully"""
    logger.info(f"Received signal {signum}, shutting down...")
    if app:
        app.stop()
    sys.exit(0)


# Global app instance
app: Optional[SolarPowerBackend] = None


def main():
    """Main entry point"""
    global app
    
    try:
        # Create and initialize app
        app = SolarPowerBackend()
        
        if not app.initialize():
            logger.error("Failed to initialize backend")
            sys.exit(1)
        
        if not app.start():
            logger.error("Failed to start backend")
            sys.exit(1)
        
        # Setup signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        
        # Keep running
        try:
            # Use time.sleep instead of signal.pause() for cross-platform compatibility
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("Keyboard interrupt received")
            app.stop()
        
    except Exception as e:
        logger.error(f"Fatal error: {str(e)}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
