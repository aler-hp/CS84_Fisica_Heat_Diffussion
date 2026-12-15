"""Carga de resultados y procesamiento estadistico experimental.

Autor de la implementacion definitiva: I5.
Estado en el repositorio base:
- ``load_results``: IMPLEMENTADO (lectura de resultados reales o sinteticos con
  el mismo codigo).
- ``calculate_statistics``: PLANTILLA pendiente de implementacion por I5.

El cargador acepta tanto los nombres del contrato de salida
(``summary.csv``, ``timeseries.csv``, ``configurations.json``,
``metadata.json``) como los nombres de los fixtures sinteticos
(``sample_summary.csv``, ``sample_timeseries.csv``,
``sample_configurations.json``). De esta forma, sustituir los datos sinteticos
por los reales no requiere cambiar el codigo de analisis.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

SUMMARY_NUMERIC_COLUMNS: tuple[str, ...] = (
    "density_requested",
    "density_actual",
    "seed",
    "nx",
    "ny",
    "nz",
    "dx",
    "dt",
    "diffusivity",
    "final_time",
    "homogenization_threshold",
    "homogenization_time",
    "effective_diffusivity",
    "effective_diffusivity_r2",
    "initial_variance",
    "final_variance",
    "final_gradient",
)

TIMESERIES_NUMERIC_COLUMNS: tuple[str, ...] = (
    "iteration",
    "time",
    "temperature_mean",
    "temperature_min",
    "temperature_max",
    "temperature_variance",
    "thermal_gradient",
    "mean_squared_displacement",
)


def _to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if pd.isna(value):
        return False
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return bool(value)


def _pick_path(base: Path, preferred: str, fallback: str) -> Path | None:
    candidate = base / preferred
    if candidate.is_file():
        return candidate
    alternative = base / fallback
    if alternative.is_file():
        return alternative
    return None


def load_results(results_dir: str | Path) -> dict[str, Any]:
    """Carga un directorio de resultados (reales o sinteticos).

    Parametros
    ----------
    results_dir:
        Directorio que contiene ``summary.csv`` y ``timeseries.csv`` (o los
        fixtures ``sample_summary.csv`` y ``sample_timeseries.csv``).

    Retorna
    -------
    dict
        ``{"summary": pandas.DataFrame, "timeseries": pandas.DataFrame,
        "configurations": list | dict | None, "metadata": dict | None,
        "paths": dict[str, Path | None], "results_dir": pathlib.Path}``.

        En ``summary``:
        - ``homogenized`` es booleano.
        - Los campos faltantes (por ejemplo ``homogenization_time`` o
          ``effective_diffusivity`` en ejecuciones no disponibles) se leen
          como ``NaN``.
        En ``timeseries``:
        - Una fila por instante registrado, con ``run_id`` como cadena y
          columnas numericas convertidas a tipo numerico (faltantes -> ``NaN``).

    Raises
    ------
    FileNotFoundError
        Si el directorio no existe o faltan los CSV obligatorios.
    ValueError
        Si los CSV estan vacios o no contienen las columnas minimas.
    """
    base = Path(results_dir)
    if not base.is_dir():
        raise FileNotFoundError(f"No existe el directorio de resultados: {base}")

    summary_path = _pick_path(base, "summary.csv", "sample_summary.csv")
    timeseries_path = _pick_path(base, "timeseries.csv", "sample_timeseries.csv")
    configurations_path = _pick_path(
        base, "configurations.json", "sample_configurations.json"
    )
    metadata_path = _pick_path(base, "metadata.json", "sample_metadata.json")

    if summary_path is None:
        raise FileNotFoundError(
            f"No se encontro summary.csv ni sample_summary.csv en {base}"
        )
    if timeseries_path is None:
        raise FileNotFoundError(
            f"No se encontro timeseries.csv ni sample_timeseries.csv en {base}"
        )

    summary = pd.read_csv(
        summary_path,
        dtype={"run_id": str, "experiment_id": str, "distribution": str, "status": str},
        keep_default_na=True,
    )
    timeseries = pd.read_csv(
        timeseries_path,
        dtype={"run_id": str},
        keep_default_na=True,
    )

    required_summary = {"run_id", "distribution", "density_requested", "homogenized"}
    required_timeseries = {"run_id", "iteration", "time", "temperature_variance"}
    missing_summary = sorted(required_summary - set(summary.columns))
    missing_timeseries = sorted(required_timeseries - set(timeseries.columns))
    if missing_summary:
        raise ValueError(
            f"summary.csv no contiene columnas obligatorias: {missing_summary}"
        )
    if missing_timeseries:
        raise ValueError(
            f"timeseries.csv no contiene columnas obligatorias: {missing_timeseries}"
        )
    if summary.empty:
        raise ValueError("summary.csv no contiene ejecuciones.")
    if timeseries.empty:
        raise ValueError("timeseries.csv no contiene registros temporales.")

    for column in SUMMARY_NUMERIC_COLUMNS:
        if column in summary.columns:
            summary[column] = pd.to_numeric(summary[column], errors="coerce")
    if "homogenized" in summary.columns:
        summary["homogenized"] = summary["homogenized"].map(_to_bool).astype(bool)
    for column in TIMESERIES_NUMERIC_COLUMNS:
        if column in timeseries.columns:
            timeseries[column] = pd.to_numeric(timeseries[column], errors="coerce")

    configurations: Any = None
    if configurations_path is not None:
        configurations = json.loads(configurations_path.read_text(encoding="utf-8"))
    metadata: Any = None
    if metadata_path is not None:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))

    snapshots_path = base / "snapshots"

    return {
        "summary": summary,
        "timeseries": timeseries,
        "configurations": configurations,
        "metadata": metadata,
        "paths": {
            "summary": summary_path,
            "timeseries": timeseries_path,
            "configurations": configurations_path,
            "metadata": metadata_path,
            "snapshots": snapshots_path if snapshots_path.is_dir() else None,
        },
        "results_dir": base,
    }


def calculate_statistics(summary: pd.DataFrame) -> pd.DataFrame:
    """Calcula estadisticas descriptivas por escenario experimental.

    Parametros
    ----------
    summary:
        DataFrame de resumen con una fila por ejecucion (formato de
        ``summary.csv``).

    Retorna
    -------
    pandas.DataFrame
        Una fila por escenario (distribucion, densidad) con, al menos:
        media, desviacion estandar, mediana, minimo, maximo, numero de
        ejecuciones validas y proporcion de ejecuciones homogenizadas para
        los indicadores relevantes (tiempo de homogenizacion, varianza final,
        gradiente final, difusividad efectiva). Debe incluir variacion
        porcentual respecto del caso base cuando este definido.

    Raises
    ------
    NotImplementedError
        Pendiente de implementacion por I5.

    Reglas metodologicas obligatorias
    ---------------------------------
    - Una repeticion es una ejecucion independiente (fila de ``summary``).
      Las muestras temporales de una misma simulacion NO son repeticiones
      independientes.
    - Las configuraciones ``ordered`` son deterministas: una unica ejecucion
      no permite estimar variabilidad estadistica. No reportar desviacion
      estandar como si fuera una muestra aleatoria.
    - Las columnas faltantes (por ejemplo ``effective_diffusivity``) se
      excluyen del calculo correspondiente y se informa ``n`` valido.
    """
    # TODO(I5): implementar estadisticas descriptivas respetando que cada
    # ejecucion es una repeticion independiente y que 'ordered' es determinista.
    raise NotImplementedError(
        "calculate_statistics aun no esta implementado: responsabilidad de I5."
    )
