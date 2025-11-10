import pandas as pd
from sqlalchemy import create_engine
from utils.logger import get_logger
from config.config import Config

logger = get_logger("db_loader")

def fetch_main_data() -> pd.DataFrame:
    try:
        logger.info("Fetching main data from MySQL")
        engine = create_engine(
            f"mysql+mysqlconnector://{Config.DB_USER}:{Config.DB_PASSWORD}@{Config.DB_HOST}:{Config.DB_PORT}/{Config.DB_NAME}",
            pool_pre_ping=True, connect_timeout=30
        )
        query = "SELECT * FROM nielsen_data"
        df = pd.read_sql(query, engine)
        logger.info(f"Fetched {len(df):,} rows from DB")
        return df
    except Exception as e:
        logger.error(f"DB fetch failed: {e}")
        raise