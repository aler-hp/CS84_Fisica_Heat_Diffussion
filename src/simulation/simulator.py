"""Simulador de difusion termica 3D mediante automata celular sincrono.

Autor de la implementacion definitiva: I1.

El nucleo numerico sin obstaculos se reutiliza de la segunda entrega
(``simulacion_difusion.py``): actualizacion sincrona, seis vecinos ortogonales,
condiciones de frontera adiabaticas (``np.pad(..., mode="edge")``) y
estabilidad ``r = D * dt / dx**2 <= 1/6``. La generalizacion con obstaculos
intercambia calor unicamente entre celdas libres vecinas; las celdas
bloqueadas conservan su valor y actuan como fronteras adiabaticas internas.

Decisiones de diseno
--------------------
- ``get_temperature()``, ``get_obstacles()`` y ``get_time()`` retornan
  copias/valores para evitar modificar el estado interno por accidente.
- ``reset()`` restaura exactamente el campo y la mascara iniciales.
- Este modulo NO contiene visualizacion, ni metricas, ni exportacion.
"""

from __future__ import annotations

from collections.abc import Mapping
from numbers import Integral
from typing import Any

import numpy as np

from .initial_conditions import central_hot_region
from .obstacles import generate_obstacles


def _validate_fixed_temperature(
    shape: tuple[int, ...],
    fixed_temperature_mask: np.ndarray | None,
    fixed_temperature: float | None,
) -> tuple[np.ndarray | None, float | None]:
    """Valida la condición interna opcional de temperatura fija."""
    if (fixed_temperature_mask is None) != (fixed_temperature is None):
        raise ValueError(
            "fixed_temperature_mask y fixed_temperature deben proporcionarse "
            "juntos."
        )
    if fixed_temperature_mask is None:
        return None, None
    fixed = np.asarray(fixed_temperature_mask)
    if fixed.dtype != np.bool_:
        raise TypeError(
            "fixed_temperature_mask debe ser un numpy.ndarray booleano."
        )
    if fixed.shape != shape:
        raise ValueError(
            "fixed_temperature_mask debe tener la misma forma que temperature."
        )
    if isinstance(fixed_temperature, bool):
        raise ValueError("fixed_temperature debe ser un número finito.")
    try:
        value = float(fixed_temperature)
    except (TypeError, ValueError) as exc:
        raise ValueError("fixed_temperature debe ser un número finito.") from exc
    if not np.isfinite(value):
        raise ValueError("fixed_temperature debe ser un número finito.")
    return np.array(fixed, dtype=bool, copy=True), value


