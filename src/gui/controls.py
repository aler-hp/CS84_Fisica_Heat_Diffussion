"""Widgets de configuracion de la GUI (PySide6, I4 V0.5).

Los widgets solo presentan y emiten eventos; no conocen ``SimulationSession``
ni modifican configuraciones por si mismos. La sincronizacion con el backend
se realiza en :mod:`gui.window` a traves de :class:`gui.controller.GuiController`.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .controller import (
    DEFAULT_SPEED,
    SPEED_FACTORS,
    STATE_FINISHED,
    STATE_PAUSED,
    STATE_PREPARED,
    STATE_RUNNING,
    STATE_UNPREPARED,
)

DEFAULT_SEED = 42
DISTRIBUTIONS: tuple[tuple[str, str], ...] = (
    ("none", "Ninguna (sin obstáculos)"),
    ("random", "Aleatoria"),
    ("ordered", "Ordenada"),
    ("grouped", "Agrupada"),
)
STOCHASTIC_DISTRIBUTIONS = ("random", "grouped")


def _safe_float(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _safe_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return int(value)
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _format_number(value: Any, *, decimals: int | None = None) -> str:
    number = _safe_float(value)
    if number is None:
        return "—"
    if decimals is not None:
        return f"{number:.{decimals}f}"
    return f"{number:g}"


class CollapsibleSection(QWidget):
    """Seccion colapsable con cabecera pulsable, cerrada por defecto."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.header_button = QToolButton(self)
        self.header_button.setText(title)
        self.header_button.setCheckable(True)
        self.header_button.setChecked(False)
        self.header_button.setAutoRaise(True)
        self.header_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.header_button.setArrowType(Qt.ArrowType.RightArrow)
        self.header_button.clicked.connect(self._on_clicked)
        layout.addWidget(self.header_button)

        self.content = QWidget(self)
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(12, 4, 4, 4)
        self.content_layout.setSpacing(6)
        self.content.setVisible(False)
        layout.addWidget(self.content)
        self._title = title

    def _on_clicked(self, checked: bool) -> None:
        self.set_expanded(bool(checked))

    def set_expanded(self, expanded: bool) -> None:
        """Abre o cierra la seccion y actualiza el indicador visual."""
        self.header_button.setChecked(bool(expanded))
        self.header_button.setArrowType(
            Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow
        )
        self.content.setVisible(bool(expanded))

    def is_expanded(self) -> bool:
        return bool(self.header_button.isChecked())

    def toggle(self) -> None:
        self.set_expanded(not self.is_expanded())


