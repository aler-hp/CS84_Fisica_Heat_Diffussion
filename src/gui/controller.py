"""Controlador de la GUI interactiva de simulacion (I4 V0.7).

Este modulo no importa PySide6: concentra la gestion de configuraciones, la
validacion interactiva mediante I2, la preparacion/invalidacion de
``SimulationSession``, la maquina de estados de ejecucion interactiva
(avance por bloques, pausa, reanudacion, paso unico y reinicio), las consultas
de metricas generadas por I3 y la exportacion interactiva. La ventana y los
widgets se comunican exclusivamente con esta clase.

Nota sobre validacion
---------------------
La validacion de la GUI es *interactiva*: delega en
``experimentation.validate_configuration`` (que a su vez usa
``validation.validate_config`` de I2 o un validador inyectado). No ejecuta el
preflight estricto de ``experimentation.preflight`` ni exige los requisitos de
una ejecucion experimental oficial (plan de 45 ejecuciones, componentes reales,
etc.). Los avisos de I2 se muestran como advertencias comprensibles y solo los
errores impiden preparar la sesion.
"""

from __future__ import annotations

import copy
import math
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import numpy as np

from experimentation.configuration import (
    get_default_config,
    load_config,
    save_config,
    set_hot_region_cells as _set_hot_region_cells_config,
    set_maintain_hot_temperature as _set_maintain_hot_temperature_config,
    set_resolution,
    update_config as _update_config,
    validate_configuration,
)
from experimentation.dependencies import (
    ExperimentDependencies,
    describe_dependencies,
    resolve_dependencies,
)
from experimentation.exporter import export_results
from experimentation.session import SimulationSession

ALLOWED_DISTRIBUTIONS = ("none", "random", "ordered", "grouped")
STOCHASTIC_DISTRIBUTIONS = ("random", "grouped")
DEFAULT_DISTRIBUTION = "none"
DEFAULT_SEED = 42
DEFAULT_DENSITY = 0.10

STATE_UNPREPARED = "unprepared"
STATE_PREPARED = "prepared"
STATE_RUNNING = "running"
STATE_PAUSED = "paused"
STATE_FINISHED = "finished"
STATE_ERROR = "error"
STATE_LABELS: dict[str, str] = {
    STATE_UNPREPARED: "Sin preparar",
    STATE_PREPARED: "Preparada",
    STATE_RUNNING: "En ejecución",
    STATE_PAUSED: "Pausada",
    STATE_FINISHED: "Finalizada",
    STATE_ERROR: "Error",
}
SPEED_FACTORS: tuple[float, ...] = (0.25, 0.5, 1.0, 2.0, 4.0)
DEFAULT_SPEED = 1.0
BASE_ITERATIONS_PER_TICK = 4

Listener = Callable[[str, dict[str, Any]], None]


def _section(config: Mapping[str, Any], name: str) -> dict[str, Any]:
    """Retorna una seccion como diccionario nuevo (vacia si no es un objeto)."""
    value = config.get(name)
    if isinstance(value, Mapping):
        return copy.deepcopy(dict(value))
    return {}


def _numeric(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _positive_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, np.integer)):
        number = int(value)
    elif isinstance(value, (float, np.floating)) and float(value).is_integer():
        number = int(value)
    else:
        return None
    return number if number > 0 else None


