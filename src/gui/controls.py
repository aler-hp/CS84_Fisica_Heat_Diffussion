"""Widgets de configuracion y reproduccion de la GUI (I4 V0.9.1).

Los widgets solo presentan y emiten eventos; no conocen ``SimulationSession``
ni modifican configuraciones por si mismos. La sincronizacion con el backend
se realiza en :mod:`gui.window` a traves de :class:`gui.controller.GuiController`.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSizePolicy,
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
from .icons import svg_icon
from .theme import PALETTE

DEFAULT_SEED = 42
DISTRIBUTIONS: tuple[tuple[str, str], ...] = (
    ("none", "Ninguna (sin obstáculos)"),
    ("random", "Aleatoria"),
    ("ordered", "Ordenada"),
    ("grouped", "Agrupada"),
)
STOCHASTIC_DISTRIBUTIONS = ("random", "grouped")
DISPLAY_MODES: tuple[tuple[str, str], ...] = (
    ("solid", "Sólido"),
    ("transparent", "Transparente"),
    ("thermal", "Térmico"),
)
THERMAL_BEHAVIORS: tuple[tuple[str, str], ...] = (
    ("absolute", "Absoluto"),
    ("adaptive", "Adaptativo"),
)
DEFAULT_DISPLAY_MODE = "thermal"
DEFAULT_THERMAL_BEHAVIOR = "adaptive"
DEFAULT_OBSTACLE_OPACITY = 0.55
VIEW_MODES: tuple[tuple[str, str, str], ...] = (
    ("full", "3D", "Vista 3D"),
    ("XY", "XY", "Corte XY"),
    ("XZ", "XZ", "Corte XZ"),
    ("YZ", "YZ", "Corte YZ"),
)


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


def _separator(parent: QWidget, *, vertical: bool = False) -> QFrame:
    line = QFrame(parent)
    line.setFrameShape(
        QFrame.Shape.VLine if vertical else QFrame.Shape.HLine
    )
    line.setFrameShadow(QFrame.Shadow.Plain)
    if vertical:
        line.setFixedWidth(1)
        line.setStyleSheet(f"background-color: {PALETTE['border']};")
    else:
        line.setFixedHeight(1)
        line.setStyleSheet(f"background-color: {PALETTE['border']};")
    return line


class CollapsibleSection(QWidget):
    """Seccion colapsable con cabecera pulsable, cerrada por defecto."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self._title = title

        self.header_button = QToolButton(self)
        self.header_button.setObjectName("flatToggle")
        self.header_button.setText(title)
        self.header_button.setCheckable(True)
        self.header_button.setChecked(False)
        self.header_button.setAutoRaise(True)
        self.header_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.header_button.setIconSize(QSize(14, 14))
        self.header_button.setIcon(
            svg_icon("chevron-right", color=PALETTE["text_muted"], size=14)
        )
        self.header_button.clicked.connect(self._on_clicked)
        layout.addWidget(self.header_button)

        self.content = QWidget(self)
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(12, 4, 2, 4)
        self.content_layout.setSpacing(6)
        self.content.setVisible(False)
        layout.addWidget(self.content)

    def _on_clicked(self, checked: bool) -> None:
        self.set_expanded(bool(checked))

    def set_expanded(self, expanded: bool) -> None:
        """Abre o cierra la seccion y actualiza el indicador visual."""
        self.header_button.setChecked(bool(expanded))
        self.header_button.setIcon(
            svg_icon(
                "chevron-down" if expanded else "chevron-right",
                color=PALETTE["text_muted"],
                size=14,
            )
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
    hot_region_changed = Signal(int, int, int)
    maintain_hot_changed = Signal(bool)
    validate_requested = Signal()
    prepare_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._syncing_density = False
        self._config_editable = True

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 8, 10)
        root.setSpacing(8)

        heading = QLabel("CONFIGURACIÓN", self)
        heading.setStyleSheet(
            f"color: {PALETTE['accent']}; font-size: 11px; font-weight: 700;"
            " letter-spacing: 1px;"
        )
        root.addWidget(heading)

        # ------------------------------------------------ parametros principales
        parameters_layout = QFormLayout()
        parameters_layout.setContentsMargins(0, 0, 0, 0)
        parameters_layout.setHorizontalSpacing(8)
        parameters_layout.setVerticalSpacing(8)
        parameters_layout.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )

        self.distribution_combo = QComboBox(self)
        self.distribution_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.distribution_combo.setMinimumContentsLength(10)
        for value, label in DISTRIBUTIONS:
            self.distribution_combo.addItem(label, value)
        self.distribution_combo.setToolTip(
            "Distribución espacial de obstáculos aislantes en el dominio."
        )
        self.distribution_combo.currentIndexChanged.connect(
            self._on_distribution_changed
        )
        parameters_layout.addRow("Obstáculos", self.distribution_combo)

        density_container = QWidget(self)
        density_layout = QHBoxLayout(density_container)
        density_layout.setContentsMargins(0, 0, 0, 0)
        density_layout.setSpacing(6)
        self.density_slider = QSlider(Qt.Orientation.Horizontal, density_container)
        self.density_slider.setRange(0, 1000)  # 0.1 % de resolucion
        self.density_slider.setSingleStep(50)  # 5 %
        self.density_slider.setPageStep(100)
        self.density_slider.setToolTip("Fracción del volumen ocupada por obstáculos.")
        self.density_spin = QDoubleSpinBox(density_container)
        self.density_spin.setRange(0.0, 100.0)
        self.density_spin.setDecimals(1)
        self.density_spin.setSingleStep(5.0)
        self.density_spin.setSuffix(" %")
        self.density_spin.setFixedWidth(76)
        self.density_slider.valueChanged.connect(self._on_density_slider_changed)
        self.density_spin.valueChanged.connect(self._on_density_spin_changed)
        density_layout.addWidget(self.density_slider, 1)
        density_layout.addWidget(self.density_spin, 0)
        parameters_layout.addRow("Densidad", density_container)

        self.seed_spin = QSpinBox(self)
        self.seed_spin.setRange(0, 2_147_483_647)
        self.seed_spin.setValue(DEFAULT_SEED)
        self.seed_spin.setToolTip(
            "Semilla reproducible para distribuciones aleatorias o agrupadas."
        )
        self.seed_spin.valueChanged.connect(self._on_seed_changed)
        parameters_layout.addRow("Semilla", self.seed_spin)

        self.max_time_spin = QDoubleSpinBox(self)
        self.max_time_spin.setRange(0.0001, 1_000_000.0)
        self.max_time_spin.setDecimals(4)
        self.max_time_spin.setSingleStep(0.05)
        self.max_time_spin.setSuffix(" s")
        self.max_time_spin.setToolTip("Tiempo físico máximo de la simulación.")
        self.max_time_spin.valueChanged.connect(self._on_max_time_changed)
        parameters_layout.addRow("Tiempo máximo", self.max_time_spin)
        root.addLayout(parameters_layout)

        root.addWidget(_separator(self))

        # --------------------------------------------------- opciones avanzadas
        self.advanced_section = CollapsibleSection("Opciones avanzadas (malla)", self)
        grid_layout = QFormLayout()
        grid_layout.setContentsMargins(0, 0, 0, 0)
        grid_layout.setHorizontalSpacing(8)
        grid_layout.setVerticalSpacing(6)
        grid_layout.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        self.nx_spin = QSpinBox(self.advanced_section.content)
        self.ny_spin = QSpinBox(self.advanced_section.content)
        self.nz_spin = QSpinBox(self.advanced_section.content)
        for spin, label in (
            (self.nx_spin, "Nx (eje X)"),
            (self.ny_spin, "Ny (eje Y)"),
            (self.nz_spin, "Nz (eje Z)"),
        ):
            spin.setRange(1, 512)
            spin.setValue(25)
            spin.setMaximumWidth(86)
            spin.setToolTip("Número de celdas de la malla en este eje.")
            spin.valueChanged.connect(self._on_grid_changed)
            grid_layout.addRow(label, spin)
        self.advanced_section.content_layout.addLayout(grid_layout)

        hot_title = QLabel("Región caliente inicial (celdas)", self.advanced_section.content)
        hot_title.setStyleSheet(
            f"color: {PALETTE['text_muted']}; font-size: 10px; font-weight: 600;"
        )
        self.advanced_section.content_layout.addWidget(hot_title)
        hot_layout = QFormLayout()
        hot_layout.setContentsMargins(0, 0, 0, 0)
        hot_layout.setHorizontalSpacing(8)
        hot_layout.setVerticalSpacing(6)
        hot_layout.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        self.hot_region_x_spin = QSpinBox(self.advanced_section.content)
        self.hot_region_y_spin = QSpinBox(self.advanced_section.content)
        self.hot_region_z_spin = QSpinBox(self.advanced_section.content)
        for axis, spin in zip(
            ("X", "Y", "Z"),
            (
                self.hot_region_x_spin,
                self.hot_region_y_spin,
                self.hot_region_z_spin,
            ),
        ):
            spin.setRange(1, 512)
            spin.setValue(5)
            spin.setMaximumWidth(86)
            spin.setToolTip(
                f"Número de celdas de la región caliente en {axis}; la región "
                "permanece centrada en el dominio."
            )
            spin.valueChanged.connect(self._on_hot_region_changed)
            hot_layout.addRow(f"Tamaño {axis}", spin)
        self.advanced_section.content_layout.addLayout(hot_layout)

        self.maintain_hot_temperature_checkbox = QCheckBox(
            "Mantener temperatura de la región caliente",
            self.advanced_section.content,
        )
        self.maintain_hot_temperature_checkbox.setChecked(False)
        self.maintain_hot_temperature_checkbox.setStyleSheet("font-size: 10px;")
        self.maintain_hot_temperature_checkbox.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        self.maintain_hot_temperature_checkbox.setToolTip(
            "Si está activa, las celdas de la región caliente mantienen su "
            "temperatura inicial durante toda la simulación como fuente térmica "
            "permanente. La conservación de energía y la difusividad efectiva "
            "no son aplicables en este modo."
        )
        self.maintain_hot_temperature_checkbox.toggled.connect(
            self._on_maintain_hot_toggled
        )
        self.advanced_section.content_layout.addWidget(
            self.maintain_hot_temperature_checkbox
        )
        # Alias breves de los controles avanzados.
        self.hot_x_spin = self.hot_region_x_spin
        self.hot_y_spin = self.hot_region_y_spin
        self.hot_z_spin = self.hot_region_z_spin
        self.maintain_hot_checkbox = self.maintain_hot_temperature_checkbox

        self.grid_info_label = QLabel(self.advanced_section.content)
        self.grid_info_label.setWordWrap(True)
        self.grid_info_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.grid_info_label.setStyleSheet(
            f"color: {PALETTE['text_muted']}; font-size: 11px;"
        )
        self.advanced_section.content_layout.addWidget(self.grid_info_label)
        root.addWidget(self.advanced_section)

        # ------------------------------------------- condiciones fisicas fijas
        self.physical_section = CollapsibleSection("Condiciones físicas", self)
        self.physical_summary_label = QLabel(self.physical_section.content)
        self.physical_summary_label.setWordWrap(True)
        self.physical_summary_label.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.physical_summary_label.setStyleSheet(
            f"color: {PALETTE['text_muted']}; font-size: 11px;"
        )
        self.physical_section.content_layout.addWidget(self.physical_summary_label)
        root.addWidget(self.physical_section)

        self.source_indicator = QLabel(
            "● Fuente térmica permanente activa", self
        )
        self.source_indicator.setObjectName("sourceBadge")
        self.source_indicator.setWordWrap(True)
        self.source_indicator.setToolTip(
            "La región caliente mantiene su temperatura inicial en cada "
            "iteración física. La conservación de energía térmica y la "
            "difusividad efectiva no son aplicables; esta configuración no "
            "forma parte del diseño experimental oficial."
        )
        self.source_indicator.setVisible(False)
        root.addWidget(self.source_indicator)

        root.addStretch(1)
        root.addWidget(_separator(self))

        # ------------------------------------------------------------ accion
        self.prepare_button = QPushButton("  Preparar simulación", self)
        self.prepare_button.setObjectName("primaryButton")
        self.prepare_button.setIcon(svg_icon("prepare", color="#FFFFFF", size=16))
        self.prepare_button.setIconSize(QSize(16, 16))
        self.prepare_button.setDefault(True)
        self.prepare_button.setToolTip(
            "Valida la configuración con I2 y prepara la sesión en t = 0."
        )
        self.prepare_button.clicked.connect(self.prepare_requested.emit)
        root.addWidget(self.prepare_button)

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

    def _on_hot_region_changed(self, _value: int) -> None:
        self.hot_region_changed.emit(
            int(self.hot_region_x_spin.value()),
            int(self.hot_region_y_spin.value()),
            int(self.hot_region_z_spin.value()),
        )

    def _on_maintain_hot_toggled(self, checked: bool) -> None:
        self._update_source_indicator(bool(checked))
        self.maintain_hot_changed.emit(bool(checked))

    def _update_source_indicator(self, active: bool) -> None:
        self.source_indicator.setVisible(bool(active))

    def _update_hot_region_limits(self, grid_values: Sequence[int]) -> None:
        for spin, limit in zip(
            (
                self.hot_region_x_spin,
                self.hot_region_y_spin,
                self.hot_region_z_spin,
            ),
            grid_values,
        ):
            maximum = max(1, int(limit))
            spin.setMaximum(maximum)
            if spin.value() > maximum:
                spin.setValue(maximum)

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
            self.hot_region_x_spin,
            self.hot_region_y_spin,
            self.hot_region_z_spin,
            self.maintain_hot_temperature_checkbox,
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
            self._update_hot_region_limits(grid_values)

            dx: float | None = None
            size_raw = domain.get("domain_size")
            if isinstance(size_raw, (list, tuple)) and len(size_raw) == 3:
                parsed_size = [_safe_float(value) for value in size_raw]
                if all(value is not None and value > 0.0 for value in parsed_size):
                    dx = float(parsed_size[0]) / float(grid_values[0])
            initial = config.get("initial_conditions")
            initial = initial if isinstance(initial, Mapping) else {}
            region = initial.get("hot_region_size")
            region_cells = [5, 5, 5]
            if (
                dx is not None
                and isinstance(region, (list, tuple))
                and len(region) == 3
            ):
                parsed_region = [_safe_float(value) for value in region]
                if all(value is not None and value > 0.0 for value in parsed_region):
                    region_cells = [
                        max(1, int(round(float(value) / dx)))
                        for value in parsed_region
                        if value is not None
                    ]
            for spin, count, limit in zip(
                (
                    self.hot_region_x_spin,
                    self.hot_region_y_spin,
                    self.hot_region_z_spin,
                ),
                region_cells,
                grid_values,
            ):
                spin.setValue(max(1, min(int(count), max(1, int(limit)))))
            maintain = initial.get(
                "maintain_hot_temperature",
                config.get("maintain_hot_temperature", False),
            )
            maintain_active = bool(maintain) if isinstance(maintain, bool) else False
            self.maintain_hot_temperature_checkbox.setChecked(maintain_active)
            self._update_source_indicator(maintain_active)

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
            self.hot_region_x_spin,
            self.hot_region_y_spin,
            self.hot_region_z_spin,
            self.maintain_hot_temperature_checkbox,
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
                region_text = " × ".join(
                    f"{value:g} m" for value in values if value is not None
                )
        region_cells_text = ""
        if (
            isinstance(region, (list, tuple))
            and len(region) == 3
            and isinstance(grid, list)
            and isinstance(size, list)
        ):
            dx_text = size[0] / grid[0]
            cells = [
                max(1, int(round(float(value) / dx_text)))
                for value in region
                if _safe_float(value) is not None
            ]
            if len(cells) == 3:
                region_cells_text = (
                    " (" + " × ".join(str(count) for count in cells) + " celdas)"
                )
        maintain_raw = initial.get(
            "maintain_hot_temperature",
            config.get("maintain_hot_temperature", False),
        )
        maintain_text = (
            "permanente (fuente térmica fija)"
            if isinstance(maintain_raw, bool) and maintain_raw
            else "solo condición inicial"
        )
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
            f"Región caliente: {region_text}{region_cells_text} · "
            f"Fuente: {maintain_text}"
        )


