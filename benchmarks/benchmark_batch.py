"""Benchmark reproducible de ejecucion secuencial por lotes (I4 V0.2.1).

Ejecuta un lote piloto de siete simulaciones (diseno oficial salvo por la
seleccion reducida de escenarios) usando el flujo real de
``run_experiment_batch``. Por defecto utiliza las dependencias reales
disponibles (I1, I3 y ``validate_config`` de I2); opcionalmente permite medir
el flujo provisional con los mocks de ``fixtures/`` mediante ``--mode mocks``.

Las mediciones se escriben en ``results/benchmarks/pilot_timings.csv`` y
``results/benchmarks/benchmark_report.json``. La instrumentacion de tiempos
se realiza con envoltorios externos que delegan en los componentes reales, sin
modificar el simulador, el tracker ni el ejecutor.
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import os
import platform
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
FIXTURES = ROOT / "fixtures"
for _path in (str(ROOT), str(SRC)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import numpy as np

from experimentation import (
    ExperimentDependencies,
    describe_dependencies,
    run_experiment,
    run_experiment_batch,
    update_config,
)

PILOT_ORDER = [
    "baseline",
    "random_05_seed42",
    "random_30_seed42",
    "ordered_05",
    "ordered_30",
    "grouped_05_seed42",
    "grouped_30_seed42",
]

TIMING_COLUMNS = [
    "repetition",
    "order",
    "run_id",
    "distribution",
    "density",
    "seed",
    "status",
    "iterations",
    "snapshots",
    "total_simulation_time_s",
    "initialization_time_s",
    "validation_time_s",
    "simulator_init_time_s",
    "tracker_init_time_s",
    "simulator_step_time_s",
    "metrics_time_s",
    "temperature_read_time_s",
    "avg_time_per_iteration_s",
    "snapshot_overhead_time_s",
    "result_size_bytes",
    "result_size_mb",
    "batch_total_time_s",
]


def _memory_info() -> dict[str, float]:
    """Consumo de memoria del proceso actual en MiB."""
    try:
        import psutil

        process = psutil.Process()
        info = process.memory_info()
        rss = float(getattr(info, "rss", getattr(info, "wset", 0)))
        peak = float(getattr(info, "peak_wset", rss))
        return {
            "rss_mb": rss / (1024.0 * 1024.0),
            "peak_rss_mb": peak / (1024.0 * 1024.0),
        }
    except Exception:
        pass
    try:
        import resource

        peak_kb = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        return {
            "rss_mb": 0.0,
            "peak_rss_mb": peak_kb / 1024.0,
        }
    except Exception:
        pass
    return {"rss_mb": 0.0, "peak_rss_mb": 0.0}


def _environment_info() -> dict[str, Any]:
    cpu_logical = os.cpu_count()
    cpu_physical = None
    ram_total_bytes = None
    try:
        import psutil

        cpu_physical = psutil.cpu_count(logical=False)
        ram_total_bytes = int(psutil.virtual_memory().total)
    except Exception:
        pass
    if ram_total_bytes is None:
        try:
            # Windows: GetPhysicallyInstalledSystemMemory devuelve KiB.
            import ctypes

            kb = ctypes.c_ulonglong()
            if ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(
                ctypes.byref(kb)
            ):
                ram_total_bytes = int(kb.value) * 1024
        except Exception:
            pass
    return {
        "platform": platform.platform(),
        "system": platform.system(),
        "release": platform.release(),
        "version": platform.version(),
        "machine": platform.machine(),
        "processor": platform.processor(),
        "cpu_logical": cpu_logical,
        "cpu_physical": cpu_physical,
        "ram_total_bytes": ram_total_bytes,
        "ram_total_gib": (
            round(ram_total_bytes / (1024.0**3), 3) if ram_total_bytes else None
        ),
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "python_executable": sys.executable,
        "numpy_version": np.__version__,
        "pid": os.getpid(),
    }


def _estimate_memory_bytes(value: Any) -> int:
    """Estimacion del tamano en memoria de una estructura de resultados."""
    if isinstance(value, np.ndarray):
        return int(value.nbytes + sys.getsizeof(value))
    if isinstance(value, dict):
        return int(
            sys.getsizeof(value)
            + sum(
                _estimate_memory_bytes(key) + _estimate_memory_bytes(item)
                for key, item in value.items()
            )
        )
    if isinstance(value, (list, tuple, set, frozenset)):
        return int(
            sys.getsizeof(value)
            + sum(_estimate_memory_bytes(item) for item in value)
        )
    return int(sys.getsizeof(value))


class _TimingState:
    """Estado mutable compartido por los envoltorios de instrumentacion."""

    def __init__(self) -> None:
        self.begin_run()

    def begin_run(self) -> None:
        self.start_time = time.perf_counter()
        self.validation_time = 0.0
        self.simulator_init_time = 0.0
        self.tracker_init_time = 0.0
        self.metrics_time = 0.0
        self.metrics_updates = 0
        self.initial_metrics_time: float | None = None
        self.step_time = 0.0
        self.step_calls = 0
        self.iterations = 0
        self.temperature_read_time = 0.0
        self.init_duration: float | None = None

    def snapshot(self) -> dict[str, Any]:
        initial_metrics = (
            self.metrics_time
            if self.initial_metrics_time is None
            else self.initial_metrics_time
        )
        runtime_metrics = max(0.0, self.metrics_time - initial_metrics)
        return {
            "validation_time_s": float(self.validation_time),
            "simulator_init_time_s": float(self.simulator_init_time),
            "tracker_init_time_s": float(self.tracker_init_time),
            "initialization_time_s": (
                None if self.init_duration is None else float(self.init_duration)
            ),
            "simulator_step_time_s": float(self.step_time),
            "metrics_time_s": float(runtime_metrics),
            "temperature_read_time_s": float(self.temperature_read_time),
            "step_calls": int(self.step_calls),
            "iterations": int(self.iterations),
            "metrics_updates": int(self.metrics_updates),
        }


def _build_instrumented_dependencies(
    mode: str, state: _TimingState
) -> tuple[ExperimentDependencies, dict[str, Any]]:
    """Construye envoltorios de tiempo alrededor de componentes reales/mocks."""
    if mode == "mocks":
        if str(FIXTURES) not in sys.path:
            sys.path.insert(0, str(FIXTURES))
        from mock_metrics import MockMetricsTracker
        from mock_simulator import MockHeatSimulator
        from mock_validation import mock_validate_config

        underlying = ExperimentDependencies(
            simulator_cls=MockHeatSimulator,
            tracker_cls=MockMetricsTracker,
            validate_fn=mock_validate_config,
        )
        provenance = describe_dependencies(underlying)
    else:
        underlying = ExperimentDependencies(
            simulator_cls=None, tracker_cls=None, validate_fn=None
        )
        provenance = describe_dependencies(underlying)
        resolved_real = ExperimentDependencies(
            simulator_cls=__import__(
                "simulation.simulator", fromlist=["HeatSimulator"]
            ).HeatSimulator,
            tracker_cls=__import__(
                "metrics.tracker", fromlist=["MetricsTracker"]
            ).MetricsTracker,
            validate_fn=__import__(
                "validation.verification", fromlist=["validate_config"]
            ).validate_config,
        )
        underlying = resolved_real

    underlying_simulator = underlying.simulator_cls
    underlying_tracker = underlying.tracker_cls
    underlying_validate = underlying.validate_fn

    def timed_validate(config):
        state.begin_run()
        started = time.perf_counter()
        result = underlying_validate(config)
        state.validation_time = time.perf_counter() - started
        return result

    class _TimedSimulatorInstance:
        def __init__(self, inner: Any) -> None:
            self._inner = inner

        def step(self, n: int = 1) -> None:
            now = time.perf_counter()
            if state.init_duration is None:
                state.init_duration = now - state.start_time
                state.initial_metrics_time = state.metrics_time
            started = now
            self._inner.step(n)
            state.step_time += time.perf_counter() - started
            state.step_calls += 1
            state.iterations += int(n)

        def get_temperature(self) -> np.ndarray:
            started = time.perf_counter()
            result = self._inner.get_temperature()
            state.temperature_read_time += time.perf_counter() - started
            return result

        def get_obstacles(self) -> np.ndarray:
            return self._inner.get_obstacles()

        def get_time(self) -> float:
            return float(self._inner.get_time())

        def reset(self) -> None:
            self._inner.reset()

        def __getattr__(self, name: str) -> Any:
            return getattr(self._inner, name)

    class TimedSimulator:
        @classmethod
        def from_config(cls, config):
            started = time.perf_counter()
            inner = underlying_simulator.from_config(config)
            state.simulator_init_time += time.perf_counter() - started
            return _TimedSimulatorInstance(inner)

    class _TimedTrackerInstance:
        def __init__(self, inner: Any) -> None:
            self._inner = inner

        def update(self, T: np.ndarray, time_value: float) -> None:
            started = time.perf_counter()
            self._inner.update(T, time_value)
            state.metrics_time += time.perf_counter() - started
            state.metrics_updates += 1

        def get_history(self):
            return self._inner.get_history()

        def get_summary(self):
            return self._inner.get_summary()

        def reset(self) -> None:
            self._inner.reset()

        def __getattr__(self, name: str) -> Any:
            return getattr(self._inner, name)

    class TimedTracker:
        @classmethod
        def from_config(cls, config, mask):
            started = time.perf_counter()
            inner = underlying_tracker.from_config(config, mask)
            state.tracker_init_time += time.perf_counter() - started
            return _TimedTrackerInstance(inner)

    instrumented = ExperimentDependencies(
        simulator_cls=TimedSimulator,
        tracker_cls=TimedTracker,
        validate_fn=timed_validate,
    )
    provenance = copy.deepcopy(provenance)
    provenance["instrumentation"] = (
        "Envoltorios de benchmark que delegan en los componentes listados; "
        "no forman parte del ejecutor principal."
    )
    return instrumented, provenance


def build_pilot_plan(
    *,
    max_time_override: float | None = None,
    warmup_steps: int | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Construye el plan piloto de 7 configuraciones a partir del plan oficial."""
    official_plan = json.loads(
        (ROOT / "configs" / "experiment_plan.json").read_text(encoding="utf-8")
    )
    pilot_plan = copy.deepcopy(official_plan)
    pilot_plan["design"] = {
        "baseline": {
            "enabled": True,
            "run_id": "baseline",
            "experiment_id": "baseline",
        },
        "densities": [0.05, 0.30],
        "distributions": [
            {"name": "random", "repetitions": 1, "seeds": [42]},
            {"name": "ordered", "repetitions": 1, "seeds": [None]},
            {"name": "grouped", "repetitions": 1, "seeds": [42]},
        ],
    }
    from experimentation import expand_experiment_plan

    expanded = {config["run_id"]: config for config in expand_experiment_plan(pilot_plan)}
    missing = [run_id for run_id in PILOT_ORDER if run_id not in expanded]
    if missing:
        raise RuntimeError(f"El plan piloto no genero las configuraciones esperadas: {missing}")
    configs = [expanded[run_id] for run_id in PILOT_ORDER]
    if max_time_override is not None:
        configs = [
            update_config(config, {"simulation.max_time": float(max_time_override)})
            for config in configs
        ]
    plan_for_output = copy.deepcopy(pilot_plan)
    if max_time_override is not None:
        plan_for_output["measurement_override"] = {
            "simulation.max_time": float(max_time_override)
        }
    if warmup_steps is not None:
        plan_for_output["warmup_steps"] = int(warmup_steps)
    return plan_for_output, configs


