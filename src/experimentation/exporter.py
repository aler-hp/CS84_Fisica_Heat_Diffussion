"""Exportacion de resultados experimentales a CSV, JSON y NPZ.

Autor de la implementacion definitiva: I4.

Respeta ``contracts/output_spec.md``:
- ``summary.csv``: una fila por ejecucion, columnas obligatorias en orden.
- ``timeseries.csv``: una fila por instante registrado.
- ``configurations.json``: configuraciones exactas utilizadas.
- ``metadata.json``: version, unidades, origen y procedencia de dependencias.
- ``snapshots/<run_id>.npz``: campos termicos comprimidos individuales.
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

OUTPUT_FILES: tuple[str, ...] = (
    "summary.csv",
    "timeseries.csv",
    "configurations.json",
    "metadata.json",
)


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


def _normalize_dependency_info(dependency_info: Any) -> dict[str, Any] | None:
    """Normaliza ExperimentDependencies, describe() o dict a JSON serializable."""
    if dependency_info is None:
        return None
    if hasattr(dependency_info, "describe") and callable(dependency_info.describe):
        data = dependency_info.describe()
    elif isinstance(dependency_info, Mapping):
        mapping = dict(dependency_info)
        if not any(
            key in mapping
            for key in ("origins", "components", "uses_provisional", "all_real")
        ):
            # Podria ser un diccionario de componentes para resolve_dependencies.
            try:
                from .dependencies import describe_dependencies

                data = describe_dependencies(mapping)
            except Exception:
                data = mapping
        else:
            data = mapping
    else:
        raise TypeError(
            "dependency_info/dependencies debe ser ExperimentDependencies, "
            "un diccionario o None."
        )
    if not isinstance(data, Mapping):
        raise ValueError("La procedencia de dependencias debe ser un diccionario.")
    result = _to_builtin(copy.deepcopy(dict(data)))
    result.setdefault("provided", True)
    return result


def _default_dependency_document() -> dict[str, Any]:
    return {
        "components": {"simulation": None, "metrics": None, "validation": None},
        "origins": {},
        "uses_provisional": None,
        "all_real": None,
        "provided": False,
    }


def _uses_provisional_value(document: Mapping[str, Any]) -> bool | None:
    value = document.get("uses_provisional")
    if isinstance(value, bool):
        return value
    origins = document.get("origins")
    if isinstance(origins, Mapping):
        if "provisional" in origins.values():
            return True
        if origins and all(origin == "real" for origin in origins.values()):
            return False
    return None


def _build_metadata_document(
    *,
    origin: str,
    result_count: int,
    metadata: Mapping[str, Any] | None,
    dependency_info: Mapping[str, Any] | None,
) -> dict[str, Any]:
    metadata_copy = dict(metadata) if metadata is not None else {}
    provenance_source = dependency_info
    if provenance_source is None:
        if "dependencies" in metadata_copy:
            provenance_source = metadata_copy.get("dependencies")
        elif "dependency_provenance" in metadata_copy:
            provenance_source = metadata_copy.get("dependency_provenance")
    provenance = _normalize_dependency_info(provenance_source)
    if provenance is None:
        provenance = _default_dependency_document()
    uses_provisional = _uses_provisional_value(provenance)

    if origin == "synthetic":
        notes = (
            "Datos sinteticos para pruebas de infraestructura; no son evidencia fisica."
        )
        if uses_provisional is True:
            notes += " Componentes provisionales (mocks) utilizados explicitamente."
    elif uses_provisional is True:
        notes = (
            "Resultados generados con componentes provisionales (mocks); "
            "no son evidencia fisica."
        )
    else:
        notes = "Resultados generados por el flujo experimental."

    metadata_document: dict[str, Any] = {
        "format_version": "1.0",
        "schema_version": "1.0",
        "origin": origin,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "result_count": result_count,
        "units": dict(UNITS),
        "files": {
            "summary": "summary.csv",
            "timeseries": "timeseries.csv",
            "configurations": "configurations.json",
            "snapshots": "snapshots/<run_id>.npz",
        },
        "snapshot_keys": list(SNAPSHOT_KEYS),
        "dependencies": provenance,
        "uses_provisional": uses_provisional,
        "all_real": provenance.get("all_real"),
        "notes": notes,
    }
    if metadata is not None:
        if not isinstance(metadata, Mapping):
            raise TypeError("metadata debe ser un diccionario o None.")
        metadata_document.update(_to_builtin(dict(metadata_copy)))
        # La procedencia normalizada prevalece sobre valores sin normalizar.
        metadata_document["dependencies"] = provenance
        metadata_document["uses_provisional"] = uses_provisional
    return metadata_document


def _prepare_result(
    result: Mapping[str, Any],
    index: int,
    seen_run_ids: set[str],
) -> dict[str, Any]:
    config = result.get("config")
    summary = result.get("summary")
    if not isinstance(config, Mapping) or not isinstance(summary, Mapping):
        raise ValueError(
            f"El resultado {index} debe tener 'config' y 'summary' como diccionarios."
        )
    run_id = _validate_run_id(summary.get("run_id", config.get("run_id")))
    if run_id in seen_run_ids:
        raise ValueError("Los run_id de los resultados deben ser unicos.")
    seen_run_ids.add(run_id)

    summary_row: list[str] = []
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
        summary_row.append(_format_cell(value))

    records = result.get("timeseries") or []
    if not isinstance(records, Sequence) or isinstance(records, (str, bytes)):
        raise ValueError(
            f"'timeseries' de {run_id!r} debe ser una lista de registros."
        )
    timeseries_rows: list[list[str]] = []
    for record in records:
        if not isinstance(record, Mapping):
            raise ValueError(
                f"Cada registro de timeseries de {run_id!r} debe ser un diccionario."
            )
        timeseries_rows.append(
            [
                _format_cell(
                    run_id
                    if column == "run_id" and record.get("run_id") in (None, "")
                    else record.get(column)
                )
                for column in TIMESERIES_COLUMNS
            ]
        )

    snapshots = result.get("snapshots")
    prepared_snapshots: dict[str, np.ndarray] | None = None
    if snapshots is not None:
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
        prepared_snapshots = {
            "temperature": temperature,
            "mask": mask,
            "times": times,
            "iterations": iterations,
        }

    return {
        "run_id": run_id,
        "config": copy.deepcopy(dict(config)),
        "summary_row": summary_row,
        "timeseries_rows": timeseries_rows,
        "snapshots": prepared_snapshots,
    }


def _check_output_conflicts(output_path: Path, overwrite: bool) -> None:
    if output_path.exists() and not output_path.is_dir():
        raise FileExistsError(
            f"La ruta de salida existe y no es un directorio: {output_path}."
        )
    if overwrite:
        return
    conflicts: list[Path] = []
    for name in OUTPUT_FILES:
        candidate = output_path / name
        if candidate.exists():
            conflicts.append(candidate)
    snapshots_dir = output_path / "snapshots"
    if snapshots_dir.exists():
        if not snapshots_dir.is_dir():
            conflicts.append(snapshots_dir)
        else:
            conflicts.extend(sorted(snapshots_dir.iterdir()))
    if conflicts:
        raise FileExistsError(
            f"El directorio de salida {output_path} ya contiene resultados "
            "previos; use overwrite=True de forma explicita para reemplazarlos."
        )


def ensure_output_available(
    output_dir: str | Path, *, overwrite: bool = False
) -> None:
    """Comprueba que el directorio no tenga resultados previos (o lo permite)."""
    _check_output_conflicts(Path(output_dir), overwrite)


def _write_snapshot(path: Path, snapshots: Mapping[str, np.ndarray]) -> None:
    np.savez_compressed(
        path,
        temperature=snapshots["temperature"],
        mask=snapshots["mask"],
        times=snapshots["times"],
        iterations=snapshots["iterations"],
    )


def export_results(
    results: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    output_dir: str | Path,
    origin: str = "experimental",
    metadata: Mapping[str, Any] | None = None,
    *,
    overwrite: bool = False,
    dependency_info: Any = None,
    dependencies: Any = None,
) -> dict[str, Path]:
    """Exporta resultados segun el contrato de salida.

    Parametros
    ----------
    results:
        Un resultado (dict) o una lista de resultados con las claves
        ``config``, ``summary``, ``timeseries`` y ``snapshots``.
    output_dir:
        Directorio de salida. Se crea si no existe. Los directorios de datos
        sinteticos y reales deben mantenerse separados.
    origin:
        Origen declarado en ``metadata.json``: ``"experimental"`` (por
        defecto) o ``"synthetic"``.
    metadata:
        Diccionario opcional con campos adicionales para ``metadata.json``.
    overwrite:
        Si es ``False`` (por defecto) no sobrescribe un directorio que ya
        contenga resultados; lanza ``FileExistsError``. Use ``True`` de forma
        explicita para reemplazar los archivos de salida.
    dependency_info, dependencies:
        Procedencia de dependencias (``ExperimentDependencies``, resultado de
        ``describe()`` o diccionario). Se registra en ``metadata.json``. Si se
        omite, se acepta ``metadata["dependencies"]`` o se marca como no
        proporcionada.

    Retorna
    -------
    dict[str, Path]
        Rutas generadas (``summary_csv``, ``timeseries_csv``,
        ``configurations_json``, ``metadata_json``, ``snapshots_dir``).

    Raises
    ------
    FileExistsError
        Si el directorio ya contiene resultados y ``overwrite=False``.
    ValueError
        Si hay ``run_id`` duplicados o invalidos, faltan columnas obligatorias
        o las dimensiones de los snapshots no cumplen el contrato.
    """
    if dependency_info is not None and dependencies is not None:
        raise ValueError("Use dependency_info o dependencies, no ambos.")
    if dependencies is not None:
        dependency_info = dependencies
    items = _normalize_results(results)
    if origin not in {"experimental", "synthetic"}:
        raise ValueError("origin debe ser 'experimental' o 'synthetic'.")
    if metadata is not None and not isinstance(metadata, Mapping):
        raise TypeError("metadata debe ser un diccionario o None.")
    normalized_provenance = _normalize_dependency_info(dependency_info)

    # Validar todo antes de escribir para no dejar archivos parciales.
    prepared_results: list[dict[str, Any]] = []
    seen_run_ids: set[str] = set()
    for index, result in enumerate(items):
        prepared_results.append(_prepare_result(result, index, seen_run_ids))

    output_path = Path(output_dir)
    _check_output_conflicts(output_path, overwrite)
    snapshots_dir = output_path / "snapshots"
    output_path.mkdir(parents=True, exist_ok=True)
    snapshots_dir.mkdir(parents=True, exist_ok=True)

    summary_path = output_path / "summary.csv"
    with summary_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(SUMMARY_COLUMNS)
        for prepared in prepared_results:
            writer.writerow(prepared["summary_row"])

    timeseries_path = output_path / "timeseries.csv"
    with timeseries_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(TIMESERIES_COLUMNS)
        for prepared in prepared_results:
            writer.writerows(prepared["timeseries_rows"])

    configurations_path = output_path / "configurations.json"
    configurations_path.write_text(
        json.dumps(
            _to_builtin([prepared["config"] for prepared in prepared_results]),
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )

    for prepared in prepared_results:
        if prepared["snapshots"] is not None:
            _write_snapshot(
                snapshots_dir / f"{prepared['run_id']}.npz",
                prepared["snapshots"],
            )

    metadata_document = _build_metadata_document(
        origin=origin,
        result_count=len(prepared_results),
        metadata=metadata,
        dependency_info=normalized_provenance,
    )
    metadata_path = output_path / "metadata.json"
    metadata_path.write_text(
        json.dumps(metadata_document, ensure_ascii=False, indent=2, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )

    return {
        "summary_csv": summary_path,
        "timeseries_csv": timeseries_path,
        "configurations_json": configurations_path,
        "metadata_json": metadata_path,
        "snapshots_dir": snapshots_dir,
    }


class ProgressiveExporter:
    """Exportador incremental para lotes grandes.

    Escribe ``summary.csv`` y ``timeseries.csv`` a medida que finaliza cada
    simulacion y guarda cada snapshot en su propio NPZ comprimido. Al llamar a
    :meth:`finalize` escribe ``configurations.json`` y ``metadata.json``.
    """

    def __init__(
        self,
        output_dir: str | Path,
        *,
        origin: str = "experimental",
        metadata: Mapping[str, Any] | None = None,
        overwrite: bool = False,
        dependency_info: Any = None,
        dependencies: Any = None,
    ) -> None:
        if dependency_info is not None and dependencies is not None:
            raise ValueError("Use dependency_info o dependencies, no ambos.")
        if dependencies is not None:
            dependency_info = dependencies
        if origin not in {"experimental", "synthetic"}:
            raise ValueError("origin debe ser 'experimental' o 'synthetic'.")
        if metadata is not None and not isinstance(metadata, Mapping):
            raise TypeError("metadata debe ser un diccionario o None.")

        self.output_path = Path(output_dir)
        _check_output_conflicts(self.output_path, overwrite)
        self.origin = origin
        self.metadata = copy.deepcopy(dict(metadata)) if metadata is not None else None
        self.dependency_info = _normalize_dependency_info(dependency_info)
        self.snapshots_dir = self.output_path / "snapshots"
        self.output_path.mkdir(parents=True, exist_ok=True)
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)
        self._run_ids: set[str] = set()
        self._configs: list[dict[str, Any]] = []
        self._result_count = 0
        self._finalized = False

        with (self.output_path / "summary.csv").open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            csv.writer(handle, lineterminator="\n").writerow(SUMMARY_COLUMNS)
        with (self.output_path / "timeseries.csv").open(
            "w", encoding="utf-8", newline=""
        ) as handle:
            csv.writer(handle, lineterminator="\n").writerow(TIMESERIES_COLUMNS)

    def export_result(self, result: Mapping[str, Any]) -> None:
        """Valida y anexa un resultado individual a los archivos en curso."""
        if self._finalized:
            raise RuntimeError("El exportador progresivo ya fue finalizado.")
        prepared = _prepare_result(result, self._result_count, self._run_ids)
        with (self.output_path / "summary.csv").open(
            "a", encoding="utf-8", newline=""
        ) as handle:
            csv.writer(handle, lineterminator="\n").writerow(prepared["summary_row"])
        if prepared["timeseries_rows"]:
            with (self.output_path / "timeseries.csv").open(
                "a", encoding="utf-8", newline=""
            ) as handle:
                csv.writer(handle, lineterminator="\n").writerows(
                    prepared["timeseries_rows"]
                )
        if prepared["snapshots"] is not None:
            _write_snapshot(
                self.snapshots_dir / f"{prepared['run_id']}.npz",
                prepared["snapshots"],
            )
        self._configs.append(prepared["config"])
        self._result_count += 1

    def finalize(
        self, metadata: Mapping[str, Any] | None = None
    ) -> dict[str, Path]:
        """Escribe ``configurations.json`` y ``metadata.json`` finales."""
        if self._finalized:
            return self.paths()
        if metadata is not None and not isinstance(metadata, Mapping):
            raise TypeError("metadata debe ser un diccionario o None.")
        merged_metadata: dict[str, Any] | None = None
        if self.metadata is not None or metadata is not None:
            merged_metadata = {}
            if self.metadata is not None:
                merged_metadata.update(self.metadata)
            if metadata is not None:
                merged_metadata.update(dict(metadata))
        configurations_path = self.output_path / "configurations.json"
        configurations_path.write_text(
            json.dumps(
                _to_builtin(self._configs),
                ensure_ascii=False,
                indent=2,
                allow_nan=False,
            )
            + "\n",
            encoding="utf-8",
        )
        metadata_document = _build_metadata_document(
            origin=self.origin,
            result_count=self._result_count,
            metadata=merged_metadata,
            dependency_info=self.dependency_info,
        )
        metadata_path = self.output_path / "metadata.json"
        metadata_path.write_text(
            json.dumps(
                metadata_document, ensure_ascii=False, indent=2, allow_nan=False
            )
            + "\n",
            encoding="utf-8",
        )
        self._finalized = True
        return self.paths()

    def paths(self) -> dict[str, Path]:
        return {
            "summary_csv": self.output_path / "summary.csv",
            "timeseries_csv": self.output_path / "timeseries.csv",
            "configurations_json": self.output_path / "configurations.json",
            "metadata_json": self.output_path / "metadata.json",
            "snapshots_dir": self.snapshots_dir,
        }

    def __enter__(self) -> "ProgressiveExporter":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is None and not self._finalized:
            self.finalize()