class ConfigurationPanel(QWidget):
    """Panel izquierdo con controles de configuracion e informacion fisica."""

    distribution_changed = Signal(str)
    density_changed = Signal(float)
    seed_changed = Signal(int)
    max_time_changed = Signal(float)
    grid_changed = Signal(int, int, int)
    validate_requested = Signal()
    prepare_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._syncing_density = False
        self._config_editable = True

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        root.setSpacing(10)

        # ------------------------------------------------ parametros principales
        parameters_group = QGroupBox("Parámetros de simulación", self)
        parameters_layout = QFormLayout(parameters_group)
        parameters_layout.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )

        self.distribution_combo = QComboBox(parameters_group)
        for value, label in DISTRIBUTIONS:
            self.distribution_combo.addItem(label, value)
        self.distribution_combo.currentIndexChanged.connect(
            self._on_distribution_changed
        )
        parameters_layout.addRow("Distribución de obstáculos:", self.distribution_combo)

        density_container = QWidget(parameters_group)
        density_layout = QHBoxLayout(density_container)
        density_layout.setContentsMargins(0, 0, 0, 0)
        density_layout.setSpacing(6)
        self.density_slider = QSlider(Qt.Orientation.Horizontal, density_container)
        self.density_slider.setRange(0, 1000)  # 0.1 % de resolucion
        self.density_slider.setSingleStep(50)  # 5 %
        self.density_slider.setPageStep(100)
        self.density_spin = QDoubleSpinBox(density_container)
        self.density_spin.setRange(0.0, 100.0)
        self.density_spin.setDecimals(1)
        self.density_spin.setSingleStep(5.0)
        self.density_spin.setSuffix(" %")
        self.density_slider.valueChanged.connect(self._on_density_slider_changed)
        self.density_spin.valueChanged.connect(self._on_density_spin_changed)
        density_layout.addWidget(self.density_slider, 1)
        density_layout.addWidget(self.density_spin, 0)
        parameters_layout.addRow("Densidad de obstáculos:", density_container)

        self.seed_spin = QSpinBox(parameters_group)
        self.seed_spin.setRange(0, 2_147_483_647)
        self.seed_spin.setValue(DEFAULT_SEED)
        self.seed_spin.valueChanged.connect(self._on_seed_changed)
        parameters_layout.addRow("Semilla de generación:", self.seed_spin)

        self.max_time_spin = QDoubleSpinBox(parameters_group)
        self.max_time_spin.setRange(0.0001, 1_000_000.0)
        self.max_time_spin.setDecimals(4)
        self.max_time_spin.setSingleStep(0.05)
        self.max_time_spin.setSuffix(" s")
        self.max_time_spin.valueChanged.connect(self._on_max_time_changed)
        parameters_layout.addRow("Tiempo máximo:", self.max_time_spin)
        root.addWidget(parameters_group)

        # --------------------------------------------------- opciones avanzadas
        self.advanced_section = CollapsibleSection("Opciones avanzadas (malla)", self)
        grid_group = QGroupBox("Resolución de la malla", self.advanced_section.content)
        grid_layout = QFormLayout(grid_group)
        grid_layout.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        self.nx_spin = QSpinBox(grid_group)
        self.ny_spin = QSpinBox(grid_group)
        self.nz_spin = QSpinBox(grid_group)
        for spin in (self.nx_spin, self.ny_spin, self.nz_spin):
            spin.setRange(1, 512)
            spin.setValue(25)
        self.nx_spin.valueChanged.connect(self._on_grid_changed)
        self.ny_spin.valueChanged.connect(self._on_grid_changed)
        self.nz_spin.valueChanged.connect(self._on_grid_changed)
        grid_layout.addRow("Nx (eje X):", self.nx_spin)
        grid_layout.addRow("Ny (eje Y):", self.ny_spin)
        grid_layout.addRow("Nz (eje Z):", self.nz_spin)
        self.advanced_section.content_layout.addWidget(grid_group)

        self.grid_info_label = QLabel(self.advanced_section.content)
        self.grid_info_label.setWordWrap(True)
        self.grid_info_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.grid_info_label.setStyleSheet("color: gray;")
        self.advanced_section.content_layout.addWidget(self.grid_info_label)
        root.addWidget(self.advanced_section)

        # ------------------------------------------- condiciones fisicas fijas
        physical_group = QGroupBox("Condiciones físicas (solo lectura)", self)
        physical_layout = QVBoxLayout(physical_group)
        self.physical_summary_label = QLabel(physical_group)
        self.physical_summary_label.setWordWrap(True)
        self.physical_summary_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        physical_layout.addWidget(self.physical_summary_label)
        root.addWidget(physical_group)

        # ------------------------------------------------------------ acciones
        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(6)
        self.validate_button = QPushButton("Validar configuración", self)
        self.prepare_button = QPushButton("Preparar simulación", self)
        self.prepare_button.setDefault(True)
        self.validate_button.clicked.connect(self.validate_requested.emit)
        self.prepare_button.clicked.connect(self.prepare_requested.emit)
        actions_layout.addWidget(self.validate_button)
        actions_layout.addWidget(self.prepare_button)
        root.addLayout(actions_layout)
        root.addStretch(1)

    # ------------------------------------------------------------- eventos
    def _on_distribution_changed(self, _index: int) -> None:
        distribution = self.distribution_combo.currentData()
        if distribution is not None:
            self.distribution_changed.emit(str(distribution))

    def _on_density_slider_changed(self, value: int) -> None:
        if self._syncing_density:
            return
        self._syncing_density = True
        try:
            self.density_spin.setValue(value / 10.0)
        finally:
            self._syncing_density = False
        self.density_changed.emit(value / 1000.0)

    def _on_density_spin_changed(self, value: float) -> None:
        if self._syncing_density:
            return
        self._syncing_density = True
        try:
            self.density_slider.setValue(int(round(value * 10.0)))
        finally:
            self._syncing_density = False
        self.density_changed.emit(float(value) / 100.0)

    def _on_seed_changed(self, value: int) -> None:
        self.seed_changed.emit(int(value))

    def _on_max_time_changed(self, value: float) -> None:
        self.max_time_changed.emit(float(value))

    def _on_grid_changed(self, _value: int) -> None:
        self.grid_changed.emit(
            int(self.nx_spin.value()),
            int(self.ny_spin.value()),
            int(self.nz_spin.value()),
        )

    # ------------------------------------------------------- sincronizacion
    def sync_from_config(self, config: Mapping[str, Any]) -> None:
        """Refleja la configuracion del controlador sin realimentar señales."""
        widgets = (
            self.distribution_combo,
            self.density_slider,
            self.density_spin,
            self.seed_spin,
            self.max_time_spin,
            self.nx_spin,
            self.ny_spin,
            self.nz_spin,
        )
        previous = [widget.blockSignals(True) for widget in widgets]
        try:
            obstacles = config.get("obstacles")
            obstacles = obstacles if isinstance(obstacles, Mapping) else {}
            raw_distribution = obstacles.get("distribution", "none")
            index = self.distribution_combo.findData(raw_distribution)
            if index < 0:
                index = self.distribution_combo.findData("none")
            self.distribution_combo.setCurrentIndex(max(index, 0))
            distribution = str(self.distribution_combo.currentData() or "none")

            seed = _safe_int(obstacles.get("seed"))
            if seed is None or seed < 0:
                seed = DEFAULT_SEED
            self.seed_spin.setValue(min(seed, self.seed_spin.maximum()))

            simulation = config.get("simulation")
            simulation = simulation if isinstance(simulation, Mapping) else {}
            max_time = _safe_float(simulation.get("max_time"))
            if max_time is None or max_time <= 0.0:
                max_time = self.max_time_spin.minimum()
            self.max_time_spin.setValue(max_time)

            domain = config.get("domain")
            domain = domain if isinstance(domain, Mapping) else {}
            grid_raw = domain.get("grid_shape")
            grid_values = [25, 25, 25]
            if isinstance(grid_raw, (list, tuple)) and len(grid_raw) == 3:
                for axis, value in enumerate(grid_raw):
                    parsed = _safe_int(value)
                    if parsed is not None and parsed > 0:
                        grid_values[axis] = parsed
            for spin, value in zip(
                (self.nx_spin, self.ny_spin, self.nz_spin), grid_values
            ):
                spin.setValue(max(spin.minimum(), min(value, spin.maximum())))

            density = 0.0
            if distribution != "none":
                parsed_density = _safe_float(obstacles.get("density"))
                if parsed_density is not None and 0.0 <= parsed_density <= 1.0:
                    density = parsed_density
            density_percent = round(density * 100.0, 1)
            self.density_spin.setValue(density_percent)
            self.density_slider.setValue(int(round(density_percent * 10.0)))

            self._set_distribution_enabled_state(distribution)
            self._update_info_labels(config)
        finally:
            for widget, state in zip(widgets, previous):
                widget.blockSignals(state)

    def _set_distribution_enabled_state(self, distribution: str) -> None:
        has_obstacles = distribution != "none"
        stochastic = distribution in STOCHASTIC_DISTRIBUTIONS
        self.density_slider.setEnabled(self._config_editable and has_obstacles)
        self.density_spin.setEnabled(self._config_editable and has_obstacles)
        self.seed_spin.setEnabled(self._config_editable and stochastic)

    def set_editable(self, editable: bool) -> None:
        """Bloquea o habilita los parametros fisicos/geometricos de la GUI."""
        self._config_editable = bool(editable)
        distribution = str(self.distribution_combo.currentData() or "none")
        self._set_distribution_enabled_state(distribution)
        for widget in (
            self.distribution_combo,
            self.max_time_spin,
            self.nx_spin,
            self.ny_spin,
            self.nz_spin,
            self.validate_button,
            self.prepare_button,
        ):
            widget.setEnabled(self._config_editable)

    @property
    def is_editable(self) -> bool:
        return bool(self._config_editable)

    def _update_info_labels(self, config: Mapping[str, Any]) -> None:
        domain = config.get("domain")
        domain = domain if isinstance(domain, Mapping) else {}
        grid_raw = domain.get("grid_shape")
        size_raw = domain.get("domain_size")
        grid = None
        size = None
        if isinstance(grid_raw, (list, tuple)) and len(grid_raw) == 3:
            parsed_grid = [_safe_int(value) for value in grid_raw]
            if all(value is not None and value > 0 for value in parsed_grid):
                grid = [int(value) for value in parsed_grid if value is not None]
        if isinstance(size_raw, (list, tuple)) and len(size_raw) == 3:
            parsed_size = [_safe_float(value) for value in size_raw]
            if all(value is not None and value > 0.0 for value in parsed_size):
                size = [float(value) for value in parsed_size if value is not None]
        if grid is not None and size is not None:
            total_cells = int(math.prod(grid))
            dx = size[0] / grid[0]
            dimensions = " × ".join(f"{value:g}" for value in size)
            warning = ""
            if total_cells >= 1_000_000:
                warning = (
                    "\n⚠ Malla muy grande (>1 000 000 celdas): el cálculo, la "
                    "escena y la memoria pueden ser muy costosos; se recomienda "
                    "reducir la resolución o usar cortes."
                )
            elif total_cells >= 125_000:
                warning = (
                    "\n⚠ Malla grande (>125 000 celdas): el avance y el "
                    "renderizado pueden ser más lentos; considere usar cortes "
                    "o una malla menor."
                )
            self.grid_info_label.setText(
                f"Celdas totales: {total_cells}\n"
                f"Dimensiones físicas: {dimensions} m (dx = {dx:g} m){warning}"
            )
        else:
            self.grid_info_label.setText(
                "Celdas totales: —\nDimensiones físicas: —"
            )

        physics = config.get("physics")
        physics = physics if isinstance(physics, Mapping) else {}
        simulation = config.get("simulation")
        simulation = simulation if isinstance(simulation, Mapping) else {}
        initial = config.get("initial_conditions")
        initial = initial if isinstance(initial, Mapping) else {}
        region = initial.get("hot_region_size")
        region_text = "—"
        if isinstance(region, (list, tuple)) and len(region) == 3:
            values = [_safe_float(value) for value in region]
            if all(value is not None for value in values):
                region_text = " × ".join(f"{value:g} m" for value in values if value is not None)
        material = physics.get("material")
        material_text = str(material) if material not in (None, "") else "—"
        boundary = physics.get("boundary_condition")
        boundary_text = str(boundary) if boundary not in (None, "") else "—"
        self.physical_summary_label.setText(
            f"Material: {material_text} · D = "
            f"{_format_number(physics.get('diffusivity'))} m²/s · "
            f"Frontera: {boundary_text}\n"
            f"dt = {_format_number(simulation.get('dt'))} s · "
            f"T ambiente = {_format_number(initial.get('ambient_temperature'))} °C · "
            f"T inicial caliente = {_format_number(initial.get('hot_temperature'))} °C · "
            f"Región caliente: {region_text}"
        )


