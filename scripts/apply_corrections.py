"""
Correction script.

This script applies corrections from a JSON correction map
to the cleaned GeoJSON files.

Input:  GeoJSON files in ../data_clean
        correction_map.json in ../reports
Output: Corrected GeoJSON files in ../data_corrected
        corrections_report.txt in ../reports
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from tqdm import tqdm

from scripts.constants import (
    CLEAN_DIR, CORRECTED_DIR, CORRECTION_MAP_FILE,
    CORRECTIONS_REPORT_FILE, REPORT_DIR
)
from scripts.utils import extract_year_from_filename
from scripts.reports import year_sort_key
from scripts.geo_types import (
    CleanProperties, CorrectionMap, YearCorrections, CorrectionEntry
)


def setup_directories() -> None:
    """Create necessary directories if they don't exist."""
    CORRECTED_DIR.mkdir(exist_ok=True)
    REPORT_DIR.mkdir(exist_ok=True)


class CorrectionReport:
    """Track corrections applied for a given year."""

    def __init__(self, year: str) -> None:
        """
        Initialize correction report for a specific year.

        Args:
            year: The year this report tracks.
        """
        self.year: str = year
        self.renamed: List[str] = []
        self.part_of_changed: List[str] = []

    def log_rename(self, original: str, new: str) -> None:
        """
        Log a rename correction.

        Args:
            original: Original name.
            new: New name.
        """
        self.renamed.append(f"{original} → {new}")

    def log_part_of(self, name: str, new_parent: Optional[str]) -> None:
        """
        Log a PART_OF correction.

        Args:
            name: Name of the feature.
            new_parent: New parent name or None for independent.
        """
        if new_parent:
            self.part_of_changed.append(f"{name} → {new_parent}")
        else:
            self.part_of_changed.append(f"{name} → independent")

    def has_changes(self) -> bool:
        """Check if this report has any changes."""
        return bool(self.renamed or self.part_of_changed)


