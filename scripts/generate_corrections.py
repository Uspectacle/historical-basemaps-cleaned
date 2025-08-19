"""
Generate corrections for GeoJSON country data using Google Gemini API.

This script:
1. Reads unique NAME and PART_OF values per year (from unique_values.json).
2. Sends a request to Gemini for each year to normalize names and PART_OF.
3. Saves all responses into correction_map.json (progressively updated).

Requirements:
- Set environment variable: export GOOGLE_API_KEY="your_api_key"
"""

import argparse
import json
import sys
import time
import re
from typing import Dict, List, Any, Optional, Tuple
from pathlib import Path
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, as_completed, Future
from threading import Lock

from google import genai
from google.genai import types
from tqdm import tqdm

from scripts.constants import (
    CORRECTION_MAP_FILE, MODEL_NAME, NAMES_FILE,
    MAX_WORKERS, MAX_NAMES_PER_REQUEST, MAX_ATTEMPT,
    REQUEST_TIMEOUT_SECONDS, MAX_REQUESTS_PER_MINUTE
)
from scripts.reports import year_sort_key


def chunk_list(items: List[Any], chunk_size: int) -> List[List[Any]]:
    """
    Split a list into chunks of at most chunk_size elements.

    Args:
        items: The list to split.
        chunk_size: Maximum size of each chunk.

    Returns:
        List of list chunks.
    """
    return [items[i:i + chunk_size] for i in range(0, len(items), chunk_size)]


class RateLimiter:
    """Simple rate limiter to control API requests."""

    def __init__(self, max_requests_per_minute: int):
        self.max_requests = max_requests_per_minute
        self.request_times: List[float] = []
        self.lock = Lock()

    def wait_if_needed(self) -> None:
        """Wait if we've exceeded the rate limit."""
        with self.lock:
            current_time = time.time()

            # Remove requests older than 1 minute
            self.request_times = [
                req_time for req_time in self.request_times
                if current_time - req_time < 60
            ]

            # If we're at the limit, wait until we can make another request
            if len(self.request_times) >= self.max_requests:
                oldest_request = min(self.request_times)
                wait_time = 60 - (current_time - oldest_request)
                if wait_time > 0:
                    time.sleep(wait_time + 0.1)  # Small buffer
                    # Clean up again after waiting
                    current_time = time.time()
                    self.request_times = [
                        req_time for req_time in self.request_times
                        if current_time - req_time < 60
                    ]

            # Record this request
            self.request_times.append(current_time)


def build_prompt(year: str, names: List[str], part_of: List[str]) -> str:
    """Builds the structured prompt for Gemini."""
    return f"""
You are an expert in historical geography.

For the year {year}, here are extracted values:
- NAME: {names}
- PART_OF: {part_of}

Your tasks:
1. Normalize NAMEs so variants map to a canonical form.
2. Normalize PART_OF values and ensure they match the historical context of {year}.
3. If a country was part of another in {year}, set 'include_in' accordingly.
   If independent, set 'include_in' to null.
4. Provide a reliable source (Wikipedia or similar) and optionally some additional notes.

Respond ONLY with valid JSON, wrapped inside a fenced JSON code block like this:
```json
{{
  "{year}": {{
    "ENTITY_NAME": {{
      "rename_to": "Canonical Name or null if unchanged",
      "include_in": "Parent entity or null if independent",
      "source": "URL",
      "note": "Additional comments"
    }}
  }}
}}
```
"""


def parse_response_json(text: Optional[str]) -> Optional[Dict[str, Any]]:
    """Safely parse a JSON string from the model response."""
    if text is None:
        return None
    try:
        # Extract JSON inside ```json ... ``` or the first {...} block
        match = re.search(r"```json(.*?)```", text, re.DOTALL)
        if match:
            text = match.group(1).strip()
        else:
            match = re.search(r"\{.*\}", text, re.DOTALL)
            if match:
                text = match.group(0)
        parsed_data: Optional[Dict[str, Any]] = json.loads(text or "")
        if isinstance(parsed_data, dict):
            return parsed_data
    except Exception:
        return None
    return None


