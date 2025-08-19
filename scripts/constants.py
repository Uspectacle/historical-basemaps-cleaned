"""
Constants for the GeoJSON cleaning script.
"""

from pathlib import Path

# Directory paths
RAW_DIR = Path("data_raw")
CLEAN_DIR = Path("data_clean")
REPORT_DIR = Path("reports")
REPORT_FILE = Path(REPORT_DIR, "clean_report.txt")
NAMES_FILE = Path(REPORT_DIR, "names.json")
CORRECTED_DIR = Path("data_corrected")
CORRECTION_MAP_FILE = Path(REPORT_DIR, "correction_map.json")
CORRECTIONS_REPORT_FILE = Path(REPORT_DIR, "corrections_report.txt")
FINAL_DIR = Path("geojson")
FINAL_CLEAN_REPORT_FILE = Path(REPORT_DIR, "final_clean_report.txt")

# Large integer for sorting purposes
INF_INT = 1 << 1000

# Valid border precision values
VALID_BORDER_PRECISION = {'1', '2', '3'}
DEFAULT_BORDER_PRECISION = 1

# Gemini API configuration
MODEL_NAME = "gemini-2.5-flash"
MAX_WORKERS = 15
MAX_REQUESTS_PER_MINUTE = 15
REQUEST_TIMEOUT_SECONDS = 300  # 5 minutes
MAX_NAMES_PER_REQUEST = 500
MAX_ATTEMPT = 5
