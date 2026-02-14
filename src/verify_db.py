
import psycopg2
import os
import sys

# Add project root to sys.path
current_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(current_dir)
if project_root not in sys.path:
    sys.path.append(project_root)

from src.config import Config

def verify():
    try:
        conn = psycopg2.connect(Config.DATABASE_URL)
        cur = conn.cursor()
        
        cur.execute("SELECT COUNT(*) FROM plants")
        plants_count = cur.fetchone()[0]
        print(f"Plants: {plants_count}")
        
        cur.execute("SELECT COUNT(*) FROM devices")
        devices_count = cur.fetchone()[0]
        print(f"Devices: {devices_count}")
        
        cur.execute("SELECT COUNT(*) FROM inverter_telemetry")
        telemetry_count = cur.fetchone()[0]
        print(f"Telemetry: {telemetry_count}")
        
        cur.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    verify()
