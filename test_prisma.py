#!/usr/bin/env python
"""Quick diagnostic to check Prisma client setup"""

import asyncio
import sys
import os

async def main():
    try:
        from prisma import Prisma
        print("✓ Prisma import successful")
        
        # Create client
        client = Prisma()
        print(f"✓ Prisma client created: {type(client)}")
        
        # Check attributes
        print(f"\nPrisma attributes (first 20):")
        attrs = [a for a in dir(client) if not a.startswith('_')]
        for attr in attrs[:20]:
            print(f"  - {attr}")
        
        # Check specifically for models
        models = [a for a in dir(client) if 'device' in a.lower() or 'plant' in a.lower()]
        print(f"\nModel-related attributes: {models}")
        
        # Try connecting
        print(f"\nAttempting to connect...")
        await client.connect()
        print(f"✓ Connected successfully")
        
        # Check attributes after connect
        attrs_after = [a for a in dir(client) if not a.startswith('_')]
        print(f"\nAttributes after connect (first 20):")
        for attr in attrs_after[:20]:
            print(f"  - {attr}")
        
        # Check for devices again
        models_after = [a for a in dir(client) if 'device' in a.lower() or 'plant' in a.lower()]
        print(f"\nModel-related attributes after connect: {models_after}")
        
        # Check what the "devices" attribute is
        if hasattr(client, 'devices'):
            print(f"\n✓ client.devices exists: {type(client.devices)}")
        else:
            print(f"\n✗ client.devices does NOT exist")
            
            # Try other variations
            for variant in ["device", "Device", "DEVICE", "Devices"]:
                if hasattr(client, variant):
                    print(f"  Found: client.{variant}")
        
        await client.disconnect()
        print(f"✓ Disconnected")
        
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())
