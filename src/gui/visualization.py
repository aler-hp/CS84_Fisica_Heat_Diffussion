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
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
from pyvistaqt import QtInteractor

from .controls import VisualizationControlBar

SLICE_AXES = ("XY", "XZ", "YZ")
OBSTACLE_COLOR = "#4a4a4a"
OBSTACLE_EDGE_COLOR = "#111111"
FIELD_EDGE_COLOR = "#222222"
FIELD_CMAP = "coolwarm"
SCALAR_BAR_TITLE = "Temperatura (°C)"
EDGE_CELL_LIMIT = 150_000  # Los bordes por celda son costosos en mallas masivas.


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
        self._obstacles_visible = True
        self._geometry_revision = 0
        self._temperature_update_count = 0
        self.scene_initialization_time_ms: float | None = None
        self.last_update_time_ms: float | None = None
        self._clear_state()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.plotter = QtInteractor(self)
        self.plotter.set_background("white")
        self.plotter.add_axes(interactive=False)
        layout.addWidget(self.plotter)

    # ------------------------------------------------------------- estado
    def _clear_state(self) -> None:
        self._initialized = False
        self._shape: tuple[int, int, int] | None = None
        self._dx: float | None = None
        self._mask: np.ndarray | None = None
        self._temperature: np.ndarray | None = None
        self._temperature_range: tuple[float, float] | None = None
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
    def obstacles_visible(self) -> bool:
        return bool(self._obstacles_visible)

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

    # -------------------------------------------------------- inicializacion
    def initialize_field(
        self,
        temperature: np.ndarray,
        mask: np.ndarray,
        dx: float,
        *,
        copy: bool = True,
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

        self.clear()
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
        self._temperature_range = (
            float(np.min(free_values)),
            float(np.max(free_values)),
        )

        nx, ny, nz = self._shape
        self._base_grid = pv.ImageData(
            dimensions=(nx + 1, ny + 1, nz + 1),
            spacing=(spacing, spacing, spacing),
            origin=(0.0, 0.0, 0.0),
        )

        self._field_mesh = self._base_grid.extract_cells(self._free_ids)
        self._field_mesh.cell_data["temperature"] = free_values
        if self._obstacle_ids.size:
            self._obstacle_mesh = self._base_grid.extract_cells(
                self._obstacle_ids
            )

        self._edges_enabled = int(self._free_ids.size) <= EDGE_CELL_LIMIT
        obstacle_edges = int(self._obstacle_ids.size) <= EDGE_CELL_LIMIT
        clim = self._render_clim()
        self._field_actor = self.plotter.add_mesh(
            self._field_mesh,
            scalars="temperature",
            clim=clim,
            cmap=FIELD_CMAP,
            show_edges=self._edges_enabled,
            edge_color=FIELD_EDGE_COLOR,
            line_width=0.5,
            opacity=self._opacity,
            name="temperature_field",
            show_scalar_bar=True,
            scalar_bar_args={
                "title": SCALAR_BAR_TITLE,
                "fmt": "%.1f",
                "n_labels": 5,
                "vertical": True,
                "position_x": 0.84,
                "position_y": 0.12,
                "width": 0.08,
                "height": 0.74,
            },
            reset_camera=False,
        )
        self._bind_actor_mesh(self._field_actor, self._field_mesh)
        if self._obstacle_mesh is not None:
            self._obstacle_actor = self.plotter.add_mesh(
                self._obstacle_mesh,
                color=OBSTACLE_COLOR,
                show_edges=obstacle_edges,
                edge_color=OBSTACLE_EDGE_COLOR,
                line_width=0.5,
                opacity=1.0,
                name="obstacle_cells",
                show_scalar_bar=False,
                reset_camera=False,
            )
        self._initialized = True
        self._geometry_revision += 1
        self._add_bounds_axes()
        self._apply_visibility(render=False)
        self.reset_camera()
        self.plotter.render()
        self.scene_initialization_time_ms = 1000.0 * (
            time.perf_counter() - start
        )

    def _add_bounds_axes(self) -> None:
        bounds = self._full_bounds()
        self.plotter.show_bounds(
            bounds=bounds,
            grid="back",
            location="outer",
            ticks="outside",
            xtitle="x (m)",
            ytitle="y (m)",
            ztitle="z (m)",
            color="black",
            font_size=9,
            minor_ticks=False,
            render=False,
        )

    # -------------------------------------------------------------- update
    def update_temperature(
        self, temperature: np.ndarray, *, copy: bool = True
    ) -> None:
        """Actualiza el campo térmico reutilizando geometría y actores.

        No reconstruye mallas, no crea actores, no cambia la escala térmica y
        no restablece la cámara. Solo se leen las celdas libres. Con
        ``copy=True`` (por defecto) no comparte memoria con la entrada.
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
        self._field_mesh.cell_data["temperature"] = free_values
        self._refresh_actor_scalars(self._field_mesh, self._field_actor)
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
    def set_opacity(self, value: float) -> None:
        """Ajusta la opacidad del campo térmico (``0.0`` a ``1.0``)."""
        if isinstance(value, bool):
            raise ValueError("La opacidad debe ser un número entre 0 y 1.")
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError("La opacidad debe ser un número entre 0 y 1.") from exc
        if not math.isfinite(number) or not 0.0 <= number <= 1.0:
            raise ValueError("La opacidad debe estar en el intervalo [0, 1].")
        self._opacity = number
        for actor in (self._field_actor, self._slice_field_actor):
            if actor is not None:
                actor.GetProperty().SetOpacity(number)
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
                opacity=self._opacity,
                name="temperature_slice_field",
                show_scalar_bar=False,
                reset_camera=False,
            )
            self._bind_actor_mesh(
                self._slice_field_actor, self._slice_field_mesh
            )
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
                opacity=1.0,
                name="obstacle_slice_cells",
                show_scalar_bar=False,
                reset_camera=False,
            )
        self._geometry_revision += 1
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
            bounds = self._slice_bounds()
            if self._slice_axis == "XY":
                self.plotter.view_xy(render=False)
            elif self._slice_axis == "XZ":
                self.plotter.view_xz(render=False)
            else:
                self.plotter.view_yz(render=False)
            self.plotter.reset_camera(bounds=bounds, render=False)
        else:
            self.plotter.view_isometric(render=False)
            self.plotter.reset_camera(bounds=self._full_bounds(), render=False)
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
        self.outdated_label.setStyleSheet(
            "background-color: #ffe8a3; color: #5c4300; padding: 4px;"
        )
        self.outdated_label.setVisible(False)
        layout.addWidget(self.outdated_label)

        self.legend_label = QLabel(
            "Color: temperatura (°C) · Gris oscuro: obstáculos (sin temperatura física)",
            self,
        )
        self.legend_label.setWordWrap(True)
        self.legend_label.setStyleSheet("color: #475569;")
        layout.addWidget(self.legend_label)

        self.viewer = ThermalVisualizationWidget(self)
        layout.addWidget(self.viewer, 1)

        self.controls.opacity_changed.connect(self.set_opacity)
        self.controls.obstacles_visibility_changed.connect(
            self.set_obstacles_visible
        )
        self.controls.view_mode_changed.connect(self._on_view_mode_changed)
        self.controls.slice_index_changed.connect(self._on_slice_changed)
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
    ) -> None:
        self.viewer.initialize_field(temperature, mask, dx, copy=copy)
        self.controls.set_available(True)
        self.controls.set_view_mode("full")
        self.controls.configure_slice(None, None, None)
        self.controls.set_opacity(self.viewer.opacity)
        self.controls.set_obstacles_visible(self.viewer.obstacles_visible)
        self.outdated_label.setVisible(False)

    def update_temperature(
        self, temperature: np.ndarray, *, copy: bool = True
    ) -> None:
        self.viewer.update_temperature(temperature, copy=copy)

    def set_opacity(self, value: float) -> None:
        self.viewer.set_opacity(value)
        self.controls.set_opacity(self.viewer.opacity)

    def set_obstacles_visible(self, visible: bool) -> None:
        self.viewer.set_obstacles_visible(visible)
        self.controls.set_obstacles_visible(self.viewer.obstacles_visible)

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
