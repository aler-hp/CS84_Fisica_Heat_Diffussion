"""Paquete de validacion matematica y numerica (responsabilidad de I2)."""

from .analytical import analytical_solution, calculate_rmse
from .convergence import run_convergence_study
from .verification import (
    check_energy_conservation,
    check_obstacle_insulation,
    check_temperature_bounds,
    validate_config,
)

__all__ = [
    "validate_config",
    "analytical_solution",
    "calculate_rmse",
    "check_energy_conservation",
    "check_temperature_bounds",
    "check_obstacle_insulation",
    "run_convergence_study",
]