class GuiController:
    """Gestiona configuracion, validacion y sesion para la GUI.

    Parameters
    ----------
    config:
        Configuracion inicial. Si se omite se usa ``configs/baseline.json``.
    dependencies, simulator_cls, tracker_cls, validate_fn:
        Componentes opcionales inyectados de forma explicita (por ejemplo los
        mocks de ``fixtures/`` en pruebas). Si se omiten se usan los
        componentes reales de I1-I3 al preparar la sesion y el validador real
        de I2 al validar. Las dependencias provisionales se identifican en
        :meth:`dependency_summary`.
    default_name:
        Nombre de la configuracion predeterminada usada al restablecer.
    """

    def __init__(
        self,
        config: Mapping[str, Any] | None = None,
        *,
        dependencies: ExperimentDependencies | Mapping[str, Any] | None = None,
        simulator_cls: Any = None,
        tracker_cls: Any = None,
        validate_fn: Any = None,
        default_name: str = "baseline",
    ) -> None:
        self.default_name = str(default_name)
        if config is not None and not isinstance(config, Mapping):
            raise TypeError("config debe ser un diccionario de configuracion.")
        self._config: dict[str, Any] = (
            copy.deepcopy(dict(config))
            if config is not None
            else get_default_config(self.default_name)
        )
        self._current_path: Path | None = None
        self._session: SimulationSession | None = None
        self.validation_result: dict[str, Any] | None = None
        self._revision = 0
        self._listeners: list[Listener] = []
        self._state = STATE_UNPREPARED
        self._speed = DEFAULT_SPEED
        self._last_error: str | None = None
        self._initial_temperature: np.ndarray | None = None
        self._initial_mask: np.ndarray | None = None
        self._session_static: dict[str, Any] | None = None

        overrides = (simulator_cls, tracker_cls, validate_fn)
        if dependencies is not None and any(value is not None for value in overrides):
            raise ValueError(
                "Proporcione 'dependencies' o simulator_cls/tracker_cls/"
                "validate_fn, no ambos."
            )
        if dependencies is not None or any(value is not None for value in overrides):
            self._resolved_dependencies: ExperimentDependencies | None = (
                resolve_dependencies(
                    dependencies,
                    simulator_cls=simulator_cls,
                    tracker_cls=tracker_cls,
                    validate_fn=validate_fn,
                )
            )
        else:
            self._resolved_dependencies = None
        self._validate_fn = (
            self._resolved_dependencies.validate_fn
            if self._resolved_dependencies is not None
            else None
        )

    # ------------------------------------------------------------------ estado
    @property
    def config(self) -> dict[str, Any]:
        """Copia independiente de la configuracion vigente."""
        return copy.deepcopy(self._config)

    @property
    def current_path(self) -> Path | None:
        """Ruta del ultimo archivo cargado o guardado, si existe."""
        return self._current_path

    @property
    def session(self) -> SimulationSession | None:
        """Sesion preparada actual o ``None`` si no hay una vigente."""
        return self._session

    @property
    def revision(self) -> int:
        """Numero de version de la configuracion, incrementado en cada cambio."""
        return self._revision

    @property
    def is_prepared(self) -> bool:
        return self._session is not None

    @property
    def state(self) -> str:
        """Estado explicito de la GUI: unprepared/prepared/running/paused/finished/error."""
        return self._state

    @property
    def state_label(self) -> str:
        """Etiqueta legible en espanol del estado actual."""
        return STATE_LABELS[self._state]

    @property
    def last_error(self) -> str | None:
        return self._last_error

    @property
    def speed(self) -> float:
        """Factor de velocidad de reproduccion (no modifica ``dt`` fisico)."""
        return float(self._speed)

    @property
    def is_config_editable(self) -> bool:
        """Los parametros fisicos/geometricos se bloquean en ejecucion o pausa."""
        return self._state not in (STATE_RUNNING, STATE_PAUSED)

    def iterations_per_tick(self, speed: float | None = None) -> int:
        """Iteraciones por actualizacion de calculo para un factor de velocidad."""
        factor = self._speed if speed is None else float(speed)
        return max(1, int(round(BASE_ITERATIONS_PER_TICK * factor)))

    def _set_state(self, new_state: str) -> None:
        if new_state not in STATE_LABELS:
            raise ValueError(f"Estado de simulacion no valido: {new_state!r}.")
        previous = self._state
        self._state = new_state
        if previous != new_state:
            self._notify(
                "state_changed",
                state=new_state,
                previous_state=previous,
                state_label=STATE_LABELS[new_state],
            )

    def _set_error(self, error: str) -> None:
        self._last_error = str(error)
        self._set_state(STATE_ERROR)

    def _ensure_config_editable(self) -> None:
        if self._state in (STATE_RUNNING, STATE_PAUSED):
            raise RuntimeError(
                "No se puede modificar la configuracion mientras la simulacion "
                "esta en ejecucion o pausada; reinicie o descarte la sesion."
            )

    def add_listener(self, listener: Listener) -> None:
        """Registra un observador ``listener(event, payload)``."""
        if listener not in self._listeners:
            self._listeners.append(listener)

    def remove_listener(self, listener: Listener) -> None:
        """Elimina un observador registrado."""
        if listener in self._listeners:
            self._listeners.remove(listener)

    def _notify(self, event: str, **payload: Any) -> None:
        for listener in list(self._listeners):
            listener(event, dict(payload))

    def _replace_config(
        self,
        config: Mapping[str, Any],
        *,
        event: str,
        path: Path | None = None,
        **payload: Any,
    ) -> dict[str, Any]:
        self._ensure_config_editable()
        had_session = self._session is not None
        self._config = copy.deepcopy(dict(config))
        self._session = None
        self._initial_temperature = None
        self._initial_mask = None
        self._session_static = None
        self.validation_result = None
        self._last_error = None
        self._revision += 1
        self._set_state(STATE_UNPREPARED)
        self._notify(
            event,
            invalidated_session=had_session,
            revision=self._revision,
            path=None if path is None else str(path),
            **payload,
        )
        return self.config

    def _apply_config(self, new_config: Mapping[str, Any]) -> dict[str, Any]:
        """Aplica una configuracion nueva e invalida cualquier sesion previa."""
        return self._replace_config(new_config, event="config_changed")

    # ------------------------------------------------------------ archivo JSON
    def load_config_file(self, path: str | Path) -> dict[str, Any]:
        """Carga una configuracion JSON preservando todos sus parametros."""
        self._ensure_config_editable()
        config_path = Path(path)
        loaded = load_config(config_path)
        self._current_path = config_path
        return self._replace_config(loaded, event="config_loaded", path=config_path)

    def save_config_file(self, path: str | Path) -> Path:
        """Guarda la configuracion vigente, incluidos los parametros internos."""
        config_path = save_config(self._config, path)
        self._current_path = config_path
        self._notify("config_saved", path=str(config_path), revision=self._revision)
        return config_path

    def reset_defaults(self) -> dict[str, Any]:
        """Restablece la configuracion predeterminada (``baseline``)."""
        self._ensure_config_editable()
        self._current_path = None
        return self._replace_config(
            get_default_config(self.default_name),
            event="config_reset",
        )

    def apply_updates(self, updates: Mapping[str, Any]) -> dict[str, Any]:
        """Aplica actualizaciones anidadas conservando el resto de claves."""
        self._ensure_config_editable()
        return self._apply_config(_update_config(self._config, updates))

    # -------------------------------------------------------- controles GUI
    def _obstacles_copy(self) -> dict[str, Any]:
        obstacles = _section(self._config, "obstacles")
        obstacles.setdefault("distribution", DEFAULT_DISTRIBUTION)
        obstacles.setdefault("density", 0.0)
        obstacles.setdefault("seed", None)
        obstacles.setdefault("protect_hot_region", True)
        return obstacles

    @staticmethod
    def _valid_density(value: Any) -> float | None:
        number = _numeric(value)
        if number is None or not 0.0 <= number <= 1.0:
            return None
        return number

    def set_distribution(self, distribution: str) -> dict[str, Any]:
        """Cambia la distribucion y normaliza densidad/semilla coherentes."""
        self._ensure_config_editable()
        if distribution not in ALLOWED_DISTRIBUTIONS:
            raise ValueError(
                f"Distribucion no valida: {distribution!r}. Use una de "
                f"{list(ALLOWED_DISTRIBUTIONS)}."
            )
        config = copy.deepcopy(self._config)
        obstacles = self._obstacles_copy()
        previous = str(obstacles.get("distribution", DEFAULT_DISTRIBUTION))
        density = self._valid_density(obstacles.get("density"))

        if distribution == "none":
            obstacles["density"] = 0.0
            obstacles["seed"] = None
        elif distribution == "ordered":
            obstacles["seed"] = None
            if previous == "none" or not density or density <= 0.0:
                obstacles["density"] = DEFAULT_DENSITY
        else:  # random / grouped
            if previous == "none" or not density or density <= 0.0:
                obstacles["density"] = DEFAULT_DENSITY
            seed = obstacles.get("seed")
            if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)) or seed < 0:
                obstacles["seed"] = DEFAULT_SEED
            else:
                obstacles["seed"] = int(seed)

        obstacles["distribution"] = distribution
        config["obstacles"] = obstacles
        return self._apply_config(config)

    def set_density(self, density: float) -> dict[str, Any]:
        """Fija la densidad de obstaculos como fraccion en ``[0, 1]``."""
        self._ensure_config_editable()
        number = _numeric(density)
        if number is None or not 0.0 <= number <= 1.0:
            raise ValueError("La densidad debe ser una fraccion finita en [0, 1].")
        config = copy.deepcopy(self._config)
        obstacles = self._obstacles_copy()
        distribution = obstacles.get("distribution", DEFAULT_DISTRIBUTION)
        if distribution == "none" and not math.isclose(number, 0.0, abs_tol=1e-12):
            raise ValueError(
                "Con distribucion 'none' (sin obstaculos) la densidad debe ser 0."
            )
        obstacles["density"] = float(number)
        config["obstacles"] = obstacles
        return self._apply_config(config)

    def set_seed(self, seed: int | None) -> dict[str, Any]:
        """Fija la semilla; las distribuciones deterministas usan ``None``."""
        self._ensure_config_editable()
        if seed is not None:
            if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)):
                raise ValueError("La semilla debe ser un entero no negativo o None.")
            if int(seed) < 0:
                raise ValueError("La semilla debe ser un entero no negativo o None.")
            seed_value: int | None = int(seed)
        else:
            seed_value = None

        config = copy.deepcopy(self._config)
        obstacles = self._obstacles_copy()
        distribution = obstacles.get("distribution", DEFAULT_DISTRIBUTION)
        if distribution in STOCHASTIC_DISTRIBUTIONS:
            if seed_value is None:
                raise ValueError(
                    f"La distribucion {distribution!r} requiere una semilla entera."
                )
            obstacles["seed"] = seed_value
        else:
            obstacles["seed"] = None
        config["obstacles"] = obstacles
        return self._apply_config(config)

    def set_max_time(self, max_time: float) -> dict[str, Any]:
        """Fija el tiempo maximo de simulacion en segundos."""
        self._ensure_config_editable()
        number = _numeric(max_time)
        if number is None or number <= 0.0:
            raise ValueError("El tiempo maximo debe ser un numero finito positivo.")
        config = copy.deepcopy(self._config)
        simulation = _section(config, "simulation")
        simulation["max_time"] = float(number)
        config["simulation"] = simulation
        return self._apply_config(config)

    def set_grid(self, nx: int, ny: int, nz: int) -> dict[str, Any]:
        """Fija ``Nx, Ny, Nz`` conservando el paso espacial de la configuracion.

        Las dimensiones fisicas se derivan como ``domain_size[i] = N_i * dx``.
        El resto de parametros internos (dt, difusividad, temperaturas,
        evaluacion) no se modifica.
        """
        self._ensure_config_editable()
        dims: list[int] = []
        for name, value in (("Nx", nx), ("Ny", ny), ("Nz", nz)):
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise ValueError(f"{name} debe ser un entero positivo.")
            if int(value) <= 0:
                raise ValueError(f"{name} debe ser un entero positivo.")
            dims.append(int(value))
        config = set_resolution(self._config, nx=dims[0], ny=dims[1], nz=dims[2])
        # La región caliente nunca puede exceder la nueva malla: si algún eje
        # se reduce por debajo del tamaño actual, se recorta a la dimensión.
        domain = _section(config, "domain")
        grid = domain.get("grid_shape")
        size = domain.get("domain_size")
        initial = _section(config, "initial_conditions")
        region = initial.get("hot_region_size")
        try:
            if (
                isinstance(grid, (list, tuple))
                and isinstance(size, (list, tuple))
                and len(grid) == 3
                and len(size) == 3
                and isinstance(region, (list, tuple))
                and len(region) == 3
            ):
                dx = float(size[0]) / float(grid[0])
                limits = [float(n) * dx for n in grid]
                clamped = [
                    min(float(value), limit)
                    for value, limit in zip(region, limits)
                ]
                if any(
                    not math.isclose(a, b, rel_tol=0.0, abs_tol=1e-15)
                    for a, b in zip(region, clamped)
                ):
                    initial["hot_region_size"] = clamped
                    config["initial_conditions"] = initial
        except (TypeError, ValueError, ZeroDivisionError):
            pass
        return self._apply_config(config)

    def set_hot_region_cells(
        self, nx_cells: int, ny_cells: int, nz_cells: int
    ) -> dict[str, Any]:
        """Fija la región caliente en celdas y deriva sus dimensiones físicas."""
        self._ensure_config_editable()
        try:
            config = _set_hot_region_cells_config(
                self._config, nx_cells, ny_cells, nz_cells
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(str(exc)) from exc
        return self._apply_config(config)

    def set_maintain_hot_temperature(self, enabled: bool) -> dict[str, Any]:
        """Activa o desactiva la temperatura fija de la región caliente."""
        self._ensure_config_editable()
        if not isinstance(enabled, (bool, np.bool_)):
            raise ValueError(
                "maintain_hot_temperature debe ser un valor booleano."
            )
        config = _set_maintain_hot_temperature_config(
            self._config, bool(enabled)
        )
        return self._apply_config(config)

    @staticmethod
    def _maintain_hot_temperature_in(config: Mapping[str, Any]) -> bool:
        initial = config.get("initial_conditions")
        if isinstance(initial, Mapping) and "maintain_hot_temperature" in initial:
            return bool(initial.get("maintain_hot_temperature", False))
        return bool(config.get("maintain_hot_temperature", False))

    @property
    def maintain_hot_temperature(self) -> bool:
        """Indica si la configuración vigente usa fuente térmica permanente."""
        return self._maintain_hot_temperature_in(self._config)

    # ------------------------------------------------------------ validacion
    def validate(self) -> dict[str, Any]:
        """Valida la configuracion de forma interactiva mediante I2.

        Retorna el diccionario de ``validate_config`` con ``valid``, ``errors``,
        ``warnings`` y ``derived_parameters``. No aplica el preflight estricto
        de ejecuciones experimentales oficiales.
        """
        try:
            result = validate_configuration(
                self._config, validate_fn=self._validate_fn
            )
        except Exception as exc:  # noqa: BLE001 - se informa en la GUI
            result = {
                "valid": False,
                "errors": [f"No se pudo validar la configuracion: {exc}"],
                "warnings": [],
                "derived_parameters": {},
            }
        self.validation_result = copy.deepcopy(result)
        self._notify("validated", result=copy.deepcopy(result))
        return copy.deepcopy(result)

    # --------------------------------------------------------------- sesion
    def prepare_session(self) -> dict[str, Any]:
        """Valida e inicializa la sesion sin avanzar temporalmente.

        Si la configuracion es invalida o falla la inicializacion no deja una
        sesion preparada, pasa al estado ``error`` y retorna un resultado
        estructurado con ``ok=False``.
        """
        if self._state in (STATE_RUNNING, STATE_PAUSED):
            raise RuntimeError(
                "No se puede preparar una nueva simulacion mientras otra esta "
                "en ejecucion o pausada."
            )
        validation = self.validate()
        if not validation.get("valid", False):
            self._session = None
            self._initial_temperature = None
            self._initial_mask = None
            self._session_static = None
            errors = validation.get("errors", [])
            if isinstance(errors, (str, bytes)) or not isinstance(errors, (list, tuple)):
                errors = [str(errors)]
            detail = "; ".join(str(item) for item in errors) or "configuracion invalida"
            error = f"No se preparo la sesion: {detail}"
            self._set_error(error)
            self._notify(
                "session_not_prepared",
                error=error,
                validation=copy.deepcopy(validation),
            )
            return {
                "ok": False,
                "status": "invalid",
                "validation": copy.deepcopy(validation),
                "session": None,
                "error": error,
            }

        try:
            session = SimulationSession(
                self._config, dependencies=self._resolved_dependencies
            )
        except Exception as exc:  # noqa: BLE001 - se informa en la GUI
            self._session = None
            self._initial_temperature = None
            self._initial_mask = None
            self._session_static = None
            error = f"No se pudo inicializar la sesion: {exc}"
            self._set_error(error)
            self._notify(
                "session_error",
                error=error,
                validation=copy.deepcopy(validation),
            )
            return {
                "ok": False,
                "status": "error",
                "validation": copy.deepcopy(validation),
                "session": None,
                "error": error,
            }

        self._session = session
        self._initial_temperature = np.array(
            session.get_temperature(), dtype=np.float64, copy=True
        )
        self._initial_mask = np.array(
            session.get_obstacles(), dtype=bool, copy=True
        )
        mask_array = self._initial_mask
        total_cells = int(mask_array.size)
        obstacle_cells = int(mask_array.sum())
        self._session_static = {
            "grid_shape": tuple(self._initial_temperature.shape),
            "total_cells": total_cells,
            "obstacle_cells": obstacle_cells,
            "obstacle_fraction": (
                obstacle_cells / total_cells if total_cells else 0.0
            ),
        }
        self._last_error = None
        self._set_state(STATE_PREPARED)
        info = self.session_info()
        self._notify(
            "session_prepared",
            validation=copy.deepcopy(validation),
            session_info=copy.deepcopy(info),
        )
        return {
            "ok": True,
            "status": "prepared",
            "validation": copy.deepcopy(validation),
            "session": session,
            "error": None,
        }

    def invalidate_session(self) -> None:
        """Invalida manualmente la sesion preparada (si existia)."""
        had_session = self._session is not None
        self._session = None
        self._initial_temperature = None
        self._initial_mask = None
        self._session_static = None
        self._set_state(STATE_UNPREPARED)
        if had_session:
            self._notify("session_invalidated", revision=self._revision)

    def discard_session(self) -> None:
        """Descarta la sesion actual y vuelve al estado ``Sin preparar``."""
        had_session = self._session is not None
        self._session = None
        self._initial_temperature = None
        self._initial_mask = None
        self._session_static = None
        self._last_error = None
        self.validation_result = None
        self._set_state(STATE_UNPREPARED)
        if had_session:
            self._notify("session_discarded", revision=self._revision)

    # ------------------------------------------------- ejecucion interactiva
    def set_speed(self, speed: float) -> float:
        """Selecciona el factor de reproduccion sin alterar ``dt`` fisico."""
        try:
            factor = float(speed)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Velocidad no valida; use una de {list(SPEED_FACTORS)}."
            ) from exc
        match = None
        for allowed in SPEED_FACTORS:
            if math.isclose(factor, allowed, rel_tol=0.0, abs_tol=1e-12):
                match = allowed
                break
        if match is None:
            raise ValueError(
                f"Velocidad no valida; use una de {list(SPEED_FACTORS)}."
            )
        self._speed = float(match)
        self._notify("speed_changed", speed=self._speed)
        return self._speed

    def start(self) -> None:
        """Inicia la ejecucion desde el estado ``Preparada``."""
        if self._state != STATE_PREPARED or self._session is None:
            raise RuntimeError("Solo se puede iniciar una simulacion preparada.")
        self._set_state(STATE_RUNNING)
        self._notify("simulation_started", state=self._state, speed=self._speed)

    def pause(self) -> None:
        """Pausa la ejecucion sin alterar el campo ni la mascara."""
        if self._state != STATE_RUNNING:
            raise RuntimeError("Solo se puede pausar una simulacion en ejecucion.")
        self._set_state(STATE_PAUSED)
        self._notify("simulation_paused", state=self._state)

    def resume(self) -> None:
        """Reanuda la ejecucion desde el estado ``Pausada``."""
        if self._state != STATE_PAUSED or self._session is None:
            raise RuntimeError("Solo se puede reanudar una simulacion pausada.")
        self._set_state(STATE_RUNNING)
        self._notify("simulation_resumed", state=self._state, speed=self._speed)

    def compute_advance_block(
        self,
        max_iterations: int | None = None,
        *,
        time_budget_s: float | None = None,
    ) -> dict[str, Any]:
        """Ejecuta un bloque de pasos sin notificar ni cambiar el estado.

        Se utiliza tanto en el avance sincrono como en un hilo de trabajo
        opcional para matrices grandes. Respeta ``time_budget_s`` entre pasos
        para no monopolizar el hilo de interfaz. No modifica la fisica ni
        omite registros de I3: cada paso se ejecuta con ``session.step(1)``.
        """
        session = self._session
        if session is None:
            return {
                "advanced": 0,
                "finished": False,
                "finish_reason": None,
                "iteration": 0,
                "time": 0.0,
                "error": "No hay ninguna sesion preparada.",
            }
        target = (
            self.iterations_per_tick(self._speed)
            if max_iterations is None
            else max(0, int(max_iterations))
        )
        before = session.get_iteration()
        start = time.perf_counter()
        advanced = 0
        try:
            while advanced < target and not session.is_finished:
                session.step(1)
                advanced = int(session.get_iteration() - before)
                if (
                    time_budget_s is not None
                    and time_budget_s >= 0.0
                    and (time.perf_counter() - start) >= time_budget_s
                ):
                    break
        except Exception as exc:  # noqa: BLE001 - se informa en la GUI
            return {
                "advanced": int(session.get_iteration() - before),
                "finished": bool(session.is_finished),
                "finish_reason": session.get_finish_reason(),
                "iteration": int(session.get_iteration()),
                "time": float(session.get_time()),
                "error": str(exc),
            }
        return {
            "advanced": int(session.get_iteration() - before),
            "finished": bool(session.is_finished),
            "finish_reason": session.get_finish_reason(),
            "iteration": int(session.get_iteration()),
            "time": float(session.get_time()),
            "error": None,
        }

    def complete_async_advance(self, result: Mapping[str, Any]) -> int:
        """Aplica en el hilo principal el resultado de un bloque asincrono."""
        error = result.get("error")
        if error:
            message = f"Error durante la ejecucion de la simulacion: {error}"
            self._set_error(message)
            self._notify("simulation_error", error=message, state=self._state)
            return int(result.get("advanced", 0))
        advanced = int(result.get("advanced", 0))
        if self._session is None:
            return advanced
        finished = bool(result.get("finished", False))
        if self._state == STATE_RUNNING:
            if finished:
                reason = result.get("finish_reason") or self._session.get_finish_reason()
                self._set_state(STATE_FINISHED)
                self._notify(
                    "simulation_finished",
                    state=self._state,
                    advanced=advanced,
                    finish_reason=reason,
                    iteration=int(result.get("iteration", self._session.get_iteration())),
                    time=float(result.get("time", self._session.get_time())),
                )
            elif advanced > 0:
                self._notify(
                    "simulation_advanced",
                    state=self._state,
                    advanced=advanced,
                    iteration=int(result.get("iteration", self._session.get_iteration())),
                    time=float(result.get("time", self._session.get_time())),
                )
        elif finished:
            reason = result.get("finish_reason") or self._session.get_finish_reason()
            self._set_state(STATE_FINISHED)
            self._notify(
                "simulation_finished",
                state=self._state,
                advanced=advanced,
                finish_reason=reason,
                iteration=int(result.get("iteration", self._session.get_iteration())),
                time=float(result.get("time", self._session.get_time())),
            )
        return advanced

    def advance_running(
        self,
        *,
        max_iterations: int | None = None,
        time_budget_s: float | None = None,
    ) -> int:
        """Avanza un bloque de iteraciones solo si el estado es ``En ejecución``.

        Retorna el numero de iteraciones realmente avanzadas. En pausa retorna
        ``0`` sin tocar la sesion. Respeta los criterios de finalizacion de
        ``SimulationSession`` (horizonte, homogenizacion/rango si estan activos).
        ``time_budget_s`` permite recortar el bloque para mantener fluida la
        interfaz en matrices grandes sin cambiar el paso fisico.
        """
        if self._state != STATE_RUNNING or self._session is None:
            return 0
        result = self.compute_advance_block(
            max_iterations, time_budget_s=time_budget_s
        )
        return self.complete_async_advance(result)

    def step_once(self) -> int:
        """Avanza exactamente una iteracion en estado Preparada o Pausada."""
        if self._state not in (STATE_PREPARED, STATE_PAUSED) or self._session is None:
            raise RuntimeError(
                "El avance de un paso solo esta disponible en estado Preparada o Pausada."
            )
        session = self._session
        before = session.get_iteration()
        try:
            session.step(1)
        except Exception as exc:  # noqa: BLE001 - se informa en la GUI
            error = f"Error durante el avance manual: {exc}"
            self._set_error(error)
            self._notify("simulation_error", error=error, state=self._state)
            return 0
        advanced = int(session.get_iteration() - before)
        if session.is_finished:
            reason = session.get_finish_reason()
            self._set_state(STATE_FINISHED)
            self._notify(
                "simulation_finished",
                state=self._state,
                advanced=advanced,
                finish_reason=reason,
                iteration=session.get_iteration(),
                time=session.get_time(),
            )
        elif advanced > 0:
            self._notify(
                "simulation_step",
                state=self._state,
                advanced=advanced,
                iteration=session.get_iteration(),
                time=session.get_time(),
            )
        return advanced

    def reset(self) -> dict[str, Any]:
        """Reinicia la sesion recuperando exactamente campo y mascara iniciales."""
        if self._session is None:
            raise RuntimeError("No hay ninguna sesion preparada para reiniciar.")
        session = self._session
        try:
            session.reset()
        except Exception as exc:  # noqa: BLE001 - se informa en la GUI
            error = f"No se pudo reiniciar la simulacion: {exc}"
            self._set_error(error)
            self._notify("simulation_error", error=error, state=self._state)
            raise
        self._last_error = None
        self._set_state(STATE_PREPARED)
        info = self.session_info()
        self._notify(
            "session_reset",
            state=self._state,
            session_info=copy.deepcopy(info),
        )
        return self.session_info()

    def get_initial_temperature(self) -> np.ndarray | None:
        """Copia del campo termico inicial capturado al preparar la sesion."""
        if self._session is None or self._initial_temperature is None:
            return None
        return self._initial_temperature.copy()

    def get_current_temperature(self) -> np.ndarray | None:
        """Copia del campo termico actual de la sesion.

        ``HeatSimulator.get_temperature()`` ya retorna una copia independiente;
        no se realiza una segunda copia innecesaria.
        """
        if self._session is None:
            return None
        return self._session.get_temperature()

    def get_obstacle_mask(self) -> np.ndarray | None:
        """Copia de la mascara booleana de obstaculos de la sesion o ``None``."""
        if self._session is None:
            return None
        return self._session.get_obstacles()

    # --------------------------------------------------------- metricas/export
    def get_metrics_history(self) -> list[dict[str, Any]]:
        """Historial temporal generado por I3 (sin recalcular metricas)."""
        if self._session is None:
            return []
        return self._session.get_history()

    def metrics_snapshot(self) -> dict[str, Any]:
        """Instantanea de metricas y progreso tomada de ``SimulationSession``."""
        source_active = self._maintain_hot_temperature_in(self._config)
        base = {
            "prepared": False,
            "state": self._state,
            "state_label": self.state_label,
            "maintain_hot_temperature": source_active,
            "effective_diffusivity_applicable": not source_active,
            "iteration": None,
            "max_iterations": None,
            "time": None,
            "max_time": None,
            "progress": None,
            "temperature_mean": None,
            "temperature_min": None,
            "temperature_max": None,
            "temperature_variance": None,
            "thermal_gradient": None,
            "homogenized": False,
            "homogenization_time": None,
            "effective_diffusivity": None,
            "effective_diffusivity_r2": None,
            "finish_reason": None,
            "grid_shape": None,
            "total_cells": None,
            "obstacle_cells": None,
            "obstacle_fraction": None,
        }
        if self._session is None:
            return base
        session = self._session
        current = session.get_current_metrics() or {}
        summary = session.get_metrics_summary()
        time_value = float(session.get_time())
        max_time = float(session.max_time)
        progress = (
            max(0.0, min(1.0, time_value / max_time)) if max_time > 0.0 else 0.0
        )
        static = self._session_static or {}
        source_active = bool(session.maintain_hot_temperature)
        return {
            "prepared": True,
            "state": self._state,
            "state_label": self.state_label,
            "maintain_hot_temperature": source_active,
            "effective_diffusivity_applicable": not source_active,
            "iteration": int(session.get_iteration()),
            "max_iterations": int(session.max_steps),
            "time": time_value,
            "max_time": max_time,
            "progress": progress,
            "temperature_mean": current.get("temperature_mean"),
            "temperature_min": current.get("temperature_min"),
            "temperature_max": current.get("temperature_max"),
            "temperature_variance": current.get("temperature_variance"),
            "thermal_gradient": current.get("thermal_gradient"),
            "homogenized": bool(summary.get("homogenized", False)),
            "homogenization_time": summary.get("homogenization_time"),
            "effective_diffusivity": (
                None
                if source_active
                else summary.get("effective_diffusivity")
            ),
            "effective_diffusivity_r2": (
                None
                if source_active
                else summary.get("effective_diffusivity_r2")
            ),
            "finish_reason": session.finish_reason,
            "grid_shape": static.get("grid_shape"),
            "total_cells": static.get("total_cells"),
            "obstacle_cells": static.get("obstacle_cells"),
            "obstacle_fraction": static.get("obstacle_fraction"),
        }

    def export_results(
        self,
        output_dir: str | Path,
        *,
        overwrite: bool = False,
    ) -> dict[str, Path]:
        """Exporta la simulacion finalizada con el exportador de V0.3.

        Solo permite exportar en estado ``Finalizada``. Marca los metadatos como
        ejecucion interactiva de la GUI y no sobrescribe por defecto.
        """
        if (
            self._state != STATE_FINISHED
            or self._session is None
            or not self._session.is_finished
        ):
            raise RuntimeError(
                "Solo se pueden exportar resultados de una simulacion finalizada."
            )
        session = self._session
        result = session.get_results()
        uses_provisional = bool(session.uses_provisional)
        origin = "synthetic" if uses_provisional else "experimental"
        if uses_provisional:
            notes = (
                "Resultado de una simulacion interactiva ejecutada desde la GUI "
                "con componentes provisionales (mocks); no es evidencia fisica."
            )
        else:
            notes = (
                "Resultado de una simulacion interactiva ejecutada desde la GUI; "
                "no forma parte del lote experimental oficial."
            )
        source_active = bool(session.maintain_hot_temperature)
        if source_active:
            notes += (
                " La región caliente se mantiene a temperatura constante "
                "(fuente térmica permanente): conservación de energía y "
                "difusividad efectiva no aplicables; no forma parte del diseño "
                "experimental oficial."
            )
        metadata = {
            "execution_mode": "interactive",
            "interactive": True,
            "source": "gui_interactive",
            "official_batch": False,
            "gui_version": "0.9.3",
            "maintain_hot_temperature": source_active,
            "notes": notes,
        }
        paths = export_results(
            result,
            output_dir,
            origin=origin,
            metadata=metadata,
            overwrite=overwrite,
            dependency_info=session.dependency_info,
        )
        self._notify(
            "export_completed",
            output_dir=str(Path(output_dir)),
            origin=origin,
            paths={key: str(value) for key, value in paths.items()},
        )
        return paths

    # --------------------------------------------------------------- resumenes
    def grid_summary(self) -> dict[str, Any]:
        """Resumen geometrico seguro de la configuracion vigente."""
        domain = _section(self._config, "domain")
        grid_raw = domain.get("grid_shape")
        size_raw = domain.get("domain_size")
        grid: list[int] | None = None
        if isinstance(grid_raw, (list, tuple)) and len(grid_raw) == 3:
            values = [_positive_int(value) for value in grid_raw]
            if all(value is not None for value in values):
                grid = [int(value) for value in values if value is not None]
        domain_size: list[float] | None = None
        if isinstance(size_raw, (list, tuple)) and len(size_raw) == 3:
            values_float = [_numeric(value) for value in size_raw]
            if all(value is not None and value > 0.0 for value in values_float):
                domain_size = [float(value) for value in values_float if value is not None]
        total_cells = int(math.prod(grid)) if grid is not None else None
        dx = None
        if grid is not None and domain_size is not None:
            dx = domain_size[0] / grid[0]
        return {
            "grid_shape": tuple(grid) if grid is not None else None,
            "domain_size": tuple(domain_size) if domain_size is not None else None,
            "total_cells": total_cells,
            "dx": dx,
        }

    def physical_summary(self) -> dict[str, Any]:
        """Resumen compacto de las condiciones fisicas internas (solo lectura)."""
        physics = _section(self._config, "physics")
        simulation = _section(self._config, "simulation")
        initial = _section(self._config, "initial_conditions")
        grid = self.grid_summary()
        hot_region_size = copy.deepcopy(initial.get("hot_region_size"))
        hot_region_cells = None
        if (
            isinstance(hot_region_size, (list, tuple))
            and len(hot_region_size) == 3
            and grid["dx"] not in (None, 0)
        ):
            parsed = [_numeric(value) for value in hot_region_size]
            if all(value is not None and value > 0 for value in parsed):
                hot_region_cells = [
                    max(1, int(round(float(value) / float(grid["dx"]))))
                    for value in parsed
                    if value is not None
                ]
        return {
            "material": physics.get("material"),
            "diffusivity": physics.get("diffusivity"),
            "boundary_condition": physics.get("boundary_condition"),
            "dt": simulation.get("dt"),
            "max_time": simulation.get("max_time"),
            "ambient_temperature": initial.get("ambient_temperature"),
            "hot_temperature": initial.get("hot_temperature"),
            "hot_region_size": hot_region_size,
            "hot_region_cells": hot_region_cells,
            "maintain_hot_temperature": self._maintain_hot_temperature_in(
                self._config
            ),
            "dx": grid["dx"],
            "domain_size": grid["domain_size"],
            "grid_shape": grid["grid_shape"],
            "total_cells": grid["total_cells"],
        }

    def dependency_summary(self) -> dict[str, Any]:
        """Origen de los componentes reales/provisionales que se usaran."""
        if self._resolved_dependencies is not None:
            return self._resolved_dependencies.describe()
        return describe_dependencies()

    def session_info(self) -> dict[str, Any]:
        """Estado resumido de la sesion preparada y de su campo inicial."""
        dependencies = (
            self._session.dependency_info
            if self._session is not None
            else self.dependency_summary()
        )
        if self._session is None:
            return {
                "prepared": False,
                "iteration": None,
                "time": None,
                "grid_shape": None,
                "temperature_shape": None,
                "total_cells": None,
                "obstacle_cells": None,
                "obstacle_fraction": None,
                "free_temperature_min": None,
                "free_temperature_max": None,
                "free_temperature_mean": None,
                "maintain_hot_temperature": self._maintain_hot_temperature_in(
                    self._config
                ),
                "uses_provisional": bool(dependencies.get("uses_provisional", False)),
                "dependency_info": dependencies,
            }

        temperature = self._session.get_temperature()
        mask = self._session.get_obstacles()
        free = ~np.asarray(mask, dtype=bool)
        obstacle_cells = int(np.asarray(mask, dtype=bool).sum())
        total_cells = int(np.asarray(mask).size)
        if np.any(free):
            free_t = temperature[free]
            temp_min = float(np.min(free_t))
            temp_max = float(np.max(free_t))
            temp_mean = float(np.mean(free_t))
        else:
            temp_min = temp_max = temp_mean = None
        return {
            "prepared": True,
            "iteration": int(self._session.get_iteration()),
            "time": float(self._session.get_time()),
            "grid_shape": tuple(temperature.shape),
            "temperature_shape": tuple(temperature.shape),
            "total_cells": total_cells,
            "obstacle_cells": obstacle_cells,
            "obstacle_fraction": (
                obstacle_cells / total_cells if total_cells else 0.0
            ),
            "free_temperature_min": temp_min,
            "free_temperature_max": temp_max,
            "free_temperature_mean": temp_mean,
            "maintain_hot_temperature": bool(
                self._session.maintain_hot_temperature
            ),
            "uses_provisional": bool(self._session.uses_provisional),
            "dependency_info": dependencies,
        }
