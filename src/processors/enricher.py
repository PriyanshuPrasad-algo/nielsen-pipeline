# src/processors/enricher.py
import pandas as pd
import re
from utils.logger import get_logger

logger = get_logger("enricher")

class DataEnricher:
    @staticmethod
    def _ensure_subcategory(df: pd.DataFrame) -> pd.DataFrame:
        """
        If 'SEGMENT' column exists → rename to 'Subcategory'
        This must run BEFORE split_category()
        """
        df = df.copy()
        if 'SEGMENT' in df.columns:
            if 'Subcategory' in df.columns:
                logger.warning("'SEGMENT' and 'Subcategory' both exist. Dropping 'SEGMENT'...")
                df = df.drop(columns=['SEGMENT'])
            else:
                df = df.rename(columns={'SEGMENT': 'Subcategory'})
                logger.info("Renamed 'SEGMENT' → 'Subcategory'")
        elif 'Subcategory' not in df.columns:
            df['Subcategory'] = None
            logger.info("Added empty 'Subcategory' column (was missing)")
        return df

    @staticmethod
    def split_category(df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        # First: ensure Subcategory exists
        df = DataEnricher._ensure_subcategory(df)

        mask = df['Category'] == 'SKIN CARE - CREAM AND LOTIONS'
        if mask.any():
            df.loc[mask, 'Category'] = (
                df.loc[mask, 'Subcategory'].astype(str).str.upper()
                .replace({'CREAM': 'CREAM', 'LOTION': 'LOTION'}, regex=True)
            )
            logger.info("Split SKIN CARE categories using Subcategory")
        return df

    @staticmethod
    def add_segments(df: pd.DataFrame) -> pd.DataFrame:
        channels = {'BEAUTY STORES', 'GROCERIES', 'Kiosk', 'MODERN TRADE', 'Pharmacies'}
        regions = {'CENTRAL', 'COAST', 'LAKE', 'NAIROBI', 'RIFT VALLEY'}
        areas = {'RURAL', 'URBAN'}
        
        df['Channel'] = df['Markets'].apply(lambda x: x if x in channels else None)
        df['Region'] = df['Markets'].apply(lambda x: x if x in regions else None)
        df['Area'] = df['Markets'].apply(lambda x: x if x in areas else None)
        logger.info("Added Channel/Region/Area segments")
        return df

    @staticmethod
    def extract_sku_num(df: pd.DataFrame) -> pd.DataFrame:
        pattern = r'(\d+(?:\.\d+)?\s?(MM|ML|L|KG|G|GM|CG))'
        df['SKU'] = df['ITEM'].apply(
            lambda x: re.search(pattern, str(x)).group(0).replace(" ", "")
            if pd.notna(x) and re.search(pattern, str(x)) else None
        )
        
        def to_numeric(sku):
            if pd.isna(sku): return None
            m = re.match(r'(\d+)([A-Za-z]+)', sku.strip())
            if not m: return None
            val, unit = int(m.group(1)), m.group(2).upper()
            return val * 1000 if unit in {'KG', 'L'} else val
        
        df['NUMERIC_SKU'] = df['SKU'].apply(to_numeric)
        logger.info("Extracted SKU and NUMERIC_SKU")
        return df

    @staticmethod
    def determine_type_usp(df: pd.DataFrame) -> pd.DataFrame:
        def get_type(row):
            cat, sku, item = row['Category'], row['NUMERIC_SKU'], str(row['ITEM']).lower()
            if pd.isna(sku): return None
            if cat == 'COOKING OIL': return 'Bulk' if sku >= 10000 else 'Consumer'
            if cat == 'LAUNDRY BAR': return 'Bar' if sku >= 500 else 'Tab'
            if cat in {'SPREADS', 'COOKING FATS'}: return 'Bulk' if sku >= 5000 else 'Consumer'
            if cat == 'TOILET SOAP':
                if 'ml' in item: return 'Other liquid'
                if sku in {15, 20}: return 'Hotel Soap'
                if 'medicated' in item: return 'Medicated Soap'
                if 'baby' in item: return 'Baby Soap'
                return 'Beauty Soap'
            return None

        def get_usp(row):
            if row['Category'].strip().upper() != 'LAUNDRY BAR': return None
            premium = {'JAMAA', 'MENENGAI', 'ZENTA', 'USHINDI', 'SUNLIGHT'}
            return 'Premium' if any(k in row['Brand'].upper() for k in premium) else 'Regular'

        df['Type'] = df.apply(get_type, axis=1)
        df['USP'] = df.apply(get_usp, axis=1)
        logger.info("Determined Type and USP")
        return df