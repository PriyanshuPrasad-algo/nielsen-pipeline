from src.pipeline import NielsenPipeline
from config.config import Config
import sys

if not Config.OPENAI_API_KEY:
    print("ERROR: OPENAI_API_KEY is missing in .env file!")
    sys.exit(1)

if __name__ == "__main__":
    pipeline = NielsenPipeline()
    pipeline.run()