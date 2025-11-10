import pandas as pd
import re
from utils.logger import get_logger

logger = get_logger("merger")

REQUIRED_COLS = ['Markets', 'Category', 'Manufacturer', 'Brand', 'ITEM', 'Facts']

class DataMerger:
    @staticmethod
    def drop_overlapping_months(main_df: pd.DataFrame, new_df: pd.DataFrame) -> pd.DataFrame:
        pattern = re.compile(r'^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s\d{4}$')
        main_months = {c for c in main_df.columns if pattern.match(c)}
        new_months = {c for c in new_df.columns if pattern.match(c)}
        overlap = main_months & new_months
        if overlap:
            logger.info(f"Dropping {len(overlap)} overlapping months: {sorted(overlap)}")
            new_df = new_df.drop(columns=overlap)
        return new_df

    @staticmethod
    def merge_with_main(main_df: pd.DataFrame, new_df: pd.DataFrame):
        logger.info("Merging new data into main")
        main_df = main_df.copy()
        new_df = new_df.copy()

        for col in new_df.columns:
            if col not in main_df.columns:
                main_df[col] = 0

        merged = main_df.merge(new_df, on=REQUIRED_COLS, how='left', suffixes=('', '_new'))
        for col in new_df.columns:
            if col not in REQUIRED_COLS:
                main_df[col] = merged[col + '_new'].combine_first(main_df[col])

        key1 = main_df[REQUIRED_COLS].astype(str).agg('_'.join, axis=1)
        key2 = new_df[REQUIRED_COLS].astype(str).agg('_'.join, axis=1)
        non_matching = new_df[~key2.isin(key1)].copy()
        logger.info(f"Found {len(non_matching)} non-matching rows")
        return main_df, non_matching

    @staticmethod
    def merge_non_matching(main_df: pd.DataFrame, non_matching: pd.DataFrame) -> pd.DataFrame:
        main_df = main_df.copy()
        non_matching = non_matching.copy()
        for col in main_df.columns:
            if col not in non_matching.columns:
                non_matching[col] = 0
        non_matching = non_matching[main_df.columns]
        result = pd.concat([main_df, non_matching], ignore_index=True)
        logger.info(f"Final merge complete: {len(result):,} rows")
        return result