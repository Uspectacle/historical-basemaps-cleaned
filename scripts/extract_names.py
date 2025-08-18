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

from tqdm import tqdm

from scripts.constants import CLEAN_DIR, REPORT_DIR, NAMES_FILE
from scripts.utils import extract_year_from_filename


class NamesExtractor:
    """Extracts unique NAME and PART_OF values per year from cleaned GeoJSON files."""

    def __init__(self) -> None:
        """Initialize the extractor."""
        self.year_data: Dict[str, Dict[str, Set[str]]] = {}

    def process_file(self, file_path: Path) -> None:
        """
        Process a single GeoJSON file and extract names.

        Args:
            file_path: Path to the GeoJSON file to process.
        """
        year = extract_year_from_filename(file_path.name)

        if year not in self.year_data:
            self.year_data[year] = {"NAME": set(), "PART_OF": set()}

        with open(file_path, "r", encoding="utf-8") as file_handle:
            data: Dict[str, Any] = json.load(file_handle)

        for feature in data.get("features", []):
            props: Dict[str, Any] = feature.get("properties", {})

            name = props.get("NAME")
            if name:
                self.year_data[year]["NAME"].add(str(name))

            part_of = props.get("PART_OF")
            if part_of:
                self.year_data[year]["PART_OF"].add(str(part_of))

    def extract_all(self) -> Dict[str, Dict[str, List[str]]]:
        """
        Extract names from all GeoJSON files in the clean directory.

        Returns:
            Dictionary with years as keys and NAME/PART_OF lists as values.
        """
        geojson_files = list(CLEAN_DIR.glob("*.geojson"))

        for file_path in tqdm(geojson_files, desc="Extracting names"):
            self.process_file(file_path)

        # Convert sets to sorted lists
        output_data: Dict[str, Dict[str, List[str]]] = {}
        for year, values in self.year_data.items():
            output_data[year] = {
                "NAME": sorted(values["NAME"]),
                "PART_OF": sorted(values["PART_OF"]),
            }

        return output_data

    def save_to_file(self, data: Dict[str, Dict[str, List[str]]],
                     output_file: Path = NAMES_FILE) -> None:
        """
        Save extracted names to a JSON file.

        Args:
            data: The extracted names data.
            output_file: Path to save the output file.
        """
        with open(output_file, "w", encoding="utf-8") as out_file:
            json.dump(data, out_file, ensure_ascii=False, indent=2)

    def extract_and_save(self, output_file: Path = NAMES_FILE) -> None:
        """
        Extract names and save them to file.

        Args:
            output_file: Path to save the output file.
        """
        data = self.extract_all()
        self.save_to_file(data, output_file)
        print(f"Names saved to {output_file}")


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
