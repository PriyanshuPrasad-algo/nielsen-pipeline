import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    ZIP_FILE_NAME = os.getenv("ZIP_FILE_NAME", "wetransfer_sep-25_2025-10-22_0838.zip")
    JSON_VARIANT_FILE = os.getenv("VARIANT_JSON", "data/Variant.json")
    LOG_DIR = "logs"
    LOG_FILE = os.path.join(LOG_DIR, "pipeline.log")
    
    # SharePoint
    TENANT_ID = os.getenv("TENANT_ID")
    CLIENT_ID = os.getenv("CLIENT_ID")
    CLIENT_SECRET = os.getenv("CLIENT_SECRET")
    
    # MySQL
    DB_USER = os.getenv("DB_USER")
    DB_PASSWORD = os.getenv("DB_PASSWORD")
    DB_HOST = os.getenv("DB_HOST")
    DB_PORT = os.getenv("DB_PORT", "3306")
    DB_NAME = os.getenv("DB_NAME")
    
    # OpenAI
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o")
    BATCH_ROWS = int(os.getenv("BATCH_ROWS", "20"))
    PARALLEL_REQUESTS = int(os.getenv("PARALLEL_REQUESTS", "4"))
    MAX_CTX_TOKENS = int(os.getenv("MAX_CTX_TOKENS", "7000"))