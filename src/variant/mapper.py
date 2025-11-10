import json
import os
from utils.logger import get_logger
from config.config import Config

logger = get_logger("variant_mapper")

def load_variant_mapping() -> dict:
    try:
        with open(Config.JSON_VARIANT_FILE, 'r') as f:
            mapping = json.load(f)
        logger.info(f"Loaded {len(mapping)} variant mappings")
        return mapping
    except (FileNotFoundError, json.JSONDecodeError):
        logger.warning("Variant JSON not found or invalid. Starting fresh.")
        return {}

def save_variant_mapping(mapping: dict):
    os.makedirs(os.path.dirname(Config.JSON_VARIANT_FILE) or '.', exist_ok=True)
    backup = Config.JSON_VARIANT_FILE + ".backup"
    if os.path.exists(Config.JSON_VARIANT_FILE):
        os.replace(Config.JSON_VARIANT_FILE, backup)
    with open(Config.JSON_VARIANT_FILE, 'w') as f:
        json.dump(mapping, f, indent=4)
    logger.info(f"Saved {len(mapping)} variants to {Config.JSON_VARIANT_FILE}")

def apply_variant_mapping(df):
    mapping = load_variant_mapping()
    df = df.copy()
    df['Variant'] = df['ITEM'].map(mapping)
    logger.info(f"Applied variant mapping to {len(df)} rows")
    return df, mapping