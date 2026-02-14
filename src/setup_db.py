import os
import psycopg2
from urllib.parse import urlparse
from dotenv import load_dotenv

load_dotenv()

def setup_timescaledb():
    db_url = os.getenv("DATABASE_URL")
    if not db_url:
        print("Error: DATABASE_URL not set in .env")
        return

    print(f"Connecting to database...")
    try:
        conn = psycopg2.connect(db_url)
        conn.autocommit = True
        cur = conn.cursor()

        # Read SQL file
        sql_file_path = "timescaledb_setup.sql"
        if not os.path.exists(sql_file_path):
             sql_file_path = "prisma/timescaledb_setup.sql" # check alternative
        
        if not os.path.exists(sql_file_path):
             print(f"Error: Could not find timescaledb_setup.sql in root or prisma/")
             return

        with open(sql_file_path, "r") as f:
            sql_content = f.read()

        print("Executing TimescaleDB setup SQL...")
        cur.execute(sql_content)
        print("✅ TimescaleDB extension enabled and hypertable created.")

        cur.close()
        conn.close()

    except Exception as e:
        print(f"❌ Error setting up TimescaleDB: {e}")

if __name__ == "__main__":
    setup_timescaledb()
