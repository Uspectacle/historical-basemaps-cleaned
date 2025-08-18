"""
Type definitions for this project data structures.
"""

from typing import Any, Dict, List, Optional, Union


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
    def borderprecision(self) -> Optional[Union[str, int]]:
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

    @property
    def name(self) -> str:
        """Get NAME field."""
        return self["NAME"]

    @property
    def border_precision(self) -> int:
        """Get BORDER_PRECISION field."""
        return self["BORDER_PRECISION"]

    @property
    def part_of(self) -> Optional[str]:
        """Get PART_OF field."""
        return self.get("PART_OF")


class CorrectionEntry(Dict[str, Optional[str]]):
    """Single correction entry with rename_to and include_in fields."""

    def __init__(self, rename_to: Optional[str] = None,
                 include_in: Optional[str] = None) -> None:
        super().__init__()
        if rename_to is not None:
            self["rename_to"] = rename_to
        if include_in is not None:
            self["include_in"] = include_in

    @property
    def rename_to(self) -> Optional[str]:
        """Get rename_to field."""
        return self.get("rename_to")

    @property
    def include_in(self) -> Optional[str]:
        """Get include_in field."""
        return self.get("include_in")


class YearCorrections(Dict[str, CorrectionEntry]):
    """Corrections for a specific year, mapping feature names to corrections."""

    def __init__(self, data: Optional[Dict[str, Dict[str, Optional[str]]]] = None) -> None:
        super().__init__()
        if data:
            for name, correction_data in data.items():
                self[name] = CorrectionEntry(
                    rename_to=correction_data.get("rename_to"),
                    include_in=correction_data.get("include_in")
                )

    def get_correction(self, name: str) -> Optional[CorrectionEntry]:
        """Get correction for a specific feature name."""
        return self.get(name)


class CorrectionMap(Dict[str, YearCorrections]):
    """Complete correction map, mapping years to their corrections."""

    def __init__(
        self,
        data: Optional[Dict[str, Dict[str, Dict[str, Optional[str]]]]] = None
    ) -> None:
        super().__init__()
        if data:
            for year, year_data in data.items():
                self[year] = YearCorrections(year_data)

    def get_year_corrections(self, year: str) -> YearCorrections:
        """Get corrections for a specific year."""
        return self.get(year, YearCorrections())


class ExtractedNames(Dict[str, List[str]]):
    """Extracted names for a specific category (NAME or PART_OF)."""

    def __init__(self, names: Optional[List[str]] = None) -> None:
        super().__init__()
        if names:
            self.extend(names)

    def extend(self, names: List[str]) -> None:
        """Add names to the collection."""
        for name in names:
            if name not in self:
                self[name] = []


class YearExtractedData(Dict[str, List[str]]):
    """Extracted names data for a specific year."""

    def __init__(self, names: Optional[List[str]] = None,
                 part_of: Optional[List[str]] = None) -> None:
        super().__init__()
        self["NAME"] = names or []
        self["PART_OF"] = part_of or []

    @property
    def names(self) -> List[str]:
        """Get NAME list."""
        return self["NAME"]

    @property
    def part_of(self) -> List[str]:
        """Get PART_OF list."""
        return self["PART_OF"]

    def add_name(self, name: str) -> None:
        """Add a name if not already present."""
        if name not in self["NAME"]:
            self["NAME"].append(name)

    def add_part_of(self, part_of: str) -> None:
        """Add a PART_OF value if not already present."""
        if part_of not in self["PART_OF"]:
            self["PART_OF"].append(part_of)


