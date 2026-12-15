"""Validacion provisional (mock) para probar el flujo de I4 sin depender de I2.

IMPORTANTE: este modulo es una implementacion provisional de prueba. No es la
validacion definitiva, no sustituye a ``validation.validate_config`` y no debe
usarse como evidencia de validez fisica. Vive en ``fixtures/`` y debe
seleccionarse de forma explicita.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any


def mock_validate_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """Comprobacion estructural minima de una configuracion.

    Retorna el mismo diccionario que el contrato de ``validate_config``:
    ``valid``, ``errors``, ``warnings`` y ``derived_parameters`` con ``dx`` y
    ``r`` cuando pueden calcularse.
    """
    errors: list[str] = []
    warnings: list[str] = []
    derived: dict[str, float] = {}

    if not isinstance(config, Mapping):
        return {
            "valid": False,
            "errors": ["La configuracion debe ser un diccionario."],
            "warnings": [],
            "derived_parameters": {},
        }

    try:
        domain = config["domain"]
        grid = [int(v) for v in domain["grid_shape"]]
        size = [float(v) for v in domain["domain_size"]]
        if len(grid) != 3 or len(size) != 3 or any(v <= 0 for v in grid + size):
            raise ValueError("domain_size y grid_shape deben ser tridimensionales positivos.")
        dx_axes = [s / n for s, n in zip(size, grid)]
        dx = dx_axes[0]
        derived["dx"] = dx
        if any(abs(v - dx) > 1e-9 * max(1.0, dx) for v in dx_axes):
            errors.append("Las celdas no son cubicas.")
        D = float(config["physics"]["diffusivity"])
        dt = float(config["simulation"]["dt"])
        if D <= 0.0 or dt <= 0.0:
            errors.append("diffusivity y dt deben ser positivos.")
        r = D * dt / (dx * dx)
        derived["r"] = r
        if r > 1.0 / 6.0 + 1e-12:
            errors.append(f"Configuracion inestable: r={r:.6g} > 1/6.")
        distribution = config["obstacles"]["distribution"]
        density = float(config["obstacles"]["density"])
        if not 0.0 <= density <= 1.0:
            errors.append("density debe estar en [0, 1].")
        if distribution not in ("none", "random", "ordered", "grouped"):
            errors.append("distribution no reconocida.")
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        errors.append(f"Configuracion incompleta o invalida: {exc}")

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "derived_parameters": derived,
    }
