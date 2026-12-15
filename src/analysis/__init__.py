"""Paquete de analisis estadistico y discusion (responsabilidad de I5)."""

from .plots import generate_comparison_plots
from .statistics import calculate_statistics, load_results
from .tables import generate_comparison_tables

__all__ = [
    "load_results",
    "calculate_statistics",
    "generate_comparison_tables",
    "generate_comparison_plots",
]
