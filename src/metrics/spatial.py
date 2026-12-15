"""Metricas espaciales instantaneas sobre celdas libres.

Autor de la implementacion definitiva: I3.
Estado en el repositorio base: PLANTILLA (pendiente de implementacion).

Todas las funciones deben excluir las celdas bloqueadas (``mask == True``).
Las formulas y unidades exactas se especifican en
``contracts/metrics_spec.md``.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np


def mean_temperature(T: np.ndarray, mask: np.ndarray) -> float:
    """Temperatura media sobre celdas libres, en °C.

    Parametros
    ----------
    T:
        Campo termico ``float64`` de forma ``(nx, ny, nz)`` en °C.
    mask:
        Mascara booleana de obstaculos; ``True`` = bloqueada.

    Retorna
    -------
    float
        Media aritmetica de ``T`` en celdas libres.

    Raises
    ------
    ValueError
        Si las formas no coinciden o no existe ninguna celda libre.
    NotImplementedError
        Pendiente de implementacion por I3.
    """
    # TODO(I3): validar entradas y calcular np.mean(T[~mask]).
    raise NotImplementedError(
        "mean_temperature aun no esta implementado: responsabilidad de I3."
    )


def temperature_variance(T: np.ndarray, mask: np.ndarray) -> float:
    """Varianza espacial poblacional sobre celdas libres, en K².

    Parametros
    ----------
    T:
        Campo termico en °C.
    mask:
        Mascara booleana de obstaculos.

    Retorna
    -------
    float
        ``mean((T_free - mean(T_free))**2)`` (``ddof=0``).

    Raises
    ------
    ValueError
        Si las formas no coinciden o no existe ninguna celda libre.
    NotImplementedError
        Pendiente de implementacion por I3.
    """
    # TODO(I3): implementar varianza poblacional sobre celdas libres.
    raise NotImplementedError(
        "temperature_variance aun no esta implementado: responsabilidad de I3."
    )


def mean_thermal_gradient(
    T: np.ndarray,
    mask: np.ndarray,
    dx: float,
) -> float:
    """Gradiente termico medio entre pares de vecinos libres, en K/m.

    Parametros
    ----------
    T:
        Campo termico en °C.
    mask:
        Mascara booleana de obstaculos.
    dx:
        Paso espacial en metros.

    Retorna
    -------
    float
        Promedio de ``|T_i - T_j| / dx`` sobre cada par de celdas libres
        adyacentes en x, y, z, contando cada par una sola vez. Si no existe
        ningun par libre adyacente retorna ``0.0``.

    Raises
    ------
    ValueError
        Si las formas no coinciden o ``dx`` no es positivo.
    NotImplementedError
        Pendiente de implementacion por I3.
    """
    # TODO(I3): considerar solo vecinos en +x, +y, +z con ambos extremos libres.
    raise NotImplementedError(
        "mean_thermal_gradient aun no esta implementado: responsabilidad de I3."
    )


def mean_squared_displacement(
    T: np.ndarray,
    mask: np.ndarray,
    dx: float,
    ambient_temperature: float,
    origin: Sequence[float],
) -> float:
    """Segundo momento espacial del exceso termico respecto de ``origin``, en m².

    Parametros
    ----------
    T:
        Campo termico en °C.
    mask:
        Mascara booleana de obstaculos.
    dx:
        Paso espacial en metros.
    ambient_temperature:
        Temperatura ambiente de referencia en °C.
    origin:
        Coordenadas fisicas ``(x0, y0, z0)`` en metros en el mismo sistema
        que los centros de celda ``x_i = (i + 0.5) * dx``.

    Retorna
    -------
    float
        ``sum_free u_i * ||r_i - origin||**2 / sum_free u_i`` con
        ``u_i = T_i - ambient_temperature``. Si la suma de excesos es cero,
        retorna ``0.0`` (documentar y cubrir en pruebas).

    Raises
    ------
    ValueError
        Si las formas no coinciden, ``dx`` no es positivo o ``origin`` no
        tiene tres componentes.
    NotImplementedError
        Pendiente de implementacion por I3.
    """
    # TODO(I3): implementar el segundo momento ponderado sobre celdas libres.
    raise NotImplementedError(
        "mean_squared_displacement aun no esta implementado: responsabilidad de I3."
    )
