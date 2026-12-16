"""Métricas espaciales instantáneas calculadas sobre celdas libres."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np


def _free_field(T: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Valida un campo y devuelve sus valores y posiciones libres."""
    field = np.asarray(T)
    obstacles = np.asarray(mask)
    if field.ndim != 3 or obstacles.ndim != 3 or field.shape != obstacles.shape:
        raise ValueError("T y mask deben tener la misma forma tridimensional.")
    if obstacles.dtype != np.bool_:
        raise ValueError("mask debe ser una matriz booleana.")
    if field.dtype.kind not in "iuf":
        raise ValueError("T debe contener valores numéricos reales.")
    free = ~obstacles
    if not np.any(free):
        raise ValueError("Debe existir al menos una celda libre.")
    values = np.asarray(field[free], dtype=np.float64)
    if not np.all(np.isfinite(values)):
        raise ValueError("T debe ser finito en todas las celdas libres.")
    return values, free


def _positive_dx(dx: float) -> float:
    """Valida y normaliza el paso espacial."""
    try:
        value = float(dx)
    except (TypeError, ValueError) as exc:
        raise ValueError("dx debe ser un valor finito positivo.") from exc
    if not np.isfinite(value) or value <= 0.0:
        raise ValueError("dx debe ser un valor finito positivo.")
    return value


def mean_temperature(T: np.ndarray, mask: np.ndarray) -> float:
    """Calcula la temperatura media (°C) de las celdas libres."""
    values, _ = _free_field(T, mask)
    return float(np.mean(values))


def temperature_variance(T: np.ndarray, mask: np.ndarray) -> float:
    """Calcula la varianza espacial poblacional (K²) de las celdas libres."""
    values, _ = _free_field(T, mask)
    return float(np.var(values, ddof=0))


def mean_thermal_gradient(T: np.ndarray, mask: np.ndarray, dx: float) -> float:
    """Promedia |T_i - T_j|/dx entre pares libres vecinos (K/m).

    Cada par se cuenta una vez, en las direcciones positivas de los tres ejes.
    Retorna 0.0 cuando no hay pares libres adyacentes.
    """
    spacing = _positive_dx(dx)
    field = np.asarray(T)
    _, free = _free_field(field, mask)
    total_difference = 0.0
    pair_count = 0
    for axis in range(3):
        left_slice = [slice(None)] * 3
        right_slice = [slice(None)] * 3
        left_slice[axis] = slice(None, -1)
        right_slice[axis] = slice(1, None)
        left_index = tuple(left_slice)
        right_index = tuple(right_slice)
        paired = free[left_index] & free[right_index]
        pair_count += int(np.count_nonzero(paired))
        total_difference += float(
            np.sum(
                np.abs(
                    np.asarray(field[left_index], dtype=np.float64)[paired]
                    - np.asarray(field[right_index], dtype=np.float64)[paired]
                ),
                dtype=np.float64,
            )
        )
    if pair_count == 0:
        return 0.0
    return float(total_difference / (pair_count * spacing))


def mean_squared_displacement(
    T: np.ndarray,
    mask: np.ndarray,
    dx: float,
    ambient_temperature: float,
    origin: Sequence[float],
) -> float:
    """Calcula el segundo momento del exceso térmico sobre las celdas libres (m²).

    Si el exceso térmico total es exactamente cero, retorna 0.0.
    """
    spacing = _positive_dx(dx)
    values, free = _free_field(T, mask)
    try:
        ambient = float(ambient_temperature)
        center = np.asarray(origin, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        raise ValueError("La temperatura ambiente y origin deben ser numéricos.") from exc
    if not np.isfinite(ambient):
        raise ValueError("La temperatura ambiente debe ser finita.")
    if center.shape != (3,) or not np.all(np.isfinite(center)):
        raise ValueError("origin debe contener tres coordenadas físicas finitas.")

    excess = values - ambient
    total_excess = float(np.sum(excess, dtype=np.float64))
    if total_excess == 0.0:
        return 0.0
    positions = np.argwhere(free).astype(np.float64)
    positions = (positions + 0.5) * spacing
    squared_distances = np.sum((positions - center) ** 2, axis=1)
    return float(np.sum(excess * squared_distances, dtype=np.float64) / total_excess)
