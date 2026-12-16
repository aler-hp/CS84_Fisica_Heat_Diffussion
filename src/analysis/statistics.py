"""Carga de resultados y procesamiento estadistico experimental.

Incluye la lectura de resultados reales o sinteticos con el mismo codigo,
el calculo de estadisticas descriptivas por escenario y la agregacion
reutilizable para tablas comparativas.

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

import numpy as np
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

# Columnas obligatorias segun contracts/output_spec.md.
SUMMARY_REQUIRED_COLUMNS: tuple[str, ...] = (
    "run_id",
    "experiment_id",
    "distribution",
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
    "homogenized",
    "homogenization_time",
    "effective_diffusivity",
    "effective_diffusivity_r2",
    "initial_variance",
    "final_variance",
    "final_gradient",
    "status",
)

TIMESERIES_REQUIRED_COLUMNS: tuple[str, ...] = (
    "run_id",
    "iteration",
    "time",
    "temperature_mean",
    "temperature_min",
    "temperature_max",
    "temperature_variance",
    "thermal_gradient",
    "mean_squared_displacement",
)

# Indicadores sobre los que se calculan las estadisticas descriptivas.
STATISTIC_METRICS: tuple[str, ...] = (
    "homogenization_time",
    "effective_diffusivity",
    "final_variance",
    "final_gradient",
)

ALLOWED_ORIGINS: frozenset[str] = frozenset({"synthetic", "experimental"})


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

    missing_summary = sorted(
        set(SUMMARY_REQUIRED_COLUMNS) - set(summary.columns)
    )
    missing_timeseries = sorted(
        set(TIMESERIES_REQUIRED_COLUMNS) - set(timeseries.columns)
    )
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
    if summary["run_id"].isna().any():
        raise ValueError("summary.csv contiene run_id faltantes.")
    if not summary["run_id"].is_unique:
        raise ValueError("summary.csv contiene run_id duplicados.")
    unknown_runs = sorted(set(timeseries["run_id"].dropna()) - set(summary["run_id"]))
    if unknown_runs:
        raise ValueError(
            f"timeseries.csv contiene run_id ausentes en summary.csv: {unknown_runs}"
        )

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
        if not isinstance(configurations, (list, dict)):
            raise ValueError(
                "configurations.json debe contener una lista o un objeto JSON."
            )
    metadata: Any = None
    if metadata_path is not None:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if not isinstance(metadata, dict):
            raise ValueError("metadata.json debe contener un objeto JSON.")
        origin = metadata.get("origin")
        if origin not in ALLOWED_ORIGINS:
            raise ValueError(
                "metadata.json debe declarar origin como 'synthetic' o 'experimental'."
            )
    else:
        origin = (
            "synthetic" if summary_path.name.startswith("sample_") else None
        )

    # Trazabilidad: se propaga el origen sin alterar las columnas del contrato.
    summary.attrs["origin"] = origin
    timeseries.attrs["origin"] = origin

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


def _completed_mask(summary: pd.DataFrame) -> pd.Series:
    """Identifica las ejecuciones con estado ``completed``."""
    if "status" not in summary.columns:
        return pd.Series(True, index=summary.index)
    status = summary["status"].astype("string").str.strip().str.lower()
    return status.eq("completed").fillna(False).astype(bool)


def _statistic_columns(group_keys: tuple[str, ...]) -> list[str]:
    columns = list(group_keys) + [
        "n_runs",
        "n_completed",
        "n_homogenized",
        "homogenized_proportion",
        "deterministic",
        "density_actual_mean",
    ]
    for metric in STATISTIC_METRICS:
        columns.extend(
            [
                f"{metric}_mean",
                f"{metric}_std",
                f"{metric}_median",
                f"{metric}_min",
                f"{metric}_max",
                f"{metric}_n",
                f"{metric}_variation_pct",
            ]
        )
    return columns


def _aggregate_by(summary: pd.DataFrame, group_keys: tuple[str, ...]) -> pd.DataFrame:
    """Agrega un resumen por claves arbitrarias con reglas metodologicas comunes."""
    if not isinstance(summary, pd.DataFrame):
        raise TypeError("summary debe ser un pandas.DataFrame.")
    missing = [column for column in group_keys if column not in summary.columns]
    if missing:
        raise ValueError(f"summary no contiene las columnas requeridas: {missing}")

    frame = summary.copy()
    if "density_requested" in frame.columns:
        frame["density_requested"] = pd.to_numeric(
            frame["density_requested"], errors="coerce"
        )
    if "homogenized" in frame.columns:
        frame["homogenized"] = frame["homogenized"].map(_to_bool).astype(bool)
    if "distribution" in frame.columns:
        frame["distribution"] = frame["distribution"].astype("string")
    completed = _completed_mask(frame)

    if frame.empty:
        return pd.DataFrame(columns=_statistic_columns(group_keys))

    rows: list[dict[str, Any]] = []
    for key_value, group in frame.groupby(list(group_keys), dropna=False, sort=True):
        if len(group_keys) == 1:
            if isinstance(key_value, tuple) and len(key_value) == 1:
                key_values = (key_value[0],)
            else:
                key_values = (key_value,)
        else:
            key_values = tuple(key_value)
        row: dict[str, Any] = dict(zip(group_keys, key_values))

        group_completed = group[completed.loc[group.index].to_numpy()]
        n_runs = int(len(group))
        n_completed = int(len(group_completed))
        row["n_runs"] = n_runs
        row["n_completed"] = n_completed

        completed_distributions = (
            set(str(value) for value in group_completed["distribution"].dropna())
            if "distribution" in group_completed.columns
            else set()
        )
        deterministic = (
            "distribution" in group_keys
            and completed_distributions == {"ordered"}
            and n_completed > 0
        )
        row["deterministic"] = bool(deterministic)

        if "homogenized" in group_completed.columns and n_completed > 0:
            homogenized_series = group_completed["homogenized"].map(_to_bool)
            n_homogenized = int(homogenized_series.sum())
            proportion = float(homogenized_series.mean())
        else:
            n_homogenized = 0
            proportion = float("nan")
        row["n_homogenized"] = n_homogenized
        row["homogenized_proportion"] = proportion

        if "density_actual" in group_completed.columns:
            density_values = pd.to_numeric(
                group_completed["density_actual"], errors="coerce"
            )
            density_values = density_values[np.isfinite(density_values)]
            row["density_actual_mean"] = (
                float(density_values.mean())
                if not density_values.empty
                else float("nan")
            )
        else:
            row["density_actual_mean"] = float("nan")

        for metric in STATISTIC_METRICS:
            if metric in group_completed.columns:
                values = pd.to_numeric(group_completed[metric], errors="coerce")
                values = values[np.isfinite(values)]
            else:
                values = pd.Series(dtype=float)
            n_valid = int(len(values))
            row[f"{metric}_n"] = n_valid
            if n_valid == 0:
                row[f"{metric}_mean"] = float("nan")
                row[f"{metric}_std"] = float("nan")
                row[f"{metric}_median"] = float("nan")
                row[f"{metric}_min"] = float("nan")
                row[f"{metric}_max"] = float("nan")
                continue
            row[f"{metric}_mean"] = float(values.mean())
            row[f"{metric}_median"] = float(values.median())
            row[f"{metric}_min"] = float(values.min())
            row[f"{metric}_max"] = float(values.max())
            if deterministic or n_valid < 2:
                row[f"{metric}_std"] = float("nan")
            else:
                row[f"{metric}_std"] = float(values.std(ddof=1))
        rows.append(row)

    result = pd.DataFrame(rows, columns=_statistic_columns(group_keys))

    # Variacion porcentual de la media de cada escenario respecto del caso base.
    baseline_values: dict[str, float] = {}
    if "distribution" in frame.columns:
        baseline_mask = completed & frame["distribution"].eq("none").fillna(False)
        baseline_df = frame[baseline_mask]
    else:
        baseline_df = frame.iloc[0:0]
    for metric in STATISTIC_METRICS:
        if metric in baseline_df.columns and not baseline_df.empty:
            values = pd.to_numeric(baseline_df[metric], errors="coerce")
            values = values[np.isfinite(values)]
            baseline_values[metric] = (
                float(values.mean()) if not values.empty else float("nan")
            )
        else:
            baseline_values[metric] = float("nan")

    for metric in STATISTIC_METRICS:
        mean_column = f"{metric}_mean"
        variation_column = f"{metric}_variation_pct"
        baseline = baseline_values.get(metric, float("nan"))
        for idx in result.index:
            mean_value = result.at[idx, mean_column]
            if np.isfinite(mean_value) and np.isfinite(baseline):
                if baseline == 0.0:
                    variation = 0.0 if mean_value == 0.0 else float("nan")
                else:
                    variation = ((mean_value - baseline) / abs(baseline)) * 100.0
            else:
                variation = float("nan")
            result.at[idx, variation_column] = variation
    return result


def calculate_statistics(summary: pd.DataFrame) -> pd.DataFrame:
    """Calcula estadisticas descriptivas por escenario experimental.

    Cada fila de ``summary`` es una repeticion independiente. Se agrupa por
    ``(distribution, density_requested)`` y se consideran solo ejecuciones con
    ``status == "completed"`` para los estadisticos; si una columna de
    indicador falta o contiene ``NaN``, ese valor se excluye del calculo y se
    informa el numero de valores validos en ``<indicador>_n``.

    La distribucion ``ordered`` representa un caso determinista: su media,
    mediana, minimo y maximo se reportan, pero su desviacion estandar queda
    como ``NaN`` para no sugerir variabilidad estadistica inexistente.

    Parametros
    ----------
    summary:
        DataFrame de resumen con una fila por ejecucion (formato de
        ``summary.csv``). Debe contener ``distribution`` y
        ``density_requested``.

    Retorna
    -------
    pandas.DataFrame
        Una fila por escenario con las columnas:
        ``distribution``, ``density_requested``, ``n_runs``, ``n_completed``,
        ``n_homogenized``, ``homogenized_proportion``, ``deterministic``,
        ``density_actual_mean`` y, para cada indicador de
        ``STATISTIC_METRICS`` (``homogenization_time``,
        ``effective_diffusivity``, ``final_variance``, ``final_gradient``),
        ``<indicador>_mean``, ``<indicador>_std``, ``<indicador>_median``,
        ``<indicador>_min``, ``<indicador>_max``, ``<indicador>_n`` y
        ``<indicador>_variation_pct`` (variacion porcentual de la media
        respecto de la media del caso base ``distribution == "none"``).

    Raises
    ------
    TypeError
        Si ``summary`` no es un ``pandas.DataFrame``.
    ValueError
        Si faltan las columnas de agrupacion requeridas.
    """
    result = _aggregate_by(summary, ("distribution", "density_requested"))
    result.attrs["origin"] = summary.attrs.get("origin") if hasattr(summary, "attrs") else None
    return result
