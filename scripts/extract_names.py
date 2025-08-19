"""
Extraction script.

This script loads cleaned GeoJSON files and extracts unique NAME and PART_OF
values per year. These will later be checked/corrected by an LLM or experts.

Input:  GeoJSON files in ../data_clean
Output: names.json in ../reports
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Set
from collections import OrderedDict

from tqdm import tqdm

from scripts.constants import CLEAN_DIR, REPORT_DIR, NAMES_FILE
from scripts.utils import extract_year_from_filename
from scripts.geo_types import ExtractedNamesCollection, YearExtractedData, CleanProperties
from scripts.reports import year_sort_key


class NamesExtractor:
    """Extracts unique NAME and PART_OF values per year from cleaned GeoJSON files."""

    def __init__(self) -> None:
        """Initialize the extractor."""
        self.year_data: Dict[str, Dict[str, Set[str]]] = {}

    def _ensure_year_initialized(self, year: str) -> None:
        """
        Ensure year entry exists in year_data.

        Args:
            year: Year string to initialize.
        """
        if year not in self.year_data:
            self.year_data[year] = {"NAME": set(), "PART_OF": set()}

    def _extract_name_from_properties(self, properties: CleanProperties, year: str) -> None:
        """
        Extract NAME field from feature properties.

        Args:
            properties: Feature properties object.
            year: Year string for logging.
        """
        name: str = properties.name
        if name and name.strip():
            self.year_data[year]["NAME"].add(name.strip())

    def _extract_part_of_from_properties(self, properties: CleanProperties, year: str) -> None:
        """
        Extract PART_OF field from feature properties.

        Args:
            properties: Feature properties object.
            year: Year string for logging.
        """
        part_of: str | None = properties.part_of
        if part_of and part_of.strip():
            # Handle multiple values separated by semicolon
            part_of_parts: List[str] = [p.strip() for p in part_of.split(';')]
            for part in part_of_parts:
                if part:
                    self.year_data[year]["PART_OF"].add(part)

    def process_file(self, file_path: Path) -> None:
        """
        Process a single GeoJSON file and extract names.

        Args:
            file_path: Path to the GeoJSON file to process.

        Raises:
            json.JSONDecodeError: If the GeoJSON file is invalid.
            IOError: If the file cannot be read.
        """
        year: str = extract_year_from_filename(file_path.name)
        self._ensure_year_initialized(year)

        with open(file_path, "r", encoding="utf-8") as file_handle:
            geojson_data: Dict[str, Any] = json.load(file_handle)

        features: List[Dict[str, Any]] = geojson_data.get("features", [])

        for feature_data in features:
            properties_data: Dict[str, Any] = feature_data.get(
                "properties", {})

            # Create CleanProperties object from the data with explicit type handling
            properties = CleanProperties(
                name=str(properties_data.get("NAME", "")),
                border_precision=int(
                    properties_data.get("BORDER_PRECISION", 1)),
                part_of=properties_data.get("PART_OF") if properties_data.get("PART_OF") is not None
                else None
            )

            self._extract_name_from_properties(properties, year)
            self._extract_part_of_from_properties(properties, year)

    def _convert_to_extracted_names_collection(self) -> ExtractedNamesCollection:
        """
        Convert internal set structure to ExtractedNamesCollection for output.

        Returns:
            ExtractedNamesCollection with sorted lists and chronologically sorted years.
        """
        collection = ExtractedNamesCollection()

        # Sort years chronologically using the year_sort_key function
        sorted_years = sorted(self.year_data.keys(), key=year_sort_key)

        for year in sorted_years:
            name_sets = self.year_data[year]
            year_data = YearExtractedData(
                names=sorted(name_sets["NAME"]),
                part_of=sorted(name_sets["PART_OF"])
            )
            collection[year] = year_data

        return collection

    def extract_all(self) -> ExtractedNamesCollection:
        """
        Extract names from all GeoJSON files in the clean directory.

        Returns:
            ExtractedNamesCollection with years as keys and NAME/PART_OF lists as values.

        Raises:
            FileNotFoundError: If clean directory doesn't exist.
        """
        if not CLEAN_DIR.exists():
            raise FileNotFoundError(f"Clean directory not found: {CLEAN_DIR}")

        geojson_files: List[Path] = list(CLEAN_DIR.glob("*.geojson"))

        if not geojson_files:
            print(f"Warning: No GeoJSON files found in {CLEAN_DIR}")
            return ExtractedNamesCollection()

        for file_path in tqdm(geojson_files, desc="Extracting names"):
            try:
                self.process_file(file_path)
            except (json.JSONDecodeError, IOError) as e:
                print(f"Warning: Failed to process {file_path}: {e}")
                continue

        return self._convert_to_extracted_names_collection()

    def save_to_file(
        self,
        data: ExtractedNamesCollection,
        output_file: Path = NAMES_FILE
    ) -> None:
        """
        Save extracted names to a JSON file with chronologically sorted years.

        Args:
            data: The extracted names data.
            output_file: Path to save the output file.

        Raises:
            IOError: If the output file cannot be written.
        """
        # Ensure parent directory exists
        output_file.parent.mkdir(parents=True, exist_ok=True)

        # Convert to OrderedDict to maintain chronological order
        # Sort years chronologically using the year_sort_key function
        sorted_years = sorted(data.keys(), key=year_sort_key)
        json_data: OrderedDict[str, Dict[str, List[str]]] = OrderedDict()

        for year in sorted_years:
            json_data[year] = dict(data[year])

        with open(output_file, "w", encoding="utf-8") as out_file:
            json.dump(json_data, out_file, ensure_ascii=False, indent=2)

    def extract_and_save(self, output_file: Path = NAMES_FILE) -> None:
        """
        Extract names and save them to file.

        Args:
            output_file: Path to save the output file.
        """
        extracted_data: ExtractedNamesCollection = self.extract_all()
        self.save_to_file(extracted_data, output_file)

        # Print summary
        total_years: int = len(extracted_data)
        total_names: int = sum(len(year_data.names)
                               for year_data in extracted_data.values())
        total_part_of: int = sum(len(year_data.part_of)
                                 for year_data in extracted_data.values())

        print(f"Names extracted and saved to {output_file}")
        print(f"Summary: {total_years} years processed")
        print(f"{total_names} unique names")
        print(f"{total_part_of} unique part_of values")


def extract_names(output_file: Path = NAMES_FILE) -> None:
    """
    Convenience function to extract names from cleaned GeoJSON files.

    Args:
        output_file: Path to save the output file.
    """
    extractor = NamesExtractor()
    extractor.extract_and_save(output_file)


def main() -> None:
    """Main function to extract unique NAME and PART_OF values per year."""
    # Ensure report directory exists
    REPORT_DIR.mkdir(exist_ok=True)

    extract_names()


if __name__ == "__main__":
    main()
