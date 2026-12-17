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
        self.density_slider.setEnabled(has_obstacles)
        self.density_spin.setEnabled(has_obstacles)
        self.seed_spin.setEnabled(stochastic)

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
            self.grid_info_label.setText(
                f"Celdas totales: {total_cells}\n"
                f"Dimensiones físicas: {dimensions} m (dx = {dx:g} m)"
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