class VisualizationControlBar(QWidget):
    """Controles compactos de visualización, separados de los parámetros físicos.

    Emite eventos para que el visor los aplique; modificar estos controles no
    toca la configuración física ni la sesión preparada.
    """

    opacity_changed = Signal(float)
    obstacles_visibility_changed = Signal(bool)
    view_mode_changed = Signal(str)
    slice_index_changed = Signal(int)
    reset_camera_requested = Signal()
    rotate_requested = Signal(float)
    zoom_requested = Signal(float)
    metrics_visibility_changed = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._syncing = False
        self._available = False
        self._slice_axis: str | None = None
        self._slice_dimension: int | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        camera_row = QHBoxLayout()
        camera_row.setSpacing(4)
        self.rotate_left_button = QToolButton(self)
        self.rotate_left_button.setText("⟲")
        self.rotate_left_button.setToolTip("Rotar la cámara a la izquierda")
        self.rotate_right_button = QToolButton(self)
        self.rotate_right_button.setText("⟳")
        self.rotate_right_button.setToolTip("Rotar la cámara a la derecha")
        self.zoom_in_button = QToolButton(self)
        self.zoom_in_button.setText("＋")
        self.zoom_in_button.setToolTip("Acercar la cámara")
        self.zoom_out_button = QToolButton(self)
        self.zoom_out_button.setText("－")
        self.zoom_out_button.setToolTip("Alejar la cámara")
        self.reset_camera_button = QPushButton("Vista inicial", self)
        self.reset_camera_button.setToolTip(
            "Restablecer la perspectiva inicial de la cámara"
        )
        self.rotate_left_button.clicked.connect(
            lambda: self.rotate_requested.emit(-30.0)
        )
        self.rotate_right_button.clicked.connect(
            lambda: self.rotate_requested.emit(30.0)
        )
        self.zoom_in_button.clicked.connect(lambda: self.zoom_requested.emit(1.2))
        self.zoom_out_button.clicked.connect(
            lambda: self.zoom_requested.emit(1.0 / 1.2)
        )
        self.reset_camera_button.clicked.connect(
            self.reset_camera_requested.emit
        )
        self.metrics_button = QToolButton(self)
        self.metrics_button.setText("Métricas")
        self.metrics_button.setCheckable(True)
        self.metrics_button.setChecked(True)
        self.metrics_button.setToolTip(
            "Mostrar u ocultar el panel de métricas para ampliar el visor"
        )
        self.metrics_button.toggled.connect(self._on_metrics_toggled)
        camera_row.addWidget(self.rotate_left_button)
        camera_row.addWidget(self.rotate_right_button)
        camera_row.addWidget(self.zoom_in_button)
        camera_row.addWidget(self.zoom_out_button)
        camera_row.addWidget(self.reset_camera_button)
        camera_row.addWidget(self.metrics_button)
        camera_hint = QLabel("Arrastrar: rotar · Rueda: zoom", self)
        camera_hint.setStyleSheet("color: gray;")
        camera_row.addWidget(camera_hint, 1)
        layout.addLayout(camera_row)

        opacity_row = QHBoxLayout()
        opacity_row.setSpacing(4)
        opacity_row.addWidget(QLabel("Opacidad campo:", self))
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.opacity_slider.setRange(0, 100)
        self.opacity_slider.setValue(100)
        self.opacity_label = QLabel("100 %", self)
        self.opacity_slider.valueChanged.connect(self._on_opacity_changed)
        opacity_row.addWidget(self.opacity_slider, 1)
        opacity_row.addWidget(self.opacity_label)
        self.obstacles_checkbox = QCheckBox("Mostrar obstáculos", self)
        self.obstacles_checkbox.setChecked(True)
        self.obstacles_checkbox.toggled.connect(
            self._on_obstacles_toggled
        )
        opacity_row.addWidget(self.obstacles_checkbox)
        layout.addLayout(opacity_row)

        view_row = QHBoxLayout()
        view_row.setSpacing(4)
        view_row.addWidget(QLabel("Vista:", self))
        self.view_combo = QComboBox(self)
        for label, value in (
            ("Vista 3D", "full"),
            ("Corte XY", "XY"),
            ("Corte XZ", "XZ"),
            ("Corte YZ", "YZ"),
        ):
            self.view_combo.addItem(label, value)
        self.view_combo.currentIndexChanged.connect(self._on_view_mode_changed)
        view_row.addWidget(self.view_combo)
        self.slice_label = QLabel("Corte: vista 3D", self)
        view_row.addWidget(self.slice_label)
        self.slice_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.slice_slider.setRange(0, 0)
        self.slice_slider.setEnabled(False)
        self.slice_slider.valueChanged.connect(self._on_slice_changed)
        view_row.addWidget(self.slice_slider, 1)
        layout.addLayout(view_row)

        self.set_available(False)

    @property
    def slice_axis(self) -> str | None:
        return self._slice_axis

    @property
    def slice_dimension(self) -> int | None:
        return self._slice_dimension

    def current_view_mode(self) -> str:
        return str(self.view_combo.currentData() or "full")

    # ------------------------------------------------------------- eventos
    def _on_opacity_changed(self, value: int) -> None:
        self.opacity_label.setText(f"{int(value)} %")
        if self._syncing:
            return
        self.opacity_changed.emit(float(value) / 100.0)

    def _on_obstacles_toggled(self, checked: bool) -> None:
        if self._syncing:
            return
        self.obstacles_visibility_changed.emit(bool(checked))

    def _on_view_mode_changed(self, _index: int) -> None:
        if self._syncing:
            return
        self.view_mode_changed.emit(self.current_view_mode())

    def _on_slice_changed(self, value: int) -> None:
        if self._syncing:
            return
        self.slice_index_changed.emit(int(value))

    def _on_metrics_toggled(self, checked: bool) -> None:
        if self._syncing:
            return
        self.metrics_visibility_changed.emit(bool(checked))

    def set_metrics_visible(self, visible: bool) -> None:
        self._syncing = True
        try:
            self.metrics_button.setChecked(bool(visible))
        finally:
            self._syncing = False

    # ------------------------------------------------------- sincronizacion
    def set_available(self, available: bool) -> None:
        """Habilita los controles cuando existe una escena inicializada."""
        self._available = bool(available)
        for widget in (
            self.rotate_left_button,
            self.rotate_right_button,
            self.zoom_in_button,
            self.zoom_out_button,
            self.reset_camera_button,
            self.opacity_slider,
            self.obstacles_checkbox,
            self.view_combo,
        ):
            widget.setEnabled(self._available)
        self.slice_slider.setEnabled(
            self._available and self._slice_axis is not None
        )

    def set_opacity(self, value: float) -> None:
        percent = max(0, min(100, int(round(float(value) * 100.0))))
        self._syncing = True
        try:
            self.opacity_slider.setValue(percent)
            self.opacity_label.setText(f"{percent} %")
        finally:
            self._syncing = False

    def set_obstacles_visible(self, visible: bool) -> None:
        self._syncing = True
        try:
            self.obstacles_checkbox.setChecked(bool(visible))
        finally:
            self._syncing = False

    def set_view_mode(self, mode: str) -> None:
        index = self.view_combo.findData(str(mode))
        if index < 0:
            index = 0
        self._syncing = True
        try:
            self.view_combo.setCurrentIndex(index)
        finally:
            self._syncing = False

    def configure_slice(
        self,
        axis: str | None,
        dimension: int | None,
        index: int | None,
    ) -> None:
        """Adapta rango y posición del slider a la dimensión del eje normal."""
        self._syncing = True
        try:
            if axis is None or dimension is None:
                self._slice_axis = None
                self._slice_dimension = None
                self.slice_slider.setRange(0, 0)
                self.slice_slider.setValue(0)
                self.slice_slider.setEnabled(False)
                self.slice_label.setText("Corte: vista 3D")
                return
            axis_text = str(axis).upper()
            dim = max(1, int(dimension))
            position = 0 if index is None else int(index)
            position = max(0, min(dim - 1, position))
            self._slice_axis = axis_text
            self._slice_dimension = dim
            self.slice_slider.setRange(0, dim - 1)
            self.slice_slider.setValue(position)
            self.slice_slider.setEnabled(self._available)
            normal = {"XY": "Z", "XZ": "Y", "YZ": "X"}[axis_text]
            self.slice_label.setText(
                f"Corte {axis_text} · índice {normal}: {position} / {dim - 1}"
            )
        finally:
            self._syncing = False

    def update_slice_label(self, axis: str, index: int, dimension: int) -> None:
        """Actualiza solo el texto del corte sin realimentar señales."""
        normal = {"XY": "Z", "XZ": "Y", "YZ": "X"}[axis.upper()]
        self.slice_label.setText(
            f"Corte {axis.upper()} · índice {normal}: {index} / {dimension - 1}"
        )


