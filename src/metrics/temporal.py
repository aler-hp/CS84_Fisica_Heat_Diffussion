"""Métricas dependientes de series temporales."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np


def _finite_series(values: Sequence[float] | np.ndarray, name: str) -> np.ndarray:
    """Convierte una serie unidimensional no vacía de valores finitos."""
    try:
        series = np.asarray(values, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} debe ser una serie numérica finita.") from exc
    if series.ndim != 1 or series.size == 0 or not np.all(np.isfinite(series)):
        raise ValueError(f"{name} debe ser una serie unidimensional no vacía y finita.")
    return series


def _validate_time_order(times: np.ndarray) -> None:
    if np.any(np.diff(times) < 0.0):
        raise ValueError("times debe estar en orden ascendente.")


def homogenization_time(
    times: Sequence[float] | np.ndarray,
    variances: Sequence[float] | np.ndarray,
    threshold: float,
) -> float | None:
    """Retorna el primer tiempo con varianza poblacional <= umbral.

    El umbral debe ser positivo y ambas series deben ser unidimensionales,
    finitas, no vacías y de igual longitud. Se permiten tiempos repetidos,
    pero no una secuencia descendente.
    """
    time_values = _finite_series(times, "times")
    variance_values = _finite_series(variances, "variances")
    if time_values.size != variance_values.size:
        raise ValueError("times y variances deben tener la misma longitud.")
    _validate_time_order(time_values)
    try:
        limit = float(threshold)
    except (TypeError, ValueError) as exc:
        raise ValueError("threshold debe ser finito y positivo.") from exc
    if not np.isfinite(limit) or limit <= 0.0:
        raise ValueError("threshold debe ser finito y positivo.")
    reached = np.flatnonzero(variance_values <= limit)
    return None if reached.size == 0 else float(time_values[reached[0]])


def effective_diffusivity(
    times: Sequence[float] | np.ndarray,
    spatial_moments: Sequence[float] | np.ndarray,
    fit_window: tuple[float, float] | Sequence[float] | None,
) -> dict[str, Any] | None:
    """Ajusta M²(t)=a+b·t en una ventana temporal explícita.

    Retorna ``None`` cuando la ventana es ``None``, no es un par finito con
    ``t0 < t1``, excede el intervalo observado, contiene menos de tres
    muestras o produce pendiente no positiva. No se aplica un umbral de R²:
    se reporta el valor resultante para que el llamador evalúe la calidad del
    ajuste sin descartar datos de forma implícita.
    """
    time_values = _finite_series(times, "times")
    moment_values = _finite_series(spatial_moments, "spatial_moments")
    if time_values.size != moment_values.size:
        raise ValueError("times y spatial_moments deben tener la misma longitud.")
    _validate_time_order(time_values)
    if fit_window is None:
        return None
    try:
        window = np.asarray(fit_window, dtype=np.float64)
    except (TypeError, ValueError):
        return None
    if window.shape != (2,) or not np.all(np.isfinite(window)):
        return None
    start, end = float(window[0]), float(window[1])
    if start >= end or start < time_values[0] or end > time_values[-1]:
        return None

    selected = (time_values >= start) & (time_values <= end)
    selected_times = time_values[selected]
    selected_moments = moment_values[selected]
    if selected_times.size < 3 or np.unique(selected_times).size < 2:
        return None

    design = np.column_stack((selected_times, np.ones(selected_times.size)))
    slope, intercept = np.linalg.lstsq(design, selected_moments, rcond=None)[0]
    if not np.isfinite(slope) or slope <= 0.0 or not np.isfinite(intercept):
        return None
    residuals = selected_moments - (slope * selected_times + intercept)
    total_sum_squares = float(
        np.sum((selected_moments - np.mean(selected_moments)) ** 2)
    )
    residual_sum_squares = float(np.sum(residuals**2))
    r2 = (
        1.0
        if total_sum_squares == 0.0
        else 1.0 - residual_sum_squares / total_sum_squares
    )
    r2 = min(1.0, float(r2))
    return {
        "effective_diffusivity": float(slope / 6.0),
        "r2": r2,
        "slope": float(slope),
        "intercept": float(intercept),
        "fit_window": [start, end],
        "n_points": int(selected_times.size),
    }
