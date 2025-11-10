# push_to_db.py
import os
import sys
from sqlalchemy import create_engine, text, inspect
from sqlalchemy.exc import SQLAlchemyError
import pandas as pd
from dotenv import load_dotenv
from tqdm import tqdm

if sys.platform.startswith('win'):
    sys.stdout.reconfigure(encoding='utf-8')

load_dotenv()

def push_dataframe_to_db(
    df: pd.DataFrame,
    table_name: str,
    chunksize: int = 5000
):
    DB_USER = os.getenv("DB_USER")
    DB_PASSWORD = os.getenv("DB_PASSWORD")
    DB_HOST = os.getenv("DB_HOST")
    DB_PORT = os.getenv("DB_PORT", "3306")
    DB_NAME = os.getenv("DB_NAME")

    if not all([DB_USER, DB_PASSWORD, DB_HOST, DB_NAME]):
        raise ValueError("Missing database credentials in .env file")

    engine = create_engine(
        f"mysql+mysqlconnector://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}",
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        pool_timeout=300,
        connect_args={
            "connect_timeout": 60,
            "read_timeout": 600,
            "write_timeout": 600,
            "use_pure": True,
            "charset": "utf8mb4",
            "autocommit": True
        },
        future=True
    )

    df = df.copy()
    for col in df.select_dtypes(include=['object', 'string']).columns:
        df[col] = df[col].astype("str").replace({'nan': None, '<NA>': None, 'None': None, '': None}).str.strip()

    total_rows = len(df)
    inspector = inspect(engine)

    print(f"Preparing table '{table_name}' with {total_rows:,} rows...")

    try:
        # CASE 1: Table exists → TRUNCATE (fastest)
        if inspector.has_table(table_name):
            print(f"Table '{table_name}' exists → TRUNCATING...")
            with engine.begin() as conn:
                conn.execute(text(f"TRUNCATE TABLE `{table_name}`"))
            print("Table truncated.")

        # CASE 2: Table doesn't exist → CREATE fresh
        else:
            print(f"Table '{table_name}' does NOT exist → CREATING...")
            df.head(0).to_sql(name=table_name, con=engine, if_exists='replace', index=False)
            print("Table created from DataFrame schema.")

        # Upload data (same for both cases)
        print(f"Uploading {total_rows:,} rows in chunks of {chunksize:,}...")
        with engine.begin() as conn:
            for start in tqdm(range(0, total_rows, chunksize), desc="Uploading", unit="chunk", ncols=100):
                chunk = df.iloc[start:start + chunksize]
                chunk.to_sql(
                    name=table_name,
                    con=conn,
                    if_exists='append',
                    index=False,
                    method='multi',
                    chunksize=chunksize
                )

        print(f"SUCCESS: '{table_name}' is ready with {total_rows:,} rows!")

    except Exception as e:
        print(f"Upload failed: {e}")
        print("Emergency fallback: Full replace...")
        try:
            df.to_sql(name=table_name, con=engine, if_exists='replace', index=False, method='multi', chunksize=chunksize)
            print("EMERGENCY FALLBACK SUCCESS!")
        except Exception as e2:
            print(f"ALL METHODS FAILED: {e2}")
            raise
    finally:
        engine.dispose()

if __name__ == "__main__":
    df = pd.read_csv("data/nielsen_data.csv")
    push_dataframe_to_db(df, "nielsen_data", chunksize=5000)