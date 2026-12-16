"""Ejecucion de experimentos individuales y por lotes.

Autor de la implementacion definitiva: I4.
Estado en el repositorio base:
- ``expand_experiment_plan``: IMPLEMENTADO (infraestructura del plan factorial).
- ``run_experiment`` y ``run_experiment_batch``: IMPLEMENTADOS como orquestador
  provisional. Por defecto usan los componentes reales (I1, I2, I3); para el
  flujo provisional con mocks deben inyectarse explicitamente
  ``simulator_cls``, ``tracker_cls`` y ``validate_fn`` desde ``fixtures/``.

Este modulo no implementa fisica, validacion ni metricas: solo coordina los
componentes y respeta las interfaces publicas.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import numpy as np

from .dependencies import ExperimentDependencies, resolve_dependencies
from .exporter import SUMMARY_COLUMNS
from .session import SimulationSession, base_summary

ALLOWED_PLAN_DISTRIBUTIONS = ("random", "ordered", "grouped")
STOCHASTIC_DISTRIBUTIONS = ("random", "grouped")


def _ordered_config(config: Mapping[str, Any]) -> dict[str, Any]:
    order = [
        "schema_version",
        "experiment_id",
        "run_id",
        "domain",
        "physics",
        "simulation",
        "initial_conditions",
        "obstacles",
        "evaluation",
    ]
    ordered = {key: copy.deepcopy(config[key]) for key in order if key in config}
    for key, value in config.items():
        if key not in ordered:
            ordered[key] = copy.deepcopy(value)
    return ordered


def _density_label(density: float) -> str:
    percentage = density * 100.0
    if abs(percentage - round(percentage)) < 1e-9:
        return f"{int(round(percentage)):02d}"
    return f"{percentage:g}".replace(".", "p")


def expand_experiment_plan(plan: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Expande el plan maestro en configuraciones individuales.

    Parametros
    ----------
    plan:
        Diccionario con las claves ``base`` y ``design`` (ver
        ``configs/experiment_plan.json``). ``design`` contiene ``baseline``,
        ``densities`` y ``distributions`` con ``name``, ``repetitions`` y
        ``seeds``.

    Retorna
    -------
    list[dict]
        Configuraciones individuales con la estructura de
        ``contracts/input_example.json``. El orden es: caso base (si esta
        habilitado), luego densidades en el orden del plan, luego
        distribuciones en el orden del plan y finalmente semillas en el orden
        indicado.

    Notas
    -----
    - Para el plan maestro se generan exactamente 1 + 4 * (5 + 1 + 5) = 45
      configuraciones individuales en 13 escenarios.
    - La distribucion ``ordered`` es determinista: su semilla puede ser
      ``null`` y el ``run_id`` no lleva sufijo de semilla.
    - Los ``run_id`` se verifican como unicos.

    Raises
    ------
    ValueError
        Si el plan esta incompleto, una distribucion no es valida, las
        repeticiones no coinciden con las semillas o hay ``run_id`` repetidos.
    """
    if not isinstance(plan, Mapping):
        raise TypeError("plan debe ser un diccionario.")
    base = plan.get("base")
    design = plan.get("design")
    if not isinstance(base, Mapping) or not isinstance(design, Mapping):
        raise ValueError("El plan debe contener los objetos 'base' y 'design'.")

    base_config = copy.deepcopy(dict(base))
    if "domain" not in base_config or "initial_conditions" not in base_config:
        raise ValueError("'base' debe incluir al menos domain e initial_conditions.")
    protect_hot = bool(
        base_config.get("obstacles", {}).get("protect_hot_region", True)
    )
    base_experiment_id = str(base_config.get("experiment_id", "factorial"))

    configs: list[dict[str, Any]] = []

    baseline = design.get("baseline", {})
    if not isinstance(baseline, Mapping):
        raise ValueError("'design.baseline' debe ser un objeto.")
    if baseline.get("enabled", True):
        config = copy.deepcopy(base_config)
        config["experiment_id"] = str(
            baseline.get("experiment_id", "baseline")
        )
        config["run_id"] = str(baseline.get("run_id", "baseline"))
        config["obstacles"] = {
            "distribution": "none",
            "density": 0.0,
            "seed": None,
            "protect_hot_region": protect_hot,
        }
        configs.append(_ordered_config(config))

    densities = design.get("densities", [])
    distributions = design.get("distributions", [])
    if not isinstance(densities, Sequence) or isinstance(densities, (str, bytes)):
        raise ValueError("'design.densities' debe ser una lista.")
    if not isinstance(distributions, Sequence) or isinstance(
        distributions, (str, bytes)
    ):
        raise ValueError("'design.distributions' debe ser una lista.")

    for density_raw in densities:
        if isinstance(density_raw, bool) or not isinstance(
            density_raw, (int, float, np.number)
        ):
            raise ValueError("Cada densidad debe ser numerica.")
        density = float(density_raw)
        if not 0.0 <= density <= 1.0:
            raise ValueError("Las densidades deben ser fracciones en [0, 1].")
        label = _density_label(density)

        for spec in distributions:
            if not isinstance(spec, Mapping):
                raise ValueError("Cada distribucion debe ser un objeto.")
            name = str(spec.get("name", ""))
            if name not in ALLOWED_PLAN_DISTRIBUTIONS:
                raise ValueError(
                    f"Distribucion no soportada en el plan: {name!r}."
                )
            seeds = spec.get("seeds")
            repetitions = spec.get("repetitions", len(seeds) if seeds is not None else None)
            if seeds is None:
                if name == "ordered":
                    if not isinstance(repetitions, int) or repetitions < 1:
                        raise ValueError(
                            "La distribucion 'ordered' requiere repetitions >= 1."
                        )
                    seeds = [None] * repetitions
                else:
                    raise ValueError(
                        f"La distribucion '{name}' requiere una lista 'seeds'."
                    )
            if not isinstance(seeds, Sequence) or isinstance(seeds, (str, bytes)):
                raise ValueError("'seeds' debe ser una lista.")
            if repetitions is None:
                repetitions = len(seeds)
            if (
                isinstance(repetitions, bool)
                or not isinstance(repetitions, int)
                or repetitions != len(seeds)
            ):
                raise ValueError(
                    f"'{name}': repetitions ({repetitions!r}) debe coincidir "
                    f"con el numero de semillas ({len(seeds)})."
                )

            for seed in seeds:
                if name in STOCHASTIC_DISTRIBUTIONS:
                    if seed is None or isinstance(seed, bool) or not isinstance(
                        seed, (int, np.integer)
                    ):
                        raise ValueError(
                            f"La distribucion '{name}' requiere semillas enteras."
                        )
                    seed_value: int | None = int(seed)
                    run_id = f"{name}_{label}_seed{seed_value}"
                else:
                    if seed is not None and (
                        isinstance(seed, bool) or not isinstance(seed, (int, np.integer))
                    ):
                        raise ValueError(
                            "La semilla de 'ordered' debe ser null o entera."
                        )
                    seed_value = None if seed is None else int(seed)
                    run_id = (
                        f"{name}_{label}"
                        if seed_value is None
                        else f"{name}_{label}_seed{seed_value}"
                    )
                config = copy.deepcopy(base_config)
                config["experiment_id"] = base_experiment_id
                config["run_id"] = run_id
                config["obstacles"] = {
                    "distribution": name,
                    "density": density,
                    "seed": seed_value,
                    "protect_hot_region": protect_hot,
                }
                configs.append(_ordered_config(config))

    run_ids = [config["run_id"] for config in configs]
    if len(set(run_ids)) != len(run_ids):
        raise ValueError("El plan genera run_id duplicados; revise densidades y semillas.")
    return configs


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

    Retorna
    -------
    dict
        ``{"config": dict, "summary": dict, "timeseries": list[dict],
        "snapshots": dict | None}``. Ante errores de validacion o ejecucion no
        lanza la excepcion: retorna ``summary["status"] == "failed"`` y guarda
        el detalle en la clave adicional ``"error"``.

    Notas
    -----
    - La sesion registra siempre el estado inicial (iteracion 0, tiempo 0).
    - Las metricas se registran cada ``evaluation.metric_interval_steps`` y se
      garantiza un registro final; los snapshots se capturan en la iteracion 0,
      cada ``snapshot_interval_steps`` y en el estado final si no coincide.
    - Los componentes reales y provisionales pueden combinarse mediante
      ``dependencies``; los mocks nunca se seleccionan automaticamente.
    """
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

    try:
        resolved = resolve_dependencies(
            dependencies,
            simulator_cls=simulator_cls,
            tracker_cls=tracker_cls,
            validate_fn=validate_fn,
        )
        session = SimulationSession(config_copy, dependencies=resolved)
        session.run_to_completion()
        result.update(session.get_results())
        return result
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
        return result


def run_experiment_batch(
    plan: Mapping[str, Any] | Sequence[Mapping[str, Any]],
    dependencies: ExperimentDependencies | Mapping[str, Any] | None = None,
    *,
    simulator_cls: Any | None = None,
    tracker_cls: Any | None = None,
    validate_fn: Callable[[Mapping[str, Any]], Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Ejecuta un lote de experimentos.

    Parametros
    ----------
    plan:
        Plan maestro (con ``base`` y ``design``) que se expande con
        ``expand_experiment_plan``, o una lista ya expandida de configuraciones
        individuales.
    dependencies:
        Conjunto explicito de dependencias (reales, provisionales o mixtas).
    simulator_cls, tracker_cls, validate_fn:
        Componentes a inyectar. Si se omiten se usan los reales. Para el flujo
        provisional con mocks, pasarlos explicitamente desde ``fixtures/``.

    Retorna
    -------
    list[dict]
        Un resultado por configuracion, en el mismo orden.
    """
    if isinstance(plan, Mapping):
        if "design" not in plan or "base" not in plan:
            raise ValueError("El plan debe contener 'base' y 'design'.")
        configs = expand_experiment_plan(plan)
    elif isinstance(plan, Sequence) and not isinstance(plan, (str, bytes)):
        configs = [copy.deepcopy(dict(config)) for config in plan]
    else:
        raise TypeError("plan debe ser un plan maestro o una lista de configuraciones.")

    return [
        run_experiment(
            config,
            dependencies,
            simulator_cls=simulator_cls,
            tracker_cls=tracker_cls,
            validate_fn=validate_fn,
        )
        for config in configs
    ]
