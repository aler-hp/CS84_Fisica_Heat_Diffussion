"""Metricas dependientes de series temporales.

Autor de la implementacion definitiva: I3.
Estado en el repositorio base: PLANTILLA (pendiente de implementacion).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np


def homogenization_time(
    times: Sequence[float] | np.ndarray,
    variances: Sequence[float] | np.ndarray,
    threshold: float,
) -> float | None:
    """Primer instante registrado cuya varianza es menor o igual al umbral.

    Parametros
    ----------
    times:
        Tiempos registrados en segundos, en orden ascendente.
    variances:
        Varianzas espaciales en K², misma longitud que ``times``.
    threshold:
        Umbral de varianza en K² (``homogenization_threshold``).

    Retorna
    -------
    float | None
        Primer ``times[i]`` con ``variances[i] <= threshold``, o ``None`` si
        la serie nunca cumple el criterio.

    Raises
    ------
    ValueError
        Si las longitudes no coinciden, las series estan vacias, los valores
        no son finitos o ``threshold`` no es positivo.
    NotImplementedError
        Pendiente de implementacion por I3.
    """
    # TODO(I3): implementar el criterio canonico de homogenizacion por varianza.
    # El umbral de rango termico es un indicador complementario (ver metrics_spec).
    raise NotImplementedError(
        "homogenization_time aun no esta implementado: responsabilidad de I3."
    )


def effective_diffusivity(
    times: Sequence[float] | np.ndarray,
    spatial_moments: Sequence[float] | np.ndarray,
    fit_window: tuple[float, float] | Sequence[float] | None,
) -> dict[str, Any] | None:
    """Estima la difusividad efectiva a partir del segundo momento espacial.

    Parametros
    ----------
    times:
        Tiempos registrados en segundos.
    spatial_moments:
        Valores del segundo momento espacial del exceso termico en m²,
        misma longitud que ``times``.
    fit_window:
        Intervalo de ajuste ``[t_inicio, t_fin]`` en segundos. Debe ser
        explicito; no se permite usar automaticamente todo el horizonte.

    Retorna
    -------
    dict | None
        Si existe un intervalo valido, un diccionario con al menos::

            {
                "effective_diffusivity": float,  # D_eff = pendiente / 6 (m²/s)
                "r2": float,                     # coeficiente de determinacion
                "slope": float,                  # pendiente en m²/s
                "intercept": float,              # ordenada en el origen en m²
                "fit_window": [t_inicio, t_fin],
                "n_points": int
            }

        Retorna ``None`` si ``fit_window`` es ``None``, no contiene al menos
        tres puntos, cae fuera del rango observado, la pendiente es no
        positiva o el ajuste no es fisicamente admisible. I3 debe documentar
        en ``contracts/metrics_spec.md`` y en el docstring definitivo el
        motivo exacto de cada rechazo.

    Raises
    ------
    ValueError
        Si ``times`` y ``spatial_moments`` tienen longitudes distintas o
        contienen valores no finitos.
    NotImplementedError
        Pendiente de implementacion por I3.
    """
    # TODO(I3): ajustar por minimos cuadrados en la ventana explicita y
    # estimar D_eff = pendiente / 6 en 3D. No usar todo el horizonte por defecto.
    raise NotImplementedError(
        "effective_diffusivity aun no esta implementado: responsabilidad de I3."
    )