def process_year(
    client: genai.Client,
    rate_limiter: RateLimiter,
    year: str,
    names: List[str],
    part_of: List[str]
) -> Tuple[str, Optional[Dict[str, Any]]]:
    """
    Process a single year with rate limiting and error handling.
    Returns a tuple of (year, correction_data).
    """
    try:
        correction_data: Dict[str, Any] = {}
        all_values = list(set(names + part_of))

        # Determine the number of chunks needed
        num_chunks = (len(all_values) + MAX_NAMES_PER_REQUEST -
                      1) // MAX_NAMES_PER_REQUEST

        if num_chunks > 1:
            chunks = chunk_list(all_values, MAX_NAMES_PER_REQUEST)

            for i, chunk in enumerate(chunks):
                rate_limiter.wait_if_needed()

                # Split chunk back into names and part_of for the prompt
                chunk_names = [v for v in chunk if v in names]
                chunk_part_of = [v for v in chunk if v in part_of]

                prompt = build_prompt(year, chunk_names, chunk_part_of)

                parsed_data = None
                for attempt in range(MAX_ATTEMPT):
                    response = client.models.generate_content(
                        model=MODEL_NAME,
                        contents=types.Part.from_text(text=prompt),
                        config=types.GenerateContentConfig(
                            temperature=0.2,
                            response_mime_type="application/json",
                        )
                    )
                    parsed_data = parse_response_json(response.text)
                    if parsed_data:
                        break
                    print(
                        f"⚠️ Invalid JSON for year {year}, chunk {i+1}, retry {attempt+1}", file=sys.stderr)
                if parsed_data:
                    correction_data.update(parsed_data.get(year, {}))
                else:
                    raise ValueError(f"Invalid JSON response for chunk {i+1}")
        else:
            rate_limiter.wait_if_needed()
            prompt = build_prompt(year, names, part_of)
            parsed_data = None
            for attempt in range(MAX_ATTEMPT):
                response = client.models.generate_content(
                    model=MODEL_NAME,
                    contents=types.Part.from_text(text=prompt),
                    config=types.GenerateContentConfig(
                        temperature=0.2,
                        response_mime_type="application/json",
                    )
                )
                parsed_data = parse_response_json(response.text)
                if parsed_data:
                    break
                print(
                    f"⚠️ Invalid JSON for year {year}, retry {attempt+1}", file=sys.stderr)
            if parsed_data:
                correction_data = parsed_data.get(year, {})
            else:
                raise ValueError("Invalid JSON response")

        return year, correction_data

    except Exception as err:
        print(f"⚠️ Failed for year {year}: {err}", file=sys.stderr)
        return year, None


def save_corrections_sorted(corrections: Dict[str, Dict[str, Any]], output_file: Path) -> None:
    """Save corrections to file with chronologically sorted years."""
    sorted_years = sorted(corrections.keys(), key=year_sort_key)
    sorted_corrections: OrderedDict[str, Dict[str, Any]] = OrderedDict()

    for year in sorted_years:
        sorted_corrections[year] = corrections[year]

    with open(output_file, "w", encoding="utf-8") as out_file:
        json.dump(sorted_corrections, out_file, indent=2, ensure_ascii=False)


def main():
    """Main entry point for generating corrections with progress tracking."""
    parser = argparse.ArgumentParser(
        description="Generate corrections for historical GeoJSON data")
    parser.add_argument(
        "--years",
        type=str,
        help="Comma-separated list of years to process (default: all years)",
    )
    args = parser.parse_args()

    client = genai.Client()
    rate_limiter = RateLimiter(MAX_REQUESTS_PER_MINUTE)

    if not NAMES_FILE.exists():
        print(f"Error: {NAMES_FILE} not found.", file=sys.stderr)
        sys.exit(1)

    with open(NAMES_FILE, "r", encoding="utf-8") as in_file:
        data: Dict[str, Dict[str, List[str]]] = json.load(in_file)

    # Load existing corrections if available
    corrections: Dict[str, Dict[str, Any]] = {}
    if Path(CORRECTION_MAP_FILE).exists():
        with open(CORRECTION_MAP_FILE, "r", encoding="utf-8") as f:
            try:
                corrections = json.load(f)
            except json.JSONDecodeError:
                print("⚠️ correction_map.json is corrupted, starting fresh")
                corrections = {}

    # Determine target years
    if args.years:
        target_years = [y.strip() for y in args.years.split(",")]
    else:
        target_years = sorted(data.keys(), key=year_sort_key)

    failed_years: List[str] = []
    completed_count = 0

    print(f"🚀 Processing {len(target_years)} years")
    print(f"with up to {MAX_WORKERS} parallel workers")
    print(f"⏱️ Rate limit: {MAX_REQUESTS_PER_MINUTE} requests/minute")
    print(f"{REQUEST_TIMEOUT_SECONDS}s timeout per request")

    # Process years in parallel with rate limiting
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        future_to_year: Dict[Future[Tuple[str,
                                          Optional[Dict[str, Any]]]], str] = {}

        for year in target_years:
            values = data.get(year)
            if not values:
                print(
                    f"⚠️ Year {year} not found in {NAMES_FILE}", file=sys.stderr)
                failed_years.append(year)
                continue

            names = values.get("NAME", [])
            part_of = values.get("PART_OF", [])

            future = executor.submit(
                process_year, client, rate_limiter, year, names, part_of
            )
            future_to_year[future] = year

        with tqdm(
            total=len(future_to_year),
            desc="Processing years",
            unit="year"
        ) as progress_bar:
            for future in as_completed(future_to_year):
                year = future_to_year[future]

                try:
                    result = future.result(timeout=REQUEST_TIMEOUT_SECONDS)
                    _, correction_data = result

                    if correction_data is None:
                        failed_years.append(year)
                    else:
                        corrections[year] = correction_data
                        completed_count += 1
                        save_corrections_sorted(
                            corrections, CORRECTION_MAP_FILE)

                except Exception as err:
                    print(f"⚠️ Failed for year {year}: {err}", file=sys.stderr)
                    failed_years.append(year)

                progress_bar.update(1)

    print(f"\n✅ Corrections saved at {CORRECTION_MAP_FILE}")
    print(
        f"📊 Successfully processed: {completed_count}/{len(target_years)} years")

    if failed_years:
        years_arg = ",".join(failed_years)
        print(f"\n⚠️ {len(failed_years)} years failed: ",
              ", ".join(failed_years))
        print("👉 You can retry failed years with:")
        print(f"   python -m scripts.generate_corrections --years {years_arg}")


if __name__ == "__main__":
    main()
