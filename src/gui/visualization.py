"""Visor tridimensional del campo térmico y obstáculos con PyVista/PyVistaQt (I4 V0.6).

La representación se basa en celdas discretas: se construye una única malla
``pyvista.ImageData`` regular con dimensiones ``(Nx+1, Ny+1, Nz+1)`` y se
extraen una sola vez las celdas libres (campo térmico) y las celdas bloqueadas
(obstáculos). No se crea un objeto gráfico por celda ni se reconstruye la
geometría al actualizar la temperatura.

Convención de orientación
-------------------------
El arreglo NumPy del modelo tiene forma ``(Nx, Ny, Nz)`` con índices
``(i, j, k)``. La celda ``(i, j, k)`` ocupa el cubo
``[i·dx, (i+1)·dx] × [j·dx, (j+1)·dx] × [k·dx, (k+1)·dx]`` y su centro es
``((i+0.5)·dx, (j+0.5)·dx, (k+0.5)·dx)``. VTK ordena las celdas de
``ImageData`` con X como índice más rápido; por ello los arreglos se asignan
con ``ravel(order="F")`` para conservar la correspondencia exacta sin
transposiciones ni desplazamientos.

Los obstáculos nunca se tratan como celdas con temperatura física: sus valores
en el arreglo térmico se ignoran y se representan con una malla y un actor
independientes, sin escala de color térmica.
"""

from __future__ import annotations

import math
import time
from collections.abc import Mapping
from typing import Any

import numpy as np
import pyvista as pv
from matplotlib.colors import LinearSegmentedColormap
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
from pyvistaqt import QtInteractor

from .controls import (
    DEFAULT_DISPLAY_MODE,
    DEFAULT_OBSTACLE_OPACITY,
    DEFAULT_THERMAL_BEHAVIOR,
    VisualizationControlBar,
)
from .theme import PALETTE

SLICE_AXES = ("XY", "XZ", "YZ")
OBSTACLE_COLOR = "#8B95A5"
OBSTACLE_EDGE_COLOR = "#2B323D"
FIELD_EDGE_COLOR = "#1B222C"
FIELD_CMAP_COLORS = (
    "#2563EB",
    "#22D3EE",
    "#FDE047",
    "#F97316",
    "#DC2626",
)
FIELD_CMAP_NAME = "blue-cyan-yellow-red"
FIELD_CMAP = LinearSegmentedColormap.from_list(
    FIELD_CMAP_NAME, list(FIELD_CMAP_COLORS), N=256
)
SCALAR_BAR_TITLE = "Temperatura (°C)"
EDGE_CELL_LIMIT = 150_000  # Los bordes por celda son costosos en mallas masivas.
EMPTY_STATE_TEXT = (
    "Pulse «Preparar simulación» para visualizar el dominio tridimensional"
)
DISPLAY_UNIT_SCALE = 1000.0  # m -> mm solo para representación visual
DISPLAY_UNIT_LABEL = "mm"
DISPLAY_UNIT_TITLES = ("x (mm)", "y (mm)", "z (mm)")

DISPLAY_MODES = ("solid", "transparent", "thermal")
THERMAL_BEHAVIORS = ("absolute", "adaptive")
THERMAL_OPACITY_FLOOR = 0.008
THERMAL_OPACITY_GAMMA = 1.30
THERMAL_NOISE_RATIO = 1e-4  # 0.01 % del intervalo térmico inicial
THERMAL_MIN_CONTRAST = 1e-6
THERMAL_LUT_SAMPLES = 64
THERMAL_ADAPTIVE_SMOOTHING = 0.25
VOLUME_CELL_GAP = 0.012
# Malla discreta de caras de celda para observar el interior. Por encima del
# límite se conserva la superficie exterior para no agotar memoria/GPU.
VOLUME_CELL_LIMIT = 150_000


def _as_temperature(array: Any, *, copy: bool = True) -> np.ndarray:
    """Arreglo float64 tridimensional; copia por defecto sin mutar la entrada."""
    try:
        if copy:
            result = np.array(array, dtype=np.float64, copy=True)
        else:
            result = np.asarray(array)
            if result.dtype != np.float64:
                result = result.astype(np.float64, copy=True)
    except (TypeError, ValueError) as exc:
        raise ValueError("temperature debe ser un arreglo numérico tridimensional.") from exc
    if result.ndim != 3 or result.size == 0:
        raise ValueError("temperature debe ser un arreglo tridimensional no vacío.")
    return result


def _as_mask(
    array: Any, shape: tuple[int, int, int], *, copy: bool = True
) -> np.ndarray:
    """Máscara booleana validada contra ``shape``; copia por defecto."""
    if copy:
        mask = np.array(array, dtype=bool, copy=True)
    else:
        mask = np.asarray(array)
        if mask.dtype != np.bool_:
            mask = mask.astype(bool, copy=True)
    if mask.ndim != 3 or mask.shape != shape:
        raise ValueError(
            "mask debe ser una máscara booleana tridimensional con la misma "
            f"forma que temperature ({shape})."
        )
    return mask


