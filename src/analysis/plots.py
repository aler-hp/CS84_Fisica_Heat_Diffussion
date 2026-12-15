"""Generacion de graficas comparativas.

Autor de la implementacion definitiva: I5.
Estado en el repositorio base: PLANTILLA (pendiente de implementacion).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd


def generate_comparison_plots(
    summary: pd.DataFrame,
    timeseries: pd.DataFrame,
    output_dir: str | Path,
) -> list[Path]:
    """Genera las graficas comparativas previstas y las guarda en disco.

    Parametros
    ----------
    summary:
        DataFrame de resumen con una fila por ejecucion.
    timeseries:
        DataFrame de series temporales con una fila por instante registrado.
    output_dir:
        Directorio de salida para las figuras (se crea si no existe).

    Retorna
    -------
    list[pathlib.Path]
        Rutas de las figuras generadas. Debe cubrir las graficas previstas:
        evolucion temporal de la varianza, varianza normalizada, gradiente
        termico, tiempo de homogenizacion frente a densidad, difusividad
        efectiva frente a densidad, comparacion entre distribuciones y
        proporcion de ejecuciones homogenizadas.

    Raises
    ------
    NotImplementedError
        Pendiente de implementacion por I5.
    """
    # TODO(I5): implementar las graficas con Matplotlib y devolver sus rutas.
    raise NotImplementedError(
        "generate_comparison_plots aun no esta implementado: responsabilidad de I5."
    )
