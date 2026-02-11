"""
Verify data in the database
"""

import asyncio
import json
from prisma import Prisma

async def main():
    db = Prisma()
    await db.connect()
    
    try:
        # Get all users
        users = await db.user.find_many()
        print("=" * 80)
        print("USERS IN DATABASE")
        print("=" * 80)
        print(json.dumps([{"user_id": u.user_id, "username": u.username, "email": u.email} for u in users], indent=2))
        print(f"\nTotal users: {len(users)}\n")
        
        # Get all plants
        plants = await db.plant.find_many()
        print("=" * 80)
        print("PLANTS IN DATABASE")
        print("=" * 80)
        for plant in plants:
            print(f"Plant ID: {plant.plant_id}")
            print(f"  Name: {plant.name}")
            print(f"  Country: {plant.country}")
            print(f"  City: {plant.city}")
            print(f"  Latitude: {plant.latitude}")
            print(f"  Longitude: {plant.longitude}")
            print(f"  Peak Power: {plant.peak_power_kw} kW")
            print(f"  Created Date: {plant.created_date}")
            print(f"  Status: {plant.status}")
            print(f"  User ID: {plant.user_id}")
            print()
        print(f"Total plants: {len(plants)}\n")
        
        # Get all devices
        devices = await db.device.find_many()
        print("=" * 80)
        print("DEVICES IN DATABASE")
        print("=" * 80)
        for device in devices:
            print(f"Device ID: {device.device_id}")
            print(f"  Plant ID: {device.plant_id}")
            print(f"  Device SN: {device.device_sn}")
            print(f"  Manufacturer: {device.manufacturer}")
            print(f"  Model: {device.model}")
            print(f"  Status: {device.status}")
            print()
        print(f"Total devices: {len(devices)}\n")
        
        # Get inverter telemetry count
        telemetry_count = await db.invertertelemetry.count()
        print("=" * 80)
        print(f"INVERTER TELEMETRY RECORDS: {telemetry_count}")
        print("=" * 80 + "\n")
        
        if telemetry_count > 0:
            telemetry = await db.invertertelemetry.find_many(take=5)
            print("Sample telemetry records:")
            for t in telemetry:
                print(f"Device SN: {t.device_sn}")
                print(f"  Timestamp: {t.timestamp}")
                print(f"  Power: {t.power_w} W")
                print(f"  Energy Today: {t.energy_today_kwh} kWh")
                print(f"  Temperature: {t.temperature_c} °C")
                print()
        
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
    finally:
        await db.disconnect()

if __name__ == "__main__":
    asyncio.run(main())
