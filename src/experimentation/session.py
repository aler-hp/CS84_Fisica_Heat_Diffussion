"""Sesion de simulacion incremental reutilizable por el runner y la GUI (I4).

Una ``SimulationSession`` valida e inicializa el simulador real o provisional
inyectado, registra el estado inicial, avanza iteraciones de una en una o en
bloques, registra metricas y snapshots segun la configuracion, detecta las
condiciones de finalizacion y conserva los resultados en memoria. No
reimplementa fisica, validacion ni formulas de metricas.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Mapping
from numbers import Integral
from typing import Any

import numpy as np

from .dependencies import ExperimentDependencies, resolve_dependencies
from .exporter import SUMMARY_COLUMNS


class ConfigurationError(ValueError):
    """Error de configuracion detectado por el validador o por la sesion."""


def base_summary(config: Mapping[str, Any]) -> dict[str, Any]:
    """Construye la parte de configuracion del resumen de salida.

    Mantiene exactamente las columnas y el orden de ``SUMMARY_COLUMNS``.
    """
    domain = config.get("domain", {}) if isinstance(config, Mapping) else {}
    physics = config.get("physics", {}) if isinstance(config, Mapping) else {}
    simulation = config.get("simulation", {}) if isinstance(config, Mapping) else {}
    obstacles = config.get("obstacles", {}) if isinstance(config, Mapping) else {}
    evaluation = config.get("evaluation", {}) if isinstance(config, Mapping) else {}
    grid = list(domain.get("grid_shape", [None, None, None])) if isinstance(domain, Mapping) else [None, None, None]
    while len(grid) < 3:
        grid.append(None)
    domain_size = (
        list(domain.get("domain_size", [None, None, None]))
        if isinstance(domain, Mapping)
        else [None, None, None]
    )
    while len(domain_size) < 3:
        domain_size.append(None)
    dx = None
    if all(
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        for value in list(grid[:3]) + list(domain_size[:3])
    ):
        try:
            dx = float(domain_size[0]) / float(grid[0])
        except (TypeError, ZeroDivisionError):
            dx = None

    summary: dict[str, Any] = {
        "run_id": config.get("run_id") if isinstance(config, Mapping) else None,
        "experiment_id": config.get("experiment_id") if isinstance(config, Mapping) else None,
        "distribution": obstacles.get("distribution", "none") if isinstance(obstacles, Mapping) else "none",
        "density_requested": obstacles.get("density") if isinstance(obstacles, Mapping) else None,
        "density_actual": None,
        "seed": obstacles.get("seed") if isinstance(obstacles, Mapping) else None,
        "nx": grid[0],
        "ny": grid[1],
        "nz": grid[2],
        "dx": dx,
        "dt": simulation.get("dt") if isinstance(simulation, Mapping) else None,
        "diffusivity": physics.get("diffusivity") if isinstance(physics, Mapping) else None,
        "final_time": None,
        "homogenization_threshold": (
            evaluation.get("homogenization_threshold")
            if isinstance(evaluation, Mapping)
            else None
        ),
        "homogenized": False,
        "homogenization_time": None,
        "effective_diffusivity": None,
        "effective_diffusivity_r2": None,
        "initial_variance": None,
        "final_variance": None,
        "final_gradient": None,
        "status": "failed",
    }
    return {column: summary.get(column) for column in SUMMARY_COLUMNS}


def _require_integer_steps(n: Any) -> int:
    if isinstance(n, bool) or not isinstance(n, Integral):
        raise TypeError("n debe ser un entero.")
    value = int(n)
    if value < 0:
        raise ValueError("n debe ser un entero no negativo.")
    return value


class SimulationSession:
    """Sesion incremental de una simulacion individual.

    Parameters
    ----------
    config:
        Configuracion individual con la estructura de
        ``contracts/input_example.json``.
    dependencies:
        Conjunto de dependencias o diccionario con componentes explicitos. Si
        se omite se usan los componentes reales de I1-I3.
    simulator_cls, tracker_cls, validate_fn:
        Alternativa compatible para inyectar componentes sueltos.
    """

    def __init__(
        self,
        config: Mapping[str, Any],
        dependencies: ExperimentDependencies | Mapping[str, Any] | None = None,
        *,
        simulator_cls: Any = None,
        tracker_cls: Any = None,
        validate_fn: Any = None,
    ) -> None:
        if not isinstance(config, Mapping):
            raise ConfigurationError("La configuracion debe ser un diccionario.")
        self.config: dict[str, Any] = copy.deepcopy(dict(config))
        self.dependencies: ExperimentDependencies = resolve_dependencies(
            dependencies,
            simulator_cls=simulator_cls,
            tracker_cls=tracker_cls,
            validate_fn=validate_fn,
        )
        self.validation_result: dict[str, Any] = {}
        self.error: str | None = None

        self._validate()
        self._parse_parameters()

        self._simulator = self.dependencies.simulator_cls.from_config(
            copy.deepcopy(self.config)
        )
        initial_mask = self._simulator.get_obstacles()
        initial_mask = np.array(initial_mask, dtype=bool, copy=True)
        self._tracker = self.dependencies.tracker_cls.from_config(
            copy.deepcopy(self.config), initial_mask.copy()
        )
        self._initial_mask = initial_mask

        self._iteration = 0
        self._finished = False
        self._finish_reason: str | None = None
        self._snapshot_temperatures: list[np.ndarray] = []
        self._snapshot_times: list[float] = []
        self._snapshot_iterations: list[int] = []
        self._last_snapshot_iteration: int | None = None
        self._last_metric_iteration: int | None = None

        self._record_initial_state()
        if self.max_steps == 0:
            self._finish("max_time")

    # ------------------------------------------------------------------ setup
    def _validate(self) -> None:
        result = self.dependencies.validate_fn(copy.deepcopy(self.config))
        if not isinstance(result, Mapping):
            raise ConfigurationError(
                "validate_fn debe retornar un diccionario de validacion."
            )
        self.validation_result = dict(result)
        if not result.get("valid", False):
            errors = result.get("errors", [])
            if isinstance(errors, (str, bytes)) or not isinstance(errors, (list, tuple)):
                errors = [str(errors)]
            detail = "; ".join(str(item) for item in errors) or "configuracion invalida"
            raise ConfigurationError(f"Configuracion invalida: {detail}")

    def _parse_parameters(self) -> None:
        try:
            simulation = self.config["simulation"]
            evaluation = self.config["evaluation"]
            dt = float(simulation["dt"])
            max_time = float(simulation["max_time"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ConfigurationError(
                "La configuracion no contiene simulation.dt, simulation.max_time "
                "o evaluation validos."
            ) from exc
        if not math.isfinite(dt) or dt <= 0.0:
            raise ConfigurationError("simulation.dt debe ser finito y positivo.")
        if not math.isfinite(max_time) or max_time <= 0.0:
            raise ConfigurationError("simulation.max_time debe ser finito y positivo.")

        self.dt = dt
        self.max_time = max_time
        self.max_steps = int(math.floor(max_time / dt + 1e-9))
        if self.max_steps < 0:
            self.max_steps = 0

        metric_interval_raw = evaluation.get("metric_interval_steps", 1)
        if isinstance(metric_interval_raw, bool) or not isinstance(
            metric_interval_raw, Integral
        ):
            raise ConfigurationError(
                "evaluation.metric_interval_steps debe ser un entero positivo."
            )
        self.metric_interval = int(metric_interval_raw)
        if self.metric_interval < 1:
            raise ConfigurationError(
                "evaluation.metric_interval_steps debe ser >= 1."
            )

        snapshot_interval_raw = evaluation.get("snapshot_interval_steps")
        if snapshot_interval_raw is None:
            self.snapshot_interval: int | None = None
        else:
            if isinstance(snapshot_interval_raw, bool) or not isinstance(
                snapshot_interval_raw, Integral
            ):
                raise ConfigurationError(
                    "evaluation.snapshot_interval_steps debe ser un entero positivo o null."
                )
            self.snapshot_interval = int(snapshot_interval_raw)
            if self.snapshot_interval < 1:
                raise ConfigurationError(
                    "evaluation.snapshot_interval_steps debe ser >= 1 o null."
                )

        self.stop_on_homogenization = bool(
            simulation.get("stop_on_homogenization", False)
        )
        threshold_raw = evaluation.get("homogenization_threshold", 0.0)
        try:
            self.homogenization_threshold = float(threshold_raw)
        except (TypeError, ValueError) as exc:
            raise ConfigurationError(
                "evaluation.homogenization_threshold debe ser numerico."
            ) from exc
        if not math.isfinite(self.homogenization_threshold):
            raise ConfigurationError(
                "evaluation.homogenization_threshold debe ser finito."
            )
        range_raw = evaluation.get("temperature_range_threshold")
        if range_raw is None:
            self.temperature_range_threshold: float | None = None
        else:
            try:
                self.temperature_range_threshold = float(range_raw)
            except (TypeError, ValueError) as exc:
                raise ConfigurationError(
                    "evaluation.temperature_range_threshold debe ser numerico o null."
                ) from exc
            if not math.isfinite(self.temperature_range_threshold):
                raise ConfigurationError(
                    "evaluation.temperature_range_threshold debe ser finito."
                )

    # -------------------------------------------------------------- registros
    def _record_initial_state(self) -> None:
        temperature = self._simulator.get_temperature()
        time_value = float(self._simulator.get_time())
        self._tracker.update(temperature, time_value)
        self._last_metric_iteration = 0
        if self.snapshot_interval is not None:
            self._capture_snapshot(0, time_value, temperature)

    def _capture_snapshot(
        self, iteration: int, time_value: float, temperature: np.ndarray
    ) -> None:
        self._snapshot_temperatures.append(
            np.array(temperature, dtype=np.float64, copy=True)
        )
        self._snapshot_times.append(float(time_value))
        self._snapshot_iterations.append(int(iteration))
        self._last_snapshot_iteration = int(iteration)

    def _record_metric(self, iteration: int, time_value: float, temperature: np.ndarray) -> None:
        self._tracker.update(temperature, time_value)
        self._last_metric_iteration = int(iteration)

    def _record_final_state(self) -> None:
        """Garantiza el registro de metricas y snapshot finales sin duplicar."""
        temperature = self._simulator.get_temperature()
        time_value = float(self._simulator.get_time())
        if self._last_metric_iteration != self._iteration:
            self._record_metric(self._iteration, time_value, temperature)
        if (
            self.snapshot_interval is not None
            and self._last_snapshot_iteration != self._iteration
        ):
            self._capture_snapshot(self._iteration, time_value, temperature)

    def _check_stop_condition(self) -> str | None:
        if not self.stop_on_homogenization:
            return None
        history = self._tracker.get_history()
        if not history:
            return None
        last = history[-1]
        variance = last.get("temperature_variance")
        if variance is not None and float(variance) <= self.homogenization_threshold:
            return "homogenization"
        range_threshold = self.temperature_range_threshold
        if range_threshold is not None:
            minimum = last.get("temperature_min")
            maximum = last.get("temperature_max")
            if (
                minimum is not None
                and maximum is not None
                and float(maximum) - float(minimum) <= range_threshold
            ):
                return "thermal_range"
        return None

    def _finish(self, reason: str) -> None:
        if self._finished:
            return
        self._finished = True
        self._finish_reason = reason
        self._record_final_state()

    # ------------------------------------------------------------- avance
    def step(self, n: int = 1) -> None:
        """Avanza ``n`` iteraciones sin superar ``max_time`` ni el estado final."""
        count = _require_integer_steps(n)
        if count == 0 or self._finished:
            return
        target = min(self._iteration + count, self.max_steps)
        while self._iteration < target and not self._finished:
            self._simulator.step(1)
            self._iteration += 1
            time_value = float(self._simulator.get_time())
            temperature: np.ndarray | None = None
            if self._iteration % self.metric_interval == 0:
                temperature = self._simulator.get_temperature()
                self._record_metric(self._iteration, time_value, temperature)
            if (
                self.snapshot_interval is not None
                and self._iteration % self.snapshot_interval == 0
            ):
                if temperature is None:
                    temperature = self._simulator.get_temperature()
                self._capture_snapshot(self._iteration, time_value, temperature)
            stop_reason = self._check_stop_condition()
            if stop_reason is not None:
                self._finish(stop_reason)
                break
            if self._iteration >= self.max_steps:
                self._finish("max_time")
                break

    def run_to_completion(self) -> None:
        """Avanza hasta agotar el horizonte o alcanzar una condicion de parada."""
        if not self._finished:
            self.step(max(0, self.max_steps - self._iteration))

    def run(self) -> None:
        """Alias de :meth:`run_to_completion`."""
        self.run_to_completion()

    # ----------------------------------------------------------- consultas
    @property
    def iteration(self) -> int:
        return int(self._iteration)

    @property
    def time(self) -> float:
        return float(self._simulator.get_time())

    @property
    def is_finished(self) -> bool:
        return bool(self._finished)

    @property
    def finished(self) -> bool:
        return self.is_finished

    @property
    def finish_reason(self) -> str | None:
        return self._finish_reason

    @property
    def simulator(self) -> Any:
        return self._simulator

    @property
    def tracker(self) -> Any:
        return self._tracker

    @property
    def maintain_hot_temperature(self) -> bool:
        """Indica si la sesión usa una región caliente mantenida (fuente fija)."""
        initial = self.config.get("initial_conditions", {})
        if isinstance(initial, Mapping) and "maintain_hot_temperature" in initial:
            return bool(initial.get("maintain_hot_temperature", False))
        return bool(self.config.get("maintain_hot_temperature", False))

    @property
    def effective_diffusivity_applicable(self) -> bool:
        """La estimación de difusividad efectiva no aplica con fuente fija."""
        return not self.maintain_hot_temperature

    @property
    def uses_provisional(self) -> bool:
        return self.dependencies.uses_provisional

    @property
    def dependency_info(self) -> dict[str, Any]:
        return self.dependencies.describe()

    def get_temperature(self) -> np.ndarray:
        return self._simulator.get_temperature()

    def get_obstacles(self) -> np.ndarray:
        return self._simulator.get_obstacles()

    def get_time(self) -> float:
        return float(self._simulator.get_time())

    def get_iteration(self) -> int:
        return int(self._iteration)

    def get_finish_reason(self) -> str | None:
        return self._finish_reason

    def get_current_metrics(self) -> dict[str, Any] | None:
        history = self._tracker.get_history()
        if not history:
            return None
        return copy.deepcopy(dict(history[-1]))

    def get_metrics(self) -> dict[str, Any] | None:
        """Alias de :meth:`get_current_metrics`."""
        return self.get_current_metrics()

    def get_history(self) -> list[dict[str, Any]]:
        return copy.deepcopy(list(self._tracker.get_history()))

    def get_timeseries(self) -> list[dict[str, Any]]:
        return self.get_history()

    def get_metrics_summary(self) -> dict[str, Any]:
        summary = self._tracker.get_summary()
        return copy.deepcopy(dict(summary))

    def get_state(self) -> dict[str, Any]:
        """Retorna una instantanea segura del estado actual para la GUI."""
        return {
            "iteration": self.get_iteration(),
            "time": self.get_time(),
            "finished": self.is_finished,
            "finish_reason": self.finish_reason,
            "temperature": self.get_temperature(),
            "obstacles": self.get_obstacles(),
            "metrics": self.get_current_metrics(),
        }

    def get_snapshots(self) -> dict[str, np.ndarray] | None:
        if self.snapshot_interval is None or not self._snapshot_temperatures:
            return None
        return {
            "temperature": np.stack(
                [np.array(item, dtype=np.float64, copy=True) for item in self._snapshot_temperatures],
                axis=0,
            ),
            "mask": np.array(self._initial_mask, dtype=bool, copy=True),
            "times": np.asarray(self._snapshot_times, dtype=np.float64).copy(),
            "iterations": np.asarray(self._snapshot_iterations, dtype=np.int64).copy(),
        }

    def get_summary(self) -> dict[str, Any]:
        """Retorna el resumen compatible con ``summary.csv``."""
        summary = base_summary(self.config)
        tracker_summary = self._tracker.get_summary()
        if isinstance(tracker_summary, Mapping):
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
            homogenization_time = summary.get("homogenization_time")
            summary["homogenization_time"] = (
                None if homogenization_time is None else float(homogenization_time)
            )
        for key in ("effective_diffusivity", "effective_diffusivity_r2"):
            if summary.get(key) is not None:
                summary[key] = float(summary[key])
        mask_final = self._simulator.get_obstacles()
        mask_array = np.asarray(mask_final)
        summary["density_actual"] = (
            float(np.mean(mask_array)) if mask_array.size else 0.0
        )
        summary["final_time"] = float(self._simulator.get_time())
        summary["status"] = "completed" if self._finished else "in_progress"
        return {column: summary.get(column) for column in SUMMARY_COLUMNS}

    def get_results(self) -> dict[str, Any]:
        """Recupera los resultados en memoria con el contrato de ``runner``."""
        return {
            "config": copy.deepcopy(self.config),
            "summary": self.get_summary(),
            "timeseries": self.get_history(),
            "snapshots": self.get_snapshots(),
        }

    # --------------------------------------------------------------- reinicio
    def reset(self) -> None:
        """Reinicia completamente simulador, tracker, snapshots y contadores."""
        self._simulator.reset()
        self._tracker.reset()
        self._iteration = 0
        self._finished = False
        self._finish_reason = None
        self._snapshot_temperatures = []
        self._snapshot_times = []
        self._snapshot_iterations = []
        self._last_snapshot_iteration = None
        self._last_metric_iteration = None
        self._record_initial_state()
        if self.max_steps == 0:
            self._finish("max_time")
