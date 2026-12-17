"""Ejecucion de experimentos individuales y por lotes.

Autor de la implementacion definitiva: I4.
Estado:
- ``expand_experiment_plan``: implementado en ``configuration.py`` y
  reexportado por compatibilidad desde este modulo.
- ``run_experiment``: implementado sobre ``SimulationSession`` (I4 V0.1);
  por defecto usa los componentes reales (I1, I2, I3) y admite inyeccion
  explicita de mocks o combinaciones mixtas mediante ``dependencies``.
- ``run_experiment_batch``: implementado (I4 V0.2) para expandir el plan,
  ejecutar secuencialmente las configuraciones, informar progreso/estado y
  aislar errores individuales sin interrumpir el lote.

Este modulo no implementa fisica, validacion ni metricas: solo coordina los
componentes y respeta las interfaces publicas.
"""

from __future__ import annotations

import copy
import math
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from .configuration import expand_experiment_plan
from .dependencies import ExperimentDependencies, resolve_dependencies
from .exporter import (
    SUMMARY_COLUMNS,
    ProgressiveExporter,
    ensure_output_available,
    export_results,
)
from .session import SimulationSession, base_summary


def _base_summary(config: Mapping[str, Any]) -> dict[str, Any]:
    """Resumen base (delegado a ``session.base_summary``)."""
    return base_summary(config)


def run_experiment(
    config: Mapping[str, Any],
    dependencies: ExperimentDependencies | Mapping[str, Any] | None = None,
    *,
    simulator_cls: Any | None = None,
    tracker_cls: Any | None = None,
    validate_fn: Callable[[Mapping[str, Any]], Mapping[str, Any]] | None = None,
    export_dir: str | Path | None = None,
    output_dir: str | Path | None = None,
    export_origin: str = "experimental",
    export_metadata: Mapping[str, Any] | None = None,
    overwrite_export: bool = False,
) -> dict[str, Any]:
    """Ejecuta una simulacion individual completa mediante ``SimulationSession``.

    Parametros
    ----------
    config:
        Configuracion individual (estructura de ``contracts/input_example.json``).
    dependencies:
        Conjunto explicito de dependencias (``ExperimentDependencies`` o
        diccionario). Si se omite se usan los componentes reales de I1-I3.
    simulator_cls:
        Clase/fabrica compatible con ``HeatSimulator``. Alternativa compatible
        a ``dependencies`` para inyectar un componente suelto.
    tracker_cls:
        Clase/fabrica compatible con ``MetricsTracker``.
    validate_fn:
        Funcion compatible con ``validate_config``.
    export_dir, output_dir:
        Directorio opcional donde exportar el resultado individual segun
        ``contracts/output_spec.md``. Si se omiten, no se escribe ningun archivo.
        ``output_dir`` es un alias de ``export_dir``.
    export_origin:
        ``"experimental"`` o ``"synthetic"`` para ``metadata.json``.
    export_metadata:
        Campos adicionales opcionales para ``metadata.json``.
    overwrite_export:
        Si es ``False`` no se sobrescriben resultados previos del directorio.

    Retorna
    -------
    dict
        ``{"config": dict, "summary": dict, "timeseries": list[dict],
        "snapshots": dict | None}``. Ante errores de validacion o ejecucion no
        lanza la excepcion: retorna ``summary["status"] == "failed"`` y guarda
        el detalle en la clave adicional ``"error"``.
    """
    if export_dir is not None and output_dir is not None:
        raise ValueError("Use export_dir o output_dir, no ambos.")
    target_dir = export_dir if export_dir is not None else output_dir

    config_copy = copy.deepcopy(dict(config)) if isinstance(config, Mapping) else config
    result: dict[str, Any] = {
        "config": config_copy,
        "summary": _base_summary(config_copy) if isinstance(config_copy, Mapping) else {},
        "timeseries": [],
        "snapshots": None,
    }
    if not isinstance(config_copy, Mapping):
        result["error"] = "La configuracion debe ser un diccionario."
        return result

    resolved_info: dict[str, Any] | None = None
    try:
        resolved = resolve_dependencies(
            dependencies,
            simulator_cls=simulator_cls,
            tracker_cls=tracker_cls,
            validate_fn=validate_fn,
        )
        resolved_info = resolved.describe()
        session = SimulationSession(config_copy, dependencies=resolved)
        session.run_to_completion()
        result.update(session.get_results())
    except Exception as exc:
        failed_summary = result.get("summary")
        if isinstance(failed_summary, dict):
            failed_summary["status"] = "failed"
        result["summary"] = {
            column: (failed_summary or {}).get(column) for column in SUMMARY_COLUMNS
        }
        result["timeseries"] = []
        result["snapshots"] = None
        result["error"] = f"{type(exc).__name__}: {exc}"

    if target_dir is not None:
        export_results(
            result,
            target_dir,
            origin=export_origin,
            metadata=export_metadata,
            overwrite=overwrite_export,
            dependency_info=resolved_info,
        )
    return result