class VisualizationControlBar(QWidget):
    """Controles compactos de visualización, separados de los parámetros físicos.

    Emite eventos para que el visor los aplique; modificar estos controles no
    toca la configuración física ni la sesión preparada.
    """

    opacity_changed = Signal(float)
    display_mode_changed = Signal(str)
    obstacle_opacity_changed = Signal(float)
    obstacles_visibility_changed = Signal(bool)
    thermal_behavior_changed = Signal(str)
    thermal_sensitivity_changed = Signal(float)
    view_mode_changed = Signal(str)
    slice_index_changed = Signal(int)
    grid_visibility_changed = Signal(bool)
    config_visibility_changed = Signal(bool)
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
        self._view_mode = "full"
        self._display_mode = DEFAULT_DISPLAY_MODE
        self._thermal_behavior = DEFAULT_THERMAL_BEHAVIOR
        self._thermal_sensitivity = 1.0
        self._obstacle_opacity = DEFAULT_OBSTACLE_OPACITY
        self._obstacles_available = False
        self._grid_visible = True
        self._config_visible = True
        self.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum
        )
        self.setMinimumWidth(0)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 2)
        layout.setSpacing(3)

        # ------------------------------------------- fila 1: cámara y vistas
        top_row = QHBoxLayout()
        top_row.setSpacing(4)

        self.camera_controls = QWidget(self)
        camera_layout = QHBoxLayout(self.camera_controls)
        camera_layout.setContentsMargins(0, 0, 0, 0)
        camera_layout.setSpacing(3)

        def icon_button(
            icon_name: str, tooltip: str, *, checkable: bool = False
        ) -> QToolButton:
            button = QToolButton(self.camera_controls)
            button.setObjectName("iconButton")
            button.setIcon(svg_icon(icon_name, size=15))
            button.setIconSize(QSize(15, 15))
            button.setFixedSize(26, 26)
            button.setToolTip(tooltip)
            button.setCheckable(checkable)
            return button

        self.rotate_left_button = icon_button(
            "rotate-left", "Rotar la cámara a la izquierda"
        )
        self.rotate_right_button = icon_button(
            "rotate-right", "Rotar la cámara a la derecha"
        )
        self.zoom_in_button = icon_button("zoom-in", "Acercar la cámara")
        self.zoom_out_button = icon_button("zoom-out", "Alejar la cámara")
        self.reset_camera_button = icon_button(
            "home", "Restablecer la vista inicial de la cámara"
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
        for button in (
            self.rotate_left_button,
            self.rotate_right_button,
            self.zoom_in_button,
            self.zoom_out_button,
            self.reset_camera_button,
        ):
            camera_layout.addWidget(button)
        top_row.addWidget(self.camera_controls)
        top_row.addWidget(_separator(self, vertical=True))

        # Botones compactos de vista 3D / XY / XZ / YZ.
        self.view_buttons: dict[str, QToolButton] = {}
        self.view_button_group = QButtonGroup(self)
        self.view_button_group.setExclusive(True)
        for mode, short_label, description in VIEW_MODES:
            button = QToolButton(self)
            button.setObjectName("viewButton")
            button.setText(short_label)
            button.setCheckable(True)
            button.setFixedHeight(26)
            button.setToolTip(
                description
                + (" (vista tridimensional)" if mode == "full" else " (corte interno)")
            )
            button.clicked.connect(
                lambda _checked=False, value=mode: self._on_view_button_clicked(
                    value
                )
            )
            self.view_buttons[mode] = button
            self.view_button_group.addButton(button)
            top_row.addWidget(button)
        self.view_3d_button = self.view_buttons["full"]
        self.view_xy_button = self.view_buttons["XY"]
        self.view_xz_button = self.view_buttons["XZ"]
        self.view_yz_button = self.view_buttons["YZ"]
        self.view_3d_button.setChecked(True)

        # Combo oculto conservado por compatibilidad de API/pruebas heredadas.
        self.view_combo = QComboBox(self)
        self.view_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.view_combo.setMinimumContentsLength(6)
        for _, _, description in VIEW_MODES:
            value = {"Vista 3D": "full", "Corte XY": "XY", "Corte XZ": "XZ", "Corte YZ": "YZ"}[
                description
            ]
            self.view_combo.addItem(description, value)
        self.view_combo.currentIndexChanged.connect(self._on_view_combo_changed)
        self.view_combo.setVisible(False)

        top_row.addWidget(_separator(self, vertical=True))
        self.slice_label = QLabel("", self)
        self.slice_label.setStyleSheet(
            f"color: {PALETTE['text_muted']}; font-size: 10px;"
        )
        self.slice_label.setSizePolicy(
            QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred
        )
        self.slice_label.setVisible(False)
        top_row.addWidget(self.slice_label)
        self.slice_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.slice_slider.setRange(0, 0)
        self.slice_slider.setEnabled(False)
        self.slice_slider.setMinimumWidth(64)
        self.slice_slider.setMaximumWidth(150)
        self.slice_slider.setToolTip("Desplace para recorrer el plano de corte.")
        self.slice_slider.valueChanged.connect(self._on_slice_changed)
        self.slice_slider.setVisible(False)
        top_row.addWidget(self.slice_slider)
        top_row.addStretch(1)

        self.grid_toggle_button = icon_button(
            "grid", "Mostrar u ocultar cuadrícula de referencia", checkable=True
        )
        self.grid_toggle_button.setChecked(True)
        self.grid_toggle_button.setAccessibleName("Cuadrícula")
        self.grid_toggle_button.setToolTip(
            "Mostrar u ocultar la cuadrícula (el indicador XYZ permanece visible)"
        )
        self.grid_toggle_button.toggled.connect(self._on_grid_toggled)
        top_row.addWidget(self.grid_toggle_button)

        self.config_toggle_button = icon_button(
            "sidebar", "Mostrar u ocultar panel de configuración (Ctrl+B)", checkable=True
        )
        self.config_toggle_button.setChecked(True)
        self.config_toggle_button.setAccessibleName("Panel de configuración")
        self.config_toggle_button.setToolTip(
            "Mostrar u ocultar el panel de configuración (Ctrl+B)"
        )
        self.config_toggle_button.toggled.connect(self._on_config_toggled)
        top_row.addWidget(self.config_toggle_button)

        self.metrics_button = icon_button(
            "metrics", "Mostrar u ocultar panel de métricas (Ctrl+M)", checkable=True
        )
        self.metrics_button.setChecked(True)
        self.metrics_button.setAccessibleName("Panel de métricas")
        self.metrics_button.toggled.connect(self._on_metrics_toggled)
        top_row.addWidget(self.metrics_button)
        layout.addLayout(top_row)

        # ---------------------- fila 2: modo, controles del modo y obstáculos
        appearance_row = QHBoxLayout()
        appearance_row.setSpacing(5)
        mode_caption = QLabel("Modo", self)
        mode_caption.setStyleSheet(f"color: {PALETTE['text_muted']}; font-size: 10px;")
        appearance_row.addWidget(mode_caption)
        self.display_mode_combo = QComboBox(self)
        self.display_mode_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.display_mode_combo.setMinimumContentsLength(7)
        self.opacity_mode_combo = self.display_mode_combo  # alias legible
        for value, label in DISPLAY_MODES:
            self.display_mode_combo.addItem(label, value)
        initial_mode_index = self.display_mode_combo.findData(self._display_mode)
        if initial_mode_index >= 0:
            self.display_mode_combo.setCurrentIndex(initial_mode_index)
        self.display_mode_combo.setToolTip(
            "Sólido: opacidad uniforme. Transparente: opacidad global ajustable. "
            "Térmico: transparencia según la temperatura."
        )
        self.display_mode_combo.currentIndexChanged.connect(
            self._on_display_mode_changed
        )
        appearance_row.addWidget(self.display_mode_combo)

        # Controles del modo transparente (visibles solo en ese modo).
        self.transparent_controls = QWidget(self)
        transparent_layout = QHBoxLayout(self.transparent_controls)
        transparent_layout.setContentsMargins(3, 0, 0, 0)
        transparent_layout.setSpacing(4)
        self.opacity_caption = QLabel("Opacidad", self.transparent_controls)
        self.opacity_caption.setStyleSheet(
            f"color: {PALETTE['text_muted']}; font-size: 10px;"
        )
        self.opacity_slider = QSlider(
            Qt.Orientation.Horizontal, self.transparent_controls
        )
        self.opacity_slider.setRange(0, 100)
        self.opacity_slider.setValue(100)
        self.opacity_slider.setMinimumWidth(72)
        self.opacity_slider.setToolTip(
            "Opacidad global de las celdas libres en modo transparente."
        )
        self.opacity_label = QLabel("100 %", self.transparent_controls)
        self.opacity_label.setStyleSheet(f"color: {PALETTE['text_muted']};")
        self.opacity_label.setMinimumWidth(36)
        self.opacity_slider.valueChanged.connect(self._on_opacity_changed)
        transparent_layout.addWidget(self.opacity_caption)
        transparent_layout.addWidget(self.opacity_slider, 1)
        transparent_layout.addWidget(self.opacity_label)
        appearance_row.addWidget(self.transparent_controls)

        # Controles del modo térmico (misma fila, visibles solo en térmico).
        self.thermal_controls = QWidget(self)
        thermal_layout = QHBoxLayout(self.thermal_controls)
        thermal_layout.setContentsMargins(3, 0, 0, 0)
        thermal_layout.setSpacing(4)
        self.thermal_behavior_combo = QComboBox(self.thermal_controls)
        self.thermal_behavior_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.thermal_behavior_combo.setMinimumContentsLength(7)
        for value, label in THERMAL_BEHAVIORS:
            self.thermal_behavior_combo.addItem(label, value)
        initial_behavior_index = self.thermal_behavior_combo.findData(
            self._thermal_behavior
        )
        if initial_behavior_index >= 0:
            self.thermal_behavior_combo.setCurrentIndex(initial_behavior_index)
        self.thermal_behavior_combo.setToolTip(
            "Absoluto usa el intervalo térmico inicial; adaptativo usa el contraste "
            "actual del campo con suavizado temporal y umbral de ruido."
        )
        self.thermal_behavior_combo.currentIndexChanged.connect(
            self._on_thermal_behavior_changed
        )
        thermal_layout.addWidget(self.thermal_behavior_combo)
        sensitivity_caption = QLabel("Sens.", self.thermal_controls)
        sensitivity_caption.setStyleSheet(
            f"color: {PALETTE['text_muted']}; font-size: 10px;"
        )
        sensitivity_caption.setToolTip(
            "Sensibilidad de la opacidad térmica (100 % = referencia)."
        )
        thermal_layout.addWidget(sensitivity_caption)
        self.sensitivity_slider = QSlider(
            Qt.Orientation.Horizontal, self.thermal_controls
        )
        self.sensitivity_slider.setRange(25, 400)
        self.sensitivity_slider.setValue(100)
        self.sensitivity_slider.setMinimumWidth(64)
        self.sensitivity_slider.setToolTip(
            "Ajusta qué diferencias de temperatura resultan visibles en la "
            "opacidad térmica (100 % = referencia)."
        )
        self.sensitivity_slider.valueChanged.connect(
            self._on_thermal_sensitivity_changed
        )
        thermal_layout.addWidget(self.sensitivity_slider, 1)
        self.sensitivity_label = QLabel("100 %", self.thermal_controls)
        self.sensitivity_label.setStyleSheet(
            f"color: {PALETTE['text_muted']};"
        )
        self.sensitivity_label.setMinimumWidth(38)
        thermal_layout.addWidget(self.sensitivity_label)
        self.thermal_mode_badge = QLabel("Adaptativo", self.thermal_controls)
        self.thermal_mode_badge.setObjectName("mutedLabel")
        self.thermal_mode_badge.setToolTip(
            "Indica el comportamiento de transparencia térmica activo."
        )
        thermal_layout.addWidget(self.thermal_mode_badge)
        appearance_row.addWidget(self.thermal_controls)

        appearance_row.addWidget(_separator(self, vertical=True))
        self.obstacles_checkbox = QCheckBox("Obstáculos", self)
        self.obstacles_checkbox.setChecked(True)
        self.obstacles_checkbox.setToolTip(
            "Mostrar u ocultar obstáculos. Representan regiones sin temperatura física."
        )
        self.obstacles_checkbox.toggled.connect(self._on_obstacles_toggled)
        appearance_row.addWidget(self.obstacles_checkbox)
        self.obstacle_opacity_label_title = QLabel("Opac.", self)
        self.obstacle_opacity_label_title.setStyleSheet(
            f"color: {PALETTE['text_muted']}; font-size: 10px;"
        )
        self.obstacle_opacity_label_title.setToolTip(
            "Opacidad independiente de los obstáculos"
        )
        appearance_row.addWidget(self.obstacle_opacity_label_title)
        self.obstacle_opacity_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.obstacle_opacity_slider.setRange(0, 100)
        self.obstacle_opacity_slider.setValue(
            int(round(self._obstacle_opacity * 100.0))
        )
        self.obstacle_opacity_slider.setMinimumWidth(64)
        self.obstacle_opacity_slider.setToolTip(
            "Opacidad independiente de los obstáculos (no depende del campo térmico)."
        )
        self.obstacle_opacity_slider.valueChanged.connect(
            self._on_obstacle_opacity_changed
        )
        appearance_row.addWidget(self.obstacle_opacity_slider, 1)
        self.obstacle_opacity_label = QLabel(
            f"{int(round(self._obstacle_opacity * 100.0))} %", self
        )
        self.obstacle_opacity_label.setStyleSheet(
            f"color: {PALETTE['text_muted']};"
        )
        self.obstacle_opacity_label.setMinimumWidth(36)
        appearance_row.addWidget(self.obstacle_opacity_label)
        appearance_row.addStretch(1)
        layout.addLayout(appearance_row)

        self._update_thermal_badge()
        self._update_mode_controls()
        self.set_available(False)

    @property
    def slice_axis(self) -> str | None:
        return self._slice_axis

    @property
    def slice_dimension(self) -> int | None:
        return self._slice_dimension

    @property
    def display_mode(self) -> str:
        return self._display_mode

    @property
    def thermal_behavior(self) -> str:
        return self._thermal_behavior

    @property
    def thermal_sensitivity(self) -> float:
        return self._thermal_sensitivity

    @property
    def obstacle_opacity(self) -> float:
        return self._obstacle_opacity

    @property
    def grid_visible(self) -> bool:
        return bool(self._grid_visible)

    @property
    def config_visible(self) -> bool:
        return bool(self._config_visible)

    @property
    def obstacles_available(self) -> bool:
        return bool(self._obstacles_available)

    def current_view_mode(self) -> str:
        return self._view_mode

    # ------------------------------------------------------------- eventos
    def _on_opacity_changed(self, value: int) -> None:
        self.opacity_label.setText(f"{int(value)} %")
        if self._syncing:
            return
        self.opacity_changed.emit(float(value) / 100.0)

    def _on_display_mode_changed(self, _index: int) -> None:
        mode = str(self.display_mode_combo.currentData() or "solid")
        self._display_mode = mode
        self._update_mode_controls()
        if self._syncing:
            return
        self.display_mode_changed.emit(mode)

    def _on_obstacles_toggled(self, checked: bool) -> None:
        self._update_obstacle_controls()
        if self._syncing:
            return
        self.obstacles_visibility_changed.emit(bool(checked))

    def _on_obstacle_opacity_changed(self, value: int) -> None:
        self.obstacle_opacity_label.setText(f"{int(value)} %")
        self._obstacle_opacity = float(value) / 100.0
        if self._syncing:
            return
        self.obstacle_opacity_changed.emit(self._obstacle_opacity)

    def _on_thermal_behavior_changed(self, _index: int) -> None:
        behavior = str(self.thermal_behavior_combo.currentData() or "absolute")
        self._thermal_behavior = behavior
        self._update_thermal_badge()
        if self._syncing:
            return
        self.thermal_behavior_changed.emit(behavior)

    def _on_thermal_sensitivity_changed(self, value: int) -> None:
        self._thermal_sensitivity = float(value) / 100.0
        self.sensitivity_label.setText(f"{int(value)} %")
        if self._syncing:
            return
        self.thermal_sensitivity_changed.emit(self._thermal_sensitivity)

    def _on_view_button_clicked(self, mode: str) -> None:
        if self._syncing:
            return
        self._view_mode = str(mode)
        self._sync_view_compat()
        self._update_slice_visibility()
        self.view_mode_changed.emit(self._view_mode)

    def _on_view_combo_changed(self, _index: int) -> None:
        if self._syncing:
            return
        mode = str(self.view_combo.currentData() or "full")
        self._view_mode = mode
        self._sync_view_buttons()
        self._update_slice_visibility()
        self.view_mode_changed.emit(mode)

    def _on_slice_changed(self, value: int) -> None:
        if self._syncing:
            return
        self.slice_index_changed.emit(int(value))

    def _on_grid_toggled(self, checked: bool) -> None:
        self._grid_visible = bool(checked)
        if self._syncing:
            return
        self.grid_visibility_changed.emit(self._grid_visible)

    def _on_config_toggled(self, checked: bool) -> None:
        self._config_visible = bool(checked)
        if self._syncing:
            return
        self.config_visibility_changed.emit(self._config_visible)

    def _on_metrics_toggled(self, checked: bool) -> None:
        if self._syncing:
            return
        self.metrics_visibility_changed.emit(bool(checked))

    def _sync_view_compat(self) -> None:
        index = self.view_combo.findData(self._view_mode)
        if index < 0:
            index = 0
        previous = self._syncing
        self._syncing = True
        try:
            self.view_combo.setCurrentIndex(index)
        finally:
            self._syncing = previous

    def _sync_view_buttons(self) -> None:
        button = self.view_buttons.get(self._view_mode)
        if button is not None:
            previous = self._syncing
            self._syncing = True
            try:
                button.setChecked(True)
            finally:
                self._syncing = previous

    def _update_slice_visibility(self) -> None:
        visible = self._slice_axis is not None and self._view_mode != "full"
        self.slice_label.setVisible(visible)
        self.slice_slider.setVisible(visible)

    def _update_thermal_badge(self) -> None:
        if self._thermal_behavior == "adaptive":
            self.thermal_mode_badge.setText("Adaptativo")
            self.thermal_mode_badge.setObjectName("adaptiveBadge")
            self.thermal_mode_badge.setToolTip(
                "La transparencia se adapta con suavizado al contraste térmico "
                "actual; la escala de colores permanece absoluta y fija. En "
                "campos uniformes no se amplifica el ruido numérico."
            )
        else:
            self.thermal_mode_badge.setText("Absoluto")
            self.thermal_mode_badge.setObjectName("mutedLabel")
            self.thermal_mode_badge.setToolTip(
                "La transparencia se calcula sobre el intervalo térmico inicial."
            )
        style = self.thermal_mode_badge.style()
        style.unpolish(self.thermal_mode_badge)
        style.polish(self.thermal_mode_badge)

    def _update_obstacle_controls(self) -> None:
        has_obstacles = self._available and self._obstacles_available
        self.obstacles_checkbox.setEnabled(has_obstacles)
        opacity_enabled = has_obstacles and self.obstacles_checkbox.isChecked()
        self.obstacle_opacity_slider.setEnabled(opacity_enabled)
        self.obstacle_opacity_label_title.setEnabled(opacity_enabled)
        self.obstacle_opacity_label.setEnabled(opacity_enabled)
        muted = PALETTE["text_muted"] if opacity_enabled else "#5E6875"
        self.obstacle_opacity_label_title.setStyleSheet(
            f"color: {muted}; font-size: 10px;"
        )
        self.obstacle_opacity_label.setStyleSheet(f"color: {muted};")
        if not self._obstacles_available:
            self.obstacles_checkbox.setToolTip(
                "La configuración actual no contiene obstáculos."
            )
        else:
            self.obstacles_checkbox.setToolTip(
                "Mostrar u ocultar obstáculos. Representan regiones sin temperatura física."
            )

    def _update_mode_controls(self) -> None:
        mode = self._display_mode
        self.transparent_controls.setVisible(mode == "transparent")
        self.thermal_controls.setVisible(mode == "thermal")
        self.opacity_slider.setEnabled(self._available and mode == "transparent")
        self.thermal_behavior_combo.setEnabled(
            self._available and mode == "thermal"
        )
        self.sensitivity_slider.setEnabled(self._available and mode == "thermal")
        self._update_thermal_badge()

    def set_metrics_visible(self, visible: bool) -> None:
        self._syncing = True
        try:
            self.metrics_button.setChecked(bool(visible))
        finally:
            self._syncing = False

    def set_grid_visible(self, visible: bool) -> None:
        self._grid_visible = bool(visible)
        self._syncing = True
        try:
            self.grid_toggle_button.setChecked(self._grid_visible)
        finally:
            self._syncing = False

    def set_config_visible(self, visible: bool) -> None:
        self._config_visible = bool(visible)
        self._syncing = True
        try:
            self.config_toggle_button.setChecked(self._config_visible)
        finally:
            self._syncing = False

    def set_obstacles_available(self, available: bool) -> None:
        self._obstacles_available = bool(available)
        self._update_obstacle_controls()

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
            self.display_mode_combo,
            self.view_combo,
            self.grid_toggle_button,
        ):
            widget.setEnabled(self._available)
        for button in self.view_buttons.values():
            button.setEnabled(self._available)
        self.config_toggle_button.setEnabled(True)
        self.metrics_button.setEnabled(True)
        self._update_mode_controls()
        self._update_obstacle_controls()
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

    def set_display_mode(self, mode: str) -> None:
        normalized = str(mode).strip().lower()
        index = self.display_mode_combo.findData(normalized)
        if index < 0:
            index = 0
        self._display_mode = str(self.display_mode_combo.itemData(index) or "solid")
        self._syncing = True
        try:
            self.display_mode_combo.setCurrentIndex(index)
            self._update_mode_controls()
        finally:
            self._syncing = False

    def set_obstacles_visible(self, visible: bool) -> None:
        self._syncing = True
        try:
            self.obstacles_checkbox.setChecked(bool(visible))
        finally:
            self._syncing = False
        self._update_obstacle_controls()

    def set_obstacle_opacity(self, value: float) -> None:
        percent = max(0, min(100, int(round(float(value) * 100.0))))
        self._obstacle_opacity = percent / 100.0
        self._syncing = True
        try:
            self.obstacle_opacity_slider.setValue(percent)
            self.obstacle_opacity_label.setText(f"{percent} %")
        finally:
            self._syncing = False

    def set_thermal_behavior(self, behavior: str) -> None:
        normalized = str(behavior).strip().lower()
        index = self.thermal_behavior_combo.findData(normalized)
        if index < 0:
            index = 0
        self._thermal_behavior = str(
            self.thermal_behavior_combo.itemData(index) or "absolute"
        )
        self._syncing = True
        try:
            self.thermal_behavior_combo.setCurrentIndex(index)
            self._update_thermal_badge()
        finally:
            self._syncing = False

    def set_thermal_sensitivity(self, value: float) -> None:
        percent = max(25, min(400, int(round(float(value) * 100.0))))
        self._thermal_sensitivity = percent / 100.0
        self._syncing = True
        try:
            self.sensitivity_slider.setValue(percent)
            self.sensitivity_label.setText(f"{percent} %")
        finally:
            self._syncing = False

    def set_view_mode(self, mode: str) -> None:
        normalized = str(mode)
        if normalized not in self.view_buttons:
            normalized = "full"
        self._view_mode = normalized
        self._syncing = True
        try:
            self._sync_view_buttons()
            index = self.view_combo.findData(normalized)
            if index >= 0:
                self.view_combo.setCurrentIndex(index)
            self._update_slice_visibility()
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
                self._update_slice_visibility()
                self.slice_label.setText("")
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
            self._update_slice_visibility()
            normal = {"XY": "Z", "XZ": "Y", "YZ": "X"}[axis_text]
            self.slice_label.setText(f"{normal}: {position} / {dim - 1}")
            self.slice_label.setToolTip(
                f"Corte {axis_text}; eje normal {normal}; índice {position}."
            )
        finally:
            self._syncing = False

    def update_slice_label(self, axis: str, index: int, dimension: int) -> None:
        """Actualiza solo el texto del corte sin realimentar señales."""
        normal = {"XY": "Z", "XZ": "Y", "YZ": "X"}[axis.upper()]
        self.slice_label.setText(f"{normal}: {index} / {dimension - 1}")
        self.slice_label.setToolTip(
            f"Corte {axis.upper()}; eje normal {normal}; índice {index}."
        )


