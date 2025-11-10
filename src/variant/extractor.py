import asyncio
import json
import re
from typing import List, Dict
import openai
import tiktoken
from tenacity import retry, wait_random_exponential, stop_after_attempt
from tqdm.auto import tqdm
from utils.logger import get_logger
from config.config import Config
from .mapper import save_variant_mapping

logger = get_logger("variant_extractor")
_enc = {}

class VariantExtractor:
    def __init__(self):
        if not Config.OPENAI_API_KEY:
            raise ValueError("OPENAI_API_KEY not found in .env file")
        self.client = openai.AsyncOpenAI(api_key=Config.OPENAI_API_KEY)
        self.model = Config.OPENAI_MODEL

    def tok_len(self, text: str) -> int:
        if self.model not in _enc:
            _enc[self.model] = tiktoken.encoding_for_model(self.model)
        return len(_enc[self.model].encode(text))

    def _batches(self, records: List[Dict]) -> List[List[Dict]]:
        buf, tokens = [], 0
        for r in records:
            t = self.tok_len(json.dumps(r, separators=(",", ":"))) + 4
            if len(buf) >= Config.BATCH_ROWS or tokens + t > Config.MAX_CTX_TOKENS:
                yield buf
                buf, tokens = [], 0
            buf.append(r)
            tokens += t
        if buf:
            yield buf

    @retry(wait=wait_random_exponential(2, 20), stop=stop_after_attempt(3))
    async def _chat(self, messages: List[Dict]):
        resp = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=0.0,
            max_tokens=1024,
            response_format={"type": "json_object"}
        )
        return resp.choices[0].message.content

    async def extract(self, df, existing_mapping: dict):
        df = df.copy()
        missing = df[df['Variant'].isna()]['ITEM'].drop_duplicates()
        if missing.empty:
            logger.info("No missing variants")
            return df

        def sanitize(x): 
            return re.sub(r'[^\x20-\x7E]', '', str(x).strip()).replace('"', "'")

        records = [{"id": sanitize(i), "desc": sanitize(i)} for i in missing]

        sem = asyncio.Semaphore(Config.PARALLEL_REQUESTS)
        results = []

        async def process_batch(batch):
            payload = json.dumps({"data": batch}, separators=(",", ":"))
            msg = [
                {"role": "system", "content": self._get_prompt()},
                {"role": "user", "content": payload}
            ]
            async with sem:
                try:
                    raw = await self._chat(msg)
                    obj = json.loads(raw)
                    keys = ["result", "results", "data", "variants"]
                    for k in keys:
                        if k in obj: return obj[k]
                    return obj if isinstance(obj, list) else [obj]
                except Exception as e:
                    logger.warning(f"Batch failed: {e}")
                    return [{"id": r["id"], "variant": "Standard"} for r in batch]

        with tqdm(total=len(list(self._batches(records))), desc="Extracting variants") as pbar:
            tasks = [process_batch(b) for b in self._batches(records)]
            for future in asyncio.as_completed(tasks):
                results.extend(await future)
                pbar.update(1)

        new_map = {r["id"]: r["variant"] for r in results}
        existing_mapping.update(new_map)
        save_variant_mapping(existing_mapping)
        df['Variant'] = df['ITEM'].map(existing_mapping)
        logger.info(f"Extracted {len(new_map)} new variants")
        return df

    def _get_prompt(self):
        return """
        You are “Variant‑Extractor PRO”, an expert that isolates the ONE most
distinctive variant word or ≤3‑word phrase for every product.

 Input format
----------------
You receive a JSON array like:
  [
    { "id": 1, "desc": "<full product description>" },
    ...
  ]

 Objective
------------
Return exactly one concise variant (1–3 words, Title Case) that best
differentiates the SKU for a shopper. Choose the most relevant scent,
flavour, feature, function, colour, or formulation. If none exists,
return **Standard**.

 Rules for Variant Extraction
--------------------------------
- **Concise & Specific**: Variant name must capture the distinctive ingredient and flavor. Max 3 words.
- **Title Case**: Capitalize each principal word (e.g., "Shea Butter", "Cocoa Butter", "Milk & Honey").
- **Include All Key Ingredients**: If multiple distinct scents or ingredients appear, include all separated by " & ".
    → Example: “Lavender and Rosemary Oils” → **"Lavender & Rosemary Oil"**
- **Canonical Forms**:
    - "Lavender Fresh", "Fresh Lavender", or "Lavender Freshness" → **"Lavender"**
    - Normalize "Aloe" → **"Aloe Vera"**, "Cocoa" → **"Cocoa Butter"**, "Glycerin" → **"Glycerine"**, "Vitamine" → **"Vitamin"**
- **Drop Redundant Words**:
    - Remove non-distinctive marketing words: "Fresh", "Soothing", "Calming", "Original", "Premium", "Classic", "New", etc.
    - Keep such words only if part of a recognized compound (e.g., "Spring Fresh")
- **No Brand or Pack Info**: Do not include brand names, product lines, pack sizes/types (e.g., "250ml", "Jar"), or marketing claims.
- **No Audience Labels**: Remove words like "Baby", "Men", "Women", "Kids", "Male/Female".
- **Variants can't be generic terms**: Never use words like "Oil", "Jelly", "Pure", "Healthy", "Premium", numeric codes, or SKU-like tokens as variants.
- **Consistency**: Use identical variant naming across entries with similar scent/ingredient combos.
    → If one product is labeled "Milk & Honey", another with the same should not be "Honey & Milk".
- **Truncate Long Phrases**: If >3 words, truncate to 2–3 most meaningful words (e.g., "Strawberry & Cream & Vitamin E" → "Strawberry & Cream").

 Standardization Instructions for All Products:
- Return only **specific, meaningful variants** based on ingredient, flavor.
- Variant must be **1–3 words** in **Title Case** (capitalize each principal word).
- If multiple distinctive elements appear, combine with " & " (e.g., "Aloe Vera & Vitamin E").
- All variants must be consistent and canonical. Examples:
    - “Lavender Bloom”, “Fresh Lavender”, “Lavender Freshness” → **“Lavender”**
    - “Strawberry Kisses”, “Strawberry Love” → **“Strawberry”**
    - “Ocean Breeze”, “Ocean Wave”, “Sea Fresh” → **“Ocean”**
    - “Cocoa” → **“Cocoa Butter”**
    - “Glycerin” → **“Glycerine”**
    - “Aloe” → **“Aloe Vera”**
- Do NOT use vague, decorative, or marketing terms as standalone variants:
    -  "Freshness", "Essence", "Bloom", "Sensation", "Glow", "Premium", "Original", "Classic", "Power", "Love", "Kisses", "Vibes"
- Do NOT include product type or brand references:
    -  "Oil", "Jelly", "Soap", "Lotion", "Cream", "Butter", "Shampoo", "Baby", "Men", "Women", "Comfort", "Downy", "Ultra", "2in1", size or packaging info like "500ml", "3x1L", "Jar", etc.
- Avoid non-descriptive functions or benefits:
    -  "Low Sud", "Hydrating", "Soothing", "No Claim", "Rinse-Free", "Anti-Bacterial"
- If no valid or distinctive variant remains after applying all rules, return:
    { "id": <id>, "variant": "Standard" }

 Final output
----------------
- Output MUST be a strict JSON array, in the same order as input:
    [
      { "id": 1, "variant": "Lavender" },
      ...
    ]
- No commentary, no trailing commas, no additional keys.

 If nothing distinctive is found, output:
  { "id": <id>, "variant": "Standard" }
        """.strip()