def run_experiment_batch(
    plan: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    dependencies: ExperimentDependencies | Mapping[str, Any] | None = None,
    *,
    simulator_cls: Any | None = None,
    tracker_cls: Any | None = None,
    validate_fn: Callable[[Mapping[str, Any]], Mapping[str, Any]] | None = None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
    verbose: bool = True,
    export_dir: str | Path | None = None,
    output_dir: str | Path | None = None,
    export_origin: str = "experimental",
    export_metadata: Mapping[str, Any] | None = None,
    progressive_export: bool = False,
    overwrite_export: bool = False,
    drop_snapshots_after_export: bool = False,
) -> list[dict[str, Any]]:
    """Ejecuta secuencialmente un lote de experimentos individuales.

    Parametros
    ----------
    plan:
        Plan maestro (con ``base`` y ``design``) que se expande dinamicamente
        con :func:`expand_experiment_plan`, o una lista ya expandida de
        configuraciones individuales.
    dependencies:
        Conjunto explicito de dependencias reales, provisionales o mixtas.
        Se resuelve una sola vez y se reutiliza para todas las ejecuciones.
    simulator_cls, tracker_cls, validate_fn:
        Alternativa compatible a ``dependencies`` para inyectar componentes
        sueltos. Si se omiten los tres y ``dependencies`` es ``None``, se usan
        los componentes reales disponibles de I1-I3.
    progress_callback:
        Funcion opcional que recibe un diccionario de evento tras cada
        ejecucion con las claves ``index`` (1-based), ``zero_based_index``,
        ``total``, ``run_id``, ``status`` (``completed``/``failed``),
        ``completed``, ``failed`` (acumulados), ``result``, ``error``,
        ``elapsed`` (s) y ``dependencies`` (descripcion de procedencia).
    verbose:
        Si es ``True`` (por defecto) imprime la procedencia de componentes,
        una linea de progreso por ejecucion y el recuento final.
    export_dir, output_dir:
        Directorio opcional de exportacion para el lote completo. Si se
        omiten, el lote funciona igual sin escribir archivos. ``output_dir``
        es un alias de ``export_dir``.
    export_origin:
        ``"experimental"`` o ``"synthetic"`` para ``metadata.json``.
    export_metadata:
        Campos adicionales opcionales para ``metadata.json``.
    progressive_export:
        Si es ``True``, exporta cada resultado al terminar su simulacion con
        ``ProgressiveExporter`` (archivos CSV incrementales y NPZ por
        resultado). Si es ``False``, exporta el lote completo al final.
    overwrite_export:
        Por defecto ``False``: no sobrescribe resultados previos; lanza
        ``FileExistsError`` antes de ejecutar el lote si el directorio ya
        contiene archivos de resultados.
    drop_snapshots_after_export:
        Opcional para exportacion progresiva: no conserva los snapshots en los
        resultados devueltos en memoria tras escribirlos a disco, reduciendo el
        uso de RAM en lotes grandes. Por defecto ``False`` (se conservan).

    Retorna
    -------
    list[dict]
        Un resultado independiente por configuracion, en el mismo orden,
        respetando el contrato de ``run_experiment``. Los errores de una
        ejecucion se registran en su ``summary["status"] == "failed"`` y en
        ``error`` sin interrumpir las demas ejecuciones.

    Notas
    -----
    - Ejecucion estrictamente secuencial; sin paralelismo.
    - La exportacion es opcional; el ejecutor sigue funcionando sin archivos.
    - La procedencia de dependencias se registra en ``metadata.json``.
    """
    if export_dir is not None and output_dir is not None:
        raise ValueError("Use export_dir o output_dir, no ambos.")
    target_dir = export_dir if export_dir is not None else output_dir

    if isinstance(plan, Mapping):
        if "design" not in plan or "base" not in plan:
            raise ValueError("El plan debe contener 'base' y 'design'.")
        configs = expand_experiment_plan(plan)
    elif isinstance(plan, Sequence) and not isinstance(plan, (str, bytes)):
        configs = []
        for index, config in enumerate(plan):
            if not isinstance(config, Mapping):
                raise TypeError(
                    f"La configuracion {index} del lote debe ser un diccionario."
                )
            configs.append(copy.deepcopy(dict(config)))
    else:
        raise TypeError("plan debe ser un plan maestro o una lista de configuraciones.")

    resolved = resolve_dependencies(
        dependencies,
        simulator_cls=simulator_cls,
        tracker_cls=tracker_cls,
        validate_fn=validate_fn,
    )
    dependency_info = resolved.describe()

    total = len(configs)
    if verbose:
        origins = dependency_info["origins"]
        components = dependency_info["components"]
        print(
            "Dependencias del lote: "
            f"simulation={origins.get('simulation')} ({components.get('simulation')}); "
            f"metrics={origins.get('metrics')} ({components.get('metrics')}); "
            f"validation={origins.get('validation')} ({components.get('validation')}); "
            f"uses_provisional={dependency_info.get('uses_provisional')}"
        )

    progressive: ProgressiveExporter | None = None
    if target_dir is not None:
        if progressive_export:
            progressive = ProgressiveExporter(
                target_dir,
                origin=export_origin,
                metadata=export_metadata,
                overwrite=overwrite_export,
                dependency_info=dependency_info,
            )
        else:
            ensure_output_available(target_dir, overwrite=overwrite_export)

    results: list[dict[str, Any]] = []
    completed_count = 0
    failed_count = 0
    for index, config in enumerate(configs, start=1):
        run_id = config.get("run_id") if isinstance(config, Mapping) else None
        started_at = time.perf_counter()
        try:
            result = run_experiment(config, dependencies=resolved)
        except Exception as exc:  # defensa si run_experiment fuese reemplazado
            failed_summary = base_summary(config) if isinstance(config, Mapping) else {}
            if isinstance(failed_summary, dict):
                failed_summary["status"] = "failed"
            result = {
                "config": copy.deepcopy(config),
                "summary": failed_summary,
                "timeseries": [],
                "snapshots": None,
                "error": f"{type(exc).__name__}: {exc}",
            }
        elapsed = time.perf_counter() - started_at
        summary = result.get("summary", {})
        status = summary.get("status", "failed") if isinstance(summary, Mapping) else "failed"
        if status == "completed":
            completed_count += 1
        else:
            status = "failed"
            failed_count += 1

        stored_result = result
        if progressive is not None:
            progressive.export_result(result)
            if drop_snapshots_after_export and result.get("snapshots") is not None:
                stored_result = dict(result)
                stored_result["snapshots"] = None
        results.append(stored_result)

        event = {
            "index": index,
            "zero_based_index": index - 1,
            "total": total,
            "run_id": summary.get("run_id") if isinstance(summary, Mapping) else run_id,
            "status": status,
            "completed": completed_count,
            "failed": failed_count,
            "result": stored_result,
            "error": result.get("error"),
            "elapsed": elapsed,
            "dependencies": dependency_info,
        }
        if progress_callback is not None:
            progress_callback(event)
        if verbose:
            line = (
                f"[{index}/{total}] {event['run_id']}: {status}"
                f" (completados={completed_count}, fallidos={failed_count})"
            )
            if status == "failed" and event["error"]:
                line += f" - {event['error']}"
            print(line)

    batch_info = {
        "total": total,
        "completed": completed_count,
        "failed": failed_count,
    }
    if target_dir is not None:
        metadata_with_batch: dict[str, Any] = dict(export_metadata or {})
        metadata_with_batch["batch"] = batch_info
        if progressive is not None:
            progressive.finalize(metadata={"batch": batch_info})
        else:
            export_results(
                results,
                target_dir,
                origin=export_origin,
                metadata=metadata_with_batch,
                overwrite=overwrite_export,
                dependency_info=dependency_info,
            )

    if verbose:
        print(
            f"Lote finalizado: {completed_count} completados, "
            f"{failed_count} fallidos (total={total})."
        )
    return results
