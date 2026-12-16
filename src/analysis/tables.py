"""Generacion de tablas comparativas.

Las tablas se construyen a partir de la misma logica estadistica que
``calculate_statistics``. Cuando se indica ``output_dir``, cada tabla se
exporta en CSV (separador coma, decimal punto, UTF-8) y Markdown con
encabezados descriptivos en espanol y unidades.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .statistics import _aggregate_by, _completed_mask, calculate_statistics

_COLUMN_DISPLAY: dict[str, str] = {
    "distribution": "Distribución",
    "density_requested": "Densidad solicitada (fracción)",
    "n_runs": "Ejecuciones",
    "n_completed": "Ejecuciones completadas",
    "n_homogenized": "Ejecuciones homogenizadas",
    "homogenized_proportion": "Proporción homogenizada",
    "deterministic": "Determinista",
    "density_actual_mean": "Densidad efectiva media",
}

_METRIC_DISPLAY: dict[str, tuple[str, str]] = {
    "homogenization_time": ("Tiempo de homogenización", "s"),
    "effective_diffusivity": ("Difusividad efectiva", "m²/s"),
    "final_variance": ("Varianza final", "K²"),
    "final_gradient": ("Gradiente térmico final", "K/m"),
}

_SUFFIX_DISPLAY: dict[str, str] = {
    "mean": "media",
    "std": "desv. estándar",
    "median": "mediana",
    "min": "mínimo",
    "max": "máximo",
    "n": "n válido",
    "variation_pct": "variación vs base (%)",
}


def _display_name(column: Any, reference_columns: pd.Index | list[Any] | None = None) -> str:
    """Convierte un nombre tecnico de columna a una etiqueta legible."""
    name = str(column)
    if name in _COLUMN_DISPLAY:
        return _COLUMN_DISPLAY[name]
    for metric, (label, unit) in _METRIC_DISPLAY.items():
        prefix = f"{metric}_"
        if name.startswith(prefix):
            suffix = name[len(prefix):]
            suffix_label = _SUFFIX_DISPLAY.get(suffix, suffix)
            if suffix == "n":
                return f"{label} — {suffix_label}"
            if suffix == "variation_pct":
                return f"{label} — {suffix_label}"
            return f"{label} — {suffix_label} ({unit})"
    if name == "total":
        return "Proporción homogenizada global"
    try:
        density = float(column)
    except (TypeError, ValueError):
        return name
    return f"Densidad {density:g}"


def _to_display_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Copia una tabla con encabezados y booleanos listos para exportar."""
    display = frame.copy()
    for column in display.columns:
        if display[column].dtype == bool or str(display[column].dtype) == "boolean":
            display[column] = display[column].map(
                lambda value: "true" if bool(value) else "false"
            )
    display.columns = [_display_name(column) for column in frame.columns]
    return display


def _markdown_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (float, np.floating)):
        if not np.isfinite(value):
            return ""
        return f"{float(value):.6g}"
    if isinstance(value, (int, np.integer)):
        return str(int(value))
    if pd.isna(value):
        return ""
    return str(value).replace("|", "\\|").replace("\n", " ")


def _to_markdown(frame: pd.DataFrame) -> str:
    """Serializa un DataFrame a una tabla Markdown sin dependencias extra."""
    headers = [str(column) for column in frame.columns]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for _, row in frame.iterrows():
        cells = [_markdown_cell(row[column]) for column in frame.columns]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def _homogenization_proportion_table(summary: pd.DataFrame) -> pd.DataFrame:
    """Tabla pivote distribucion x densidad con proporcion homogenizada."""
    if "distribution" not in summary.columns or "density_requested" not in summary.columns:
        raise ValueError(
            "summary debe contener 'distribution' y 'density_requested'."
        )
    frame = summary.copy()
    frame["distribution"] = frame["distribution"].astype("string")
    frame["density_requested"] = pd.to_numeric(
        frame["density_requested"], errors="coerce"
    )
    if "homogenized" not in frame.columns:
        return pd.DataFrame(columns=["distribution", "total"])
    frame["homogenized"] = frame["homogenized"].map(
        lambda value: value if isinstance(value, (bool, np.bool_)) else False
    )
    completed = _completed_mask(frame)
    completed_frame = frame[completed]
    if completed_frame.empty:
        return pd.DataFrame(columns=["distribution", "total"])
    grouped = completed_frame.groupby(
        ["distribution", "density_requested"], dropna=False
    )["homogenized"].mean()
    pivot = grouped.unstack("density_requested")
    pivot = pivot.sort_index(axis=1)
    totals = completed_frame.groupby("distribution")["homogenized"].mean()
    pivot["total"] = pivot.index.map(totals)
    pivot = pivot.reset_index()
    return pivot


def generate_comparison_tables(
    summary: pd.DataFrame,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Genera tablas comparativas entre densidades y distribuciones.

    Parametros
    ----------
    summary:
        DataFrame de resumen con una fila por ejecucion (formato de
        ``summary.csv``).
    output_dir:
        Directorio opcional donde guardar las tablas en CSV y Markdown. Si es
        ``None`` solo se retornan las tablas en memoria.

    Retorna
    -------
    dict[str, pandas.DataFrame]
        Diccionario con las siguientes claves, todas tablas de Pandas:

        ``scenario_summary``
            Estadisticas descriptivas por ``(distribution, density_requested)``
            (salida de ``calculate_statistics``).
        ``by_distribution``
            Agregado por distribucion (todas las densidades juntas).
        ``by_density``
            Agregado por densidad solicitada (todas las distribuciones juntas).
        ``homogenization_proportion``
            Tabla pivote distribucion x densidad con la proporcion de
            ejecuciones completadas homogenizadas y una columna ``total``.

        Si ``output_dir`` no es ``None``, se crean
        ``<clave>.csv`` y ``<clave>.md`` con encabezados en espanol. Las
        ejecuciones ``ordered`` no reportan desviacion estandar (queda ``NaN``
        en memoria y vacia en la exportacion).

    Raises
    ------
    TypeError
        Si ``summary`` no es un ``pandas.DataFrame``.
    ValueError
        Si faltan columnas de agrupacion requeridas.
    """
    if not isinstance(summary, pd.DataFrame):
        raise TypeError("summary debe ser un pandas.DataFrame.")
    missing = [
        column
        for column in ("distribution", "density_requested")
        if column not in summary.columns
    ]
    if missing:
        raise ValueError(f"summary no contiene las columnas requeridas: {missing}")

    tables: dict[str, pd.DataFrame] = {
        "scenario_summary": calculate_statistics(summary),
        "by_distribution": _aggregate_by(summary, ("distribution",)),
        "by_density": _aggregate_by(summary, ("density_requested",)),
        "homogenization_proportion": _homogenization_proportion_table(summary),
    }
    origin = summary.attrs.get("origin") if hasattr(summary, "attrs") else None
    for table in tables.values():
        table.attrs["origin"] = origin

    if output_dir is not None:
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        for key, table in tables.items():
            display = _to_display_frame(table)
            display.to_csv(
                directory / f"{key}.csv",
                index=False,
                sep=",",
                decimal=".",
                lineterminator="\n",
                encoding="utf-8",
            )
            (directory / f"{key}.md").write_text(
                _to_markdown(display), encoding="utf-8"
            )

    return tables
