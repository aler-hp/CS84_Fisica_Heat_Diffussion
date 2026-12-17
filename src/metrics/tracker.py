"""Registro incremental de métricas durante una simulación."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

import numpy as np

from .spatial import (
    mean_squared_displacement,
    mean_temperature,
    mean_thermal_gradient,
    temperature_variance,
)
from .temporal import effective_diffusivity, homogenization_time


class MetricsTracker:
    """Calcula métricas en cada actualización y expone historial y resumen."""

    def __init__(self) -> None:
        self._run_id: str | None = None
        self._dt: float | None = None
        self._dx: float | None = None
        self._mask: np.ndarray | None = None
        self._ambient_temperature: float | None = None
        self._origin: tuple[float, float, float] | None = None
        self._homogenization_threshold: float | None = None
        self._temperature_range_threshold: float | None = None
        self._fit_window: tuple[float, float] | None = None
        self._maintain_hot_temperature = False
        self._history: list[dict[str, Any]] = []

    @classmethod
    def from_config(
        cls, config: Mapping[str, Any], mask: np.ndarray
    ) -> "MetricsTracker":
        """Crea un tracker validando la máscara y los parámetros necesarios."""
        obstacles = np.asarray(mask)
        if obstacles.ndim != 3 or obstacles.dtype != np.bool_:
            raise ValueError("mask debe ser una matriz booleana tridimensional.")
        if not np.any(~obstacles):
            raise ValueError("mask debe contener al menos una celda libre.")
        try:
            domain = config["domain"]
            simulation = config["simulation"]
            evaluation = config["evaluation"]
            initial_conditions = config["initial_conditions"]
            grid_shape = tuple(int(value) for value in domain["grid_shape"])
            domain_size = np.asarray(domain["domain_size"], dtype=np.float64)
            dt = float(simulation["dt"])
            threshold = float(evaluation["homogenization_threshold"])
            ambient = float(initial_conditions["ambient_temperature"])
            run_id = str(config["run_id"])
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise ValueError("La configuración no contiene parámetros válidos para métricas.") from exc

        if len(grid_shape) != 3 or any(value <= 0 for value in grid_shape):
            raise ValueError("domain.grid_shape debe contener tres dimensiones positivas.")
        if any(float(raw) != size for raw, size in zip(domain["grid_shape"], grid_shape)):
            raise ValueError("domain.grid_shape debe contener enteros.")
        if obstacles.shape != grid_shape:
            raise ValueError("mask debe coincidir con domain.grid_shape.")
        if (
            domain_size.shape != (3,)
            or not np.all(np.isfinite(domain_size))
            or np.any(domain_size <= 0.0)
        ):
            raise ValueError("domain.domain_size debe contener tres longitudes positivas.")
        if not np.isfinite(dt) or dt <= 0.0:
            raise ValueError("simulation.dt debe ser finito y positivo.")
        if not np.isfinite(threshold) or threshold <= 0.0:
            raise ValueError("evaluation.homogenization_threshold debe ser finito y positivo.")
        if not np.isfinite(ambient):
            raise ValueError("initial_conditions.ambient_temperature debe ser finita.")

        spacing = domain_size / np.asarray(grid_shape, dtype=np.float64)
        if not np.allclose(spacing, spacing[0], rtol=1e-9, atol=0.0):
            raise ValueError("MetricsTracker requiere celdas cúbicas.")

        range_threshold_raw = evaluation.get("temperature_range_threshold")
        range_threshold: float | None = None
        if range_threshold_raw is not None:
            try:
                range_threshold = float(range_threshold_raw)
            except (TypeError, ValueError) as exc:
                raise ValueError("temperature_range_threshold debe ser numérico.") from exc
            if not np.isfinite(range_threshold) or range_threshold <= 0.0:
                raise ValueError("temperature_range_threshold debe ser finito y positivo.")

        raw_window = evaluation.get("effective_diffusivity_fit_window")
        fit_window: tuple[float, float] | None = None
        if raw_window is not None:
            try:
                window = np.asarray(raw_window, dtype=np.float64)
            except (TypeError, ValueError) as exc:
                raise ValueError("fit_window debe ser null o un par de tiempos.") from exc
            if (
                window.shape != (2,)
                or not np.all(np.isfinite(window))
                or window[0] >= window[1]
            ):
                raise ValueError("fit_window debe ser null o un par finito con t0 < t1.")
            fit_window = (float(window[0]), float(window[1]))

        maintain_raw = initial_conditions.get(
            "maintain_hot_temperature",
            config.get("maintain_hot_temperature", False),
        )
        if not isinstance(maintain_raw, (bool, np.bool_)):
            raise ValueError(
                "initial_conditions.maintain_hot_temperature debe ser booleano."
            )

        tracker = cls()
        tracker._run_id = run_id
        tracker._dt = dt
        tracker._dx = float(spacing[0])
        tracker._mask = obstacles.copy()
        tracker._ambient_temperature = ambient
        tracker._origin = tuple(float(value / 2.0) for value in domain_size)
        tracker._homogenization_threshold = threshold
        tracker._temperature_range_threshold = range_threshold
        tracker._fit_window = fit_window
        tracker._maintain_hot_temperature = bool(maintain_raw)
        return tracker

    @property
    def maintain_hot_temperature(self) -> bool:
        """Indica si el campo tiene una fuente térmica permanente."""
        return bool(self._maintain_hot_temperature)

    @property
    def effective_diffusivity_applicable(self) -> bool:
        """La difusión libre con D_eff no es aplicable con fuente permanente."""
        return not self._maintain_hot_temperature

    def update(self, T: np.ndarray, time: float) -> None:
        """Calcula y añade un registro inmutable por valores derivados."""
        if (
            self._mask is None
            or self._dt is None
            or self._dx is None
            or self._ambient_temperature is None
            or self._origin is None
            or self._run_id is None
        ):
            raise ValueError("Cree el tracker mediante from_config antes de update.")
        try:
            timestamp = float(time)
        except (TypeError, ValueError) as exc:
            raise ValueError("time debe ser finito y no negativo.") from exc
        if not np.isfinite(timestamp) or timestamp < 0.0:
            raise ValueError("time debe ser finito y no negativo.")
        if self._history and timestamp < float(self._history[-1]["time"]):
            raise ValueError("Los registros deben añadirse en orden temporal ascendente.")

        field = np.asarray(T)
        temperature_mean = mean_temperature(field, self._mask)
        free_temperatures = field[~self._mask]
        record = {
            "run_id": self._run_id,
            "iteration": int(round(timestamp / self._dt)),
            "time": timestamp,
            "temperature_mean": temperature_mean,
            "temperature_min": float(np.min(free_temperatures)),
            "temperature_max": float(np.max(free_temperatures)),
            "temperature_variance": temperature_variance(field, self._mask),
            "thermal_gradient": mean_thermal_gradient(field, self._mask, self._dx),
            "mean_squared_displacement": mean_squared_displacement(
                field,
                self._mask,
                self._dx,
                self._ambient_temperature,
                self._origin,
            ),
        }
        self._history.append(record)

    def get_history(self) -> list[dict[str, Any]]:
        """Retorna una copia profunda del historial de timeseries."""
        return copy.deepcopy(self._history)

    def get_summary(self) -> dict[str, Any]:
        """Retorna los indicadores finales requeridos por el contrato de salida."""
        if not self._history:
            return {
                "initial_variance": None,
                "final_variance": None,
                "final_gradient": None,
                "homogenized": False,
                "homogenization_time": None,
                "effective_diffusivity": None,
                "effective_diffusivity_r2": None,
            }

        times = [float(record["time"]) for record in self._history]
        variances = [float(record["temperature_variance"]) for record in self._history]
        moments = [float(record["mean_squared_displacement"]) for record in self._history]
        homogenized_at = homogenization_time(
            times, variances, float(self._homogenization_threshold)
        )
        if self._maintain_hot_temperature:
            # La fuente permanente introduce energía y altera el segundo
            # momento: no se reporta una difusividad equivalente a difusión libre.
            fit = None
        else:
            fit = effective_diffusivity(times, moments, self._fit_window)
        final_record = self._history[-1]
        return {
            "initial_variance": variances[0],
            "final_variance": variances[-1],
            "final_gradient": float(final_record["thermal_gradient"]),
            "homogenized": homogenized_at is not None,
            "homogenization_time": homogenized_at,
            "effective_diffusivity": (
                None if fit is None else float(fit["effective_diffusivity"])
            ),
            "effective_diffusivity_r2": None if fit is None else float(fit["r2"]),
        }

    def reset(self) -> None:
        """Borra el historial y conserva intacta la configuración del tracker."""
        self._history.clear()
