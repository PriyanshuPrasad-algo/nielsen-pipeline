from utils.logger import get_logger
from src.fetchers.sharepoint_fetcher import fetch_from_sharepoint
from src.fetchers.db_loader import fetch_main_data
from src.processors.merger import DataMerger
from src.processors.enricher import DataEnricher
from src.variant.mapper import apply_variant_mapping
from src.variant.extractor import VariantExtractor
from src.processors.summarizer import DataSummarizer
from push_to_db import push_dataframe_to_db
import pandas as pd
import asyncio

logger = get_logger("pipeline")

class NielsenPipeline:
    def __init__(self):
        self.extractor = VariantExtractor()

    def run(self):
        try:
            logger.info("=== Nielsen Pipeline Started ===")

            # 1. Fetch data
            print("Fetching main data...")
            main_data = pd.read_csv(r'data\NielsenData.csv')
            print("Fetching new files from SharePoint...")
            new_files = fetch_from_sharepoint()
            print("Combining new files...")
            new_data = pd.concat(new_files.values(), ignore_index=True)
            print(f"New data has {len(new_data):,} rows")
            # 2. Preprocess
            new_data = DataEnricher.split_category(new_data)
            new_data = DataMerger.drop_overlapping_months(main_data, new_data)
            print(f"After dropping overlapping months, new data has {len(new_data):,} rows")
            # 3. Merge
            main_data, remaining = DataMerger.merge_with_main(main_data, new_data)
            remaining = DataEnricher.add_segments(remaining)
            remaining = DataEnricher.extract_sku_num(remaining)
            remaining = DataEnricher.determine_type_usp(remaining)
            print(f"After merging, main data has {len(main_data):,} rows and remaining has {len(remaining):,} rows")
            # 4. Variants
            print("Applying existing variant mappings...")
            remaining, mapping = apply_variant_mapping(remaining)
            print(f"Extracting variants for {remaining['Variant'].isna().sum():,} missing items...")
            remaining = asyncio.run(self.extractor.extract(remaining, mapping))
            print("Saving updated variant mappings...")

            # 5. Final merge & filter
            main_data = DataMerger.merge_non_matching(main_data, remaining)
            main_data = DataSummarizer.keep_last_24_months(main_data)

            main_data.to_csv("data/NielsenData.csv", index=False)
            logger.info("Saved main_data to data/NielsenData.csv")

            # 6. Summarize
            final_data = DataSummarizer.add_summary_columns(main_data)
            final_data['Brand'] = final_data['Brand'].replace('FRESH FRI', 'FRESHFRI')
            final_data['Category'] = final_data['Category'].replace('AIR FRESHENERS', 'AIR FRESHNERS')

            push_dataframe_to_db(final_data, "nielsen_data", chunksize=5000)
            #final_data.to_csv("data/nielsen_data.csv", index=False)
            logger.info("Saved final_data to nielsen_data")
            logger.info("=== Pipeline Completed Successfully ===")
            return final_data

        except Exception as e:
            logger.error(f"Pipeline failed: {e}", exc_info=True)
            raise