def update_temperature(
    temperature: np.ndarray,
    mask: np.ndarray,
    r: float,
    *,
    fixed_temperature_mask: np.ndarray | None = None,
    fixed_temperature: float | None = None,
) -> np.ndarray:
    """Avanza un paso temporal la ecuacion de difusion explicita.

    Parametros
    ----------
    temperature:
        Campo termico ``float64`` de forma ``(nx, ny, nz)``.
    mask:
        Mascara booleana de obstaculos con la misma forma. ``True`` indica
        celda bloqueada.
    r:
        Numero de Fourier ``r = D * dt / dx**2``. Debe cumplir ``r <= 1/6``.
    fixed_temperature_mask, fixed_temperature:
        Condición interna opcional de temperatura fija (fuente térmica
        permanente). Las celdas marcadas como libres se fijan a
        ``fixed_temperature`` después de cada actualización síncrona; las
        celdas bloqueadas nunca se modifican y tienen prioridad.

    Retorna
    -------
    numpy.ndarray
        Nuevo campo ``float64`` actualizado.

    Raises
    ------
    ValueError
        Si las formas no coinciden, la mascara no es booleana o ``r`` viola
        la condicion de estabilidad.

    Notas
    -----
    En celdas libres se aplica

    ``T_i^{n+1} = T_i^n + r * sum_{j libre}(T_j^n - T_i^n)``

    con frontera adiabatica externa (``np.pad(temperature, 1, mode="edge")``)
    y flujo nulo hacia celdas bloqueadas. Las celdas bloqueadas permanecen
    invariantes. Para una mascara completamente libre se usa el mismo nucleo
    exacto de la segunda entrega.
    """
    temperature = np.asarray(temperature)
    mask = np.asarray(mask)
    if temperature.ndim != 3:
        raise ValueError("temperature debe ser un arreglo tridimensional.")
    if mask.dtype != np.bool_ or mask.shape != temperature.shape:
        raise ValueError(
            "mask debe ser booleana y tener la misma forma que temperature."
        )
    r = float(r)
    if not np.isfinite(r) or r < 0.0:
        raise ValueError("r debe ser un numero finito no negativo.")
    if r > 1.0 / 6.0 + 1e-12:
        raise ValueError(
            f"r={r:.6g} viola la condicion de estabilidad r <= 1/6."
        )
    fixed_mask, fixed_value = _validate_fixed_temperature(
        temperature.shape, fixed_temperature_mask, fixed_temperature
    )

    t = np.asarray(temperature, dtype=np.float64)
    if not np.any(mask):
        # Nucleo vectorizado reutilizado de simulacion_difusion.py (segunda entrega).
        padded = np.pad(t, 1, mode="edge")
        neighbours = (
            padded[2:, 1:-1, 1:-1] + padded[:-2, 1:-1, 1:-1]
            + padded[1:-1, 2:, 1:-1] + padded[1:-1, :-2, 1:-1]
            + padded[1:-1, 1:-1, 2:] + padded[1:-1, 1:-1, :-2]
        )
        updated = t + r * (neighbours - 6.0 * t)
    else:
        # Generalizacion con obstaculos: se suma solo la diferencia con vecinos
        # libres; los vecinos bloqueados no aportan (flujo nulo).
        padded_t = np.pad(t, 1, mode="edge")
        padded_free = ~np.pad(mask, 1, mode="edge")
        neighbour_slices = (
            (slice(2, None), slice(1, -1), slice(1, -1)),
            (slice(None, -2), slice(1, -1), slice(1, -1)),
            (slice(1, -1), slice(2, None), slice(1, -1)),
            (slice(1, -1), slice(None, -2), slice(1, -1)),
            (slice(1, -1), slice(1, -1), slice(2, None)),
            (slice(1, -1), slice(1, -1), slice(None, -2)),
        )
        exchange = np.zeros_like(t)
        for slices in neighbour_slices:
            neighbour_t = padded_t[slices]
            neighbour_free = padded_free[slices]
            exchange += np.where(neighbour_free, neighbour_t - t, 0.0)

        updated = t + r * exchange
        updated = np.where(mask, t, updated)

    if fixed_mask is not None and fixed_value is not None:
        # La condición de temperatura fija se aplica en cada iteración física;
        # las celdas bloqueadas conservan su valor y no son fuente térmica.
        updated = np.where(fixed_mask & ~mask, fixed_value, updated)
    return updated


