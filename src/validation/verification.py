"""Verificacion de parametros y comprobaciones fisicas/numericas.

Autor de la implementacion definitiva: I2.
Estado en el repositorio base:
- ``validate_config``: implementacion provisional basica (estructura,
  celdas cubicas y condicion de estabilidad). I2 debe ampliarla y validarla
  con los datos de prueba disponibles.
- ``check_energy_conservation``, ``check_temperature_bounds`` y
  ``check_obstacle_insulation``: PLANTILLAS pendientes de I2.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

import numpy as np

SUPPORTED_SCHEMA_VERSION = "1.0"
ALLOWED_DISTRIBUTIONS = ("none", "random", "ordered", "grouped")
STOCHASTIC_DISTRIBUTIONS = ("random", "grouped")


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float, np.integer, np.floating))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _is_integer(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, np.integer)):
        return True
    return isinstance(value, (float, np.floating)) and float(value).is_integer()


def _section(
    config: Mapping[str, Any], name: str, errors: list[str]
) -> Mapping[str, Any]:
    value = config.get(name)
    if not isinstance(value, Mapping):
        errors.append(f"Falta la seccion '{name}' o no es un objeto JSON.")
        return {}
    return value


def _vector3(
    value: Any,
    name: str,
    errors: list[str],
    *,
    integer: bool = False,
    positive: bool = True,
) -> list[float] | None:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        errors.append(f"'{name}' debe ser una lista de tres elementos.")
        return None
    result: list[float] = []
    for item in value:
        if integer:
            if not _is_integer(item) or int(item) <= 0:
                errors.append(f"'{name}' debe contener enteros positivos.")
                return None
            result.append(float(int(item)))
        else:
            if not _is_number(item):
                errors.append(f"'{name}' debe contener numeros finitos.")
                return None
            number = float(item)
            if positive and number <= 0.0:
                errors.append(f"'{name}' debe contener valores positivos.")
                return None
            result.append(number)
    return result


def validate_config(config: Mapping[str, Any]) -> dict[str, Any]:
    """Valida una configuracion individual y calcula parametros derivados.

    Parametros
    ----------
    config:
        Diccionario con la estructura de ``contracts/input_example.json``.

    Retorna
    -------
    dict
        ``{"valid": bool, "errors": list[str], "warnings": list[str],
        "derived_parameters": {"dx": float, "dy": float, "dz": float,
        "r": float}}``. Los parametros derivados solo se incluyen si pueden
        calcularse. Nunca lanza excepciones por errores de contenido.

    Reglas comprobadas en la implementacion provisional
    ----------------------------------------------------
    - Secciones y tipos basicos presentes.
    - ``domain_size / grid_shape`` positivo, igual en x, y, z (celdas cubicas).
    - ``boundary_condition == "adiabatic"``.
    - ``dx``, ``r = D * dt / dx**2`` y ``r <= 1/6``.
    - Condicion inicial ``central_hot_region`` con temperaturas y tamano
      validos y region contenida en el dominio.
    - Obstaculos: distribucion permitida, densidad en ``[0, 1]``, semilla
      entera para distribuciones estocasticas (``ordered`` puede usar
      ``null``), proteccion booleana.
    - Evaluacion: umbrales positivos, intervalos enteros positivos y ventana
      de ajuste valida (``null`` o ``[t0, t1]`` con ``0 <= t0 < t1 <= max_time``).

    I2 debe ampliar estas comprobaciones (por ejemplo, validar propiedades
    fisicas de la region caliente frente al paso espacial) y documentar
    cualquier regla adicional en ``contracts/validation_spec.md``.
    """
    errors: list[str] = []
    warnings: list[str] = []
    derived: dict[str, float] = {}

    if not isinstance(config, Mapping):
        return {
            "valid": False,
            "errors": ["La configuracion debe ser un diccionario JSON."],
            "warnings": [],
            "derived_parameters": {},
        }

    if config.get("schema_version") != SUPPORTED_SCHEMA_VERSION:
        errors.append(
            f"'schema_version' debe ser '{SUPPORTED_SCHEMA_VERSION}'."
        )
    for field in ("experiment_id", "run_id"):
        value = config.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"'{field}' debe ser una cadena no vacia.")

    # ------------------------------------------------------------------ dominio
    domain = _section(config, "domain", errors)
    domain_size = _vector3(
        domain.get("domain_size"), "domain.domain_size", errors
    )
    grid_shape = _vector3(
        domain.get("grid_shape"),
        "domain.grid_shape",
        errors,
        integer=True,
    )
    dx: float | None = None
    dy: float | None = None
    dz: float | None = None
    if domain_size is not None and grid_shape is not None:
        dx_axes = [size / n for size, n in zip(domain_size, grid_shape)]
        dx, dy, dz = dx_axes
        derived["dx"] = float(f"{dx:.12g}")
        derived["dy"] = float(f"{dy:.12g}")
        derived["dz"] = float(f"{dz:.12g}")
        if not np.allclose(dx_axes, dx, rtol=1e-9, atol=1e-12):
            errors.append(
                "La implementacion actual exige celdas cubicas: "
                "domain_size / grid_shape debe coincidir en x, y, z "
                f"(dx={dx_axes[0]:.6g}, dy={dx_axes[1]:.6g}, dz={dx_axes[2]:.6g})."
            )

    # ------------------------------------------------------------------ fisica
    physics = _section(config, "physics", errors)
    D: float | None = None
    if "diffusivity" in physics:
        if _is_number(physics["diffusivity"]) and float(physics["diffusivity"]) > 0.0:
            D = float(physics["diffusivity"])
        else:
            errors.append("'physics.diffusivity' debe ser un numero positivo.")
    else:
        errors.append("Falta 'physics.diffusivity'.")
    if physics.get("boundary_condition") != "adiabatic":
        errors.append(
            "La implementacion actual solo soporta "
            "'physics.boundary_condition' == 'adiabatic'."
        )
    material = physics.get("material")
    if not isinstance(material, str) or not material.strip():
        warnings.append("'physics.material' no esta definido o esta vacio.")
    elif str(material).lower() != "copper":
        warnings.append(
            f"Material '{material}': revise que 'physics.diffusivity' "
            "corresponda al material indicado."
        )

    # --------------------------------------------------------------- simulacion
    simulation = _section(config, "simulation", errors)
    dt: float | None = None
    max_time: float | None = None
    if "dt" in simulation:
        if _is_number(simulation["dt"]) and float(simulation["dt"]) > 0.0:
            dt = float(simulation["dt"])
        else:
            errors.append("'simulation.dt' debe ser un numero positivo.")
    else:
        errors.append("Falta 'simulation.dt'.")
    if "max_time" in simulation:
        if _is_number(simulation["max_time"]) and float(simulation["max_time"]) > 0.0:
            max_time = float(simulation["max_time"])
        else:
            errors.append("'simulation.max_time' debe ser un numero positivo.")
    else:
        errors.append("Falta 'simulation.max_time'.")
    if not isinstance(simulation.get("stop_on_homogenization"), bool):
        errors.append("'simulation.stop_on_homogenization' debe ser booleano.")

    r: float | None = None
    if D is not None and dt is not None and dx is not None and dx > 0.0:
        r = D * dt / (dx * dx)
        derived["r"] = float(f"{r:.12g}")
        if r > 1.0 / 6.0 + 1e-12:
            errors.append(
                f"Configuracion inestable: r={r:.6g} supera el limite 1/6 "
                f"({1.0 / 6.0:.6g}). Reduzca dt o dx, o revise D."
            )
        elif r > 0.99 / 6.0:
            warnings.append(
                f"r={r:.6g} esta muy cerca del limite de estabilidad 1/6."
            )

    # ------------------------------------------------------ condicion inicial
    initial = _section(config, "initial_conditions", errors)
    if initial.get("type") != "central_hot_region":
        errors.append(
            "'initial_conditions.type' debe ser 'central_hot_region' en la "
            "implementacion actual."
        )
    ambient: float | None = None
    hot: float | None = None
    for name in ("ambient_temperature", "hot_temperature"):
        value = initial.get(name)
        if _is_number(value):
            if name == "ambient_temperature":
                ambient = float(value)
            else:
                hot = float(value)
        else:
            errors.append(
                f"'initial_conditions.{name}' debe ser un numero finito."
            )
    if ambient is not None and hot is not None and hot <= ambient:
        errors.append(
            "'initial_conditions.hot_temperature' debe ser mayor que "
            "'ambient_temperature'."
        )
    region_size = _vector3(
        initial.get("hot_region_size"), "initial_conditions.hot_region_size", errors
    )
    if (
        region_size is not None
        and domain_size is not None
        and any(size > length + 1e-12 for size, length in zip(region_size, domain_size))
    ):
        errors.append(
            "La region caliente ('hot_region_size') excede el dominio fisico."
        )
    if region_size is not None and dx is not None:
        if any(round(size / dx) < 1 for size in region_size):
            warnings.append(
                "Al menos una dimension de la region caliente es menor que dx; "
                "se usara una celda como minimo."
            )

    # ---------------------------------------------------------------- obstaculos
    obstacles = _section(config, "obstacles", errors)
    distribution = obstacles.get("distribution")
    if distribution not in ALLOWED_DISTRIBUTIONS:
        errors.append(
            "'obstacles.distribution' debe ser una de "
            f"{list(ALLOWED_DISTRIBUTIONS)}."
        )
    density: float | None = None
    if _is_number(obstacles.get("density")):
        density = float(obstacles["density"])
        if not 0.0 <= density <= 1.0:
            errors.append(
                "'obstacles.density' debe ser una fraccion en [0, 1] "
                "(no un porcentaje)."
            )
    else:
        errors.append("'obstacles.density' debe ser un numero finito.")
    seed = obstacles.get("seed")
    if seed is not None and (isinstance(seed, bool) or not _is_integer(seed)):
        errors.append("'obstacles.seed' debe ser un entero o null.")
    if distribution in STOCHASTIC_DISTRIBUTIONS and seed is None:
        errors.append(
            f"La distribucion '{distribution}' requiere una semilla entera "
            "('obstacles.seed')."
        )
    if distribution == "none" and density not in (None, 0.0):
        errors.append(
            "El caso base sin obstaculos exige 'obstacles.distribution' == "
            "'none' y 'obstacles.density' == 0.0."
        )
    if distribution in ("random", "ordered", "grouped") and density == 0.0:
        warnings.append(
            f"La distribucion '{distribution}' con densidad 0 genera una "
            "mascara sin obstaculos."
        )
    if not isinstance(obstacles.get("protect_hot_region"), bool):
        errors.append("'obstacles.protect_hot_region' debe ser booleano.")

    # ---------------------------------------------------------------- evaluacion
    evaluation = _section(config, "evaluation", errors)
    for name in ("homogenization_threshold", "temperature_range_threshold"):
        value = evaluation.get(name)
        if not (_is_number(value) and float(value) > 0.0):
            errors.append(f"'evaluation.{name}' debe ser un numero positivo.")
    for name in ("metric_interval_steps", "snapshot_interval_steps"):
        value = evaluation.get(name)
        if value is None and name == "snapshot_interval_steps":
            continue
        if not (_is_integer(value) and int(value) >= 1):
            errors.append(
                f"'evaluation.{name}' debe ser un entero positivo"
                + (" o null." if name == "snapshot_interval_steps" else ".")
            )
    fit_window = evaluation.get("effective_diffusivity_fit_window")
    if fit_window is not None:
        if (
            not isinstance(fit_window, (list, tuple))
            or len(fit_window) != 2
            or not all(_is_number(v) for v in fit_window)
        ):
            errors.append(
                "'evaluation.effective_diffusivity_fit_window' debe ser null "
                "o una lista [t_inicio, t_fin]."
            )
        else:
            t0, t1 = float(fit_window[0]), float(fit_window[1])
            if t0 < 0.0 or t0 >= t1:
                errors.append(
                    "'effective_diffusivity_fit_window' requiere "
                    "0 <= t_inicio < t_fin."
                )
            if max_time is not None and t1 > max_time + 1e-12:
                errors.append(
                    "'effective_diffusivity_fit_window' excede 'max_time'."
                )

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "derived_parameters": derived,
    }


def check_energy_conservation(
    initial_temperature: np.ndarray,
    final_temperature: np.ndarray,
    mask: np.ndarray | None = None,
    rtol: float = 1e-10,
    atol: float = 1e-8,
) -> dict[str, Any]:
    """Comprueba conservacion de la energia termica en celdas libres.

    Parametros
    ----------
    initial_temperature:
        Campo inicial en °C.
    final_temperature:
        Campo final en °C, misma forma que el inicial.
    mask:
        Mascara booleana opcional de obstaculos; ``True`` se excluye de la
        suma de energia.
    rtol, atol:
        Tolerancias relativa y absoluta para considerar conservada la suma.

    Retorna
    -------
    dict
        Debe incluir al menos ``{"passed": bool, "initial_sum": float,
        "final_sum": float, "absolute_error": float, "relative_error": float,
        "tolerance": float, "message": str}``.

    Raises
    ------
    NotImplementedError
        Pendiente de implementacion por I2.
    """
    # TODO(I2): sumar sobre celdas libres, comparar con tolerancias y documentar.
    raise NotImplementedError(
        "check_energy_conservation aun no esta implementado: responsabilidad de I2."
    )


def check_temperature_bounds(
    temperature: np.ndarray,
    initial_min: float,
    initial_max: float,
    mask: np.ndarray | None = None,
    atol: float = 1e-9,
) -> dict[str, Any]:
    """Comprueba que la temperatura permanece dentro de los limites termicos.

    Parametros
    ----------
    temperature:
        Campo termico a evaluar en °C.
    initial_min, initial_max:
        Temperaturas minima y maxima iniciales en °C.
    mask:
        Mascara booleana opcional de obstaculos; ``True`` se excluye.
    atol:
        Tolerancia absoluta para comparar con los limites.

    Retorna
    -------
    dict
        Debe incluir al menos ``{"passed": bool, "minimum": float,
        "maximum": float, "initial_min": float, "initial_max": float,
        "message": str}``.

    Raises
    ------
    NotImplementedError
        Pendiente de implementacion por I2.
    """
    # TODO(I2): comprobar minimum >= initial_min - atol y maximum <= initial_max + atol.
    raise NotImplementedError(
        "check_temperature_bounds aun no esta implementado: responsabilidad de I2."
    )


def check_obstacle_insulation(
    initial_temperature: np.ndarray,
    final_temperature: np.ndarray,
    mask: np.ndarray,
    atol: float = 1e-12,
) -> dict[str, Any]:
    """Comprueba el aislamiento de los obstaculos.

    Parametros
    ----------
    initial_temperature:
        Campo inicial en °C.
    final_temperature:
        Campo final en °C.
    mask:
        Mascara booleana de obstaculos (``True`` = bloqueada).
    atol:
        Tolerancia absoluta para las comprobaciones numericas.

    Retorna
    -------
    dict
        Debe incluir al menos ``{"passed": bool, "blocked_cells": int,
        "max_blocked_change": float, "message": str}``. I2 puede ampliar la
        verificacion (por ejemplo, ausencia de flujo a traves de la interfaz
        libre-bloqueada) manteniendo estas claves.

    Raises
    ------
    NotImplementedError
        Pendiente de implementacion por I2.
    """
    # TODO(I2): verificar que las celdas bloqueadas no cambian y que el
    # intercambio libre-bloqueado es nulo; documentar criterio en validation_spec.
    raise NotImplementedError(
        "check_obstacle_insulation aun no esta implementado: responsabilidad de I2."
    )
