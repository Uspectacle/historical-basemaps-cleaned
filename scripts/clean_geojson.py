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
from pathlib import Path
from typing import Any, Dict, List, Union

from tqdm import tqdm

from shapely.geometry import shape, mapping
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from scripts.constants import RAW_DIR, CLEAN_DIR, REPORT_DIR, REPORT_FILE
from scripts.reports import Report, YearReport
from scripts.geo_types import CleanFeature, CleanFeatureCollection, CleanProperties
from scripts.utils import clean_properties, extract_year_from_filename, flatten_geometry, validate_and_fix_geometry


def setup_directories() -> None:
    """Create necessary directories if they don't exist."""
    CLEAN_DIR.mkdir(exist_ok=True)
    REPORT_DIR.mkdir(exist_ok=True)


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
    setup_directories()

    report = Report()

    geojson_files = list(RAW_DIR.glob("*.geojson"))
    for file_path in tqdm(geojson_files, desc="Cleaning files"):
        out_path = CLEAN_DIR / file_path.name
        clean_geojson(file_path, out_path, report)

    report.save(REPORT_FILE)
    print(f"\nReport saved to {REPORT_FILE}")


if __name__ == "__main__":
    main()