class SimulationControlPanel(QGroupBox):
    """Controles de ejecucion temporal, separados de configuracion y visor."""

    start_requested = Signal()
    pause_requested = Signal()
    resume_requested = Signal()
    step_requested = Signal()
    reset_requested = Signal()
    speed_changed = Signal(float)
    export_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Ejecución de la simulación", parent)
        self._state = STATE_UNPREPARED
        self._syncing = False

        layout = QVBoxLayout(self)
        layout.setSpacing(6)

        row1 = QHBoxLayout()
        row1.setSpacing(4)
        self.start_button = QPushButton("Iniciar", self)
        self.pause_button = QPushButton("Pausar", self)
        self.resume_button = QPushButton("Reanudar", self)
        self.start_button.clicked.connect(self.start_requested.emit)
        self.pause_button.clicked.connect(self.pause_requested.emit)
        self.resume_button.clicked.connect(self.resume_requested.emit)
        row1.addWidget(self.start_button)
        row1.addWidget(self.pause_button)
        row1.addWidget(self.resume_button)
        layout.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(4)
        self.step_button = QPushButton("Avanzar paso", self)
        self.reset_button = QPushButton("Reiniciar", self)
        self.export_button = QPushButton("Exportar resultados", self)
        self.step_button.clicked.connect(self.step_requested.emit)
        self.reset_button.clicked.connect(self.reset_requested.emit)
        self.export_button.clicked.connect(self.export_requested.emit)
        row2.addWidget(self.step_button)
        row2.addWidget(self.reset_button)
        row2.addWidget(self.export_button)
        layout.addLayout(row2)

        speed_row = QHBoxLayout()
        speed_row.setSpacing(4)
        speed_label = QLabel("Velocidad de reproducción:", self)
        self.speed_combo = QComboBox(self)
        for factor in SPEED_FACTORS:
            text = f"{factor:g}×"
            self.speed_combo.addItem(text, float(factor))
        default_index = self.speed_combo.findData(float(DEFAULT_SPEED))
        if default_index >= 0:
            self.speed_combo.setCurrentIndex(default_index)
        self.speed_combo.setToolTip(
            "Modifica la frecuencia de avance visual; no altera simulation.dt."
        )
        self.speed_combo.currentIndexChanged.connect(self._on_speed_changed)
        speed_row.addWidget(speed_label)
        speed_row.addWidget(self.speed_combo, 1)
        layout.addLayout(speed_row)

        self.set_state(STATE_UNPREPARED)

    @property
    def state(self) -> str:
        return self._state

    def current_speed(self) -> float:
        return float(self.speed_combo.currentData() or DEFAULT_SPEED)

    def set_speed(self, speed: float) -> None:
        for index in range(self.speed_combo.count()):
            if abs(float(self.speed_combo.itemData(index)) - float(speed)) < 1e-9:
                self._syncing = True
                try:
                    self.speed_combo.setCurrentIndex(index)
                finally:
                    self._syncing = False
                return

    def _on_speed_changed(self, _index: int) -> None:
        if self._syncing:
            return
        self.speed_changed.emit(self.current_speed())

    def set_state(self, state: str) -> None:
        """Habilita/deshabilita controles segun el estado explicito actual."""
        self._state = str(state)
        self.start_button.setEnabled(state == STATE_PREPARED)
        self.pause_button.setEnabled(state == STATE_RUNNING)
        self.resume_button.setEnabled(state == STATE_PAUSED)
        self.step_button.setEnabled(state in (STATE_PREPARED, STATE_PAUSED))
        self.reset_button.setEnabled(
            state in (STATE_PREPARED, STATE_RUNNING, STATE_PAUSED, STATE_FINISHED)
        )
        self.export_button.setEnabled(state == STATE_FINISHED)
        # La velocidad puede prepararse antes de iniciar y cambiarse en marcha.
        self.speed_combo.setEnabled(True)
