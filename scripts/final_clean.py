"""
Final cleaning script for corrected GeoJSON files.

This script loads GeoJSON files from the 'data_corrected' directory and performs:
- Trims whitespace from 'NAME' and 'PART_OF' fields.
- Deduplicates features by 'NAME' and merges their geometries,
  similar to the initial clean_geojson.py script.

Input:  GeoJSON files in ../data_corrected
Output: Final GeoJSON files in ../data_final
Report: final_clean_report.txt in ../reports
"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from tqdm import tqdm
from shapely.geometry import shape, mapping
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

# Import constants and utility functions from existing scripts
from scripts.constants import CORRECTED_DIR, FINAL_DIR, REPORT_DIR, FINAL_CLEAN_REPORT_FILE
from scripts.reports import Report, YearReport
from scripts.geo_types import CleanFeature, CleanFeatureCollection, CleanProperties, Geometry
from scripts.utils import extract_year_from_filename, validate_and_fix_geometry


def setup_directories() -> None:
    """Create necessary directories if they don't exist."""
    FINAL_DIR.mkdir(exist_ok=True)
    REPORT_DIR.mkdir(exist_ok=True)


def clean_and_group_features_final(
    features: List[Dict[str, Any]],
    year_report: YearReport
) -> List[CleanFeature]:
    """
    Clean features (trimming), group by NAME, and merge duplicates.
    This function is adapted from clean_geojson.py's clean_and_group_features.

    Args:
        features: List of feature dictionaries from the corrected data.
        year_report: Year report object for logging changes.

    Returns:
        List of cleaned and merged features.
    """
    grouped: Dict[str,
                  Dict[str, Union[CleanProperties, List[BaseGeometry]]]] = {}

    year_report.total_before += len(features)

    for feat in features:
        properties_data = feat.get("properties", {})
        name: Optional[str] = properties_data.get("NAME")
        part_of: Optional[str] = properties_data.get("PART_OF")

        # Trim NAME and PART_OF
        if name:
            name = name.strip()
            properties_data["NAME"] = name
        else:
            year_report.log_removed()  # Log as removed if NAME is missing after trim
            continue  # Skip features without a name

        if part_of:
            part_of = part_of.strip()
            properties_data["PART_OF"] = part_of

        # Create a CleanProperties object from the cleaned properties
        # This assumes CleanProperties can handle direct dictionary input
        # and has the necessary fields.
        try:
            props = CleanProperties(
                name=name,
                border_precision=properties_data.get("BORDER_PRECISION", 1),
                part_of=part_of
            )
        except Exception as e:
            print(
                f"Warning: Could not create CleanProperties for {name}: {e}. Skipping feature.")
            continue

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

        # Log merge if there were multiple geometries for this name
        if len(geom_list) > 1:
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

            # Ensure the output Geometry matches the expected structure from geo_types.py
            final_geometry = Geometry(
                geom_type=merged_geom.geom_type,
                coordinates=merged_geom_mapping["coordinates"]
            )

            merged_features.append(CleanFeature(
                properties=properties,
                geometry=final_geometry
            ))

        except Exception as e:
            print(
                f"Warning: Failed to merge geometries for feature '{name}': {e}")
            # Try to use the first valid geometry as fallback
            for geom in geom_list:
                if not geom.is_empty and geom.is_valid:
                    try:
                        merged_geom_mapping = mapping(geom)
                        # Ensure the output Geometry matches the expected structure
                        fallback_geometry = Geometry(
                            geom_type=geom.geom_type,
                            coordinates=merged_geom_mapping["coordinates"]
                        )
                        merged_features.append(CleanFeature(
                            properties=properties,
                            geometry=fallback_geometry
                        ))
                        break
                    except Exception:
                        continue
            else:
                print(
                    f"Warning: Could not create any valid geometry for feature '{name}', skipping")

    year_report.total_after += len(merged_features)
    return merged_features


def final_clean_geojson(input_file: Path, output_file: Path, report: Report) -> None:
    """
    Load, clean (trim/merge), and save a GeoJSON file.

    Args:
        input_file: Path to input GeoJSON file (from data_corrected).
        output_file: Path to output final cleaned GeoJSON file.
        report: Report object for logging changes.
    """
    # Extract year from filename
    year = extract_year_from_filename(input_file.name)
    year_report = report.get_year_report(year)

    with open(input_file, "r", encoding="utf-8") as file_handle:
        data: Dict[str, Any] = json.load(file_handle)

    cleaned_features = clean_and_group_features_final(
        data.get("features", []), year_report)
    clean_collection = CleanFeatureCollection(cleaned_features)

    with open(output_file, "w", encoding="utf-8") as file_handle:
        json.dump(clean_collection, file_handle, ensure_ascii=False, indent=2)


def main() -> None:
    """Main function to process all GeoJSON files in data_corrected."""
    setup_directories()

    report = Report()

    geojson_files = list(CORRECTED_DIR.glob("*.geojson"))

    if not geojson_files:
        print(f"No GeoJSON files found in {CORRECTED_DIR}.")
        print("Please ensure you've run apply_corrections.py first.")
        return

    for file_path in tqdm(geojson_files, desc="Applying final cleaning"):
        out_path = FINAL_DIR / file_path.name
        final_clean_geojson(file_path, out_path, report)

    report.save(FINAL_CLEAN_REPORT_FILE)
    print(f"\nFinal cleaning report saved to {FINAL_CLEAN_REPORT_FILE}")


if __name__ == "__main__":
    main()