class ThermalVisualizationWidget(QWidget):
    """Visor PyVista integrado con la interfaz incremental preparada para V0.7.

    Interfaz pública
    ----------------
    ``initialize_field(temperature, mask, dx)``, ``update_temperature(temperature)``,
    ``set_opacity(value)``, ``set_obstacles_visible(visible)``,
    ``set_slice(axis, index)``, ``show_full_domain()``, ``reset_camera()`` y
    ``clear()``.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._opacity = 1.0
        self._display_mode = DEFAULT_DISPLAY_MODE
        self._thermal_behavior = DEFAULT_THERMAL_BEHAVIOR
        self._thermal_sensitivity = 1.0
        self._obstacle_opacity = DEFAULT_OBSTACLE_OPACITY
        self._ambient_temperature: float | None = None
        self._adaptive_offset: float | None = None
        self._adaptive_contrast: float | None = None
        self._grid_visible = True
        self._bounds_actor: Any = None
        self._axis_label_format: str = "%.1f"
        self._obstacles_visible = True
        self._geometry_revision = 0
        self._temperature_update_count = 0
        self.scene_initialization_time_ms: float | None = None
        self.last_update_time_ms: float | None = None
        self._clear_state()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.plotter = QtInteractor(self)
        self.plotter.set_background(PALETTE["viewer"])
        try:
            self.plotter.add_axes(
                interactive=False, color=PALETTE["text_muted"]
            )
        except TypeError:
            self.plotter.add_axes(interactive=False)
        self._show_empty_state_message()
        layout.addWidget(self.plotter)

    # ------------------------------------------------------------- estado
    def _clear_state(self) -> None:
        self._initialized = False
        self._shape: tuple[int, int, int] | None = None
        self._dx: float | None = None
        self._mask: np.ndarray | None = None
        self._temperature: np.ndarray | None = None
        self._free_temperature_values: np.ndarray | None = None
        self._temperature_range: tuple[float, float] | None = None
        self._ambient_temperature = None
        self._adaptive_offset = None
        self._adaptive_contrast = None
        self._bounds_actor = None
        self._mode = "full"
        self._slice_axis: str | None = None
        self._slice_index: int | None = None
        self._base_grid: Any = None
        self._free_ids: np.ndarray | None = None
        self._obstacle_ids: np.ndarray | None = None
        self._free_c_ids: np.ndarray | None = None
        self._slice_free_ids: np.ndarray | None = None
        self._slice_obstacle_ids: np.ndarray | None = None
        self._slice_free_c_ids: np.ndarray | None = None
        self._edges_enabled = True
        self._field_mesh: Any = None
        self._volume_mesh: Any = None
        self._active_field_mesh: Any = None
        self._obstacle_mesh: Any = None
        self._slice_field_mesh: Any = None
        self._slice_obstacle_mesh: Any = None
        self._field_actor: Any = None
        self._obstacle_actor: Any = None
        self._slice_field_actor: Any = None
        self._slice_obstacle_actor: Any = None

    @property
    def is_initialized(self) -> bool:
        return bool(self._initialized)

    @property
    def shape(self) -> tuple[int, int, int] | None:
        return self._shape

    @property
    def dx(self) -> float | None:
        return self._dx

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def slice_axis(self) -> str | None:
        return self._slice_axis

    @property
    def slice_index(self) -> int | None:
        return self._slice_index

    @property
    def opacity(self) -> float:
        return float(self._opacity)

    @property
    def display_mode(self) -> str:
        """Modo de representación: ``solid``, ``transparent`` o ``thermal``."""
        return self._display_mode

    @property
    def obstacle_opacity(self) -> float:
        return float(self._obstacle_opacity)

    @property
    def obstacles_visible(self) -> bool:
        return bool(self._obstacles_visible)

    @property
    def display_unit_scale(self) -> float:
        """Factor visual de unidades internas a milímetros (solo representación)."""
        return float(DISPLAY_UNIT_SCALE)

    @property
    def display_unit_label(self) -> str:
        return DISPLAY_UNIT_LABEL

    @property
    def display_bounds(self) -> tuple[float, float, float, float, float, float] | None:
        if self._shape is None or self._dx is None:
            return None
        return self._full_display_bounds()

    @property
    def grid_visible(self) -> bool:
        return bool(self._grid_visible)

    @property
    def bounds_axes_actor(self) -> Any:
        return self._bounds_actor

    @property
    def axis_label_format(self) -> str:
        return self._axis_label_format

    @property
    def adaptive_reference_contrast(self) -> float | None:
        """Contraste suavizado usado por la transparencia adaptativa."""
        return self._adaptive_contrast

    @property
    def thermal_behavior(self) -> str:
        return self._thermal_behavior

    @property
    def thermal_sensitivity(self) -> float:
        return float(self._thermal_sensitivity)

    @property
    def ambient_temperature(self) -> float | None:
        return self._ambient_temperature

    @property
    def thermal_noise_floor(self) -> float:
        """Diferencia mínima de contraste para el modo adaptativo."""
        if self._temperature_range is None:
            return THERMAL_MIN_CONTRAST
        span = max(
            0.0, float(self._temperature_range[1]) - float(self._temperature_range[0])
        )
        return max(THERMAL_MIN_CONTRAST, span * THERMAL_NOISE_RATIO)

    @property
    def edges_enabled(self) -> bool:
        return bool(self._edges_enabled)

    def _f_ids_to_c_ids(self, f_ids: np.ndarray) -> np.ndarray:
        """Convierte indices aplanados orden F (VTK) a orden C (NumPy)."""
        assert self._shape is not None
        nx, ny, nz = self._shape
        ids = np.asarray(f_ids, dtype=np.int64)
        if ids.size == 0:
            return np.empty(0, dtype=np.int64)
        i = ids % nx
        j = (ids // nx) % ny
        k = ids // (nx * ny)
        return (i * ny * nz + j * nz + k).astype(np.int64, copy=False)

    @property
    def temperature_range(self) -> tuple[float, float] | None:
        """Escala térmica fija ``(T_min, T_max)`` tomada del estado inicial."""
        return self._temperature_range

    @property
    def initial_temperature_range(self) -> tuple[float, float] | None:
        """Alias de :attr:`temperature_range`."""
        return self._temperature_range

    @property
    def geometry_revision(self) -> int:
        return int(self._geometry_revision)

    @property
    def temperature_update_count(self) -> int:
        return int(self._temperature_update_count)

    @property
    def field_mesh(self) -> Any:
        return self._field_mesh

    @property
    def volume_mesh(self) -> Any:
        """Malla discreta de caras de celda para transparencia/volumen."""
        return self._volume_mesh

    @property
    def obstacle_mesh(self) -> Any:
        return self._obstacle_mesh

    @property
    def slice_field_mesh(self) -> Any:
        return self._slice_field_mesh

    @property
    def slice_obstacle_mesh(self) -> Any:
        return self._slice_obstacle_mesh

    @property
    def field_actor(self) -> Any:
        return self._field_actor

    @property
    def obstacle_actor(self) -> Any:
        return self._obstacle_actor

    @property
    def slice_field_actor(self) -> Any:
        return self._slice_field_actor

    @property
    def slice_obstacle_actor(self) -> Any:
        return self._slice_obstacle_actor

    @property
    def scalar_bar_actor(self) -> Any:
        """Actor de la barra de colores térmica (``None`` si no hay escena)."""
        if not self._initialized:
            return None
        try:
            return self.plotter.scalar_bars[SCALAR_BAR_TITLE]
        except Exception:  # noqa: BLE001 - seguridad entre versiones de PyVista
            return None

    @property
    def current_temperature(self) -> np.ndarray | None:
        return None if self._temperature is None else self._temperature.copy()

    @property
    def current_mask(self) -> np.ndarray | None:
        return None if self._mask is None else self._mask.copy()

    def _render_clim(self) -> tuple[float, float]:
        assert self._temperature_range is not None
        low, high = self._temperature_range
        if math.isclose(low, high, rel_tol=0.0, abs_tol=1e-12):
            return (low - 0.5, high + 0.5)
        return (low, high)

    def _full_bounds(self) -> tuple[float, float, float, float, float, float]:
        assert self._shape is not None and self._dx is not None
        nx, ny, nz = self._shape
        length = self._dx
        return (0.0, nx * length, 0.0, ny * length, 0.0, nz * length)

    def _slice_bounds(self) -> tuple[float, float, float, float, float, float]:
        assert self._shape is not None and self._dx is not None
        assert self._slice_axis is not None and self._slice_index is not None
        nx, ny, nz = self._shape
        dx = self._dx
        x0, x1 = 0.0, nx * dx
        y0, y1 = 0.0, ny * dx
        z0, z1 = 0.0, nz * dx
        if self._slice_axis == "XY":
            z0 = self._slice_index * dx
            z1 = z0 + dx
        elif self._slice_axis == "XZ":
            y0 = self._slice_index * dx
            y1 = y0 + dx
        else:  # YZ
            x0 = self._slice_index * dx
            x1 = x0 + dx
        return (x0, x1, y0, y1, z0, z1)

    @staticmethod
    def _scaled_bounds(
        bounds: tuple[float, float, float, float, float, float]
    ) -> tuple[float, float, float, float, float, float]:
        scale = DISPLAY_UNIT_SCALE
        return tuple(float(value) * scale for value in bounds)  # type: ignore[return-value]

    def _full_display_bounds(self) -> tuple[float, float, float, float, float, float]:
        return self._scaled_bounds(self._full_bounds())

    def _slice_display_bounds(self) -> tuple[float, float, float, float, float, float]:
        return self._scaled_bounds(self._slice_bounds())

    def _show_empty_state_message(self) -> None:
        try:
            self.plotter.add_text(
                EMPTY_STATE_TEXT,
                position="center",
                font_size=11,
                color=PALETTE["text_muted"],
                name="empty_state_message",
                render=False,
            )
        except Exception:  # noqa: BLE001 - decoracion defensiva
            pass

    # ------------------------------------------------------ opacidad térmica
    def _opacity_scale(self) -> float:
        """Factor de sensibilidad: 100 % = referencia, >100 % más contraste."""
        sensitivity = max(0.05, float(self._thermal_sensitivity))
        return 0.5 + 0.5 * sensitivity

    def _raw_adaptive_range(self) -> tuple[float, float] | None:
        values = self._free_temperature_values
        if values is None or values.size == 0:
            return None
        return (float(np.min(values)), float(np.max(values)))

    def _update_adaptive_tracking(
        self, *, reset: bool = False
    ) -> tuple[float, float] | None:
        """Actualiza el contraste adaptativo con suavizado temporal.

        El suavizado evita saltos bruscos de opacidad entre actualizaciones
        consecutivas. Los cambios grandes (por ejemplo al reiniciar la sesión)
        reinician la referencia para no dejar un transitorio prolongado.
        """
        raw = self._raw_adaptive_range()
        if raw is None:
            self._adaptive_offset = None
            self._adaptive_contrast = None
            return None
        raw_min, raw_max = raw
        raw_contrast = max(0.0, raw_max - raw_min)
        noise_floor = self.thermal_noise_floor
        previous_contrast = self._adaptive_contrast
        previous_offset = self._adaptive_offset
        snap = (
            reset
            or previous_contrast is None
            or previous_offset is None
        )
        if not snap:
            assert previous_contrast is not None and previous_offset is not None
            previous_span = max(previous_contrast, noise_floor)
            big_change = (
                raw_contrast > previous_span * 1.75
                or raw_contrast < previous_span * 0.25
                or abs(raw_min - previous_offset)
                > max(noise_floor * 10.0, previous_span * 0.5)
            )
            snap = big_change
        if snap:
            self._adaptive_offset = raw_min
            self._adaptive_contrast = raw_contrast
        else:
            assert previous_contrast is not None and previous_offset is not None
            alpha = THERMAL_ADAPTIVE_SMOOTHING
            self._adaptive_offset = previous_offset + alpha * (
                raw_min - previous_offset
            )
            self._adaptive_contrast = previous_contrast + alpha * (
                raw_contrast - previous_contrast
            )
        return raw

    def _thermal_reference_contrast(self) -> tuple[float, float, float, bool]:
        """Devuelve ``(referencia, desplazamiento, contraste, uniforme)``."""
        if self._temperature_range is None or self._ambient_temperature is None:
            return (1.0, 0.0, 0.0, True)
        span0 = max(
            0.0,
            float(self._temperature_range[1]) - float(self._temperature_range[0]),
        )
        ambient = float(self._ambient_temperature)
        if span0 <= THERMAL_MIN_CONTRAST:
            return (1.0, ambient, 0.0, True)
        if self._thermal_behavior == "adaptive":
            raw = self._raw_adaptive_range()
            if raw is None:
                return (span0, ambient, 0.0, True)
            raw_min, raw_max = raw
            raw_contrast = max(0.0, raw_max - raw_min)
            noise_floor = self.thermal_noise_floor
            if raw_contrast <= noise_floor:
                # Campo uniforme o solo ruido numérico: sin regiones "calientes"
                # artificiales, opacidad uniforme y baja.
                return (1.0, raw_min, raw_contrast, True)
            if self._adaptive_offset is None or self._adaptive_contrast is None:
                self._update_adaptive_tracking()
            assert self._adaptive_offset is not None
            assert self._adaptive_contrast is not None
            contrast = max(0.0, float(self._adaptive_contrast))
            offset = float(self._adaptive_offset)
            if contrast <= noise_floor:
                return (1.0, offset, contrast, True)
            return (contrast, offset, contrast, False)
        return (span0, ambient, span0, False)

    def thermal_opacity_for_temperature(
        self, temperature: Any
    ) -> np.ndarray:
        """Opacidad térmica (0..1) para uno o varios valores de temperatura.

        En modo absoluto usa el intervalo térmico inicial de la simulación; en
        modo adaptativo usa el contraste térmico actual del campo. En ambos
        casos temperaturas próximas a la referencia son más transparentes y
        las temperaturas elevadas más opacas. Si el campo adaptativo es
        uniforme (contraste por debajo del umbral de ruido), devuelve una
        opacidad uniforme baja para no inventar regiones calientes.
        """
        temps = np.asarray(temperature, dtype=np.float64)
        if self._temperature_range is None or self._ambient_temperature is None:
            return np.ones_like(temps, dtype=np.float64)
        reference, offset, _contrast, uniform = self._thermal_reference_contrast()
        if uniform:
            return np.full(temps.shape, THERMAL_OPACITY_FLOOR, dtype=np.float64)
        scale = self._opacity_scale()
        denominator = max(reference / scale, THERMAL_MIN_CONTRAST)
        ratio = np.clip((temps - offset) / denominator, 0.0, 1.0)
        return THERMAL_OPACITY_FLOOR + (
            1.0 - THERMAL_OPACITY_FLOOR
        ) * np.power(ratio, THERMAL_OPACITY_GAMMA)

    def _thermal_lookup_curve(self) -> np.ndarray:
        low, high = self._render_clim()
        samples = np.linspace(low, high, THERMAL_LUT_SAMPLES)
        return self.thermal_opacity_for_temperature(samples)

    def _build_volume_cell_mesh(
        self,
        free_c_ids: np.ndarray,
        free_values: np.ndarray,
        spacing: float,
        shape: tuple[int, int, int],
    ) -> Any:
        """Construye una malla de cubos discretos (una por celda libre).

        Se usa en los modos transparente y térmico para poder observar celdas
        internas, a diferencia de la superficie exterior. Cada cara conserva
        la temperatura de su celda y las celdas bloqueadas quedan excluidas.
        """
        coords = np.column_stack(
            np.unravel_index(free_c_ids, shape)
        ).astype(np.float64)
        low, high = VOLUME_CELL_GAP, 1.0 - VOLUME_CELL_GAP
        corners = np.array(
            [
                [low, low, low],
                [high, low, low],
                [high, high, low],
                [low, high, low],
                [low, low, high],
                [high, low, high],
                [high, high, high],
                [low, high, high],
            ],
            dtype=np.float64,
        )
        count = int(free_c_ids.size)
        points = (
            (coords[:, None, :] + corners[None, :, :]) * spacing
        ).reshape(-1, 3)
        local_quads = np.array(
            [
                [0, 3, 2, 1],
                [4, 5, 6, 7],
                [0, 1, 5, 4],
                [1, 2, 6, 5],
                [2, 3, 7, 6],
                [3, 0, 4, 7],
            ],
            dtype=np.int64,
        )
        vertex_ids = (
            (np.arange(count, dtype=np.int64) * 8)[:, None, None]
            + local_quads[None, :, :]
        )
        faces = np.empty((count * 6, 5), dtype=np.int64)
        faces[:, 0] = 4
        faces[:, 1:] = vertex_ids.reshape(-1, 4)
        mesh = pv.PolyData(points, faces.ravel())
        mesh.cell_data["temperature"] = np.repeat(
            np.asarray(free_values, dtype=np.float64), 6
        )
        return mesh

    def _target_field_mesh(self) -> Any:
        if (
            self._display_mode in ("transparent", "thermal")
            and self._volume_mesh is not None
        ):
            return self._volume_mesh
        return self._field_mesh

    def _sync_field_actor_mesh(self) -> None:
        if self._field_actor is None:
            return
        target = self._target_field_mesh()
        if target is None:
            return
        if self._active_field_mesh is target:
            return
        try:
            self._field_actor.mapper.SetInputData(target)
        except Exception:  # noqa: BLE001 - se conserva el enlace previo
            self._bind_actor_mesh(self._field_actor, target)
        self._active_field_mesh = target
        self._refresh_actor_scalars(target, self._field_actor)

    def _transparent_face_opacity(self) -> float:
        """Opacidad por cara para que la opacidad global sea perceptible."""
        opacity = max(0.0, min(1.0, float(self._opacity)))
        if opacity <= 0.0:
            return 0.0
        if opacity >= 1.0:
            return 1.0
        if self._shape is None:
            layers = 32
        else:
            layers = max(8, 2 * int(round(max(self._shape))))
        per_face = 1.0 - (1.0 - opacity) ** (1.0 / layers)
        # El actor conserva la propiedad de opacidad clásica (compatibilidad);
        # la LUT compensa la superposición de caras para el volumen discreto.
        return min(1.0, per_face / opacity)

    def _apply_field_actor_state(self, actor: Any) -> None:
        """Aplica modo de visualización y opacidad a un actor del campo."""
        if actor is None:
            return
        if actor is self._field_actor:
            self._sync_field_actor_mesh()
        prop = actor.GetProperty()
        try:
            lookup_table = actor.mapper.lookup_table
        except Exception:  # noqa: BLE001 - mapper sin lookup table
            lookup_table = None
        is_volume = (
            actor is self._field_actor
            and self._volume_mesh is not None
            and self._active_field_mesh is self._volume_mesh
        )
        try:
            if actor is self._field_actor:
                prop.show_edges = False if is_volume else self._edges_enabled
        except Exception:  # noqa: BLE001 - propiedades de actor variables
            pass
        if self._display_mode == "thermal":
            prop.SetOpacity(1.0)
            if lookup_table is not None:
                curve = self._thermal_lookup_curve()
                lookup_table.apply_opacity(
                    curve, interpolate=False, kind="linear"
                )
            edge_opacity = 0.22
        elif self._display_mode == "transparent":
            if lookup_table is not None:
                if is_volume:
                    lookup_table.apply_opacity(self._transparent_face_opacity())
                else:
                    lookup_table.apply_opacity(1.0)
            prop.SetOpacity(self._opacity)
            edge_opacity = 0.35
        else:  # solid
            if lookup_table is not None:
                lookup_table.apply_opacity(1.0)
            prop.SetOpacity(1.0)
            edge_opacity = 1.0
        try:
            prop.SetEdgeOpacity(edge_opacity)
        except Exception:  # noqa: BLE001 - versiones sin EdgeOpacity
            try:
                prop.edge_opacity = edge_opacity
            except Exception:  # noqa: BLE001
                pass
        try:
            actor.mapper.Modified()
        except Exception:  # noqa: BLE001
            pass
        actor.Modified()

    def _apply_all_field_actor_states(self) -> None:
        for actor in (self._field_actor, self._slice_field_actor):
            self._apply_field_actor_state(actor)

    def _apply_obstacle_actor_states(self) -> None:
        for actor in (self._obstacle_actor, self._slice_obstacle_actor):
            if actor is not None:
                actor.GetProperty().SetOpacity(self._obstacle_opacity)
                actor.Modified()

    @staticmethod
    def _apply_display_scale(actor: Any) -> None:
        """Escala solo la representación visual (m -> mm, sin tocar datos)."""
        if actor is None:
            return
        try:
            actor.SetScale(
                DISPLAY_UNIT_SCALE, DISPLAY_UNIT_SCALE, DISPLAY_UNIT_SCALE
            )
        except Exception:  # noqa: BLE001 - API de actor variable
            try:
                actor.scale = (
                    DISPLAY_UNIT_SCALE,
                    DISPLAY_UNIT_SCALE,
                    DISPLAY_UNIT_SCALE,
                )
            except Exception:  # noqa: BLE001
                pass

    # -------------------------------------------------------- inicializacion
    def initialize_field(
        self,
        temperature: np.ndarray,
        mask: np.ndarray,
        dx: float,
        *,
        copy: bool = True,
        ambient_temperature: float | None = None,
    ) -> None:
        """Construye la escena inicial a partir del campo y la máscara.

        La escala térmica queda fijada por los valores iniciales de las celdas
        libres. Las celdas bloqueadas se excluyen del campo y se representan
        como una malla independiente. Con ``copy=True`` (por defecto) las
        entradas no se modifican ni se comparten por referencia.
        """
        start = time.perf_counter()
        temperature_array = _as_temperature(temperature, copy=copy)
        mask_array = _as_mask(mask, temperature_array.shape, copy=copy)
        if isinstance(dx, bool):
            raise ValueError("dx debe ser un número finito positivo.")
        try:
            spacing = float(dx)
        except (TypeError, ValueError) as exc:
            raise ValueError("dx debe ser un número finito positivo.") from exc
        if not math.isfinite(spacing) or spacing <= 0.0:
            raise ValueError("dx debe ser un número finito positivo.")

        flat_mask = mask_array.ravel(order="F")
        free_ids = np.flatnonzero(~flat_mask)
        obstacle_ids = np.flatnonzero(flat_mask)
        if free_ids.size == 0:
            raise ValueError(
                "La máscara no contiene celdas libres para visualizar el campo."
            )

        ambient_value: float | None = None
        if ambient_temperature is not None:
            if isinstance(ambient_temperature, bool):
                raise ValueError(
                    "ambient_temperature debe ser un número finito o None."
                )
            try:
                ambient_value = float(ambient_temperature)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    "ambient_temperature debe ser un número finito o None."
                ) from exc
            if not math.isfinite(ambient_value):
                raise ValueError(
                    "ambient_temperature debe ser un número finito o None."
                )

        self.clear()
        try:
            self.plotter.remove_actor("empty_state_message", render=False)
        except Exception:  # noqa: BLE001 - mensaje ya ausente
            pass
        self._shape = temperature_array.shape
        self._dx = spacing
        self._mask = mask_array
        self._temperature = temperature_array
        self._free_ids = free_ids
        self._obstacle_ids = obstacle_ids
        self._free_c_ids = self._f_ids_to_c_ids(free_ids)
        free_values = temperature_array.reshape(-1)[self._free_c_ids]
        if not np.all(np.isfinite(free_values)):
            raise ValueError(
                "El campo térmico contiene valores no finitos en celdas libres."
            )
        self._free_temperature_values = np.asarray(
            free_values, dtype=np.float64
        )
        self._temperature_range = (
            float(np.min(free_values)),
            float(np.max(free_values)),
        )
        if ambient_value is None:
            ambient_value = self._temperature_range[0]
        self._ambient_temperature = float(ambient_value)
        self._update_adaptive_tracking(reset=True)

        nx, ny, nz = self._shape
        self._base_grid = pv.ImageData(
            dimensions=(nx + 1, ny + 1, nz + 1),
            spacing=(spacing, spacing, spacing),
            origin=(0.0, 0.0, 0.0),
        )

        self._field_mesh = self._base_grid.extract_cells(self._free_ids)
        self._field_mesh.cell_data["temperature"] = free_values
        self._volume_mesh = None
        self._active_field_mesh = None
        if int(self._free_ids.size) <= VOLUME_CELL_LIMIT:
            self._volume_mesh = self._build_volume_cell_mesh(
                self._free_c_ids,
                self._free_temperature_values,
                spacing,
                self._shape,
            )
        if self._obstacle_ids.size:
            self._obstacle_mesh = self._base_grid.extract_cells(
                self._obstacle_ids
            )

        self._edges_enabled = int(self._free_ids.size) <= EDGE_CELL_LIMIT
        obstacle_edges = int(self._obstacle_ids.size) <= EDGE_CELL_LIMIT
        clim = self._render_clim()
        scalar_bar_args = {
            "title": SCALAR_BAR_TITLE,
            "fmt": "%.1f",
            "n_labels": 5,
            "vertical": True,
            "position_x": 0.86,
            "position_y": 0.12,
            "width": 0.08,
            "height": 0.74,
            "color": PALETTE["text"],
            "title_font_size": 11,
            "label_font_size": 10,
        }
        try:
            self._field_actor = self.plotter.add_mesh(
                self._field_mesh,
                scalars="temperature",
                clim=clim,
                cmap=FIELD_CMAP,
                show_edges=self._edges_enabled,
                edge_color=FIELD_EDGE_COLOR,
                line_width=0.5,
                opacity=1.0,
                name="temperature_field",
                show_scalar_bar=True,
                scalar_bar_args=scalar_bar_args,
                reset_camera=False,
            )
        except TypeError:
            scalar_bar_args.pop("title_font_size", None)
            scalar_bar_args.pop("label_font_size", None)
            scalar_bar_args.pop("color", None)
            self._field_actor = self.plotter.add_mesh(
                self._field_mesh,
                scalars="temperature",
                clim=clim,
                cmap=FIELD_CMAP,
                show_edges=self._edges_enabled,
                edge_color=FIELD_EDGE_COLOR,
                line_width=0.5,
                opacity=1.0,
                name="temperature_field",
                show_scalar_bar=True,
                scalar_bar_args=scalar_bar_args,
                reset_camera=False,
            )
        self._bind_actor_mesh(self._field_actor, self._field_mesh)
        self._active_field_mesh = self._field_mesh
        self._apply_display_scale(self._field_actor)
        self._apply_field_actor_state(self._field_actor)
        if self._obstacle_mesh is not None:
            self._obstacle_actor = self.plotter.add_mesh(
                self._obstacle_mesh,
                color=OBSTACLE_COLOR,
                show_edges=obstacle_edges,
                edge_color=OBSTACLE_EDGE_COLOR,
                line_width=0.5,
                opacity=self._obstacle_opacity,
                name="obstacle_cells",
                show_scalar_bar=False,
                reset_camera=False,
            )
            self._apply_display_scale(self._obstacle_actor)
        self._initialized = True
        self._geometry_revision += 1
        self._add_bounds_axes()
        self._apply_visibility(render=False)
        self._apply_obstacle_actor_states()
        self.reset_camera()
        self.plotter.render()
        self.scene_initialization_time_ms = 1000.0 * (
            time.perf_counter() - start
        )

    @staticmethod
    def _axis_tick_format(
        bounds: tuple[float, float, float, float, float, float]
    ) -> str:
        spans = (
            abs(bounds[1] - bounds[0]),
            abs(bounds[3] - bounds[2]),
            abs(bounds[5] - bounds[4]),
        )
        positive = [span for span in spans if span > 0.0]
        if not positive:
            return "%.1f"
        step = min(positive) / 4.0
        decimals = max(0, min(4, -int(math.floor(math.log10(step)))))
        return f"%.{decimals}f"

    def _configure_bounds_actor(self, actor: Any) -> None:
        if actor is None:
            return
        for name in ("X", "Y", "Z"):
            try:
                lines = getattr(actor, f"Get{name}AxesLinesProperty")()
                lines.SetOpacity(0.68)
                lines.SetLineWidth(1.0)
            except Exception:  # noqa: BLE001
                pass
            try:
                grid_lines = getattr(actor, f"Get{name}AxesGridlinesProperty")()
                grid_lines.SetOpacity(0.22)
                grid_lines.SetLineWidth(1.0)
            except Exception:  # noqa: BLE001
                pass
        try:
            actor.SetDrawXInnerGridlines(False)
            actor.SetDrawYInnerGridlines(False)
            actor.SetDrawZInnerGridlines(False)
        except Exception:  # noqa: BLE001
            pass

    def _apply_grid_visibility(self, *, render: bool = True) -> None:
        actor = self._bounds_actor
        if actor is not None:
            for name in ("X", "Y", "Z"):
                try:
                    getattr(
                        actor,
                        f"Draw{name}Gridlines{'On' if self._grid_visible else 'Off'}",
                    )()
                except Exception:  # noqa: BLE001
                    try:
                        getattr(
                            actor,
                            f"SetDraw{name}Gridlines",
                        )(1 if self._grid_visible else 0)
                    except Exception:  # noqa: BLE001
                        pass
            try:
                actor.Modified()
            except Exception:  # noqa: BLE001
                pass
        if render:
            self.plotter.render()

    def set_grid_visible(self, visible: bool) -> None:
        """Muestra u oculta la cuadrícula manteniendo el indicador XYZ."""
        self._grid_visible = bool(visible)
        self._apply_grid_visibility(render=True)

    def _add_bounds_axes(self) -> None:
        bounds = self._full_display_bounds()
        self._axis_label_format = self._axis_tick_format(bounds)
        try:
            actor = self.plotter.show_bounds(
                bounds=bounds,
                grid="back",
                location="outer",
                ticks="outside",
                xtitle=DISPLAY_UNIT_TITLES[0],
                ytitle=DISPLAY_UNIT_TITLES[1],
                ztitle=DISPLAY_UNIT_TITLES[2],
                color="#7E8B9C",
                font_size=8,
                bold=False,
                fmt=self._axis_label_format,
                minor_ticks=False,
                render=False,
            )
        except TypeError:
            actor = self.plotter.show_bounds(
                bounds=bounds,
                grid="back",
                location="outer",
                ticks="outside",
                xtitle=DISPLAY_UNIT_TITLES[0],
                ytitle=DISPLAY_UNIT_TITLES[1],
                ztitle=DISPLAY_UNIT_TITLES[2],
                color="#7E8B9C",
                font_size=8,
                minor_ticks=False,
                render=False,
            )
        self._bounds_actor = actor
        self._configure_bounds_actor(actor)
        self._apply_grid_visibility(render=False)

    # -------------------------------------------------------------- update
    def update_temperature(
        self,
        temperature: np.ndarray,
        *,
        copy: bool = True,
        reset_thermal_smoothing: bool = False,
    ) -> None:
        """Actualiza el campo térmico reutilizando geometría y actores.

        No reconstruye mallas, no crea actores, no cambia la escala térmica y
        no restablece la cámara. Solo se leen las celdas libres. Con
        ``copy=True`` (por defecto) no comparte memoria con la entrada.
        ``reset_thermal_smoothing`` reinicia la referencia adaptativa (por
        ejemplo tras reiniciar la simulación); en ejecución normal se suaviza.
        """
        if not self._initialized or self._mask is None or self._shape is None:
            raise RuntimeError(
                "El visor no está inicializado; llame primero a initialize_field."
            )
        start = time.perf_counter()
        array = _as_temperature(temperature, copy=copy)
        if array.shape != self._shape:
            raise ValueError(
                "La nueva temperatura debe tener la misma forma que la escena "
                f"inicializada ({self._shape})."
            )
        assert self._free_c_ids is not None
        flattened = array.reshape(-1)
        free_values = flattened[self._free_c_ids]
        if not np.all(np.isfinite(free_values)):
            raise ValueError(
                "El campo térmico contiene valores no finitos en celdas libres."
            )
        self._temperature = array
        self._free_temperature_values = np.asarray(
            free_values, dtype=np.float64
        )
        self._update_adaptive_tracking(reset=reset_thermal_smoothing)
        self._field_mesh.cell_data["temperature"] = free_values
        if self._volume_mesh is not None:
            self._volume_mesh.cell_data["temperature"] = np.repeat(
                self._free_temperature_values, 6
            )
        target = self._target_field_mesh() or self._field_mesh
        if self._field_actor is not None:
            self._sync_field_actor_mesh()
            self._refresh_actor_scalars(target, self._field_actor)
        if (
            self._slice_field_mesh is not None
            and self._slice_field_actor is not None
            and self._slice_free_c_ids is not None
        ):
            self._slice_field_mesh.cell_data["temperature"] = flattened[
                self._slice_free_c_ids
            ]
            self._refresh_actor_scalars(
                self._slice_field_mesh, self._slice_field_actor
            )
        # La opacidad térmica depende de los escalares actuales; en modo
        # adaptativo la función de transferencia se recalcula con el contraste
        # actual suavizado sin modificar la escala de colores absoluta.
        if self._display_mode == "thermal":
            self._apply_all_field_actor_states()
        self._temperature_update_count += 1
        self.plotter.render()
        self.last_update_time_ms = 1000.0 * (time.perf_counter() - start)

    def _bind_actor_mesh(self, actor: Any, mesh: Any) -> None:
        """Hace que el mapper del actor use directamente la malla actualizable.

        ``Plotter.add_mesh`` puede crear una copia superficial del dataset; al
        reasignar la entrada del mapper a la malla retenida, las actualizaciones
        de ``cell_data`` se reflejan sin reconstruir geometría ni actores.
        """
        if actor is None or mesh is None:
            return
        try:
            actor.mapper.SetInputData(mesh)
        except Exception:  # noqa: BLE001 - se conserva la entrada creada por PyVista
            pass

    def _refresh_actor_scalars(self, mesh: Any, actor: Any) -> None:
        if actor is None:
            return
        cell_data = mesh.GetCellData()
        if cell_data.GetArray("temperature") is not None:
            cell_data.SetActiveScalars("temperature")
        mesh.Modified()
        mapper = actor.mapper
        mapper.SetScalarRange(*self._render_clim())
        mapper.Modified()
        actor.Modified()

    # ----------------------------------------------------------- apariencia
    @staticmethod
    def _validate_opacity(value: float, label: str = "La opacidad") -> float:
        if isinstance(value, bool):
            raise ValueError(f"{label} debe ser un número entre 0 y 1.")
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{label} debe ser un número entre 0 y 1.") from exc
        if not math.isfinite(number) or not 0.0 <= number <= 1.0:
            raise ValueError(f"{label} debe estar en el intervalo [0, 1].")
        return number

    def set_opacity(self, value: float) -> None:
        """Ajusta la opacidad uniforme del campo (modo transparente)."""
        number = self._validate_opacity(value)
        self._opacity = number
        self._display_mode = "transparent"
        self._apply_all_field_actor_states()
        self.plotter.render()

    def set_display_mode(self, mode: str) -> None:
        """Selecciona ``solid``, ``transparent`` o ``thermal`` sin mover cámara."""
        normalized = str(mode).strip().lower()
        if normalized not in DISPLAY_MODES:
            raise ValueError(
                "Modo de visualización no válido; use 'solid', 'transparent' "
                "o 'thermal'."
            )
        self._display_mode = normalized
        self._apply_all_field_actor_states()
        self.plotter.render()

    def set_thermal_behavior(self, behavior: str) -> None:
        """Selecciona el comportamiento absoluto o adaptativo de la opacidad."""
        normalized = str(behavior).strip().lower()
        if normalized not in THERMAL_BEHAVIORS:
            raise ValueError(
                "Comportamiento térmico no válido; use 'absolute' o 'adaptive'."
            )
        self._thermal_behavior = normalized
        if normalized == "adaptive":
            self._update_adaptive_tracking(reset=True)
        if self._display_mode == "thermal":
            self._apply_all_field_actor_states()
            self.plotter.render()

    def set_thermal_sensitivity(self, value: float) -> None:
        """Ajusta la sensibilidad de la transparencia térmica (factor > 0)."""
        if isinstance(value, bool):
            raise ValueError("La sensibilidad debe ser un número finito positivo.")
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "La sensibilidad debe ser un número finito positivo."
            ) from exc
        if not math.isfinite(number) or number <= 0.0:
            raise ValueError("La sensibilidad debe ser un número finito positivo.")
        self._thermal_sensitivity = number
        if self._display_mode == "thermal":
            self._apply_all_field_actor_states()
            self.plotter.render()

    def set_obstacle_opacity(self, value: float) -> None:
        """Ajusta la opacidad de los obstáculos independientemente del campo."""
        number = self._validate_opacity(value, "La opacidad de obstáculos")
        self._obstacle_opacity = number
        self._apply_obstacle_actor_states()
        self.plotter.render()

    def set_obstacles_visible(self, visible: bool) -> None:
        """Muestra u oculta los obstáculos sin afectar al campo térmico."""
        self._obstacles_visible = bool(visible)
        self._apply_visibility()
        self.plotter.render()

    def _apply_visibility(self, *, render: bool = True) -> None:
        if self._field_actor is not None:
            self._field_actor.SetVisibility(
                self._initialized and self._mode == "full"
            )
        if self._obstacle_actor is not None:
            self._obstacle_actor.SetVisibility(
                self._initialized
                and self._mode == "full"
                and self._obstacles_visible
            )
        if self._slice_field_actor is not None:
            self._slice_field_actor.SetVisibility(
                self._initialized and self._mode == "slice"
            )
        if self._slice_obstacle_actor is not None:
            self._slice_obstacle_actor.SetVisibility(
                self._initialized
                and self._mode == "slice"
                and self._obstacles_visible
            )
        if render:
            self.plotter.render()

    # --------------------------------------------------------------- cortes
    def slice_dimension_for(self, axis: str) -> int:
        """Número de posiciones de corte permitidas para ``axis``.

        - ``XY`` corta en Z (índice ``0..Nz-1``).
        - ``XZ`` corta en Y (índice ``0..Ny-1``).
        - ``YZ`` corta en X (índice ``0..Nx-1``).
        """
        if self._shape is None:
            raise RuntimeError("El visor no está inicializado.")
        normalized = str(axis).strip().upper()
        nx, ny, nz = self._shape
        if normalized == "XY":
            return int(nz)
        if normalized == "XZ":
            return int(ny)
        if normalized == "YZ":
            return int(nx)
        raise ValueError("Eje de corte no válido; use 'XY', 'XZ' o 'YZ'.")

    def _slice_ids(
        self, axis: str, index: int
    ) -> tuple[np.ndarray, np.ndarray]:
        assert self._shape is not None and self._mask is not None
        nx, ny, nz = self._shape
        if axis == "XY":
            slice_mask = self._mask[:, :, index]
            i_idx = np.arange(nx)[:, None]
            j_idx = np.arange(ny)[None, :]
            global_ids = (
                i_idx + nx * j_idx + nx * ny * index
            ).ravel(order="F")
        elif axis == "XZ":
            slice_mask = self._mask[:, index, :]
            i_idx = np.arange(nx)[:, None]
            k_idx = np.arange(nz)[None, :]
            global_ids = (
                i_idx + nx * (index + ny * k_idx)
            ).ravel(order="F")
        else:
            slice_mask = self._mask[index, :, :]
            j_idx = np.arange(ny)[:, None]
            k_idx = np.arange(nz)[None, :]
            global_ids = (
                index + nx * (j_idx + ny * k_idx)
            ).ravel(order="F")
        flat_slice_mask = slice_mask.ravel(order="F")
        local_free = np.flatnonzero(~flat_slice_mask)
        local_blocked = np.flatnonzero(flat_slice_mask)
        return global_ids[local_free], global_ids[local_blocked]

    def _remove_slice_actors(self) -> None:
        for actor in (self._slice_field_actor, self._slice_obstacle_actor):
            if actor is not None:
                try:
                    self.plotter.remove_actor(actor, render=False)
                except Exception:  # noqa: BLE001 - actor ya eliminado
                    pass
        self._slice_field_actor = None
        self._slice_obstacle_actor = None
        self._slice_field_mesh = None
        self._slice_obstacle_mesh = None
        self._slice_free_ids = None
        self._slice_obstacle_ids = None
        self._slice_free_c_ids = None

    def set_slice(self, axis: str, index: int) -> None:
        """Muestra un corte interno XY, XZ o YZ en la posición indicada."""
        if not self._initialized:
            raise RuntimeError(
                "El visor no está inicializado; llame primero a initialize_field."
            )
        normalized = str(axis).strip().upper()
        if normalized not in SLICE_AXES:
            raise ValueError("Eje de corte no válido; use 'XY', 'XZ' o 'YZ'.")
        if isinstance(index, bool) or not isinstance(index, (int, np.integer)):
            raise ValueError("El índice del corte debe ser un entero.")
        dimension = self.slice_dimension_for(normalized)
        index_int = int(index)
        if index_int < 0 or index_int >= dimension:
            raise ValueError(
                f"Índice de corte fuera de rango para {normalized}: "
                f"0 <= índice <= {dimension - 1}."
            )

        axis_changed = self._mode != "slice" or self._slice_axis != normalized
        self._remove_slice_actors()
        self._mode = "slice"
        self._slice_axis = normalized
        self._slice_index = index_int

        free_ids, obstacle_ids = self._slice_ids(normalized, index_int)
        self._slice_free_ids = free_ids
        self._slice_obstacle_ids = obstacle_ids
        self._slice_free_c_ids = self._f_ids_to_c_ids(free_ids)
        flattened = self._temperature.reshape(-1)
        clim = self._render_clim()
        slice_edges = int(free_ids.size) <= EDGE_CELL_LIMIT
        if free_ids.size:
            self._slice_field_mesh = self._base_grid.extract_cells(free_ids)
            self._slice_field_mesh.cell_data["temperature"] = flattened[
                self._slice_free_c_ids
            ]
            self._slice_field_actor = self.plotter.add_mesh(
                self._slice_field_mesh,
                scalars="temperature",
                clim=clim,
                cmap=FIELD_CMAP,
                show_edges=slice_edges,
                edge_color=FIELD_EDGE_COLOR,
                line_width=0.5,
                opacity=1.0,
                name="temperature_slice_field",
                show_scalar_bar=False,
                reset_camera=False,
            )
            self._bind_actor_mesh(
                self._slice_field_actor, self._slice_field_mesh
            )
            self._apply_display_scale(self._slice_field_actor)
            self._apply_field_actor_state(self._slice_field_actor)
        if obstacle_ids.size:
            self._slice_obstacle_mesh = self._base_grid.extract_cells(
                obstacle_ids
            )
            self._slice_obstacle_actor = self.plotter.add_mesh(
                self._slice_obstacle_mesh,
                color=OBSTACLE_COLOR,
                show_edges=int(obstacle_ids.size) <= EDGE_CELL_LIMIT,
                edge_color=OBSTACLE_EDGE_COLOR,
                line_width=0.5,
                opacity=self._obstacle_opacity,
                name="obstacle_slice_cells",
                show_scalar_bar=False,
                reset_camera=False,
            )
            self._apply_display_scale(self._slice_obstacle_actor)
        self._geometry_revision += 1
        self._apply_obstacle_actor_states()
        self._apply_visibility(render=False)
        if axis_changed:
            self.reset_camera()
        else:
            self.plotter.render()

    def show_full_domain(self) -> None:
        """Vuelve de un corte a la vista tridimensional completa."""
        if not self._initialized:
            self._mode = "full"
            return
        self._mode = "full"
        self._apply_visibility(render=False)
        self.reset_camera()

    # -------------------------------------------------------------- camara
    def reset_camera(self) -> None:
        """Restablece la perspectiva inicial correspondiente al modo actual."""
        if not self._initialized:
            self.plotter.reset_camera()
            return
        if self._mode == "slice" and self._slice_axis is not None:
            bounds = self._slice_display_bounds()
            if self._slice_axis == "XY":
                self.plotter.view_xy(render=False)
            elif self._slice_axis == "XZ":
                self.plotter.view_xz(render=False)
            else:
                self.plotter.view_yz(render=False)
            self.plotter.reset_camera(bounds=bounds, render=False)
        else:
            self.plotter.view_isometric(render=False)
            self.plotter.reset_camera(bounds=self._full_display_bounds(), render=False)
        self.plotter.render()

    def rotate_camera(self, angle: float) -> None:
        """Rota la cámara alrededor del eje vertical en ``angle`` grados."""
        if not self._initialized:
            return
        try:
            value = float(angle)
        except (TypeError, ValueError):
            return
        if not math.isfinite(value):
            return
        camera = self.plotter.camera
        azimuth = getattr(camera, "Azimuth", None)
        if callable(azimuth):
            azimuth(value)
        else:  # compatibilidad con versiones que exponen la propiedad
            camera.azimuth = float(camera.azimuth) + value
        self.plotter.render()

    def zoom_camera(self, factor: float) -> None:
        """Acerca (``factor > 1``) o aleja (``0 < factor < 1``) la cámara."""
        if not self._initialized:
            return
        if isinstance(factor, bool):
            return
        try:
            value = float(factor)
        except (TypeError, ValueError):
            return
        if not math.isfinite(value) or value <= 0.0:
            return
        self.plotter.zoom_camera(value)
        self.plotter.render()

    # --------------------------------------------------------------- limpieza
    def clear(self) -> None:
        """Elimina toda la escena gráfica y reinicia el estado del visor.

        Conserva las preferencias de opacidad y visibilidad de obstáculos.
        La escala térmica se recalcula en la siguiente inicialización.
        """
        try:
            self.plotter.remove_bounds_axes()
        except Exception:  # noqa: BLE001 - no habia ejes de dominio
            pass
        self.plotter.clear()
        self._clear_state()
        self.scene_initialization_time_ms = None
        self.last_update_time_ms = None
        if not self._initialized:
            self.plotter.set_background(PALETTE["viewer"])
            self._show_empty_state_message()
        self.plotter.render()

    def release(self) -> None:
        """Libera referencias de datos y cierra el interactor sin renderizar."""
        self._clear_state()
        try:
            self.plotter.close()
        except Exception:  # noqa: BLE001 - cierre defensivo
            pass

    def closeEvent(self, event) -> None:  # noqa: N802 - API Qt
        try:
            self.plotter.close()
        except Exception:  # noqa: BLE001 - cierre defensivo
            pass
        super().closeEvent(event)


class VisualizationPanel(QWidget):
    """Panel central: controles compactos + visor PyVista + aviso de desactualización."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        self.controls = VisualizationControlBar(self)
        layout.addWidget(self.controls)

        self.outdated_label = QLabel(
            "Visualización desactualizada: la configuración cambió. "
            "Prepare una nueva simulación para actualizarla.",
            self,
        )
        self.outdated_label.setWordWrap(True)
        self.outdated_label.setObjectName("outdatedBanner")
        self.outdated_label.setVisible(False)
        layout.addWidget(self.outdated_label)

        self.viewer = ThermalVisualizationWidget(self)
        layout.addWidget(self.viewer, 1)

        self.controls.opacity_changed.connect(self.set_opacity)
        self.controls.display_mode_changed.connect(self.set_display_mode)
        self.controls.obstacle_opacity_changed.connect(self.set_obstacle_opacity)
        self.controls.obstacles_visibility_changed.connect(
            self.set_obstacles_visible
        )
        self.controls.thermal_behavior_changed.connect(
            self.set_thermal_behavior
        )
        self.controls.thermal_sensitivity_changed.connect(
            self.set_thermal_sensitivity
        )
        self.controls.view_mode_changed.connect(self._on_view_mode_changed)
        self.controls.slice_index_changed.connect(self._on_slice_changed)
        self.controls.grid_visibility_changed.connect(self.set_grid_visible)
        self.controls.reset_camera_requested.connect(self.reset_camera)
        self.controls.rotate_requested.connect(self.viewer.rotate_camera)
        self.controls.zoom_requested.connect(self.viewer.zoom_camera)

    # ------------------------------------------------- interfaz equivalente
    def initialize_field(
        self,
        temperature: np.ndarray,
        mask: np.ndarray,
        dx: float,
        *,
        copy: bool = True,
        ambient_temperature: float | None = None,
    ) -> None:
        self.viewer.initialize_field(
            temperature,
            mask,
            dx,
            copy=copy,
            ambient_temperature=ambient_temperature,
        )
        self.controls.set_available(True)
        self.controls.set_obstacles_available(
            self.viewer.obstacle_mesh is not None
        )
        self.controls.set_view_mode("full")
        self.controls.configure_slice(None, None, None)
        self.controls.set_opacity(self.viewer.opacity)
        self.controls.set_display_mode(self.viewer.display_mode)
        self.controls.set_obstacle_opacity(self.viewer.obstacle_opacity)
        self.controls.set_obstacles_visible(self.viewer.obstacles_visible)
        self.controls.set_thermal_behavior(self.viewer.thermal_behavior)
        self.controls.set_thermal_sensitivity(self.viewer.thermal_sensitivity)
        self.controls.set_grid_visible(self.viewer.grid_visible)
        self.outdated_label.setVisible(False)

    def update_temperature(
        self,
        temperature: np.ndarray,
        *,
        copy: bool = True,
        reset_thermal_smoothing: bool = False,
    ) -> None:
        self.viewer.update_temperature(
            temperature,
            copy=copy,
            reset_thermal_smoothing=reset_thermal_smoothing,
        )

    def set_opacity(self, value: float) -> None:
        self.viewer.set_opacity(value)
        self.controls.set_opacity(self.viewer.opacity)
        if self.controls.display_mode != self.viewer.display_mode:
            self.controls.set_display_mode(self.viewer.display_mode)

    def set_display_mode(self, mode: str) -> None:
        self.viewer.set_display_mode(mode)
        self.controls.set_display_mode(self.viewer.display_mode)

    def set_obstacle_opacity(self, value: float) -> None:
        self.viewer.set_obstacle_opacity(value)
        self.controls.set_obstacle_opacity(self.viewer.obstacle_opacity)

    def set_obstacles_visible(self, visible: bool) -> None:
        self.viewer.set_obstacles_visible(visible)
        self.controls.set_obstacles_visible(self.viewer.obstacles_visible)

    def set_thermal_behavior(self, behavior: str) -> None:
        self.viewer.set_thermal_behavior(behavior)
        self.controls.set_thermal_behavior(self.viewer.thermal_behavior)

    def set_thermal_sensitivity(self, value: float) -> None:
        self.viewer.set_thermal_sensitivity(value)
        self.controls.set_thermal_sensitivity(self.viewer.thermal_sensitivity)

    def set_grid_visible(self, visible: bool) -> None:
        self.viewer.set_grid_visible(visible)
        self.controls.set_grid_visible(self.viewer.grid_visible)

    def set_slice(self, axis: str, index: int) -> None:
        self.viewer.set_slice(axis, index)
        normalized = str(axis).strip().upper()
        dimension = self.viewer.slice_dimension_for(normalized)
        self.controls.set_view_mode(normalized)
        self.controls.configure_slice(
            normalized, dimension, int(self.viewer.slice_index)
        )

    def show_full_domain(self) -> None:
        self.viewer.show_full_domain()
        self.controls.set_view_mode("full")
        self.controls.configure_slice(None, None, None)

    def reset_camera(self) -> None:
        self.viewer.reset_camera()

    def clear(self) -> None:
        self.viewer.clear()
        self.controls.set_obstacles_available(False)
        self.controls.set_view_mode("full")
        self.controls.configure_slice(None, None, None)
        self.controls.set_available(False)
        self.outdated_label.setVisible(False)

    # ------------------------------------------------------ estado visual
    def mark_outdated(self, message: str | None = None) -> None:
        """Marca la escena existente como desactualizada respecto a la configuración."""
        if message:
            self.outdated_label.setText(message)
        self.outdated_label.setVisible(True)

    def set_outdated(self, outdated: bool, message: str | None = None) -> None:
        if message:
            self.outdated_label.setText(message)
        self.outdated_label.setVisible(bool(outdated))

    @property
    def is_outdated(self) -> bool:
        return not self.outdated_label.isHidden()

    def _on_view_mode_changed(self, mode: str) -> None:
        if not self.viewer.is_initialized:
            return
        if mode == "full":
            self.show_full_domain()
            return
        axis = str(mode).strip().upper()
        dimension = self.viewer.slice_dimension_for(axis)
        if self.controls.slice_axis == axis:
            index = int(self.controls.slice_slider.value())
        else:
            index = dimension // 2
        self.viewer.set_slice(axis, index)
        self.controls.configure_slice(axis, dimension, index)

    def _on_slice_changed(self, index: int) -> None:
        if not self.viewer.is_initialized:
            return
        axis = self.controls.slice_axis or self.viewer.slice_axis
        if axis is None:
            return
        self.viewer.set_slice(axis, int(index))
        self.controls.update_slice_label(
            axis, int(index), self.viewer.slice_dimension_for(axis)
        )

    def release(self) -> None:
        self.viewer.release()

    def closeEvent(self, event) -> None:  # noqa: N802 - API Qt
        try:
            self.viewer.close()
        except Exception:  # noqa: BLE001 - cierre defensivo
            pass
        super().closeEvent(event)
