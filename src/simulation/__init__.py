"""Paquete de simulacion termica (responsabilidad de I1).

Exporta la interfaz publica acordada en ``contracts/interfaces.md``.
"""

from .initial_conditions import central_hot_region, uniform_field
from .obstacles import generate_obstacles
from .simulator import HeatSimulator, update_temperature

__all__ = [
    "HeatSimulator",
    "update_temperature",
    "generate_obstacles",
    "central_hot_region",
    "uniform_field",
]
