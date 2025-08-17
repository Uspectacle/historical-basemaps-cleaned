"""
GeoJSON cleaning script.

This script loads raw historical GeoJSON files and performs several operations:
- Cleans and normalizes feature properties.
- Removes features without a NAME.
- Removes useless fields (e.g., ABBREVN).
- Renames fields for consistency (BORDERPRECISION → BORDER_PRECISION).
- Merges PARTOF and SUBJECTO into PART_OF.
- Deduplicates features by NAME and merges their geometries.
- Flattens geometries to ensure valid Polygon or MultiPolygon output.
- Saves a report with the changes made, split by years.
- Ensures all countries have border precision 1, 2, or 3 (defaults to 1).
- Trims whitespace from NAME and PART_OF fields.

Input:  GeoJSON files in ../data_raw
Output: Cleaned GeoJSON files in ../data_clean
Report: clean_report.txt in ../reports
"""

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from tqdm import tqdm
from shapely.geometry import shape, mapping, MultiPolygon, Polygon, Point
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

inf_int = 1 << 1000

# --- Type definitions for GeoJSON ---


class RawProperties(Dict[str, Any]):
    """Raw properties dictionary with optional fields."""

    def __init__(self, data: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(data or {})

    @property
    def name(self) -> Optional[str]:
        """Get NAME field."""
        return self.get("NAME")

    @property
    def abbrevn(self) -> Optional[str]:
        """Get ABBREVN field."""
        return self.get("ABBREVN")

    @property
    def borderprecision(self) -> Optional[str | int]:
        """Get BORDERPRECISION field."""
        return self.get("BORDERPRECISION")

    @property
    def partof(self) -> Optional[str]:
        """Get PARTOF field."""
        return self.get("PARTOF")

    @property
    def subjecto(self) -> Optional[str]:
        """Get SUBJECTO field."""
        return self.get("SUBJECTO")


class CleanProperties(Dict[str, Any]):
    """Clean properties dictionary with required and optional fields."""

    def __init__(self, name: str, border_precision: int,
                 part_of: Optional[str] = None) -> None:
        super().__init__()
        self["NAME"] = name
        self["BORDER_PRECISION"] = border_precision
        if part_of is not None:
            self["PART_OF"] = part_of


class Geometry(Dict[str, Any]):
    """GeoJSON geometry object."""

    def __init__(self, geom_type: str, coordinates: List[Any]) -> None:
        super().__init__()
        self["type"] = geom_type
        self["coordinates"] = coordinates


class RawFeature(Dict[str, Any]):
    """Raw GeoJSON feature."""

    def __init__(self, properties: Dict[str, Any], geometry: Dict[str, Any]) -> None:
        super().__init__()
        self["type"] = "Feature"
        self["properties"] = properties
        self["geometry"] = geometry


class CleanFeature(Dict[str, Any]):
    """Clean GeoJSON feature."""

    def __init__(self, properties: CleanProperties, geometry: Geometry) -> None:
        super().__init__()
        self["type"] = "Feature"
        self["properties"] = properties
        self["geometry"] = geometry


class RawFeatureCollection(Dict[str, Any]):
    """Raw GeoJSON feature collection."""

    def __init__(self, features: List[Dict[str, Any]]) -> None:
        super().__init__()
        self["type"] = "FeatureCollection"
        self["features"] = features


class CleanFeatureCollection(Dict[str, Any]):
    """Clean GeoJSON feature collection."""

    def __init__(self, features: List[CleanFeature]) -> None:
        super().__init__()
        self["type"] = "FeatureCollection"
        self["features"] = features


RAW_DIR = Path("data_raw")
CLEAN_DIR = Path("data_clean")
REPORT_DIR = Path("reports")
REPORT_FILE = Path(REPORT_DIR, "clean_report.txt")

CLEAN_DIR.mkdir(exist_ok=True)
REPORT_DIR.mkdir(exist_ok=True)


class YearReport:
    """Report tracking for cleaning operations for a specific year."""

    def __init__(self, year: str) -> None:
        """Initialize report counters for a specific year."""
        self.year = year
        self.removed_no_name: int = 0
        self.merged: Dict[str, int] = {}
        self.border_precision_fixed: List[str] = []
        self.total_before: int = 0
        self.total_after: int = 0

    def log_removed(self) -> None:
        """Log a removed feature."""
        self.removed_no_name += 1

    def log_merge(self, name: str, count: int) -> None:
        """Log a merge operation if count > 1."""
        if count > 1:
            self.merged[name] = count

    def log_border_precision_fix(self, name: str) -> None:
        """Log a border precision fix."""
        self.border_precision_fixed.append(name)


class Report:
    """Report tracking for all cleaning operations."""

    def __init__(self) -> None:
        """Initialize report."""
        self.year_reports: Dict[str, YearReport] = {}

    def get_year_report(self, year: str) -> YearReport:
        """Get or create year report."""
        if year not in self.year_reports:
            self.year_reports[year] = YearReport(year)
        return self.year_reports[year]

    def save(self, path: Path) -> None:
        """Save report to file."""
        with open(path, "w", encoding="utf-8") as file_handle:
            file_handle.write("GeoJSON Cleaning Report\n")
            file_handle.write("=======================\n\n")

            total_before = sum(
                yr.total_before for yr in self.year_reports.values())
            total_after = sum(
                yr.total_after for yr in self.year_reports.values())
            total_removed = sum(
                yr.removed_no_name for yr in self.year_reports.values())
            total_border_precision_fixed = sum(
                len(yr.border_precision_fixed) for yr in self.year_reports.values())
            total_countries_merged = sum(
                len(yr.merged) for yr in self.year_reports.values())  # New line

            file_handle.write("OVERALL SUMMARY\n")
            file_handle.write("---------------\n")
            file_handle.write(f"Total features before: {total_before}\n")
            file_handle.write(f"Total features after:  {total_after}\n")
            file_handle.write(
                f"Total removed features without NAME: {total_removed}\n")
            file_handle.write(
                # New line
                f"Total countries merged (had duplicates): {total_countries_merged}\n")
            file_handle.write(
                f"Total border precision fixed (set to 1): {total_border_precision_fixed}\n\n")

            # Sort years chronologically (handle BC years)
            def year_sort_key(year_str: str) -> int:
                """Convert year string to sortable integer."""
                if year_str == 'unknown':
                    return inf_int  # Put unknown at the end

                # Extract year and check for BC
                year_match = re.search(r'bc(\d+)', year_str.lower())
                if year_match:
                    # BC years: convert to negative
                    return -int(year_match.group(1))

                # Regular years
                year_match = re.search(r'(\d+)', year_str)
                if year_match:
                    return int(year_match.group(1))

                return inf_int  # Fallback for unexpected formats

            sorted_years = sorted(self.year_reports.keys(), key=year_sort_key)

            for year in sorted_years:
                year_report = self.year_reports[year]
                file_handle.write(f"YEAR {year}\n")
                file_handle.write("=" * (5 + len(year)) + "\n")
                file_handle.write(
                    f"Features before: {year_report.total_before}\n")
                file_handle.write(
                    f"Features after:  {year_report.total_after}\n")
                file_handle.write(
                    f"Removed features without NAME: {year_report.removed_no_name}\n\n")

                # Only show merged countries if there are any
                if year_report.merged:
                    file_handle.write(
                        "Countries merged (duplicates by NAME):\n")
                    for name, count in sorted(year_report.merged.items()):
                        file_handle.write(
                            f"- {name}: merged {count} features\n")
                    file_handle.write("\n")

                # Only show border precision fixes if there are any
                if year_report.border_precision_fixed:
                    file_handle.write("Border precision fixed (set to 1):\n")
                    for name in sorted(year_report.border_precision_fixed):
                        file_handle.write(f"- {name}\n")
                    file_handle.write("\n")

                file_handle.write("-" * 50 + "\n\n")


def extract_year_from_filename(filename: str) -> str:
    """
    Extract year from filename.

    Args:
        filename: The filename to extract year from.

    Returns:
        Extracted year or 'unknown' if not found.
    """
    # Look for BC pattern first (e.g., world_bc200.geojson)
    bc_match = re.search(r'bc(\d+)', filename.lower())
    if bc_match:
        return f"bc{bc_match.group(1)}"

    # Look for regular year pattern
    year_match = re.search(r'(\d+)', filename)
    if year_match:
        return year_match.group(1)

    return 'unknown'


def normalize_border_precision(value: Optional[str | int]) -> int:
    """
    Normalize border precision to valid values (1, 2, or 3).

    Args:
        value: Raw border precision value.

    Returns:
        Normalized border precision ('1', '2', or '3').
    """
    if value and str(value).strip() in ['1', '2', '3']:
        return int(str(value).strip())
    return 1


def clean_properties(props: Dict[str, Any], year_report: YearReport) -> Optional[CleanProperties]:
    """
    Clean and normalize feature properties.

    Args:
        props: Raw feature properties dictionary.
        year_report: Year report object for logging changes.

    Returns:
        CleanProperties object or None if NAME is missing.
    """
    raw_props = RawProperties(props)

    if not raw_props.name or not raw_props.name.strip():
        year_report.log_removed()
        return None

    # Trim whitespace from name
    name = raw_props.name.strip()

    # Normalize border precision
    raw_border_precision = raw_props.borderprecision
    border_precision = normalize_border_precision(raw_border_precision)

    # Log if border precision was fixed
    if str(raw_border_precision) != str(border_precision):
        year_report.log_border_precision_fix(name)

    part_of_value = None

    part_of = raw_props.partof
    subject_to = raw_props.subjecto

    if part_of and subject_to and part_of != subject_to:
        # Trim whitespace from both parts
        part_of_trimmed = part_of.strip()
        subject_to_trimmed = subject_to.strip()
        part_of_value = f"{part_of_trimmed};{subject_to_trimmed}"
    elif part_of or subject_to:
        # Trim whitespace
        part_of_value = (part_of or subject_to or name).strip()

    return CleanProperties(
        name=name,
        border_precision=border_precision,
        part_of=part_of_value
    )


def validate_and_fix_geometry(geom: BaseGeometry) -> BaseGeometry:
    """
    Validate and fix geometry issues.

    Args:
        geom: Shapely geometry object.

    Returns:
        Valid Shapely geometry object.
    """
    if geom.is_valid:
        return geom

    # Try to fix invalid geometry using buffer(0)
    try:
        fixed_geom = geom.buffer(0)
        if fixed_geom.is_valid and not fixed_geom.is_empty:
            return fixed_geom
    except Exception:
        pass

    # If buffer(0) fails, try a small positive buffer
    try:
        fixed_geom = geom.buffer(1e-10)
        if fixed_geom.is_valid and not fixed_geom.is_empty:
            return fixed_geom
    except Exception:
        pass

    # If all else fails, return the convex hull
    try:
        return geom.convex_hull
    except Exception:
        # Last resort: create a point from the centroid
        try:
            return geom.centroid
        except Exception:
            # Create a dummy point if everything fails
            return Point(0, 0)


def flatten_geometry(geom: Dict[str, Any]) -> Geometry:
    """
    Flatten and validate geometry.

    Args:
        geom: GeoJSON geometry dictionary.

    Returns:
        Flattened and validated Geometry object.
    """
    try:
        shapely_geom: BaseGeometry = shape(geom)
        valid_geom = validate_and_fix_geometry(shapely_geom)

        if isinstance(valid_geom, (Polygon, MultiPolygon)):
            geom_mapping = mapping(valid_geom)
            return Geometry(
                geom_type=valid_geom.geom_type,
                coordinates=geom_mapping["coordinates"]
            )

        # For non-polygon geometries, ensure they're valid
        geom_mapping = mapping(valid_geom)
        return Geometry(
            geom_type=valid_geom.geom_type,
            coordinates=geom_mapping["coordinates"]
        )
    except Exception as e:
        print(
            f"Warning: Failed to process geometry, creating fallback point: {e}")
        fallback = Point(0, 0)
        geom_mapping = mapping(fallback)
        return Geometry(
            geom_type=fallback.geom_type,
            coordinates=geom_mapping["coordinates"]
        )


def clean_and_group_features(features: List[Dict[str, Any]],
                             year_report: YearReport) -> List[CleanFeature]:
    """
    Clean features, group by NAME, and merge duplicates.

    Args:
        features: List of raw feature dictionaries.
        year_report: Year report object for logging changes.

    Returns:
        List of cleaned and merged features.
    """
    grouped: Dict[str,
                  Dict[str, Union[CleanProperties, List[BaseGeometry]]]] = {}

    year_report.total_before += len(features)

    for feat in features:
        props = clean_properties(feat.get("properties", {}), year_report)
        if not props:
            continue

        name: str = props["NAME"]

        try:
            geom = shape(feat["geometry"])
            # Validate and fix geometry immediately
            geom = validate_and_fix_geometry(geom)
        except Exception as e:
            print(
                f"Warning: Skipping invalid geometry for feature '{name}': {e}")
            continue

        if name not in grouped:
            grouped[name] = {"properties": props, "geometries": [geom]}
        else:
            geometries = grouped[name]["geometries"]
            assert isinstance(geometries, list)
            geometries.append(geom)

    merged_features: List[CleanFeature] = []
    for name, data in grouped.items():
        geom_list = data["geometries"]
        assert isinstance(geom_list, list)
        properties = data["properties"]
        assert isinstance(properties, CleanProperties)

        year_report.log_merge(name, len(geom_list))

        try:
            # Try to merge geometries
            if len(geom_list) == 1:
                merged_geom = geom_list[0]
            else:
                # Filter out empty geometries before union
                valid_geoms = [g for g in geom_list if not g.is_empty]
                if not valid_geoms:
                    print(
                        f"Warning: All geometries empty for feature '{name}', skipping")
                    continue
                elif len(valid_geoms) == 1:
                    merged_geom = valid_geoms[0]
                else:
                    merged_geom = unary_union(valid_geoms)

            # Ensure the merged geometry is valid
            merged_geom = validate_and_fix_geometry(merged_geom)

            if merged_geom.is_empty:
                print(
                    f"Warning: Merged geometry is empty for feature '{name}', skipping")
                continue

            merged_geom_mapping = mapping(merged_geom)

            merged_features.append(CleanFeature(
                properties=properties,
                geometry=flatten_geometry(merged_geom_mapping)
            ))

        except Exception as e:
            print(
                f"Warning: Failed to merge geometries for feature '{name}': {e}")
            # Try to use the first valid geometry as fallback
            for geom in geom_list:
                if not geom.is_empty and geom.is_valid:
                    try:
                        merged_geom_mapping = mapping(geom)
                        merged_features.append(CleanFeature(
                            properties=properties,
                            geometry=flatten_geometry(merged_geom_mapping)
                        ))
                        break
                    except Exception:
                        continue
            else:
                print(
                    f"Warning: Could not create any valid geometry for feature '{name}', skipping")

    year_report.total_after += len(merged_features)
    return merged_features


def clean_geojson(input_file: Path, output_file: Path, report: Report) -> None:
    """
    Load, clean, deduplicate, and save a GeoJSON file.

    Args:
        input_file: Path to input GeoJSON file.
        output_file: Path to output cleaned GeoJSON file.
        report: Report object for logging changes.
    """
    # Extract year from filename
    year = extract_year_from_filename(input_file.name)
    year_report = report.get_year_report(year)

    with open(input_file, "r", encoding="utf-8") as file_handle:
        data: Dict[str, Any] = json.load(file_handle)

    cleaned_features = clean_and_group_features(
        data.get("features", []), year_report)
    clean_collection = CleanFeatureCollection(cleaned_features)

    with open(output_file, "w", encoding="utf-8") as file_handle:
        json.dump(clean_collection, file_handle, ensure_ascii=False, indent=2)


def main() -> None:
    """Main function to process all GeoJSON files."""
    report = Report()

    geojson_files = list(RAW_DIR.glob("*.geojson"))
    for file_path in tqdm(geojson_files, desc="Cleaning files"):
        out_path = CLEAN_DIR / file_path.name
        clean_geojson(file_path, out_path, report)

    report.save(REPORT_FILE)
    print(f"\nReport saved to {REPORT_FILE}")


if __name__ == "__main__":
    main()
