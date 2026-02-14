import asyncio
from src.db import db

async def main():
    print("Connecting to DB...")
    await db.connect()
    
    try:
        print("Checking Plant model access...")
        count_plants = await db.plant.count()
        print(f"Plants count: {count_plants}")
        
        print("Checking Device model access...")
        count_devices = await db.device.count()
        print(f"Devices count: {count_devices}")
        
        print("SUCCESS: Prisma client is working with new model names.")
    except Exception as e:
        print(f"FAILURE: {e}")
    finally:
        await db.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
