"""Paquete de metricas y diseno experimental (responsabilidad de I3)."""

from .spatial import (
    mean_squared_displacement,
    mean_temperature,
    mean_thermal_gradient,
    temperature_variance,
)
from .temporal import effective_diffusivity, homogenization_time
from .tracker import MetricsTracker

__all__ = [
    "mean_temperature",
    "temperature_variance",
    "mean_thermal_gradient",
    "mean_squared_displacement",
    "homogenization_time",
    "effective_diffusivity",
    "MetricsTracker",
]
