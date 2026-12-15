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

from .exporter import SUMMARY_COLUMNS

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
    domain = config.get("domain", {}) if isinstance(config, Mapping) else {}
    physics = config.get("physics", {}) if isinstance(config, Mapping) else {}
    simulation = config.get("simulation", {}) if isinstance(config, Mapping) else {}
    obstacles = config.get("obstacles", {}) if isinstance(config, Mapping) else {}
    evaluation = config.get("evaluation", {}) if isinstance(config, Mapping) else {}
    grid = list(domain.get("grid_shape", [None, None, None]))
    while len(grid) < 3:
        grid.append(None)
    domain_size = list(domain.get("domain_size", [None, None, None]))
    while len(domain_size) < 3:
        domain_size.append(None)
    dx = None
    if all(isinstance(v, (int, float)) for v in list(grid[:3]) + list(domain_size[:3])):
        try:
            dx = float(domain_size[0]) / float(grid[0])
        except (TypeError, ZeroDivisionError):
            dx = None

    summary: dict[str, Any] = {
        "run_id": config.get("run_id"),
        "experiment_id": config.get("experiment_id"),
        "distribution": obstacles.get("distribution", "none"),
        "density_requested": obstacles.get("density"),
        "density_actual": None,
        "seed": obstacles.get("seed"),
        "nx": grid[0],
        "ny": grid[1],
        "nz": grid[2],
        "dx": dx,
        "dt": simulation.get("dt"),
        "diffusivity": physics.get("diffusivity"),
        "final_time": None,
        "homogenization_threshold": evaluation.get("homogenization_threshold"),
        "homogenized": False,
        "homogenization_time": None,
        "effective_diffusivity": None,
        "effective_diffusivity_r2": None,
        "initial_variance": None,
        "final_variance": None,
        "final_gradient": None,
        "status": "failed",
    }
    # Mantener solo las columnas obligatorias en el orden del contrato.
    return {column: summary.get(column) for column in SUMMARY_COLUMNS}


