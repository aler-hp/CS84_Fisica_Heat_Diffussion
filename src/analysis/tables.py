"""Generacion de tablas comparativas.

Autor de la implementacion definitiva: I5.
Estado en el repositorio base: PLANTILLA (pendiente de implementacion).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd


def generate_comparison_tables(
    summary: pd.DataFrame,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Genera tablas comparativas entre densidades y distribuciones.

    Parametros
    ----------
    summary:
        DataFrame de resumen con una fila por ejecucion.
    output_dir:
        Directorio opcional donde guardar las tablas (por ejemplo, CSV o
        Markdown). Si es ``None`` solo se retornan las tablas en memoria.

    Retorna
    -------
    dict[str, pandas.DataFrame | str]
        I5 debe documentar las claves y formatos definitivos (por ejemplo,
        resumen por densidad, comparacion entre distribuciones y proporcion
        de ejecuciones homogenizadas). No debe interpretar una unica
        ejecucion ``ordered`` como muestra con variabilidad conocida.

    Raises
    ------
    NotImplementedError
        Pendiente de implementacion por I5.
    """
    # TODO(I5): construir tablas comparativas y exportarlas si output_dir existe.
    raise NotImplementedError(
        "generate_comparison_tables aun no esta implementado: responsabilidad de I5."
    )
