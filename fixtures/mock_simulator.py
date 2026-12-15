"""Simulador provisional (mock) para probar el flujo de I4 sin depender de I1.

IMPORTANTE: este simulador NO resuelve la ecuacion de difusion. Solo relaja
sinteticamente el campo hacia su media con una exponencial para generar campos
validos en forma, tipo y rango. No debe usarse para obtener conclusiones
fisicas ni presentarse como resultados experimentales. Vive en ``fixtures/`` y
debe seleccionarse de forma explicita.
"""

from __future__ import annotations

from collections.abc import Mapping
from numbers import Integral
from typing import Any

import numpy as np


def _mock_initial_field(
    shape: tuple[int, int, int],
    dx: float,
    ambient: float,
    hot: float,
    region_size: tuple[float, float, float],
) -> np.ndarray:
    field = np.full(shape, ambient, dtype=np.float64)
    slices = []
    for n, size in zip(shape, region_size):
        count = max(1, min(n, int(round(size / dx))))
        start = (n - count) // 2
        slices.append(slice(start, start + count))
    field[tuple(slices)] = hot
    return field


def _mock_mask_from_config(
    config: Mapping[str, Any],
    shape: tuple[int, int, int],
    protected_region: np.ndarray,
) -> np.ndarray:
    obstacles = config.get("obstacles", {})
    distribution = str(obstacles.get("distribution", "none"))
    density = float(obstacles.get("density", 0.0))
    mask = np.zeros(shape, dtype=bool)
    if distribution == "none" or density <= 0.0:
        return mask
    seed = obstacles.get("seed")
    rng = np.random.default_rng(0 if seed is None else int(seed))
    allowed = np.flatnonzero(~protected_region)
    n_blocked = int(density * mask.size)
    n_blocked = min(n_blocked, allowed.size)
    if n_blocked > 0:
        chosen = rng.choice(allowed, size=n_blocked, replace=False)
        mask.ravel()[chosen] = True
    if obstacles.get("protect_hot_region", True):
        mask[protected_region] = False
    return mask


class MockHeatSimulator:
    """Implementacion provisional compatible con ``HeatSimulator``.

    El estado termico se actualiza multiplicando el exceso respecto de la
    media inicial por ``exp(-dt / tau)`` en cada paso (``tau = 0.25 s``). Es
    una curva sintetica rapida y determinista, adecuada solo para pruebas de
    integracion y exportacion.
    """

    MOCK_TAU = 0.25

    def __init__(
        self,
        initial_temperature: np.ndarray,
        mask: np.ndarray,
        dx: float,
        dt: float,
        D: float,
    ) -> None:
        temperature = np.array(initial_temperature, dtype=np.float64, copy=True)
        if temperature.ndim != 3:
            raise ValueError("initial_temperature debe ser tridimensional.")
        mask_array = np.asarray(mask)
        if mask_array.dtype != np.bool_:
            raise TypeError("mask debe ser booleana.")
        mask_copy = np.array(mask_array, dtype=bool, copy=True)
        if mask_copy.shape != temperature.shape:
            raise ValueError("initial_temperature y mask deben tener la misma forma.")
        dx, dt, D = float(dx), float(dt), float(D)
        if dx <= 0.0 or dt <= 0.0 or D <= 0.0:
            raise ValueError("dx, dt y D deben ser positivos.")
        if D * dt / (dx * dx) > 1.0 / 6.0 + 1e-12:
            raise ValueError("Condicion de estabilidad violada (r > 1/6).")

        self.dx, self.dt, self.D = dx, dt, D
        self.r = D * dt / (dx * dx)
        self._initial_temperature = temperature
        self._initial_mask = mask_copy
        self._temperature = temperature.copy()
        self._mask = mask_copy.copy()
        self._time = 0.0
        self._iteration = 0
        if np.any(~self._mask):
            self._reference_mean = float(self._temperature[~self._mask].mean())
        else:
            self._reference_mean = float(self._temperature.mean())

    @classmethod
    def from_config(cls, config: Mapping[str, Any]) -> "MockHeatSimulator":
        """Construye el mock a partir de una configuracion tipo contrato."""
        domain = config["domain"]
        shape = tuple(int(v) for v in domain["grid_shape"])
        domain_size = tuple(float(v) for v in domain["domain_size"])
        dx_axes = [size / n for size, n in zip(domain_size, shape)]
        if not np.allclose(dx_axes, dx_axes[0], rtol=1e-9, atol=1e-12):
            raise ValueError("La configuracion exige celdas cubicas.")
        dx = dx_axes[0]
        dt = float(config["simulation"]["dt"])
        D = float(config["physics"]["diffusivity"])
        initial = config["initial_conditions"]
        temperature = _mock_initial_field(
            shape,
            dx,
            float(initial["ambient_temperature"]),
            float(initial["hot_temperature"]),
            tuple(float(v) for v in initial["hot_region_size"]),
        )
        protected = temperature == float(initial["hot_temperature"])
        mask = _mock_mask_from_config(config, shape, protected)
        return cls(temperature, mask, dx, dt, D)

    def step(self, n: int = 1) -> None:
        """Avanza ``n`` pasos aplicando relajacion exponencial sintetica."""
        if isinstance(n, bool) or not isinstance(n, Integral):
            raise TypeError("n debe ser un entero.")
        n = int(n)
        if n < 0:
            raise ValueError("n debe ser un entero no negativo.")
        if n == 0:
            return
        factor = float(np.exp(-n * self.dt / self.MOCK_TAU))
        free = ~self._mask
        self._temperature[free] = self._reference_mean + (
            self._temperature[free] - self._reference_mean
        ) * factor
        self._iteration += n
        self._time = self._iteration * self.dt

    def get_temperature(self) -> np.ndarray:
        """Retorna una copia del campo termico sintetico actual."""
        return self._temperature.copy()

    def get_obstacles(self) -> np.ndarray:
        """Retorna una copia de la mascara de obstaculos."""
        return self._mask.copy()

    def get_time(self) -> float:
        """Retorna el tiempo simulado en segundos."""
        return float(self._time)

    def reset(self) -> None:
        """Restaura el estado inicial del mock."""
        self._temperature = self._initial_temperature.copy()
        self._mask = self._initial_mask.copy()
        self._time = 0.0
        self._iteration = 0
        if np.any(~self._mask):
            self._reference_mean = float(self._temperature[~self._mask].mean())
        else:
            self._reference_mean = float(self._temperature.mean())