class CorrectionApplier:
    """Applies corrections to GeoJSON files based on correction map."""

    def __init__(self, correction_map_file: Path = CORRECTION_MAP_FILE) -> None:
        """
        Initialize the correction applier.

        Args:
            correction_map_file: Path to the correction map JSON file.
        """
        self.correction_map_file: Path = correction_map_file
        self.correction_map: CorrectionMap = CorrectionMap()
        self.reports: Dict[str, CorrectionReport] = {}

    def load_correction_map(self) -> None:
        """
        Load the correction map from JSON file.

        Raises:
            FileNotFoundError: If correction map file doesn't exist.
            json.JSONDecodeError: If correction map JSON is invalid.
        """
        if not self.correction_map_file.exists():
            raise FileNotFoundError(
                f"Correction map file not found: {self.correction_map_file}"
            )

        with open(self.correction_map_file, "r", encoding="utf-8") as file_handle:
            raw_data: Dict[str, Any] = json.load(file_handle)

        self.correction_map = CorrectionMap(raw_data)

    def _copy_file_unchanged(self, input_file: Path, output_file: Path) -> None:
        """
        Copy input file to output without changes.

        Args:
            input_file: Source file path.
            output_file: Destination file path.
        """
        with open(input_file, "r", encoding="utf-8") as in_file:
            geojson_data: Dict[str, Any] = json.load(in_file)
        with open(output_file, "w", encoding="utf-8") as out_file:
            json.dump(geojson_data, out_file, ensure_ascii=False, indent=2)

    def _apply_name_correction(
        self,
        properties: CleanProperties,
        correction: CorrectionEntry,
        report: CorrectionReport,
        current_name: str
    ) -> str:
        """
        Apply name correction if specified.

        Args:
            properties: Feature properties to modify.
            correction: Correction entry with rename_to field.
            report: Report to log changes to.
            current_name: Current name of the feature.

        Returns:
            Updated name (either original or renamed).
        """
        rename_to = correction.rename_to
        if rename_to and rename_to != current_name:
            properties["NAME"] = rename_to
            report.log_rename(current_name, rename_to)
            return rename_to
        return current_name

    def _apply_part_of_correction(
        self,
        properties: CleanProperties,
        correction: CorrectionEntry,
        report: CorrectionReport,
        name: str
    ) -> None:
        """
        Apply PART_OF correction if specified.

        Args:
            properties: Feature properties to modify.
            correction: Correction entry with include_in field.
            report: Report to log changes to.
            name: Name of the feature (for logging).
        """
        if "include_in" not in correction:
            return

        include_in = correction.include_in

        if include_in:
            properties["PART_OF"] = include_in
            report.log_part_of(name, include_in)
        elif "include_in" in correction:  # Explicitly set to None
            # Remove PART_OF if include_in is explicitly null
            if "PART_OF" in properties:
                del properties["PART_OF"]
            report.log_part_of(name, None)

    def apply_corrections_to_file(self, input_file: Path, output_file: Path) -> None:
        """
        Apply corrections to a single GeoJSON file.

        Args:
            input_file: Path to input GeoJSON file.
            output_file: Path to output corrected GeoJSON file.
        """
        year: str = extract_year_from_filename(input_file.name)
        year_corrections: YearCorrections = self.correction_map.get_year_corrections(
            year)

        with open(input_file, "r", encoding="utf-8") as file_handle:
            geojson_data: Dict[str, Any] = json.load(file_handle)

        # Skip processing if no corrections for this year
        if not year_corrections:
            self._copy_file_unchanged(input_file, output_file)
            return

        report: CorrectionReport = self.reports.setdefault(
            year, CorrectionReport(year))
        features: List[Dict[str, Any]] = geojson_data.get("features", [])

        for feature_data in features:
            properties_data: Dict[str, Any] = feature_data.get(
                "properties", {})

            properties = CleanProperties(
                name=str(properties_data.get("NAME", "")),
                border_precision=int(
                    properties_data.get("BORDER_PRECISION", 1)),
                part_of=properties_data.get("PART_OF") if properties_data.get("PART_OF") is not None
                else None
            )

            name: str = properties.name.strip() if properties.name else ""
            if not name:
                continue

            correction: Optional[CorrectionEntry] = year_corrections.get_correction(
                name)
            if not correction:
                continue

            # Apply name correction
            updated_name = self._apply_name_correction(
                properties, correction, report, name
            )

            # Apply PART_OF correction
            self._apply_part_of_correction(
                properties, correction, report, updated_name
            )

            # Update the original feature data
            feature_data["properties"] = dict(properties)

        # Save corrected file
        with open(output_file, "w", encoding="utf-8") as out_file:
            json.dump(geojson_data, out_file, ensure_ascii=False, indent=2)

    def apply_all_corrections(self) -> None:
        """Apply corrections to all GeoJSON files in the clean directory."""
        self.load_correction_map()

        geojson_files: List[Path] = list(CLEAN_DIR.glob("*.geojson"))

        if not geojson_files:
            print("No GeoJSON files found in clean directory.")
            return

        for file_path in tqdm(geojson_files, desc="Applying corrections"):
            output_path: Path = CORRECTED_DIR / file_path.name
            self.apply_corrections_to_file(file_path, output_path)

    def save_report(self, report_file: Path = CORRECTIONS_REPORT_FILE) -> None:
        """
        Save the corrections report to file.

        Args:
            report_file: Path to save the corrections report.
        """
        with open(report_file, "w", encoding="utf-8") as file_handle:
            file_handle.write("Corrections Report\n")
            file_handle.write("==================\n\n")

            total_renamed: int = sum(len(report.renamed)
                                     for report in self.reports.values())
            total_part_of_changed: int = sum(
                len(report.part_of_changed) for report in self.reports.values()
            )

            file_handle.write("OVERALL SUMMARY\n")
            file_handle.write("---------------\n")
            file_handle.write(f"Total renamed features: {total_renamed}\n")
            file_handle.write(
                f"Total PART_OF corrections: {total_part_of_changed}\n\n")

            # Sort years chronologically
            sorted_years: List[str] = sorted(
                self.reports.keys(), key=year_sort_key)

            for year in sorted_years:
                report: CorrectionReport = self.reports[year]

                if not report.has_changes():
                    continue

                file_handle.write(f"YEAR {year}\n")
                file_handle.write("=" * (5 + len(year)) + "\n")

                if report.renamed:
                    file_handle.write("Renamed:\n")
                    for rename in sorted(report.renamed):
                        file_handle.write(f"- {rename}\n")
                    file_handle.write("\n")

                if report.part_of_changed:
                    file_handle.write("PART_OF corrections:\n")
                    for part_of_change in sorted(report.part_of_changed):
                        file_handle.write(f"- {part_of_change}\n")
                    file_handle.write("\n")

                file_handle.write("-" * 50 + "\n\n")

            if not any(report.has_changes() for report in self.reports.values()):
                file_handle.write("No corrections were applied.\n")


def apply_corrections(
    correction_map_file: Path = CORRECTION_MAP_FILE,
    report_file: Path = CORRECTIONS_REPORT_FILE
) -> None:
    """
    Convenience function to apply corrections to cleaned GeoJSON files.

    Args:
        correction_map_file: Path to the correction map JSON file.
        report_file: Path to save the corrections report.
    """
    setup_directories()

    applier: CorrectionApplier = CorrectionApplier(correction_map_file)
    applier.apply_all_corrections()
    applier.save_report(report_file)

    print(f"Corrections applied. Report saved to {report_file}")


def main() -> None:
    """Main function to apply corrections."""
    apply_corrections()


if __name__ == "__main__":
    main()