def run_experiment(
    config: Mapping[str, Any],
    *,
    simulator_cls: Any | None = None,
    tracker_cls: Any | None = None,
    validate_fn: Callable[[Mapping[str, Any]], Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Ejecuta una simulacion individual y recolecta resultados.

    Parametros
    ----------
    config:
        Configuracion individual (estructura de ``contracts/input_example.json``).
    simulator_cls:
        Clase/fabrica con la interfaz de ``HeatSimulator`` (metodo
        ``from_config`` y metodos de instancia). Si es ``None`` se usa la
        implementacion real de ``simulation.simulator``.
    tracker_cls:
        Clase/fabrica con la interfaz de ``MetricsTracker``. Si es ``None`` se
        usa la implementacion real de ``metrics.tracker``.
    validate_fn:
        Funcion con la interfaz de ``validate_config``. Si es ``None`` se usa
        la implementacion real de ``validation.verification``.

    Retorna
    -------
    dict
        ``{"config": dict, "summary": dict, "timeseries": list[dict],
        "snapshots": dict | None}``. Ante errores de validacion o ejecucion no
        lanza la excepcion: retorna ``summary["status"] == "failed"`` y guarda
        el detalle en la clave adicional ``"error"``.

    Notas
    -----
    - El estado inicial (iteracion 0, tiempo 0) siempre se registra en
      ``timeseries``.
    - Las metricas se registran cada ``evaluation.metric_interval_steps``.
    - Los snapshots se capturan en la iteracion 0, cada
      ``evaluation.snapshot_interval_steps`` y en el estado final si no
      coincide con un intervalo. Si el intervalo es ``null``, ``snapshots``
      es ``None``.
    - ``density_actual`` se calcula como la fraccion de celdas bloqueadas de
      la mascara efectiva retornada por el simulador.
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

    if validate_fn is None:
        from validation.verification import validate_config as validate_fn
    if simulator_cls is None:
        from simulation.simulator import HeatSimulator as simulator_cls
    if tracker_cls is None:
        from metrics.tracker import MetricsTracker as tracker_cls

    try:
        validation = validate_fn(config_copy)
    except Exception as exc:  # pragma: no cover - defensa ante validadores externos
        result["error"] = f"Error en validacion: {type(exc).__name__}: {exc}"
        return result
    if not isinstance(validation, Mapping) or not validation.get("valid", False):
        errors = validation.get("errors", []) if isinstance(validation, Mapping) else []
        result["error"] = "Configuracion invalida: " + "; ".join(str(e) for e in errors)
        return result

    try:
        simulation_cfg = config_copy["simulation"]
        evaluation_cfg = config_copy["evaluation"]
        dt = float(simulation_cfg["dt"])
        max_time = float(simulation_cfg["max_time"])
        max_steps = int(math.floor(max_time / dt + 1e-9))
        metric_interval = int(evaluation_cfg.get("metric_interval_steps", 1))
        if metric_interval < 1:
            raise ValueError("metric_interval_steps debe ser >= 1.")
        raw_snapshot_interval = evaluation_cfg.get("snapshot_interval_steps")
        snapshot_interval = (
            None if raw_snapshot_interval is None else int(raw_snapshot_interval)
        )
        if snapshot_interval is not None and snapshot_interval < 1:
            raise ValueError("snapshot_interval_steps debe ser >= 1 o null.")
        stop_on_homogenization = bool(
            simulation_cfg.get("stop_on_homogenization", False)
        )
        homogenization_threshold = float(
            evaluation_cfg.get("homogenization_threshold", 0.0)
        )
        range_threshold_raw = evaluation_cfg.get("temperature_range_threshold")
        range_threshold = (
            None if range_threshold_raw is None else float(range_threshold_raw)
        )

        simulator = simulator_cls.from_config(config_copy)
        initial_mask = simulator.get_obstacles()
        tracker = tracker_cls.from_config(config_copy, initial_mask)

        snapshot_temperatures: list[np.ndarray] = []
        snapshot_times: list[float] = []
        snapshot_iterations: list[int] = []

        def capture(iteration_value: int, time_value: float, field: np.ndarray) -> None:
            if snapshot_interval is None:
                return
            snapshot_temperatures.append(np.array(field, dtype=np.float64, copy=True))
            snapshot_times.append(float(time_value))
            snapshot_iterations.append(int(iteration_value))

        T_current = simulator.get_temperature()
        time_current = float(simulator.get_time())
        tracker.update(T_current, time_current)
        capture(0, time_current, T_current)

        iteration = 0
        while iteration < max_steps:
            simulator.step(1)
            iteration += 1
            time_current = float(simulator.get_time())
            T_current = simulator.get_temperature()
            if iteration % metric_interval == 0:
                tracker.update(T_current, time_current)
            if snapshot_interval is not None and iteration % snapshot_interval == 0:
                capture(iteration, time_current, T_current)
            if stop_on_homogenization:
                history = tracker.get_history()
                if history:
                    last = history[-1]
                    variance = last.get("temperature_variance")
                    variance_ok = (
                        variance is not None
                        and float(variance) <= homogenization_threshold
                    )
                    range_ok = False
                    if (
                        range_threshold is not None
                        and last.get("temperature_max") is not None
                        and last.get("temperature_min") is not None
                    ):
                        thermal_range = float(last["temperature_max"]) - float(
                            last["temperature_min"]
                        )
                        range_ok = thermal_range <= range_threshold
                    if variance_ok or range_ok:
                        break

        if snapshot_interval is not None and (
            not snapshot_iterations or snapshot_iterations[-1] != iteration
        ):
            capture(iteration, time_current, T_current)

        history = tracker.get_history()
        tracker_summary = tracker.get_summary()
        if not isinstance(tracker_summary, Mapping):
            raise TypeError("get_summary() debe retornar un diccionario.")
        if not isinstance(history, Sequence) or isinstance(history, (str, bytes)):
            raise TypeError("get_history() debe retornar una lista de registros.")

        summary = _base_summary(config_copy)
        for key in (
            "initial_variance",
            "final_variance",
            "final_gradient",
            "homogenized",
            "homogenization_time",
            "effective_diffusivity",
            "effective_diffusivity_r2",
        ):
            if key in tracker_summary:
                summary[key] = tracker_summary[key]
        summary["homogenized"] = bool(summary.get("homogenized", False))
        if not summary["homogenized"]:
            summary["homogenization_time"] = None
        else:
            h_time = summary.get("homogenization_time")
            summary["homogenization_time"] = (
                None if h_time is None else float(h_time)
            )
        for key in ("effective_diffusivity", "effective_diffusivity_r2"):
            if summary.get(key) is not None:
                summary[key] = float(summary[key])
        mask_final = simulator.get_obstacles()
        summary["density_actual"] = float(np.mean(mask_final)) if mask_final.size else 0.0
        summary["final_time"] = float(time_current)
        summary["status"] = "completed"
        summary = {column: summary.get(column) for column in SUMMARY_COLUMNS}

        if snapshot_interval is not None and snapshot_temperatures:
            snapshots: dict[str, Any] | None = {
                "temperature": np.stack(snapshot_temperatures, axis=0),
                "mask": np.array(initial_mask, dtype=bool, copy=True),
                "times": np.asarray(snapshot_times, dtype=np.float64),
                "iterations": np.asarray(snapshot_iterations, dtype=np.int64),
            }
        else:
            snapshots = None

        result.update(
            {
                "summary": summary,
                "timeseries": [copy.deepcopy(dict(record)) for record in history],
                "snapshots": snapshots,
            }
        )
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
            simulator_cls=simulator_cls,
            tracker_cls=tracker_cls,
            validate_fn=validate_fn,
        )
        for config in configs
    ]