class ExtractedNamesCollection(Dict[str, YearExtractedData]):
    """Complete collection of extracted names across all years."""

    def __init__(self, data: Optional[Dict[str, Dict[str, List[str]]]] = None) -> None:
        super().__init__()
        if data:
            for year, year_data in data.items():
                self[year] = YearExtractedData(
                    names=year_data.get("NAME", []),
                    part_of=year_data.get("PART_OF", [])
                )

    def get_year_data(self, year: str) -> YearExtractedData:
        """Get extracted data for a specific year."""
        if year not in self:
            self[year] = YearExtractedData()
        return self[year]

    def add_name_for_year(self, year: str, name: str) -> None:
        """Add a name for a specific year."""
        year_data = self.get_year_data(year)
        year_data.add_name(name)

    def add_part_of_for_year(self, year: str, part_of: str) -> None:
        """Add a PART_OF value for a specific year."""
        year_data = self.get_year_data(year)
        year_data.add_part_of(part_of)


class Geometry(Dict[str, Any]):
    """GeoJSON geometry object."""

    def __init__(self, geom_type: str, coordinates: List[Any]) -> None:
        super().__init__()
        self["type"] = geom_type
        self["coordinates"] = coordinates


class RawFeature(Dict[str, Any]):
    """Raw GeoJSON feature."""

    def __init__(self, properties: RawProperties, geometry: Geometry) -> None:
        super().__init__()
        self["type"] = "Feature"
        self["properties"] = properties
        self["geometry"] = geometry

    @property
    def properties(self) -> RawProperties:
        """Get feature properties."""
        return RawProperties(self.get("properties", {}))

    @property
    def geometry(self) -> Geometry:
        """Get feature geometry."""
        geom_data = self.get("geometry", {})
        return Geometry(
            geom_type=geom_data.get("type", ""),
            coordinates=geom_data.get("coordinates", [])
        )


class CleanFeature(Dict[str, Any]):
    """Clean GeoJSON feature."""

    def __init__(self, properties: CleanProperties, geometry: Geometry) -> None:
        super().__init__()
        self["type"] = "Feature"
        self["properties"] = properties
        self["geometry"] = geometry

    @property
    def properties(self) -> CleanProperties:
        """Get feature properties."""
        props_data = self.get("properties", {})
        return CleanProperties(
            name=props_data.get("NAME", ""),
            border_precision=props_data.get("BORDER_PRECISION", 1),
            part_of=props_data.get("PART_OF")
        )

    @property
    def geometry(self) -> Geometry:
        """Get feature geometry."""
        geom_data = self.get("geometry", {})
        return Geometry(
            geom_type=geom_data.get("type", ""),
            coordinates=geom_data.get("coordinates", [])
        )


class RawFeatureCollection(Dict[str, Any]):
    """Raw GeoJSON feature collection."""

    def __init__(self, features: List[RawFeature]) -> None:
        super().__init__()
        self["type"] = "FeatureCollection"
        self["features"] = features

    @property
    def features(self) -> List[RawFeature]:
        """Get features list."""
        features_data = self.get("features", [])
        return [
            RawFeature(
                properties=RawProperties(f.get("properties", {})),
                geometry=Geometry(
                    geom_type=f.get("geometry", {}).get("type", ""),
                    coordinates=f.get("geometry", {}).get("coordinates", [])
                )
            )
            for f in features_data
        ]


class CleanFeatureCollection(Dict[str, Any]):
    """Clean GeoJSON feature collection."""

    def __init__(self, features: List[CleanFeature]) -> None:
        super().__init__()
        self["type"] = "FeatureCollection"
        self["features"] = features

    @property
    def features(self) -> List[CleanFeature]:
        """Get features list."""
        features_data = self.get("features", [])
        return [
            CleanFeature(
                properties=CleanProperties(
                    name=f.get("properties", {}).get("NAME", ""),
                    border_precision=f.get("properties", {}).get(
                        "BORDER_PRECISION", 1),
                    part_of=f.get("properties", {}).get("PART_OF")
                ),
                geometry=Geometry(
                    geom_type=f.get("geometry", {}).get("type", ""),
                    coordinates=f.get("geometry", {}).get("coordinates", [])
                )
            )
            for f in features_data
        ]
