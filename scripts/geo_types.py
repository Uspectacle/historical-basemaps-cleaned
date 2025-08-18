"""
Type definitions for GeoJSON data structures.
"""

from typing import Any, Dict, List, Optional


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