class HeatSimulator:
    """Automata celular termico tridimensional con actualizacion sincrona.

    Parametros
    ----------
    initial_temperature:
        Campo termico inicial ``float64`` de forma ``(nx, ny, nz)`` en °C.
    mask:
        Mascara booleana de obstaculos de la misma forma. ``True`` = bloqueada.
    dx:
        Paso espacial en metros (celdas cubicas).
    dt:
        Paso temporal en segundos.
    D:
        Difusividad termica en m²/s.
    fixed_temperature_mask, fixed_temperature:
        Condición interna opcional de temperatura fija (fuente térmica
        permanente). Si se omiten, el simulador conserva el comportamiento
        clásico sin fuentes.

    Raises
    ------
    ValueError
        Si las dimensiones no coinciden, los parametros no son positivos, se
        viola ``r = D * dt / dx**2 <= 1/6`` o la condición de temperatura fija
        es inválida.
    TypeError
        Si ``mask`` no es un arreglo booleano o el campo no es numerico.
    """

    def __init__(
        self,
        initial_temperature: np.ndarray,
        mask: np.ndarray,
        dx: float,
        dt: float,
        D: float,
        *,
        fixed_temperature_mask: np.ndarray | None = None,
        fixed_temperature: float | None = None,
    ) -> None:
        temperature = np.array(initial_temperature, dtype=np.float64, copy=True)
        if temperature.ndim != 3:
            raise ValueError(
                "initial_temperature debe ser un arreglo tridimensional."
            )
        if not np.all(np.isfinite(temperature)):
            raise ValueError("initial_temperature debe contener valores finitos.")
        mask_array = np.asarray(mask)
        if mask_array.dtype != np.bool_:
            raise TypeError("mask debe ser un numpy.ndarray de tipo booleano.")
        mask_copy = np.array(mask_array, dtype=bool, copy=True)
        if mask_copy.shape != temperature.shape:
            raise ValueError(
                "initial_temperature y mask deben tener exactamente la misma forma."
            )

        dx = float(dx)
        dt = float(dt)
        D = float(D)
        if not np.isfinite(dx) or dx <= 0.0:
            raise ValueError("dx debe ser positivo y finito (metros).")
        if not np.isfinite(dt) or dt <= 0.0:
            raise ValueError("dt debe ser positivo y finito (segundos).")
        if not np.isfinite(D) or D <= 0.0:
            raise ValueError("D debe ser positivo y finito (m²/s).")

        r = D * dt / (dx * dx)
        if r > 1.0 / 6.0 + 1e-12:
            raise ValueError(
                f"r={r:.6g} viola la condicion de estabilidad r <= 1/6. "
                "Reduzca dt o dx, o revise la difusividad."
            )

        self.dx = dx
        self.dt = dt
        self.D = D
        self.r = r
        fixed_mask, fixed_value = _validate_fixed_temperature(
            temperature.shape, fixed_temperature_mask, fixed_temperature
        )

        self._initial_temperature = temperature
        self._initial_mask = mask_copy
        self._fixed_temperature_mask = fixed_mask
        self._fixed_temperature = fixed_value
        self._temperature = temperature.copy()
        self._mask = mask_copy.copy()
        self._time = 0.0
        self._iteration = 0

    @classmethod
    def from_config(cls, config: Mapping[str, Any]) -> "HeatSimulator":
        """Construye un simulador a partir de un diccionario de configuracion.

        Deriva ``dx`` de ``domain_size / grid_shape`` (exigiendo celdas
        cubicas), construye la condicion inicial ``central_hot_region`` y la
        mascara de obstaculos segun ``obstacles``. Si
        ``protect_hot_region`` es verdadero, la region caliente inicial se
        pasa como ``protected_region`` a ``generate_obstacles``.

        Raises
        ------
        ValueError
            Si el dominio no tiene celdas cubicas, la condicion inicial no es
            soportada o los parametros de obstaculos son invalidos.
        """
        domain = config["domain"]
        grid_shape = tuple(int(v) for v in domain["grid_shape"])
        domain_size = tuple(float(v) for v in domain["domain_size"])
        if len(grid_shape) != 3 or len(domain_size) != 3:
            raise ValueError("domain_size y grid_shape deben tener 3 componentes.")
        if any(n <= 0 for n in grid_shape) or any(size <= 0 for size in domain_size):
            raise ValueError("domain_size y grid_shape deben ser positivos.")
        dx_values = [size / n for size, n in zip(domain_size, grid_shape)]
        dx = dx_values[0]
        if not np.allclose(dx_values, dx, rtol=1e-9, atol=1e-12):
            raise ValueError(
                "La implementacion actual exige celdas cubicas: "
                "domain_size / grid_shape debe ser igual en x, y, z."
            )

        physics = config["physics"]
        D = float(physics["diffusivity"])
        dt = float(config["simulation"]["dt"])
        if physics.get("boundary_condition", "adiabatic") != "adiabatic":
            raise ValueError(
                "La implementacion actual solo soporta fronteras adiabaticas."
            )

        initial = config["initial_conditions"]
        if initial["type"] != "central_hot_region":
            raise ValueError(
                "Tipo de condicion inicial no soportado: "
                f"{initial['type']!r}."
            )
        temperature = central_hot_region(
            grid_shape,
            dx,
            float(initial["ambient_temperature"]),
            float(initial["hot_temperature"]),
            tuple(float(v) for v in initial["hot_region_size"]),
        )

        obstacles = config.get("obstacles", {})
        distribution = str(obstacles.get("distribution", "none"))
        density = float(obstacles.get("density", 0.0))
        if distribution == "none" or density == 0.0:
            mask = np.zeros(grid_shape, dtype=bool)
        else:
            protected = None
            if obstacles.get("protect_hot_region", True):
                protected = temperature == float(initial["hot_temperature"])
            mask = generate_obstacles(
                grid_shape,
                density,
                distribution,
                seed=obstacles.get("seed"),
                protected_region=protected,
            )

        maintain_raw = initial.get(
            "maintain_hot_temperature",
            config.get("maintain_hot_temperature", False),
        )
        if not isinstance(maintain_raw, (bool, np.bool_)):
            raise ValueError(
                "'initial_conditions.maintain_hot_temperature' debe ser booleano."
            )
        fixed_mask = None
        fixed_temperature = None
        if bool(maintain_raw):
            fixed_temperature = float(initial["hot_temperature"])
            fixed_mask = (temperature == fixed_temperature) & ~mask

        return cls(
            temperature,
            mask,
            dx,
            dt,
            D,
            fixed_temperature_mask=fixed_mask,
            fixed_temperature=fixed_temperature,
        )

    def step(self, n: int = 1) -> None:
        """Avanza ``n`` pasos temporales de forma incremental.

        Parametros
        ----------
        n:
            Numero entero no negativo de pasos a ejecutar.

        Raises
        ------
        ValueError
            Si ``n`` no es un entero no negativo.
        """
        if isinstance(n, bool) or not isinstance(n, Integral):
            raise TypeError("n debe ser un entero.")
        n = int(n)
        if n < 0:
            raise ValueError("n debe ser un entero no negativo.")
        for _ in range(n):
            self._temperature = update_temperature(
                self._temperature,
                self._mask,
                self.r,
                fixed_temperature_mask=self._fixed_temperature_mask,
                fixed_temperature=self._fixed_temperature,
            )
            self._iteration += 1
        self._time = self._iteration * self.dt

    @property
    def maintain_hot_temperature(self) -> bool:
        """Indica si la condición interna de temperatura fija está activa."""
        return bool(
            self._fixed_temperature_mask is not None
            and self._fixed_temperature is not None
        )

    @property
    def fixed_temperature(self) -> float | None:
        """Temperatura impuesta a las celdas fijas (``None`` si no hay fuente)."""
        return self._fixed_temperature

    @property
    def fixed_temperature_mask(self) -> np.ndarray | None:
        """Copia de la máscara de celdas con temperatura fija, o ``None``."""
        if self._fixed_temperature_mask is None:
            return None
        return self._fixed_temperature_mask.copy()

    def get_temperature(self) -> np.ndarray:
        """Retorna una copia del campo termico actual en °C."""
        return self._temperature.copy()

    def get_obstacles(self) -> np.ndarray:
        """Retorna una copia booleana de la mascara de obstaculos."""
        return self._mask.copy()

    def get_time(self) -> float:
        """Retorna el tiempo fisico simulado en segundos."""
        return float(self._time)

    def reset(self) -> None:
        """Restaura campo, mascara, tiempo e iteracion iniciales."""
        self._temperature = self._initial_temperature.copy()
        self._mask = self._initial_mask.copy()
        self._time = 0.0
        self._iteration = 0
