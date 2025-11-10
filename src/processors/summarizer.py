import pandas as pd
import re
from datetime import datetime
from utils.logger import get_logger

logger = get_logger("summarizer")

ID_COLS = [
    'Markets', 'Category', 'Subcategory', 'Manufacturer', 'Brand',
    'ITEM', 'Facts', 'Channel', 'Region', 'Area',
    'SKU', 'NUMERIC_SKU', 'Type', 'USP', 'Variant'
]

class DataSummarizer:
    @staticmethod
    def keep_last_24_months(df: pd.DataFrame) -> pd.DataFrame:
        pattern = re.compile(r'^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s\d{4}$')
        months = [c for c in df.columns if pattern.match(c)]
        if not months:
            return df
        months = sorted(months, key=lambda x: datetime.strptime(x, '%b %Y'))[-24:]
        cols = [c for c in ID_COLS if c in df.columns] + months
        df = df[cols].copy()
        logger.info(f"Kept last 24 months: {months[0]} to {months[-1]}")
        return df

    @staticmethod
    def add_summary_columns(df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        pattern = re.compile(r'^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s\d{4}$')
        date_cols = [c for c in df.columns if pattern.match(c)]
        if not date_cols:
            for col in ['Current Month', 'Previous Month', 'Current Year', 'Previous Year',
                        'Current Half Year', 'Previous Half Year', 'Current Quarter',
                        'Previous Quarter', 'Total Sales']:
                df[col] = 0
            return df

        sorted_cols = sorted(date_cols, key=lambda x: datetime.strptime(x, '%b %Y'))
        n = len(sorted_cols)

        def take(k): return sorted_cols[-k:] if n >= k else sorted_cols

        summaries = {
            'Current Month': take(1),
            'Previous Month': take(2)[:1],
            'Current Year': take(12),
            'Previous Year': sorted_cols[-24:-12] if n >= 24 else sorted_cols[:-12] if n > 12 else [],
            'Current Half Year': take(6),
            'Previous Half Year': sorted_cols[-12:-6] if n >= 12 else sorted_cols[:-6] if n > 6 else [],
            'Current Quarter': take(3),
            'Previous Quarter': sorted_cols[-6:-3] if n >= 6 else sorted_cols[:-3] if n > 3 else [],
            'Total Sales': date_cols
        }

        for name, cols in summaries.items():
            df[name] = df[cols].sum(axis=1) if cols else 0

        df = df.drop(columns=date_cols, errors='ignore')
        logger.info("Added sales summary columns")
        return df