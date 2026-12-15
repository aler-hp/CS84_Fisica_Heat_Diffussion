"""Registro de metricas provisional (mock) para probar I4 sin depender de I3.

IMPORTANTE: las metricas de este modulo son curvas sinteticas, no calculos
sobre el campo termico. Sirven unicamente para probar el flujo de ejecucion y
exportacion. No son resultados fisicos. Vive en ``fixtures/`` y debe
seleccionarse de forma explicita.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Mapping
from typing import Any

import numpy as np


class MockMetricsTracker:
    """Implementacion provisional compatible con ``MetricsTracker``."""

    MOCK_TAU = 0.25

    def __init__(
        self,
        run_id: str,
        dt: float,
        threshold: float,
        initial_variance: float,
        ambient: float,
        hot: float,
        gradient_scale: float,
        msd_inf: float,
        fit_window: tuple[float, float] | None = None,
    ) -> None:
        self._run_id = str(run_id)
        self._dt = float(dt)
        self._threshold = float(threshold)
        self._var0 = float(initial_variance)
        self._ambient = float(ambient)
        self._hot = float(hot)
        self._mean = float(ambient)  # se recalcula en from_config
        self._gradient_scale = float(gradient_scale)
        self._msd_inf = float(msd_inf)
        self._fit_window = fit_window
        self._history: list[dict[str, Any]] = []

    @classmethod
    def from_config(
        cls, config: Mapping[str, Any], mask: np.ndarray
    ) -> "MockMetricsTracker":
        """Crea el tracker sintetico a partir de configuracion y mascara."""
        mask_array = np.asarray(mask)
        if mask_array.dtype != np.bool_ or mask_array.ndim != 3:
            raise ValueError("mask debe ser una mascara booleana tridimensional.")
        shape = mask_array.shape
        domain = config["domain"]
        domain_size = [float(v) for v in domain["domain_size"]]
        dx = domain_size[0] / shape[0]
        initial = config["initial_conditions"]
        ambient = float(initial["ambient_temperature"])
        hot = float(initial["hot_temperature"])
        region_size = [float(v) for v in initial["hot_region_size"]]
        hot_count = 1
        for n, size in zip(shape, region_size):
            hot_count *= max(1, min(n, int(round(size / dx))))
        fraction = hot_count / float(np.prod(shape))
        initial_variance = fraction * (1.0 - fraction) * (hot - ambient) ** 2
        mean = ambient + (hot - ambient) * fraction
        fit_window_raw = config["evaluation"].get("effective_diffusivity_fit_window")
        fit_window: tuple[float, float] | None = None
        if fit_window_raw is not None:
            if len(fit_window_raw) != 2:
                raise ValueError(
                    "effective_diffusivity_fit_window debe ser null o [t_inicio, t_fin]."
                )
            fit_window = (float(fit_window_raw[0]), float(fit_window_raw[1]))
        instance = cls(
            run_id=str(config["run_id"]),
            dt=float(config["simulation"]["dt"]),
            threshold=float(config["evaluation"]["homogenization_threshold"]),
            initial_variance=initial_variance,
            ambient=ambient,
            hot=hot,
            gradient_scale=0.0033333333333333335 * (hot - ambient) / dx,
            msd_inf=1.0e-4 * (dx / 0.001) ** 2,
            fit_window=fit_window,
        )
        instance._mean = mean
        return instance

    def _curve(self, time: float) -> tuple[float, float, float, float, float, float]:
        t = float(time)
        decay = math.exp(-t / self.MOCK_TAU)
        variance = self._var0 * math.exp(-2.0 * t / self.MOCK_TAU)
        temp_min = self._mean - (self._mean - self._ambient) * decay
        temp_max = self._mean + (self._hot - self._mean) * decay
        gradient = self._gradient_scale * decay
        msd = self._msd_inf * (1.0 - math.exp(-t / 0.4))
        return self._mean, temp_min, temp_max, variance, gradient, msd

    def update(self, T: np.ndarray, time: float) -> None:
        """Registra un instante sintetico; ``T`` solo se valida en forma."""
        T_array = np.asarray(T)
        if T_array.ndim != 3:
            raise ValueError("T debe ser tridimensional.")
        mean, tmin, tmax, variance, gradient, msd = self._curve(time)
        self._history.append(
            {
                "run_id": self._run_id,
                "iteration": int(round(float(time) / self._dt)),
                "time": float(time),
                "temperature_mean": mean,
                "temperature_min": tmin,
                "temperature_max": tmax,
                "temperature_variance": variance,
                "thermal_gradient": gradient,
                "mean_squared_displacement": msd,
            }
        )

    def get_history(self) -> list[dict[str, Any]]:
        """Retorna una copia de los registros sinteticos."""
        return copy.deepcopy(self._history)

    def get_summary(self) -> dict[str, Any]:
        """Retorna el resumen sintetico derivado de las curvas del mock."""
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
        initial_variance = self._history[0]["temperature_variance"]
        final_record = self._history[-1]
        homogenization_time = None
        for record in self._history:
            if record["temperature_variance"] <= self._threshold:
                homogenization_time = float(record["time"])
                break
        # Coherente con el contrato: sin ventana explicita no se estima D_eff.
        if self._fit_window is not None and len(self._history) >= 3:
            effective_d = 0.000105
            r2 = 0.97
        else:
            effective_d = None
            r2 = None
        return {
            "initial_variance": float(initial_variance),
            "final_variance": float(final_record["temperature_variance"]),
            "final_gradient": float(final_record["thermal_gradient"]),
            "homogenized": homogenization_time is not None,
            "homogenization_time": homogenization_time,
            "effective_diffusivity": effective_d,
            "effective_diffusivity_r2": r2,
        }

    def reset(self) -> None:
        """Limpia el historial sintetico."""
        self._history = []