def _resolve_mode_provenance(mode: str) -> dict[str, Any]:
    if mode == "mocks":
        if str(FIXTURES) not in sys.path:
            sys.path.insert(0, str(FIXTURES))
        from mock_metrics import MockMetricsTracker
        from mock_simulator import MockHeatSimulator
        from mock_validation import mock_validate_config

        return describe_dependencies(
            ExperimentDependencies(
                simulator_cls=MockHeatSimulator,
                tracker_cls=MockMetricsTracker,
                validate_fn=mock_validate_config,
            )
        )
    return describe_dependencies(
        ExperimentDependencies(simulator_cls=None, tracker_cls=None, validate_fn=None)
    )


def _summary_stats(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"mean": None, "median": None, "min": None, "max": None, "stdev": None}
    return {
        "mean": float(statistics.mean(values)),
        "median": float(statistics.median(values)),
        "min": float(min(values)),
        "max": float(max(values)),
        "stdev": float(statistics.stdev(values)) if len(values) > 1 else 0.0,
    }


def _project_45(
    per_config_stats: dict[str, dict[str, Any]],
    density_values: list[float],
) -> dict[str, Any]:
    """Proyeccion estratificada por distribucion y densidad."""

    def mean_total(run_id: str) -> float:
        return float(per_config_stats[run_id]["total_simulation_time_s"]["mean"])

    def mean_volume(run_id: str) -> float:
        return float(per_config_stats[run_id]["result_size_bytes"]["mean"])

    baseline_time = mean_total("baseline")
    baseline_volume = mean_volume("baseline")
    ids = {
        "random": {
            0.05: "random_05_seed42",
            0.30: "random_30_seed42",
        },
        "ordered": {
            0.05: "ordered_05",
            0.30: "ordered_30",
        },
        "grouped": {
            0.05: "grouped_05_seed42",
            0.30: "grouped_30_seed42",
        },
    }

    def interpolate(metric_fn, distribution: str, density: float) -> float:
        low_id = ids[distribution][0.05]
        high_id = ids[distribution][0.30]
        low = metric_fn(low_id)
        high = metric_fn(high_id)
        if density <= 0.05:
            return low
        if density >= 0.30:
            return high
        return low + (high - low) * ((density - 0.05) / 0.25)

    scenarios: list[dict[str, Any]] = []
    total_time = baseline_time
    total_volume = baseline_volume
    scenarios.append(
        {
            "run_id": "baseline",
            "distribution": "none",
            "density": 0.0,
            "repetitions": 1,
            "estimated_time_per_simulation_s": baseline_time,
            "estimated_total_time_s": baseline_time,
            "estimated_volume_per_simulation_bytes": baseline_volume,
            "estimated_total_volume_bytes": baseline_volume,
        }
    )
    repetition_counts = {"random": 5, "ordered": 1, "grouped": 5}
    for distribution, repetitions in repetition_counts.items():
        for density in density_values:
            t_sim = interpolate(mean_total, distribution, density)
            v_sim = interpolate(mean_volume, distribution, density)
            scenarios.append(
                {
                    "distribution": distribution,
                    "density": density,
                    "repetitions": repetitions,
                    "estimated_time_per_simulation_s": t_sim,
                    "estimated_total_time_s": t_sim * repetitions,
                    "estimated_volume_per_simulation_bytes": v_sim,
                    "estimated_total_volume_bytes": v_sim * repetitions,
                }
            )
            total_time += t_sim * repetitions
            total_volume += v_sim * repetitions

    simple_mean_time = statistics.mean(
        float(stats["total_simulation_time_s"]["mean"])
        for stats in per_config_stats.values()
    ) * 45.0
    return {
        "method": (
            "Proyeccion estratificada: baseline medido + interpolacion lineal "
            "entre densidades 0.05 y 0.30 por distribucion, multiplicada por las "
            "repeticiones oficiales (random 5, ordered 1, grouped 5)."
        ),
        "official_densities": density_values,
        "official_counts": {
            "baseline": 1,
            "random": 20,
            "ordered": 4,
            "grouped": 20,
            "total": 45,
        },
        "scenarios": scenarios,
        "estimated_total_time_s": float(total_time),
        "estimated_total_time_min": float(total_time / 60.0),
        "simple_mean_extrapolation_time_s": float(simple_mean_time),
        "simple_mean_extrapolation_time_min": float(simple_mean_time / 60.0),
        "estimated_total_result_volume_bytes": float(total_volume),
        "estimated_total_result_volume_mb": float(total_volume / (1024.0 * 1024.0)),
        "note": (
            "La proyeccion usa los parametros oficiales 25x25x25, dt=0.001 s, "
            "max_time=2 s y metric_interval=1. Solo son mediciones del entorno "
            "actual y no sustituyen la ejecucion cientifica definitiva."
        ),
    }


