"""
Report generation classes for the GeoJSON cleaning script.
"""

import re

from pathlib import Path
from typing import Dict, List

from scripts.constants import INF_INT


def year_sort_key(year_str: str) -> int:
    """
    Convert year string to sortable integer.

    Args:
        year_str: Year string to convert.

    Returns:
        Sortable integer representation of the year.
    """
    if year_str == 'unknown':
        return INF_INT  # Put unknown at the end

    # Extract year and check for BC
    year_match = re.search(r'bc(\d+)', year_str.lower())
    if year_match:
        # BC years: convert to negative
        return -int(year_match.group(1))

    # Regular years
    year_match = re.search(r'(\d+)', year_str)
    if year_match:
        return int(year_match.group(1))

    return INF_INT  # Fallback for unexpected formats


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
                len(yr.merged) for yr in self.year_reports.values())

            file_handle.write("OVERALL SUMMARY\n")
            file_handle.write("---------------\n")
            file_handle.write(f"Total features before: {total_before}\n")
            file_handle.write(f"Total features after:  {total_after}\n")
            file_handle.write(
                f"Total removed features without NAME: {total_removed}\n")
            file_handle.write(
                f"Total countries merged (had duplicates): {total_countries_merged}\n")
            file_handle.write(
                f"Total border precision fixed (set to 1): {total_border_precision_fixed}\n\n")

            # Sort years chronologically (handle BC years)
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