class SimulationControlPanel(QFrame):
    """Barra de reproducción compacta bajo el visor (V0.9.1).

    Sustituye los botones independientes de inicio/pausa/reanudación por un
    único botón dinámico. Mantiene las restricciones de estado del controlador.
    """

    play_pause_requested = Signal()
    # Señales heredadas conservadas para compatibilidad de integraciones.
    start_requested = Signal()
    pause_requested = Signal()
    resume_requested = Signal()
    step_requested = Signal()
    reset_requested = Signal()
    speed_changed = Signal(float)
    export_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("playbackBar")
        self._state = STATE_UNPREPARED
        self._syncing = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(4)

        row1 = QHBoxLayout()
        row1.setSpacing(6)

        self.restart_button = QToolButton(self)
        self.restart_button.setIcon(svg_icon("restart", size=16))
        self.restart_button.setIconSize(QSize(16, 16))
        self.restart_button.setFixedSize(30, 30)
        self.restart_button.setToolTip(
            "Reiniciar simulación: recuperar las condiciones iniciales exactas"
        )
        self.restart_button.clicked.connect(self.reset_requested.emit)
        row1.addWidget(self.restart_button)

        self.play_pause_button = QToolButton(self)
        self.play_pause_button.setObjectName("playButton")
        self.play_pause_button.setIcon(svg_icon("play", color="#FFFFFF", size=17))
        self.play_pause_button.setIconSize(QSize(17, 17))
        self.play_pause_button.setFixedSize(36, 36)
        self.play_pause_button.setToolTip("Iniciar simulación")
        self.play_pause_button.clicked.connect(self._on_play_pause_clicked)
        row1.addWidget(self.play_pause_button)

        self.step_button = QToolButton(self)
        self.step_button.setIcon(svg_icon("step", size=16))
        self.step_button.setIconSize(QSize(16, 16))
        self.step_button.setFixedSize(30, 30)
        self.step_button.setToolTip("Avanzar un paso (una iteración)")
        self.step_button.clicked.connect(self.step_requested.emit)
        row1.addWidget(self.step_button)

        row1.addWidget(_separator(self, vertical=True))
        speed_caption = QLabel("Velocidad", self)
        speed_caption.setStyleSheet(f"color: {PALETTE['text_muted']}; font-size: 11px;")
        row1.addWidget(speed_caption)
        self.speed_combo = QComboBox(self)
        for factor in SPEED_FACTORS:
            text = f"{factor:g}×"
            self.speed_combo.addItem(text, float(factor))
        default_index = self.speed_combo.findData(float(DEFAULT_SPEED))
        if default_index >= 0:
            self.speed_combo.setCurrentIndex(default_index)
        self.speed_combo.setFixedWidth(70)
        self.speed_combo.setToolTip(
            "Modifica la frecuencia de avance visual; no altera simulation.dt."
        )
        self.speed_combo.currentIndexChanged.connect(self._on_speed_changed)
        row1.addWidget(self.speed_combo)

        row1.addStretch(1)
        self.export_button = QToolButton(self)
        self.export_button.setIcon(svg_icon("export", size=15))
        self.export_button.setIconSize(QSize(15, 15))
        self.export_button.setText("Exportar")
        self.export_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.export_button.setToolTip(
            "Exportar resultados de la simulación interactiva (solo al finalizar)"
        )
        self.export_button.clicked.connect(self.export_requested.emit)
        row1.addWidget(self.export_button)
        layout.addLayout(row1)

        self.progress_bar = QProgressBar(self)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(8)
        layout.addWidget(self.progress_bar)

        info_row = QHBoxLayout()
        info_row.setSpacing(6)
        time_caption = QLabel("Tiempo", self)
        time_caption.setStyleSheet(f"color: {PALETTE['text_muted']}; font-size: 10px;")
        info_row.addWidget(time_caption)
        self.time_label = QLabel("—", self)
        self.time_label.setStyleSheet(
            f"color: {PALETTE['text']}; font-size: 11px; font-weight: 600;"
        )
        info_row.addWidget(self.time_label)
        info_row.addStretch(1)
        self.progress_label = QLabel("—", self)
        self.progress_label.setStyleSheet(
            f"color: {PALETTE['text_muted']}; font-size: 10px;"
        )
        info_row.addWidget(self.progress_label)
        iteration_caption = QLabel("Iteración", self)
        iteration_caption.setStyleSheet(
            f"color: {PALETTE['text_muted']}; font-size: 10px;"
        )
        info_row.addWidget(iteration_caption)
        self.iteration_label = QLabel("—", self)
        self.iteration_label.setStyleSheet(
            f"color: {PALETTE['text']}; font-size: 11px; font-weight: 600;"
        )
        info_row.addWidget(self.iteration_label)
        layout.addLayout(info_row)

        # Alias de compatibilidad: visualmente existe un unico boton dinamico.
        self.reset_button = self.restart_button
        self.start_button = self.play_pause_button
        self.pause_button = self.play_pause_button
        self.resume_button = self.play_pause_button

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

    def _on_play_pause_clicked(self) -> None:
        if self._state == STATE_PREPARED:
            self.start_requested.emit()
        elif self._state == STATE_RUNNING:
            self.pause_requested.emit()
        elif self._state == STATE_PAUSED:
            self.resume_requested.emit()
        self.play_pause_requested.emit()

    def set_state(self, state: str) -> None:
        """Actualiza el botón dinámico y habilita controles según el estado."""
        self._state = str(state)
        can_toggle = state in (STATE_PREPARED, STATE_RUNNING, STATE_PAUSED)
        self.play_pause_button.setEnabled(can_toggle)
        if state == STATE_RUNNING:
            self.play_pause_button.setIcon(
                svg_icon("pause", color="#FFFFFF", size=17)
            )
            self.play_pause_button.setToolTip("Pausar simulación")
            self.play_pause_button.setAccessibleName("Pausar simulación")
        elif state == STATE_PAUSED:
            self.play_pause_button.setIcon(
                svg_icon("play", color="#FFFFFF", size=17)
            )
            self.play_pause_button.setToolTip("Reanudar simulación")
            self.play_pause_button.setAccessibleName("Reanudar simulación")
        else:
            self.play_pause_button.setIcon(
                svg_icon("play", color="#FFFFFF", size=17)
            )
            self.play_pause_button.setToolTip("Iniciar simulación")
            self.play_pause_button.setAccessibleName("Iniciar simulación")
        self.step_button.setEnabled(state in (STATE_PREPARED, STATE_PAUSED))
        self.restart_button.setEnabled(
            state in (STATE_PREPARED, STATE_RUNNING, STATE_PAUSED, STATE_FINISHED)
        )
        self.export_button.setEnabled(state == STATE_FINISHED)
        # La velocidad puede prepararse antes de iniciar y cambiarse en marcha.
        self.speed_combo.setEnabled(True)