def _recommendation(
    projected_minutes: float,
) -> dict[str, Any]:
    if projected_minutes < 5.0:
        decision = "keep_sequential"
        rationale = (
            f"La proyeccion para 45 simulaciones es {projected_minutes:.2f} min "
            "(< 5 min). Mantener la ejecucion secuencial evita complejidad y "
            "riesgos de memoria sin beneficio operativo relevante."
        )
    elif projected_minutes <= 15.0:
        decision = "evaluate_parallelism"
        rationale = (
            f"La proyeccion es {projected_minutes:.2f} min (entre 5 y 15 min). "
            "Evaluar si el ahorro potencial justifica la complejidad adicional; "
            "no incorporar paralelismo sin prueba aislada y beneficio claro."
        )
    else:
        decision = "consider_parallel_probe"
        rationale = (
            f"La proyeccion es {projected_minutes:.2f} min (> 15 min). "
            "Considerar una prueba aislada de paralelismo entre simulaciones "
            "independientes con 2 y 4 procesos antes de decidir."
        )
    return {
        "criteria": {
            "less_than_5_min": "mantener ejecucion secuencial",
            "5_to_15_min": "evaluar si el ahorro potencial justifica la complejidad",
            "more_than_15_min": "considerar prueba de paralelismo (2 y 4 procesos)",
        },
        "projected_minutes": projected_minutes,
        "decision": decision,
        "rationale": rationale,
        "isolated_parallel_probe_performed": False,
        "parallelism_incorporated_in_runner": False,
    }


