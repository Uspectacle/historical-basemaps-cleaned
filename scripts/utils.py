"""
Utility functions for the GeoJSON cleaning script.
"""

import re
from typing import Any, Dict, Optional

from shapely.geometry import shape, mapping, MultiPolygon, Polygon, Point
from shapely.geometry.base import BaseGeometry

from scripts.constants import VALID_BORDER_PRECISION, DEFAULT_BORDER_PRECISION
from scripts.reports import YearReport
from scripts.geo_types import RawProperties, CleanProperties, Geometry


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
        Normalized border precision (1, 2, or 3).
    """
    if value and str(value).strip() in VALID_BORDER_PRECISION:
        return int(str(value).strip())
    return DEFAULT_BORDER_PRECISION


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

    part_of_clean = part_of.strip() if part_of else None
    subject_to_clean = subject_to.strip() if subject_to else None

    # Filter out values that match the name
    values = [v for v in [part_of_clean, subject_to_clean]
              if v and v != name]

    if len(values) == 2:
        if values[0] == values[1]:
            part_of_value = values[0]
        else:
            part_of_value = f"{values[0]};{values[1]}"
    elif len(values) == 1:
        part_of_value = values[0]
    else:
        part_of_value = name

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
