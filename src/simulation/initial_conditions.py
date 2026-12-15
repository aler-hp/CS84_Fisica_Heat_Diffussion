"""Condiciones iniciales para el simulador de difusion termica.

Este modulo contiene condiciones iniciales reutilizables. La condicion
``central_hot_region`` reproduce la condicion de la entrega anterior:
temperatura ambiente en todo el dominio y una region cubica central caliente.

Autor de la implementacion definitiva: I1.
Estado en el repositorio base: implementacion de referencia reutilizada de la
segunda entrega (caso sin obstaculos). I1 puede anadir nuevas condiciones
iniciales manteniendo la interfaz publica de ``central_hot_region``.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np


def _validate_shape(shape: Sequence[int]) -> tuple[int, int, int]:
    if len(shape) != 3:
        raise ValueError("El campo termico debe ser tridimensional: shape=(nx, ny, nz).")
    result: list[int] = []
    for value in shape:
        if isinstance(value, bool) or int(value) != value or int(value) <= 0:
            raise ValueError("Cada dimension de shape debe ser un entero positivo.")
        result.append(int(value))
    return result[0], result[1], result[2]


def central_hot_region(
    shape: Sequence[int],
    dx: float,
    ambient: float,
    hot: float,
    region_size: Sequence[float],
) -> np.ndarray:
    """Genera un campo con una region caliente cubica centrada en el dominio.

    Parametros
    ----------
    shape:
        Dimensiones de la malla ``(nx, ny, nz)``.
    dx:
        Paso espacial uniforme en metros (celdas cubicas).
    ambient:
        Temperatura ambiente en grados Celsius.
    hot:
        Temperatura de la region caliente en grados Celsius.
    region_size:
        Tamano fisico de la region caliente ``(lx, ly, lz)`` en metros.

    Retorna
    -------
    numpy.ndarray
        Campo ``float64`` de forma ``shape`` con la region caliente centrada.

    Notas
    -----
    El numero de celdas calientes por eje es ``round(region_size / dx)``,
    con un minimo de una celda. Si el cociente no es entero se redondea al
    entero mas cercano. La ventana se centra con ``(n - count) // 2``.

    Ejemplo
    -------
    >>> T = central_hot_region((25, 25, 25), 0.001, 20.0, 80.0, (0.005, 0.005, 0.005))
    >>> T.shape, T.dtype, float(T.min()), float(T.max())
    ((25, 25, 25), dtype('float64'), 20.0, 80.0)
    """
    nx, ny, nz = _validate_shape(shape)
    dx = float(dx)
    if not np.isfinite(dx) or dx <= 0.0:
        raise ValueError("dx debe ser un numero positivo en metros.")
    ambient = float(ambient)
    hot = float(hot)
    if not np.isfinite(ambient) or not np.isfinite(hot):
        raise ValueError("Las temperaturas ambiente y caliente deben ser finitas.")
    if len(region_size) != 3:
        raise ValueError("region_size debe tener tres componentes (lx, ly, lz).")
    sizes = [float(v) for v in region_size]
    if any(not np.isfinite(v) or v <= 0.0 for v in sizes):
        raise ValueError("region_size debe contener valores positivos en metros.")

    grid = (nx, ny, nz)
    field = np.full(grid, ambient, dtype=np.float64)
    slices: list[slice] = []
    for n, size in zip(grid, sizes):
        count = max(1, int(round(size / dx)))
        if count > n:
            raise ValueError(
                "La region caliente es mas grande que el dominio en algun eje."
            )
        start = (n - count) // 2
        slices.append(slice(start, start + count))
    field[tuple(slices)] = hot
    return field


def uniform_field(shape: Sequence[int], temperature: float) -> np.ndarray:
    """Genera un campo termico uniforme de tipo ``float64``.

    Utilidad auxiliar para pruebas y ejemplos. No forma parte del contrato
    minimo, pero se mantiene estable para los fixtures.
    """
    nx, ny, nz = _validate_shape(shape)
    temperature = float(temperature)
    if not np.isfinite(temperature):
        raise ValueError("temperature debe ser finita.")
    return np.full((nx, ny, nz), temperature, dtype=np.float64)