def run_benchmark(
    *,
    repetitions: int = 3,
    mode: str = "real",
    max_time_override: float | None = None,
    warmup: bool = True,
    verbose: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Ejecuta el benchmark y retorna (filas, reporte)."""
    if repetitions < 1:
        raise ValueError("repetitions debe ser >= 1.")
    if mode not in {"real", "mocks"}:
        raise ValueError("mode debe ser 'real' o 'mocks'.")

    memory_start = _memory_info()
    plan_info, configs = build_pilot_plan(max_time_override=max_time_override)
    state = _TimingState()
    instrumented_deps, provenance = _build_instrumented_dependencies(mode, state)

    # Calentamiento separado de las mediciones: una ejecucion del baseline.
    warmup_info: dict[str, Any] | None = None
    if warmup:
        warmup_config = copy.deepcopy(configs[0])
        started = time.perf_counter()
        warmup_result = run_experiment(
            warmup_config, dependencies=instrumented_deps
        )
        warmup_elapsed = time.perf_counter() - started
        warmup_info = {
            "description": (
                "Ejecucion de calentamiento separada: baseline completo con los "
                "mismos parametros del lote; descartada de las mediciones."
                if max_time_override is None
                else (
                    "Ejecucion de calentamiento separada: baseline con la "
                    "sobrescritura de max_time del benchmark rapido; descartada."
                )
            ),
            "run_id": warmup_config.get("run_id"),
            "max_time_s": warmup_config["simulation"]["max_time"],
            "elapsed_s": float(warmup_elapsed),
            "status": warmup_result["summary"]["status"],
            "completed": warmup_result["summary"]["status"] == "completed",
        }
        del warmup_result
    memory_after_warmup = _memory_info()

    rows: list[dict[str, Any]] = []
    repetition_summaries: list[dict[str, Any]] = []
    measured_start = time.perf_counter()
    for repetition in range(1, repetitions + 1):
        current_rows: list[dict[str, Any]] = []

        def on_progress(event: dict[str, Any]) -> None:
            result = event["result"]
            summary = result["summary"]
            record = state.snapshot()
            config = result["config"]
            total_sim = float(event["elapsed"])
            initialization = record["initialization_time_s"]
            if initialization is None:
                initialization = max(
                    0.0,
                    total_sim
                    - record["simulator_step_time_s"]
                    - record["metrics_time_s"],
                )
            overhead = max(
                0.0,
                total_sim
                - float(initialization)
                - record["simulator_step_time_s"]
                - record["metrics_time_s"],
            )
            iterations = int(record["iterations"])
            snapshots = result.get("snapshots")
            snapshot_count = (
                int(snapshots["temperature"].shape[0])
                if snapshots is not None
                else 0
            )
            row = {
                "repetition": repetition,
                "order": int(event["index"]),
                "run_id": summary.get("run_id"),
                "distribution": config["obstacles"]["distribution"],
                "density": float(config["obstacles"]["density"]),
                "seed": config["obstacles"]["seed"],
                "status": summary.get("status"),
                "iterations": iterations,
                "snapshots": snapshot_count,
                "total_simulation_time_s": total_sim,
                "initialization_time_s": float(initialization),
                "validation_time_s": record["validation_time_s"],
                "simulator_init_time_s": record["simulator_init_time_s"],
                "tracker_init_time_s": record["tracker_init_time_s"],
                "simulator_step_time_s": record["simulator_step_time_s"],
                "metrics_time_s": record["metrics_time_s"],
                "temperature_read_time_s": record["temperature_read_time_s"],
                "avg_time_per_iteration_s": (
                    total_sim / iterations if iterations > 0 else 0.0
                ),
                "snapshot_overhead_time_s": float(overhead),
                "result_size_bytes": 0,  # se completa tras el lote
                "result_size_mb": 0.0,
                "batch_total_time_s": None,  # se completa tras el lote
            }
            current_rows.append(row)
            if verbose:
                print(
                    f"rep {repetition} [{event['index']}/{event['total']}] "
                    f"{row['run_id']}: {row['status']} "
                    f"total={total_sim:.3f}s init={initialization:.4f}s"
                )

        batch_started = time.perf_counter()
        results = run_experiment_batch(
            configs,
            dependencies=instrumented_deps,
            progress_callback=on_progress,
            verbose=False,
        )
        batch_elapsed = time.perf_counter() - batch_started
        for row, result in zip(current_rows, results):
            size_bytes = _estimate_memory_bytes(result)
            row["result_size_bytes"] = int(size_bytes)
            row["result_size_mb"] = float(size_bytes / (1024.0 * 1024.0))
            row["batch_total_time_s"] = float(batch_elapsed)
        rows.extend(current_rows)
        completed = sum(
            1 for result in results if result["summary"].get("status") == "completed"
        )
        failed = len(results) - completed
        result_volume = sum(row["result_size_bytes"] for row in current_rows)
        memory = _memory_info()
        repetition_summaries.append(
            {
                "repetition": repetition,
                "batch_total_time_s": float(batch_elapsed),
                "sum_simulation_time_s": float(
                    sum(row["total_simulation_time_s"] for row in current_rows)
                ),
                "mean_simulation_time_s": float(
                    statistics.mean(
                        row["total_simulation_time_s"] for row in current_rows
                    )
                ),
                "completed": completed,
                "failed": failed,
                "result_volume_bytes": int(result_volume),
                "result_volume_mb": float(result_volume / (1024.0 * 1024.0)),
                "peak_rss_mb": memory["peak_rss_mb"],
                "rss_after_batch_mb": memory["rss_mb"],
            }
        )
        del results
    measured_total_wall = time.perf_counter() - measured_start

    # Estadisticas por configuracion
    per_config_stats: dict[str, dict[str, Any]] = {}
    for run_id in PILOT_ORDER:
        run_rows = [row for row in rows if row["run_id"] == run_id]
        per_config_stats[run_id] = {
            "distribution": run_rows[0]["distribution"],
            "density": run_rows[0]["density"],
            "seed": run_rows[0]["seed"],
            "status": sorted({row["status"] for row in run_rows}),
            "repetitions": len(run_rows),
            "total_simulation_time_s": _summary_stats(
                [row["total_simulation_time_s"] for row in run_rows]
            ),
            "initialization_time_s": _summary_stats(
                [row["initialization_time_s"] for row in run_rows]
            ),
            "simulator_step_time_s": _summary_stats(
                [row["simulator_step_time_s"] for row in run_rows]
            ),
            "metrics_time_s": _summary_stats(
                [row["metrics_time_s"] for row in run_rows]
            ),
            "snapshot_overhead_time_s": _summary_stats(
                [row["snapshot_overhead_time_s"] for row in run_rows]
            ),
            "avg_time_per_iteration_s": _summary_stats(
                [row["avg_time_per_iteration_s"] for row in run_rows]
            ),
            "result_size_bytes": _summary_stats(
                [float(row["result_size_bytes"]) for row in run_rows]
            ),
        }

    batch_times = [item["batch_total_time_s"] for item in repetition_summaries]
    all_sim_times = [row["total_simulation_time_s"] for row in rows]
    all_init = [row["initialization_time_s"] for row in rows]
    all_metrics = [row["metrics_time_s"] for row in rows]
    all_overhead = [row["snapshot_overhead_time_s"] for row in rows]
    all_volume = [float(row["result_size_bytes"]) for row in rows]
    memory_final = _memory_info()
    projection = _project_45(per_config_stats, [0.05, 0.10, 0.20, 0.30])
    max_peak_rss_mb = max(
        memory_start["peak_rss_mb"],
        memory_after_warmup["peak_rss_mb"],
        memory_final["peak_rss_mb"],
        max((item["peak_rss_mb"] for item in repetition_summaries), default=0.0),
    )
    mean_batch_volume_mb = statistics.mean(
        item["result_volume_mb"] for item in repetition_summaries
    )
    base_process_overhead_mb = max(0.0, max_peak_rss_mb - mean_batch_volume_mb)
    projection["observed_process_peak_rss_mb"] = float(max_peak_rss_mb)
    projection["observed_pilot_result_volume_mb"] = float(mean_batch_volume_mb)
    projection["estimated_process_peak_rss_mb_all_results"] = float(
        base_process_overhead_mb + projection["estimated_total_result_volume_mb"]
    )
    projection["estimate_process_peak_note"] = (
        "Estimacion si run_experiment_batch conserva los 45 resultados en "
        "memoria simultaneamente (comportamiento actual): overhead base del "
        "proceso + volumen proyectado de resultados. Si se liberaran los "
        "resultados por ejecucion, el pico se mantendria cerca del medido "
        "para un lote pequeno."
    )
    recommendation = _recommendation(projection["estimated_total_time_min"])

    report: dict[str, Any] = {
        "benchmark": "I4 V0.2.1 — rendimiento de ejecucion secuencial por lotes",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "measurement_scope": {
            "mode": mode,
            "is_provisional": mode == "mocks",
            "note": (
                "Mediciones con mocks provisionales: no extrapolar como "
                "rendimiento del modelo real."
                if mode == "mocks"
                else (
                    "Componentes reales disponibles: I1 (HeatSimulator), I3 "
                    "(MetricsTracker) y validate_config de I2. Las demas "
                    "funciones de I2 no intervienen en el flujo de ejecucion."
                )
            ),
            "instrumentation": provenance.get("instrumentation"),
        },
        "environment": _environment_info(),
        "dependencies_provenance": provenance,
        "memory": {
            "start_peak_rss_mb": memory_start["peak_rss_mb"],
            "after_warmup_peak_rss_mb": memory_after_warmup["peak_rss_mb"],
            "final_peak_rss_mb": memory_final["peak_rss_mb"],
            "max_peak_rss_mb": max_peak_rss_mb,
            "final_rss_mb": memory_final["rss_mb"],
            "result_volume_note": (
                "El volumen de resultados se estima con sys.getsizeof recursivo "
                "sobre config, summary, timeseries y snapshots; el pico de RAM "
                "es el working set/RSS maximo observado del proceso."
            ),
        },
        "plan": {
            "description": (
                "Lote piloto de 7 simulaciones: baseline + densidades 0.05/0.30 "
                "para random, ordered y grouped; 25^3, dt=0.001 s, max_time=2 s, "
                "metric_interval=1, snapshot_interval=50 (plan oficial)."
            ),
            "configurations": [
                {
                    "run_id": config["run_id"],
                    "distribution": config["obstacles"]["distribution"],
                    "density": config["obstacles"]["density"],
                    "seed": config["obstacles"]["seed"],
                    "grid_shape": config["domain"]["grid_shape"],
                    "dt": config["simulation"]["dt"],
                    "max_time": config["simulation"]["max_time"],
                    "metric_interval_steps": config["evaluation"][
                        "metric_interval_steps"
                    ],
                    "snapshot_interval_steps": config["evaluation"][
                        "snapshot_interval_steps"
                    ],
                }
                for config in configs
            ],
            "pilot_plan": {
                "base": plan_info["base"],
                "design": plan_info["design"],
                "measurement_override": plan_info.get("measurement_override"),
            },
        },
        "measurements": {
            "repetitions": repetitions,
            "warmup": warmup_info,
            "measured_total_wall_time_s": float(measured_total_wall),
            "per_repetition": repetition_summaries,
            "batch_total_time_s": _summary_stats(batch_times),
            "simulation_total_time_s": _summary_stats(all_sim_times),
            "initialization_time_s": _summary_stats(all_init),
            "metrics_time_s": _summary_stats(all_metrics),
            "snapshot_overhead_time_s": _summary_stats(all_overhead),
            "result_size_mb": _summary_stats(
                [value / (1024.0 * 1024.0) for value in all_volume]
            ),
            "per_configuration": per_config_stats,
            "notes": {
                "initialization_time_s": (
                    "Incluye validacion, creacion de simulador y tracker, "
                    "registro inicial de metricas y snapshot inicial."
                ),
                "metrics_time_s": (
                    "Tiempo acumulado en Tracker.update durante el avance "
                    "(excluye la actualizacion inicial ya incluida en init)."
                ),
                "snapshot_overhead_time_s": (
                    "Residual no intrusivo: total - init - pasos - metricas; "
                    "agrupa copia de snapshots, lectura de campos y ensamblado "
                    "del resultado, por lo que no aísla solo el snapshot."
                ),
            },
        },
        "projection_45": projection,
        "parallelism_evaluation": recommendation,
    }
    return rows, report


def write_outputs(
    rows: list[dict[str, Any]],
    report: dict[str, Any],
    output_dir: Path,
) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "pilot_timings.csv"
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=TIMING_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            formatted = {}
            for key in TIMING_COLUMNS:
                value = row.get(key)
                if value is None:
                    formatted[key] = ""
                elif isinstance(value, float):
                    formatted[key] = f"{value:.9g}"
                else:
                    formatted[key] = value
            writer.writerow(formatted)
    report_path = output_dir / "benchmark_report.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return csv_path, report_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Benchmark reproducible del lote piloto secuencial (I4 V0.2.1)."
        )
    )
    parser.add_argument(
        "--repetitions",
        type=int,
        default=3,
        help="Numero de repeticiones medidas del lote piloto (por defecto 3).",
    )
    parser.add_argument(
        "--mode",
        choices=("real", "mocks"),
        default="real",
        help=(
            "Dependencias reales disponibles (por defecto) o mocks explicitos "
            "de fixtures/ (mediciones provisionales)."
        ),
    )
    parser.add_argument(
        "--max-time",
        type=float,
        default=None,
        help=(
            "Sobrescribe simulation.max_time solo para pruebas rapidas; no usar "
            "en la medicion oficial."
        ),
    )
    parser.add_argument(
        "--no-warmup",
        action="store_true",
        help="Omite la ejecucion de calentamiento separada.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "results" / "benchmarks",
        help="Directorio de salida para CSV y JSON.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Imprime progreso por simulacion durante el benchmark.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    rows, report = run_benchmark(
        repetitions=args.repetitions,
        mode=args.mode,
        max_time_override=args.max_time,
        warmup=not args.no_warmup,
        verbose=args.verbose,
    )
    csv_path, report_path = write_outputs(rows, report, args.output_dir)
    measurements = report["measurements"]
    projection = report["projection_45"]
    print(f"CSV: {csv_path}")
    print(f"JSON: {report_path}")
    print(
        "Lote piloto: "
        f"{measurements['batch_total_time_s']['mean']:.2f} s/lote (media de "
        f"{report['measurements']['repetitions']} repeticiones)"
    )
    print(
        "Proyeccion 45 simulaciones: "
        f"{projection['estimated_total_time_min']:.2f} min "
        f"({projection['estimated_total_time_s']:.1f} s)"
    )
    print(
        "Decision paralelismo: "
        f"{report['parallelism_evaluation']['decision']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
