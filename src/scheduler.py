"""
Scheduler and background worker for periodic data ingestion
Uses APScheduler for robust cron-like scheduling with async support
"""

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from datetime import datetime
import asyncio
from logger import get_logger
from clients import GrowattAPIClient
from ingestion import DataIngestionService
from config import Config

logger = get_logger(__name__)


def _run_async_job(coro, db_client):
    """Helper to run async coroutine from synchronous job context with database connection"""
    async def with_db_context():
        # Ensure database is connected
        await db_client.connect()
        try:
            return await coro
        finally:
            await db_client.disconnect()
    
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return loop.run_until_complete(with_db_context())
    finally:
        loop.close()


class SchedulerManager:
    """Manages background scheduling of data ingestion tasks"""
    
    def __init__(self, ingestion_service: DataIngestionService, db_client=None):
        """
        Initialize scheduler
        
        Args:
            ingestion_service: Data ingestion service instance
            db_client: Prisma database client
        """
        self.ingestion_service = ingestion_service
        self.db_client = db_client
        self.scheduler = BackgroundScheduler()
        
        # Configure scheduler with proper jobstore configuration
        self.scheduler.configure(
            jobstores={'default': {'type': 'memory', 'class': 'apscheduler.jobstores.memory:MemoryJobStore'}},
            executors={'default': {'type': 'threadpool', 'max_workers': 3}},
            job_defaults={'coalesce': True, 'max_instances': 1}
        )
        
        self.jobs = []
        logger.info("Initialized SchedulerManager")
    
    def start(self) -> bool:
        """
        Start the scheduler with all configured jobs
        
        Returns:
            True if scheduler started successfully
        """
        try:
            self._add_jobs()
            self.scheduler.start()
            logger.info("Scheduler started successfully")
            
            # Run critical jobs immediately on background thread (don't wait for first scheduled time)
            logger.info("Starting initial data ingestion in background...")
            from threading import Thread
            import time
            
            def run_initial_jobs():
                """Run initial jobs without blocking startup"""
                time.sleep(2)  # Give Prisma a moment to initialize
                
                try:
                    logger.info("Running initial inverter telemetry ingestion...")
                    self._job_inverter_telemetry()
                except Exception as e:
                    logger.warning(f"Initial telemetry job failed (will retry in 5 min): {str(e)}")
                
                try:
                    logger.info("Running initial plant/device sync...")
                    self._job_sync_plants_devices()
                except Exception as e:
                    logger.warning(f"Initial plant/device sync failed (will retry daily): {str(e)}")
            
            # Run jobs in background thread so startup isn't blocked
            init_thread = Thread(target=run_initial_jobs, daemon=True)
            init_thread.start()
            
            return True
        except Exception as e:
            logger.error(f"Failed to start scheduler: {str(e)}")
            return False
    
    def stop(self):
        """Stop the scheduler gracefully"""
        try:
            self.scheduler.shutdown(wait=True)
            logger.info("Scheduler stopped")
        except Exception as e:
            logger.error(f"Error stopping scheduler: {str(e)}")
    
    def _add_jobs(self):
        """Add scheduled jobs to the scheduler"""
        
        # 1. Real-time inverter telemetry (every 5 minutes)
        logger.info(f"Scheduling inverter telemetry every {Config.INVERTER_DATA_INTERVAL_MINUTES} minute(s)")
        job_id = self.scheduler.add_job(
            self._job_inverter_telemetry,
            IntervalTrigger(minutes=Config.INVERTER_DATA_INTERVAL_MINUTES),
            id="inverter_telemetry_ingestion",
            name="Inverter Telemetry Ingestion",
            replace_existing=True,
            misfire_grace_time=60  # Grace period before marking as misfired
        )
        self.jobs.append(job_id)
        logger.debug(f"Scheduled job: {job_id}")
        
        # 2. Plant summary (hourly)
        logger.info(f"Scheduling plant summary every {Config.PLANT_DATA_INTERVAL_HOURS} hour(s)")
        job_id = self.scheduler.add_job(
            self._job_plant_summary,
            IntervalTrigger(hours=Config.PLANT_DATA_INTERVAL_HOURS),
            id="plant_summary_ingestion",
            name="Plant Summary Ingestion",
            replace_existing=True,
            misfire_grace_time=300
        )
        self.jobs.append(job_id)
        logger.debug(f"Scheduled job: {job_id}")
        
        # 3. Sync plant/device inventory (daily at 2 AM)
        logger.info("Scheduling plant/device sync daily at 02:00 UTC")
        job_id = self.scheduler.add_job(
            self._job_sync_plants_devices,
            CronTrigger(hour=2, minute=0),
            id="plant_device_sync",
            name="Plant & Device Sync",
            replace_existing=True,
            misfire_grace_time=600
        )
        self.jobs.append(job_id)
        logger.debug(f"Scheduled job: {job_id}")
        
        # 4. Sync inverter specs (daily at 3 AM)
        logger.info("Scheduling inverter specs sync daily at 03:00 UTC")
        job_id = self.scheduler.add_job(
            self._job_sync_inverter_specs,
            CronTrigger(hour=3, minute=0),
            id="inverter_specs_sync",
            name="Inverter Specs Sync",
            replace_existing=True,
            misfire_grace_time=600
        )
        self.jobs.append(job_id)
        logger.debug(f"Scheduled job: {job_id}")
        
        # 5. Optional: Historical backfill (when enabled)
        if Config.ENABLE_TELEMETRY_BACKFILL:
            logger.info(f"Scheduling telemetry backfill (daily at 04:00 UTC, {Config.BACKFILL_DAYS} days)")
            job_id = self.scheduler.add_job(
                self._job_backfill_telemetry,
                CronTrigger(hour=4, minute=0),
                id="telemetry_backfill",
                name="Telemetry Backfill",
                replace_existing=True,
                misfire_grace_time=600
            )
            self.jobs.append(job_id)
            logger.debug(f"Scheduled job: {job_id}")
    
    # ========================================================================
    # JOB DEFINITIONS
    # ========================================================================
    
    def _job_inverter_telemetry(self):
        """Job: Ingest latest inverter telemetry"""
        job_start = datetime.now()
        logger.info("=== Starting inverter telemetry ingestion job ===")
        
        try:
            results = _run_async_job(self.ingestion_service.ingest_latest_inverter_telemetry(), self.db_client)
            
            duration = (datetime.now() - job_start).total_seconds()
            logger.info(
                f"Inverter telemetry job completed in {duration:.2f}s: "
                f"fetched={results.get('records_fetched', 0)}, "
                f"stored={results.get('records_stored', 0)}, "
                f"errors={results.get('errors', 0)}"
            )
            
        except Exception as e:
            logger.error(f"CRITICAL: Inverter telemetry job failed: {str(e)}", exc_info=True)
    
    def _job_plant_summary(self):
        """Job: Sync plant energy summaries"""
        job_start = datetime.now()
        logger.info("=== Starting plant summary ingestion job ===")
        
        try:
            # Get all plants and sync their summaries
            logger.info("Syncing plant energy summaries (today's data)")
            
            results_total = {"updated": 0, "errors": 0}
            
            # TODO: Get all plants from database and call sync_plant_summary for each
            # For now, this requires database context
            logger.info(
                f"Plant summary job completed in {(datetime.now() - job_start).total_seconds():.2f}s: "
                f"updated={results_total['updated']}, "
                f"errors={results_total['errors']}"
            )
            
        except Exception as e:
            logger.error(f"CRITICAL: Plant summary job failed: {str(e)}", exc_info=True)
    
    def _job_sync_plants_devices(self):
        """Job: Sync plants and devices inventory"""
        job_start = datetime.now()
        logger.info("=== Starting plant and device sync job ===")
        
        try:
            # For now, sync devices for user_id=1
            # In production, iterate all users
            results = _run_async_job(self.ingestion_service.sync_plants_and_devices(user_id=1), self.db_client)
            
            logger.info(
                f"Plant/device sync job completed in {(datetime.now() - job_start).total_seconds():.2f}s: "
                f"plants_created={results.get('plants_created', 0)}, "
                f"plants_updated={results.get('plants_updated', 0)}, "
                f"devices_created={results.get('devices_created', 0)}, "
                f"devices_updated={results.get('devices_updated', 0)}"
            )
            
        except Exception as e:
            logger.error(f"CRITICAL: Plant/device sync job failed: {str(e)}", exc_info=True)
    
    def _job_sync_inverter_specs(self):
        """Job: Sync inverter specifications"""
        job_start = datetime.now()
        logger.info("=== Starting inverter specs sync job ===")
        
        try:
            # TODO: Get all devices and sync their specs
            logger.info("Syncing inverter specifications for all devices")
            
            results = {"synced": 0, "errors": 0}
            
            duration = (datetime.now() - job_start).total_seconds()
            logger.info(
                f"Inverter specs sync job completed in {duration:.2f}s: "
                f"synced={results['synced']}, errors={results['errors']}"
            )
            
        except Exception as e:
            logger.error(f"CRITICAL: Inverter specs sync job failed: {str(e)}", exc_info=True)
    
    def _job_backfill_telemetry(self):
        """Job: Backfill historical telemetry data"""
        job_start = datetime.now()
        logger.info("=== Starting telemetry backfill job ===")
        
        try:
            logger.info(f"Backfilling telemetry for past {Config.BACKFILL_DAYS} days")
            
            # TODO: Iterate all inverters and backfill their historical data
            logger.info("Telemetry backfill requires device list from database")
            
            duration = (datetime.now() - job_start).total_seconds()
            logger.info(f"Telemetry backfill job completed in {duration:.2f}s")
            
        except Exception as e:
            logger.error(f"CRITICAL: Telemetry backfill job failed: {str(e)}", exc_info=True)
    
    def get_job_list(self):
        """Get list of scheduled jobs"""
        return self.scheduler.get_jobs()
    
    def pause_job(self, job_id: str):
        """Pause a specific job"""
        try:
            self.scheduler.pause_job(job_id)
            logger.info(f"Paused job: {job_id}")
        except Exception as e:
            logger.error(f"Error pausing job {job_id}: {str(e)}")
    
    def resume_job(self, job_id: str):
        """Resume a paused job"""
        try:
            self.scheduler.resume_job(job_id)
            logger.info(f"Resumed job: {job_id}")
        except Exception as e:
            logger.error(f"Error resuming job {job_id}: {str(e)}")


def create_scheduler(ingestion_service: DataIngestionService, db_client=None) -> SchedulerManager:
    """
    Factory function to create and configure scheduler
    
    Args:
        ingestion_service: Data ingestion service
        db_client: Prisma database client
        
    Returns:
        Configured SchedulerManager instance
    """
    return SchedulerManager(ingestion_service, db_client)
