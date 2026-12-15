"""Exportacion de resultados experimentales a CSV, JSON y NPZ.

Autor de la implementacion definitiva: I4.
Estado en el repositorio base: IMPLEMENTADO (infraestructura de exportacion).

Respeta ``contracts/output_spec.md``:
- ``summary.csv``: una fila por ejecucion, columnas obligatorias en orden.
- ``timeseries.csv``: una fila por instante registrado.
- ``configurations.json``: configuraciones de las ejecuciones.
- ``metadata.json``: unidades, version y origen de los datos.
- ``snapshots/<run_id>.npz``: campos termicos individuales.
"""

from __future__ import annotations

import copy
import csv
import json
import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

SUMMARY_COLUMNS: tuple[str, ...] = (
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

TIMESERIES_COLUMNS: tuple[str, ...] = (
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

SNAPSHOT_KEYS: tuple[str, ...] = ("temperature", "mask", "times", "iterations")

UNITS: dict[str, str] = {
    "time": "s",
    "final_time": "s",
    "homogenization_time": "s",
    "dx": "m",
    "dt": "s",
    "diffusivity": "m^2/s",
    "effective_diffusivity": "m^2/s",
    "temperature_mean": "degC",
    "temperature_min": "degC",
    "temperature_max": "degC",
    "temperature": "degC",
    "temperature_variance": "K^2",
    "initial_variance": "K^2",
    "final_variance": "K^2",
    "thermal_gradient": "K/m",
    "final_gradient": "K/m",
    "mean_squared_displacement": "m^2",
    "homogenization_threshold": "K^2",
    "density_requested": "fraction [0, 1]",
    "density_actual": "fraction [0, 1]",
    "effective_diffusivity_r2": "adimensional",
}


def _to_builtin(value: Any) -> Any:
    """Convierte tipos de NumPy a tipos nativos serializables en JSON."""
    if isinstance(value, Mapping):
        return {str(k): _to_builtin(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_builtin(v) for v in value]
    if isinstance(value, np.ndarray):
        return _to_builtin(value.tolist())
    if isinstance(value, np.generic):
        return _to_builtin(value.item())
    if isinstance(value, Path):
        return str(value)
    return value


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return False
    try:
        return bool(math.isnan(float(value)))
    except (TypeError, ValueError):
        return False


def _format_cell(value: Any) -> str:
    """Formatea una celda CSV: booleanos en minuscula, faltantes vacios."""
    if _is_missing(value):
        return ""
    if isinstance(value, (bool, np.bool_)):
        return "true" if bool(value) else "false"
    if isinstance(value, (int, np.integer)) and not isinstance(value, bool):
        return str(int(value))
    if isinstance(value, (float, np.floating)):
        number = float(value)
        if math.isnan(number):
            return ""
        return format(number, ".15g")
    return str(value)


def _normalize_results(results: Any) -> list[Mapping[str, Any]]:
    if isinstance(results, Mapping):
        items = [results]
    elif isinstance(results, Sequence) and not isinstance(results, (str, bytes)):
        items = list(results)
    else:
        raise TypeError("results debe ser un resultado o una lista de resultados.")
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            raise TypeError(f"El resultado {index} no es un diccionario.")
        if "summary" not in item or "timeseries" not in item or "config" not in item:
            raise ValueError(
                f"El resultado {index} debe contener 'config', 'summary' y 'timeseries'."
            )
    return items


def _validate_run_id(run_id: Any) -> str:
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("Cada resultado necesita un 'run_id' no vacio.")
    if any(separator in run_id for separator in ("/", "\\")) or run_id in {".", ".."}:
        raise ValueError(f"run_id no seguro para nombre de archivo: {run_id!r}.")
    return run_id


def export_results(
    results: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    output_dir: str | Path,
    origin: str = "experimental",
    metadata: Mapping[str, Any] | None = None,
) -> dict[str, Path]:
    """Exporta resultados segun el contrato de salida.

    Parametros
    ----------
    results:
        Un resultado (dict) o una lista de resultados con las claves
        ``config``, ``summary``, ``timeseries`` y ``snapshots``.
    output_dir:
        Directorio de salida. Se crea si no existe. Los directorios de datos
        sinteticos y reales deben mantenerse separados (por ejemplo,
        ``results/experiments/synthetic/...`` y
        ``results/experiments/real/...``).
    origin:
        Origen declarado en ``metadata.json``: ``"experimental"`` (por
        defecto) o ``"synthetic"``.
    metadata:
        Diccionario opcional con campos adicionales para ``metadata.json``.

    Retorna
    -------
    dict[str, Path]
        Rutas generadas (``summary_csv``, ``timeseries_csv``,
        ``configurations_json``, ``metadata_json``, ``snapshots_dir``).

    Raises
    ------
    ValueError
        Si hay ``run_id`` duplicados o invalidos, faltan columnas obligatorias
        o las dimensiones de los snapshots no cumplen el contrato.
    """
    items = _normalize_results(results)
    if origin not in {"experimental", "synthetic"}:
        raise ValueError("origin debe ser 'experimental' o 'synthetic'.")

    output_path = Path(output_dir)
    snapshots_dir = output_path / "snapshots"
    output_path.mkdir(parents=True, exist_ok=True)
    snapshots_dir.mkdir(parents=True, exist_ok=True)

    run_ids: list[str] = []
    configs: list[Any] = []
    for index, result in enumerate(items):
        config = result.get("config")
        summary = result.get("summary")
        if not isinstance(config, Mapping) or not isinstance(summary, Mapping):
            raise ValueError(
                f"El resultado {index} debe tener 'config' y 'summary' como diccionarios."
            )
        run_id = _validate_run_id(
            summary.get("run_id", config.get("run_id"))
        )
        run_ids.append(run_id)
        configs.append(copy.deepcopy(dict(config)))
    if len(set(run_ids)) != len(run_ids):
        raise ValueError("Los run_id de los resultados deben ser unicos.")

    # ------------------------------------------------------------- summary.csv
    summary_path = output_path / "summary.csv"
    with summary_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(SUMMARY_COLUMNS)
        for result, run_id in zip(items, run_ids):
            summary = result["summary"]
            row: list[str] = []
            for column in SUMMARY_COLUMNS:
                value = summary.get(column)
                if column == "run_id" and (value is None or value == ""):
                    value = run_id
                if column == "homogenized" and value is None:
                    value = False
                if column == "status" and value is None:
                    value = "failed"
                if column == "status" and value not in {"completed", "failed"}:
                    raise ValueError(
                        f"status invalido para {run_id!r}: {value!r}; "
                        "use 'completed' o 'failed'."
                    )
                row.append(_format_cell(value))
            writer.writerow(row)

    # ---------------------------------------------------------- timeseries.csv
    timeseries_path = output_path / "timeseries.csv"
    with timeseries_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(TIMESERIES_COLUMNS)
        for result, run_id in zip(items, run_ids):
            records = result.get("timeseries") or []
            if not isinstance(records, Sequence) or isinstance(records, (str, bytes)):
                raise ValueError(
                    f"'timeseries' de {run_id!r} debe ser una lista de registros."
                )
            for record in records:
                if not isinstance(record, Mapping):
                    raise ValueError(
                        f"Cada registro de timeseries de {run_id!r} debe ser un diccionario."
                    )
                writer.writerow(
                    [
                        _format_cell(
                            run_id
                            if column == "run_id" and record.get("run_id") in (None, "")
                            else record.get(column)
                        )
                        for column in TIMESERIES_COLUMNS
                    ]
                )

    # ----------------------------------------------------- configurations.json
    configurations_path = output_path / "configurations.json"
    configurations_path.write_text(
        json.dumps(_to_builtin(configs), ensure_ascii=False, indent=2, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )

    # --------------------------------------------------------- snapshots/*.npz
    for result, run_id in zip(items, run_ids):
        snapshots = result.get("snapshots")
        if snapshots is None:
            continue
        if not isinstance(snapshots, Mapping):
            raise ValueError(f"'snapshots' de {run_id!r} debe ser un diccionario o None.")
        missing = [key for key in SNAPSHOT_KEYS if key not in snapshots]
        if missing:
            raise ValueError(
                f"Snapshots de {run_id!r} sin claves obligatorias: {missing}."
            )
        temperature = np.asarray(snapshots["temperature"], dtype=np.float64)
        mask = np.asarray(snapshots["mask"], dtype=bool)
        times = np.asarray(snapshots["times"], dtype=np.float64)
        iterations = np.asarray(snapshots["iterations"], dtype=np.int64)
        if temperature.ndim != 4:
            raise ValueError(
                f"temperature de {run_id!r} debe tener forma (n_snapshots, nx, ny, nz)."
            )
        if mask.ndim != 3 or tuple(temperature.shape[1:]) != tuple(mask.shape):
            raise ValueError(
                f"mask de {run_id!r} debe tener forma (nx, ny, nz) compatible."
            )
        n_snapshots = temperature.shape[0]
        if times.shape != (n_snapshots,) or iterations.shape != (n_snapshots,):
            raise ValueError(
                f"times e iterations de {run_id!r} deben tener longitud n_snapshots."
            )
        np.savez_compressed(
            snapshots_dir / f"{run_id}.npz",
            temperature=temperature,
            mask=mask,
            times=times,
            iterations=iterations,
        )

    # ------------------------------------------------------------- metadata.json
    metadata_document: dict[str, Any] = {
        "format_version": "1.0",
        "schema_version": "1.0",
        "origin": origin,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "result_count": len(items),
        "units": dict(UNITS),
        "files": {
            "summary": "summary.csv",
            "timeseries": "timeseries.csv",
            "configurations": "configurations.json",
            "snapshots": "snapshots/<run_id>.npz",
        },
        "snapshot_keys": list(SNAPSHOT_KEYS),
        "notes": (
            "Datos sinteticos para pruebas de infraestructura; no son evidencia fisica."
            if origin == "synthetic"
            else "Resultados generados por el flujo experimental."
        ),
    }
    if metadata is not None:
        if not isinstance(metadata, Mapping):
            raise TypeError("metadata debe ser un diccionario o None.")
        metadata_document.update(_to_builtin(dict(metadata)))
    metadata_path = output_path / "metadata.json"
    metadata_path.write_text(
        json.dumps(metadata_document, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )

    return {
        "summary_csv": summary_path,
        "timeseries_csv": timeseries_path,
        "configurations_json": configurations_path,
        "metadata_json": metadata_path,
        "snapshots_dir": snapshots_dir,
    }
