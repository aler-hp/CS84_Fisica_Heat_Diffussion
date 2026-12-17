"""Ventana principal de la GUI interactiva de I4 (V0.6–V0.9.1, PySide6 + PyVistaQt).

Estructura en tres regiones redimensionables mediante ``QSplitter``:
- panel izquierdo: configuración de la simulación;
- panel central: visor tridimensional PyVista/PyVistaQt y barra de reproducción;
- panel derecho: métricas y gráficas temporales.

Una barra de estado compacta muestra estado, validación y procedencia de
dependencias; el registro de mensajes se expande bajo demanda y los errores
críticos permanecen visibles en una alerta. La ventana solo orquesta widgets y
eventos: toda la configuración, validación y preparación se delega en
:class:`gui.controller.GuiController`.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from time import perf_counter
from typing import Any

from PySide6.QtCore import QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QScrollArea,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .controller import (
    STATE_FINISHED,
    STATE_PAUSED,
    STATE_PREPARED,
    STATE_RUNNING,
    STATE_UNPREPARED,
    GuiController,
)
from .controls import ConfigurationPanel, SimulationControlPanel
from .icons import svg_icon
from .metrics_panel import MetricsPanel
from .theme import PALETTE, build_stylesheet


def _format_number(value: Any, *, decimals: int | None = None) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "—"
    number = float(value)
    if decimals is not None:
        return f"{number:.{decimals}f}"
    return f"{number:g}"


class _AdvanceThread(QThread):
    """Hilo opcional para bloques de avance en matrices grandes."""

    result_ready = Signal(object)

    def __init__(
        self,
        controller: GuiController,
        max_iterations: int,
        time_budget_s: float,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._controller = controller
        self._max_iterations = int(max_iterations)
        self._time_budget_s = float(time_budget_s)

    def run(self) -> None:  # noqa: D401 - metodo requerido por QThread
        result = self._controller.compute_advance_block(
            self._max_iterations, time_budget_s=self._time_budget_s
        )
        self.result_ready.emit(result)


class MainWindow(QMainWindow):
    """Ventana principal de configuracion e inicializacion de simulaciones."""

    def __init__(
        self,
        controller: GuiController | None = None,
        *,
        dependencies: Any = None,
        parent: QWidget | None = None,
        compute_interval_ms: int = 40,
        render_interval_ms: int = 50,
        graph_interval_s: float = 0.25,
        compute_time_budget_s: float = 0.020,
        async_cell_threshold: int = 250_000,
        auto_prepare: bool = False,
    ) -> None:
        super().__init__(parent)
        if controller is not None and dependencies is not None:
            raise ValueError(
                "Proporcione 'controller' o 'dependencies', no ambos."
            )
        self.controller = controller or GuiController(dependencies=dependencies)
        self._listener = self._on_controller_event
        self.controller.add_listener(self._listener)
        self._render_pending = False
        self._visualization_error_reported = False
        self._base_render_interval_ms = max(1, int(render_interval_ms))
        self._compute_time_budget_s = max(0.0, float(compute_time_budget_s))
        self._async_cell_threshold = max(0, int(async_cell_threshold))
        self.last_render_duration_ms: float | None = None
        self._compute_timer = QTimer(self)
        self._compute_timer.setInterval(max(1, int(compute_interval_ms)))
        self._compute_timer.timeout.connect(self._on_compute_tick)
        self._render_timer = QTimer(self)
        self._render_timer.setInterval(self._base_render_interval_ms)
        self._render_timer.timeout.connect(self._on_render_tick)
        self._advance_thread: _AdvanceThread | None = None
        self._pause_requested = False
        self._reset_requested = False
        self._discard_requested = False
        self.async_blocks_started = 0

        self.setWindowTitle(
            "Difusión térmica 3D — Simulación interactiva"
        )
        self.resize(1280, 820)
        self._build_ui(graph_interval_s=graph_interval_s)
        self._apply_style()
        self._build_menu()
        self._connect_panel()
        self._refresh_from_config()
        self._apply_controller_state()
        self._update_status()
        self.append_message(
            "Configuración predeterminada cargada (baseline). "
            "Ajuste los parámetros y use «Preparar simulación»."
        )
        self._log_dependency_state()
        if self.visualization_panel is None:
            self.append_message(
                "Visualización 3D no disponible: "
                f"{self._visualization_error}. Instale las dependencias "
                "opcionales con: python -m pip install -e \".[gui]\"",
                level="warning",
            )
        if auto_prepare:
            self.prepare_simulation()

    # ------------------------------------------------------------------- UI
    def _build_ui(self, *, graph_interval_s: float = 0.25) -> None:
        central = QWidget(self)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(8, 6, 8, 4)
        root_layout.setSpacing(5)

        # Alerta persistente para errores críticos (fuera del registro).
        self.alert_banner = QLabel("", central)
        self.alert_banner.setObjectName("alertBanner")
        self.alert_banner.setWordWrap(True)
        self.alert_banner.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        self.alert_banner.setVisible(False)
        root_layout.addWidget(self.alert_banner)

        self.vertical_splitter = QSplitter(Qt.Orientation.Vertical, central)
        self.vertical_splitter.setChildrenCollapsible(False)
        self.horizontal_splitter = QSplitter(
            Qt.Orientation.Horizontal, self.vertical_splitter
        )
        self.horizontal_splitter.setChildrenCollapsible(False)
        self.horizontal_splitter.setHandleWidth(3)

        # ------------------------------------ panel izquierdo: configuración
        self.config_panel = ConfigurationPanel()
        left_frame = QFrame(self.horizontal_splitter)
        left_frame.setObjectName("leftPanel")
        left_layout = QVBoxLayout(left_frame)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(self.config_panel)
        left_scroll = QScrollArea(self.horizontal_splitter)
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setWidget(left_frame)
        left_scroll.setMinimumWidth(205)
        self.config_scroll = left_scroll
        self.horizontal_splitter.addWidget(left_scroll)

        # ------------------------------ panel central: visor y reproducción
        self.center_frame = QFrame(self.horizontal_splitter)
        self.center_frame.setObjectName("centerPanel")
        center_layout = QVBoxLayout(self.center_frame)
        center_layout.setContentsMargins(7, 7, 7, 7)
        center_layout.setSpacing(6)
        self.visualization_panel = None
        self.visualization_fallback: QFrame | None = None
        self._visualization_error = ""
        center_widget: QWidget
        try:
            from .visualization import VisualizationPanel

            self.visualization_panel = VisualizationPanel(self.center_frame)
            center_widget = self.visualization_panel
        except ImportError as exc:
            self._visualization_error = str(exc)
            self.visualization_fallback = QFrame(self.center_frame)
            self.visualization_fallback.setObjectName("visualizationFallback")
            self.visualization_fallback.setFrameShape(QFrame.Shape.StyledPanel)
            fallback_layout = QVBoxLayout(self.visualization_fallback)
            fallback_label = QLabel(
                "Visualización 3D no disponible: faltan PyVista/PyVistaQt.\n"
                "Instale las dependencias opcionales con "
                "python -m pip install -e \".[gui]\"",
                self.visualization_fallback,
            )
            fallback_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            fallback_label.setWordWrap(True)
            fallback_label.setObjectName("mutedLabel")
            fallback_layout.addWidget(fallback_label, 1)
            center_widget = self.visualization_fallback
        center_layout.addWidget(center_widget, 1)

        self.playback_panel = SimulationControlPanel(self.center_frame)
        self.simulation_panel = self.playback_panel
        center_layout.addWidget(self.playback_panel)
        self.horizontal_splitter.addWidget(self.center_frame)

        # --------------------------------- panel derecho: métricas (I3)
        self.metrics_panel = MetricsPanel(
            self.horizontal_splitter,
            graph_interval_s=graph_interval_s,
            playback=self.playback_panel,
        )
        self.metrics_scroll = QScrollArea(self.horizontal_splitter)
        self.metrics_scroll.setWidgetResizable(True)
        self.metrics_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.metrics_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.metrics_scroll.setWidget(self.metrics_panel)
        self.metrics_scroll.setMinimumWidth(215)
        self.horizontal_splitter.addWidget(self.metrics_scroll)
        self.horizontal_splitter.setStretchFactor(0, 19)
        self.horizontal_splitter.setStretchFactor(1, 60)
        self.horizontal_splitter.setStretchFactor(2, 21)
        self.horizontal_splitter.setSizes([240, 760, 265])
        self.vertical_splitter.addWidget(self.horizontal_splitter)

        # ------------------------- registro de mensajes colapsable (oculto)
        self.log_panel = QFrame(self.vertical_splitter)
        self.log_panel.setObjectName("logPanel")
        log_layout = QVBoxLayout(self.log_panel)
        log_layout.setContentsMargins(8, 5, 8, 6)
        log_layout.setSpacing(4)
        log_header = QHBoxLayout()
        log_title = QLabel("REGISTRO DE MENSAJES", self.log_panel)
        log_title.setStyleSheet(
            f"color: {PALETTE['text_muted']}; font-size: 10px; font-weight: 700;"
            " letter-spacing: 0.8px;"
        )
        log_header.addWidget(log_title)
        log_header.addStretch(1)
        self.log_close_button = QToolButton(self.log_panel)
        self.log_close_button.setIcon(svg_icon("close", size=13))
        self.log_close_button.setIconSize(QSize(13, 13))
        self.log_close_button.setFixedSize(24, 24)
        self.log_close_button.setToolTip("Ocultar el registro de mensajes")
        self.log_close_button.clicked.connect(lambda: self.set_log_visible(False))
        log_header.addWidget(self.log_close_button)
        log_layout.addLayout(log_header)

        self.messages_view = QPlainTextEdit(self.log_panel)
        self.messages_view.setReadOnly(True)
        self.messages_view.setMaximumBlockCount(2000)
        self.messages_view.setMinimumHeight(90)
        log_layout.addWidget(self.messages_view, 1)
        self.log_panel.setVisible(False)
        self.bottom_panel = self.log_panel  # alias de compatibilidad
        self.vertical_splitter.addWidget(self.log_panel)
        self.vertical_splitter.setStretchFactor(0, 1)
        self.vertical_splitter.setStretchFactor(1, 0)
        self.vertical_splitter.setSizes([700, 160])

        root_layout.addWidget(self.vertical_splitter, 1)
        self.setCentralWidget(central)

        # --------------------------------------- barra de estado compacta
        status = self.statusBar()
        status.setSizeGripEnabled(True)
        self.status_label = QLabel("Estado: Sin preparar", status)
        self.status_label.setObjectName("statusPill")
        self.validation_label = QLabel("Validación: sin validar", status)
        self.validation_label.setObjectName("mutedLabel")
        self.dependencies_label = QLabel("", status)
        self.dependencies_label.setObjectName("mutedLabel")
        self.log_toggle_button = QToolButton(status)
        self.log_toggle_button.setIcon(svg_icon("log", size=14))
        self.log_toggle_button.setIconSize(QSize(14, 14))
        self.log_toggle_button.setText("Registro")
        self.log_toggle_button.setToolButtonStyle(
            Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        )
        self.log_toggle_button.setCheckable(True)
        self.log_toggle_button.setChecked(False)
        self.log_toggle_button.setToolTip(
            "Mostrar u ocultar el registro de mensajes (Ctrl+L)"
        )
        self.log_toggle_button.toggled.connect(self.set_log_visible)
        status.addWidget(self.status_label)
        status.addWidget(self.validation_label)
        status.addPermanentWidget(self.dependencies_label)
        status.addPermanentWidget(self.log_toggle_button)
        self.last_status_message = "Listo"
        status.setToolTip("Listo")

    def _status_feedback(self, message: str) -> None:
        """Registra retroalimentación breve sin ocultar los indicadores fijos."""
        self.last_status_message = str(message)
        self.statusBar().setToolTip(str(message))
        self.status_label.setToolTip(str(message))

    def _apply_style(self) -> None:
        self.setStyleSheet(build_stylesheet())

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("&Archivo")
        self.action_load = QAction("Cargar configuración…", self)
        self.action_load.setShortcut(QKeySequence.StandardKey.Open)
        self.action_load.triggered.connect(self.open_config_dialog)
        file_menu.addAction(self.action_load)

        self.action_save = QAction("Guardar configuración…", self)
        self.action_save.setShortcut(QKeySequence.StandardKey.Save)
        self.action_save.triggered.connect(self.save_config_dialog)
        file_menu.addAction(self.action_save)

        self.action_export = QAction("Exportar resultados…", self)
        self.action_export.setShortcut(QKeySequence("Ctrl+E"))
        self.action_export.triggered.connect(self.export_results_dialog)
        file_menu.addAction(self.action_export)

        file_menu.addSeparator()
        self.action_reset = QAction(
            "Restablecer valores predeterminados", self
        )
        self.action_reset.triggered.connect(self.reset_defaults)
        file_menu.addAction(self.action_reset)

        file_menu.addSeparator()
        self.action_exit = QAction("Salir", self)
        self.action_exit.setShortcut(QKeySequence.StandardKey.Quit)
        self.action_exit.triggered.connect(self.close)
        file_menu.addAction(self.action_exit)

        simulation_menu = self.menuBar().addMenu("&Simulación")
        self.action_validate = QAction("Validar configuración", self)
        self.action_validate.triggered.connect(self.validate_configuration)
        simulation_menu.addAction(self.action_validate)

        self.action_prepare = QAction("Preparar simulación", self)
        self.action_prepare.triggered.connect(self.prepare_simulation)
        simulation_menu.addAction(self.action_prepare)

        self.action_discard = QAction("Descartar sesión", self)
        self.action_discard.triggered.connect(self.discard_session)
        simulation_menu.addAction(self.action_discard)

        view_menu = self.menuBar().addMenu("&Ver")
        self.action_toggle_config = QAction(
            "Mostrar panel de configuración", self
        )
        self.action_toggle_config.setCheckable(True)
        self.action_toggle_config.setChecked(True)
        self.action_toggle_config.setShortcut(QKeySequence("Ctrl+B"))
        self.action_toggle_config.toggled.connect(self.set_config_visible)
        view_menu.addAction(self.action_toggle_config)

        self.action_toggle_grid = QAction("Mostrar cuadrícula", self)
        self.action_toggle_grid.setCheckable(True)
        self.action_toggle_grid.setChecked(True)
        self.action_toggle_grid.setShortcut(QKeySequence("Ctrl+G"))
        self.action_toggle_grid.toggled.connect(self.set_grid_visible)
        view_menu.addAction(self.action_toggle_grid)

        self.action_toggle_metrics = QAction(
            "Mostrar panel de métricas", self
        )
        self.action_toggle_metrics.setCheckable(True)
        self.action_toggle_metrics.setChecked(True)
        self.action_toggle_metrics.setShortcut(QKeySequence("Ctrl+M"))
        self.action_toggle_metrics.toggled.connect(self.set_metrics_visible)
        view_menu.addAction(self.action_toggle_metrics)

        self.action_toggle_log = QAction(
            "Mostrar registro de mensajes", self
        )
        self.action_toggle_log.setCheckable(True)
        self.action_toggle_log.setChecked(False)
        self.action_toggle_log.setShortcut(QKeySequence("Ctrl+L"))
        self.action_toggle_log.toggled.connect(self.set_log_visible)
        view_menu.addAction(self.action_toggle_log)

    def _connect_panel(self) -> None:
        self.config_panel.distribution_changed.connect(
            self._on_distribution_changed
        )
        self.config_panel.density_changed.connect(self._on_density_changed)
        self.config_panel.seed_changed.connect(self._on_seed_changed)
        self.config_panel.max_time_changed.connect(self._on_max_time_changed)
        self.config_panel.grid_changed.connect(self._on_grid_changed)
        self.config_panel.hot_region_changed.connect(self._on_hot_region_changed)
        self.config_panel.maintain_hot_changed.connect(
            self._on_maintain_hot_changed
        )
        self.config_panel.validate_requested.connect(self.validate_configuration)
        self.config_panel.prepare_requested.connect(self.prepare_simulation)
        self.simulation_panel.play_pause_requested.connect(
            self._on_play_pause_requested
        )
        self.simulation_panel.step_requested.connect(self.step_simulation)
        self.simulation_panel.reset_requested.connect(self.reset_simulation)
        self.simulation_panel.export_requested.connect(self.export_results_dialog)
        self.simulation_panel.speed_changed.connect(self._on_speed_changed)
        if self.visualization_panel is not None:
            self.visualization_panel.controls.metrics_visibility_changed.connect(
                self.set_metrics_visible
            )
            self.visualization_panel.controls.config_visibility_changed.connect(
                self.set_config_visible
            )
            self.visualization_panel.controls.grid_visibility_changed.connect(
                self._sync_grid_action
            )

    def _on_play_pause_requested(self) -> None:
        state = self.controller.state
        if state == STATE_PREPARED:
            self.start_simulation()
        elif state == STATE_RUNNING:
            self.pause_simulation()
        elif state == STATE_PAUSED:
            self.resume_simulation()

    def set_metrics_visible(self, visible: bool) -> None:
        """Colapsa o muestra el panel de métricas para ampliar el visor."""
        visible = bool(visible)
        self.metrics_scroll.setVisible(visible)
        self.action_toggle_metrics.blockSignals(True)
        self.action_toggle_metrics.setChecked(visible)
        self.action_toggle_metrics.blockSignals(False)
        if self.visualization_panel is not None:
            self.visualization_panel.controls.set_metrics_visible(visible)

    @property
    def metrics_visible(self) -> bool:
        return not self.metrics_scroll.isHidden()

    def set_config_visible(self, visible: bool) -> None:
        """Oculta o restaura el panel izquierdo para ampliar el visor."""
        visible = bool(visible)
        self.config_scroll.setVisible(visible)
        action = getattr(self, "action_toggle_config", None)
        if action is not None:
            action.blockSignals(True)
            action.setChecked(visible)
            action.blockSignals(False)
        if self.visualization_panel is not None:
            self.visualization_panel.controls.set_config_visible(visible)

    @property
    def config_visible(self) -> bool:
        return not self.config_scroll.isHidden()

    def _sync_grid_action(self, visible: bool) -> None:
        action = getattr(self, "action_toggle_grid", None)
        if action is not None:
            action.blockSignals(True)
            action.setChecked(bool(visible))
            action.blockSignals(False)

    def set_grid_visible(self, visible: bool) -> None:
        """Muestra u oculta la cuadrícula sin retirar el indicador XYZ."""
        visible = bool(visible)
        self._sync_grid_action(visible)
        if self.visualization_panel is not None:
            self.visualization_panel.set_grid_visible(visible)

    @property
    def grid_visible(self) -> bool:
        return bool(self.action_toggle_grid.isChecked())

    def set_log_visible(self, visible: bool) -> None:
        """Expande o contrae el registro de mensajes bajo demanda."""
        visible = bool(visible)
        self.log_panel.setVisible(visible)
        self.log_toggle_button.blockSignals(True)
        self.log_toggle_button.setChecked(visible)
        self.log_toggle_button.blockSignals(False)
        self.action_toggle_log.blockSignals(True)
        self.action_toggle_log.setChecked(visible)
        self.action_toggle_log.blockSignals(False)
        if visible:
            total = max(300, self.vertical_splitter.height())
            log_height = 150
            self.vertical_splitter.setSizes(
                [max(160, total - log_height), log_height]
            )

    @property
    def log_visible(self) -> bool:
        return not self.log_panel.isHidden()

    def toggle_log(self) -> None:
        self.set_log_visible(not self.log_visible)

    # ------------------------------------------------------------- eventos GUI
    def _run_setter(self, callback, *args) -> None:
        try:
            callback(*args)
        except (TypeError, ValueError) as exc:
            self.append_message(str(exc), level="error")
            self._refresh_from_config()

    def _on_distribution_changed(self, distribution: str) -> None:
        self._run_setter(self.controller.set_distribution, distribution)

    def _on_density_changed(self, density: float) -> None:
        self._run_setter(self.controller.set_density, density)

    def _on_seed_changed(self, seed: int) -> None:
        self._run_setter(self.controller.set_seed, seed)

    def _on_max_time_changed(self, max_time: float) -> None:
        self._run_setter(self.controller.set_max_time, max_time)

    def _on_grid_changed(self, nx: int, ny: int, nz: int) -> None:
        self._run_setter(self.controller.set_grid, nx, ny, nz)

    def _on_hot_region_changed(self, nx: int, ny: int, nz: int) -> None:
        self._run_setter(self.controller.set_hot_region_cells, nx, ny, nz)

    def _on_maintain_hot_changed(self, enabled: bool) -> None:
        self._run_setter(
            self.controller.set_maintain_hot_temperature, bool(enabled)
        )

    # -------------------------------------------------------- acciones archivo
    def open_config_dialog(self) -> None:
        start = (
            str(self.controller.current_path.parent)
            if self.controller.current_path is not None
            else str(Path.cwd())
        )
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Cargar configuración",
            start,
            "Configuración JSON (*.json);;Todos los archivos (*)",
        )
        if path:
            self.load_config_file(path)

    def save_config_dialog(self) -> None:
        if self.controller.current_path is not None:
            default_path = str(self.controller.current_path)
        else:
            default_path = str(Path.cwd() / "configuracion.json")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Guardar configuración",
            default_path,
            "Configuración JSON (*.json);;Todos los archivos (*)",
        )
        if not path:
            return
        if not path.lower().endswith(".json"):
            path = f"{path}.json"
        self.save_config_file(path)

    def load_config_file(self, path: str | Path) -> bool:
        try:
            self.controller.load_config_file(path)
            return True
        except Exception as exc:  # noqa: BLE001 - se informa en la GUI
            self.append_message(
                f"No se pudo cargar la configuración desde {path}: {exc}",
                level="error",
            )
            self._status_feedback("Error al cargar la configuración")
            return False

    def save_config_file(self, path: str | Path) -> bool:
        try:
            self.controller.save_config_file(path)
            return True
        except Exception as exc:  # noqa: BLE001 - se informa en la GUI
            self.append_message(
                f"No se pudo guardar la configuración en {path}: {exc}",
                level="error",
            )
            self._status_feedback("Error al guardar la configuración")
            return False

    def reset_defaults(self) -> None:
        try:
            self.controller.reset_defaults()
        except Exception as exc:  # noqa: BLE001 - se informa en la GUI
            self.append_message(
                f"No se pudieron restablecer los valores predeterminados: {exc}",
                level="error",
            )

    # ------------------------------------------------- validacion y sesion
    def validate_configuration(self) -> dict[str, Any]:
        return self.controller.validate()

    def prepare_simulation(self) -> dict[str, Any]:
        return self.controller.prepare_session()

    def initial_temperature(self):
        """Campo termico inicial de la sesion preparada o ``None``."""
        return self.controller.get_initial_temperature()

    def obstacle_mask(self):
        """Mascara de obstaculos de la sesion preparada o ``None``."""
        return self.controller.get_obstacle_mask()

    # ------------------------------------------------- ejecucion interactiva
    def _start_timers(self) -> None:
        self._render_pending = True
        self._render_timer.setInterval(self._base_render_interval_ms)
        if not self._compute_timer.isActive():
            self._compute_timer.start()
        if not self._render_timer.isActive():
            self._render_timer.start()

    def _stop_timers(self) -> None:
        self._compute_timer.stop()
        self._render_timer.stop()
        self._render_pending = False
        self._render_timer.setInterval(self._base_render_interval_ms)

    def _use_async_worker(self) -> bool:
        grid = self.controller.grid_summary()
        total_cells = int(grid.get("total_cells") or 0)
        return total_cells >= self._async_cell_threshold

    def _start_async_advance(self, max_iterations: int) -> None:
        thread = _AdvanceThread(
            self.controller,
            max_iterations,
            self._compute_time_budget_s,
            self,
        )
        thread.result_ready.connect(self._on_async_advance_result)
        thread.finished.connect(self._on_async_thread_finished)
        thread.finished.connect(thread.deleteLater)
        self._advance_thread = thread
        self.async_blocks_started += 1
        thread.start()

    def _on_async_thread_finished(self) -> None:
        self._advance_thread = None

    def _on_async_advance_result(self, result: dict[str, Any]) -> None:
        if self._reset_requested:
            self._reset_requested = False
            self._pause_requested = False
            try:
                self.controller.reset()
            except Exception:  # noqa: BLE001 - el evento ya informa el error
                pass
            return
        if self._discard_requested:
            self._discard_requested = False
            self._pause_requested = False
            self.controller.discard_session()
            return
        self.controller.complete_async_advance(result)
        if self._pause_requested:
            self._pause_requested = False
            if self.controller.state == STATE_RUNNING:
                try:
                    self.controller.pause()
                except (RuntimeError, ValueError) as exc:
                    self.append_message(str(exc), level="error")
        elif self.controller.state == STATE_RUNNING:
            self._render_pending = True

    def _on_compute_tick(self) -> None:
        if self.controller.state != STATE_RUNNING:
            self._compute_timer.stop()
            return
        if self._advance_thread is not None:
            return
        target = self.controller.iterations_per_tick()
        if self._use_async_worker():
            self._start_async_advance(target)
        else:
            self.controller.advance_running(
                max_iterations=target,
                time_budget_s=self._compute_time_budget_s,
            )

    def _on_render_tick(self) -> None:
        if self.controller.state != STATE_RUNNING:
            return
        if self._advance_thread is not None:
            return
        if self._render_pending:
            self._render_pending = False
            start = perf_counter()
            self._render_simulation(force=False)
            elapsed_ms = 1000.0 * (perf_counter() - start)
            self.last_render_duration_ms = elapsed_ms
            if elapsed_ms <= self._base_render_interval_ms:
                self._render_timer.setInterval(self._base_render_interval_ms)
            else:
                self._render_timer.setInterval(
                    min(1000, max(self._base_render_interval_ms, int(elapsed_ms * 1.5)))
                )

    def _render_simulation(self, *, force: bool = False) -> None:
        session = self.controller.session
        if session is None:
            return
        if (
            self.visualization_panel is not None
            and self.visualization_panel.viewer.is_initialized
        ):
            temperature = self.controller.get_current_temperature()
            if temperature is not None:
                try:
                    self.visualization_panel.update_temperature(
                        temperature, copy=False
                    )
                except Exception as exc:  # noqa: BLE001 - se informa en la GUI
                    if not self._visualization_error_reported:
                        self._visualization_error_reported = True
                        self.append_message(
                            f"No se pudo actualizar la visualización 3D: {exc}",
                            level="error",
                        )
        snapshot = self.controller.metrics_snapshot()
        self.metrics_panel.update_metrics(
            snapshot,
            history_provider=self.controller.get_metrics_history,
            force=force,
        )
        self._update_status(snapshot)

    def _refresh_metrics(self, *, force: bool = False) -> None:
        snapshot = self.controller.metrics_snapshot()
        self.metrics_panel.update_metrics(
            snapshot,
            history_provider=self.controller.get_metrics_history,
            force=force,
        )

    def _apply_controller_state(self) -> None:
        state = self.controller.state
        self.simulation_panel.set_state(state)
        editable = self.controller.is_config_editable
        self.config_panel.set_editable(editable)
        self.action_load.setEnabled(editable)
        self.action_reset.setEnabled(editable)
        self.action_prepare.setEnabled(editable)
        self.action_validate.setEnabled(editable)
        self.action_save.setEnabled(True)
        self.action_discard.setEnabled(self.controller.session is not None)
        self.action_export.setEnabled(state == STATE_FINISHED)
        self._update_status()

    def start_simulation(self) -> None:
        if self.controller.state != STATE_PREPARED:
            return
        try:
            self.controller.start()
        except (RuntimeError, ValueError) as exc:
            self.append_message(str(exc), level="error")

    def pause_simulation(self) -> None:
        if self.controller.state != STATE_RUNNING:
            return
        if self._advance_thread is not None:
            self._pause_requested = True
            self._status_feedback("Pausando tras el bloque en curso…")
            return
        try:
            self.controller.pause()
        except (RuntimeError, ValueError) as exc:
            self.append_message(str(exc), level="error")

    def resume_simulation(self) -> None:
        if self.controller.state != STATE_PAUSED:
            return
        try:
            self.controller.resume()
        except (RuntimeError, ValueError) as exc:
            self.append_message(str(exc), level="error")

    def step_simulation(self) -> int:
        if self.controller.state not in (STATE_PREPARED, STATE_PAUSED):
            return 0
        try:
            return self.controller.step_once()
        except (RuntimeError, ValueError) as exc:
            self.append_message(str(exc), level="error")
            return 0

    def reset_simulation(self) -> None:
        self._stop_timers()
        if self.controller.session is None:
            self.append_message(
                "No hay ninguna sesión preparada para reiniciar.",
                level="warning",
            )
            return
        if self._advance_thread is not None:
            self._reset_requested = True
            self._pause_requested = False
            self._status_feedback("Reiniciando tras el bloque en curso…")
            return
        try:
            self.controller.reset()
        except Exception:  # noqa: BLE001 - el evento simulation_error ya informa
            if self.controller.state != "error":
                self.append_message(
                    "No se pudo reiniciar la simulación.", level="error"
                )

    def discard_session(self) -> None:
        self._stop_timers()
        if self._advance_thread is not None:
            self._discard_requested = True
            self._reset_requested = False
            self._pause_requested = False
            return
        self.controller.discard_session()

    def _on_speed_changed(self, speed: float) -> None:
        try:
            self.controller.set_speed(speed)
        except ValueError as exc:
            self.append_message(str(exc), level="error")

    def export_results_to(
        self,
        output_dir: str | Path,
        *,
        overwrite: bool = False,
    ) -> dict[str, Path] | None:
        try:
            return self.controller.export_results(output_dir, overwrite=overwrite)
        except Exception as exc:  # noqa: BLE001 - se informa en la GUI
            self.append_message(
                f"No se pudieron exportar los resultados: {exc}", level="error"
            )
            self._status_feedback("Error al exportar resultados")
            return None

    def export_results_dialog(self) -> None:
        if self.controller.state != STATE_FINISHED:
            self.append_message(
                "Solo se pueden exportar resultados de una simulación finalizada.",
                level="warning",
            )
            return
        start = str(Path.cwd() / "results" / "experiments" / "real")
        directory = QFileDialog.getExistingDirectory(
            self,
            "Exportar resultados de la simulación interactiva",
            start,
        )
        if directory:
            self.export_results_to(directory)

    # ------------------------------------------------------- visualizacion
    def _initialize_visualization(self) -> None:
        self._visualization_error_reported = False
        if self.visualization_panel is None:
            return
        temperature = self.controller.get_initial_temperature()
        mask = self.controller.get_obstacle_mask()
        grid = self.controller.grid_summary()
        dx = grid.get("dx")
        if temperature is None or mask is None or dx is None:
            return
        ambient = self._configured_ambient_temperature()
        try:
            self.visualization_panel.initialize_field(
                temperature,
                mask,
                dx,
                copy=False,
                ambient_temperature=ambient,
            )
        except Exception as exc:  # noqa: BLE001 - se informa en la GUI
            self.append_message(
                f"No se pudo inicializar la visualización 3D: {exc}",
                level="error",
            )
            return
        self.append_message(
            "Visualización 3D actualizada con el campo térmico inicial.",
            level="success",
        )

    def _configured_ambient_temperature(self) -> float | None:
        initial = self.controller.config.get("initial_conditions")
        if not isinstance(initial, Mapping):
            return None
        raw = initial.get("ambient_temperature")
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return None
        value = float(raw)
        return value if value == value and abs(value) != float("inf") else None

    def _mark_visualization_outdated(self) -> None:
        if self.visualization_panel is None:
            return
        if self.visualization_panel.viewer.is_initialized:
            self.visualization_panel.set_outdated(True)

    # ----------------------------------------------------- refresco de vista
    def _refresh_from_config(self) -> None:
        self.config_panel.sync_from_config(self.controller.config)
        self._update_status()

    def _dependency_text(self, info: Mapping[str, Any] | None = None) -> str:
        info = info if isinstance(info, Mapping) else self.controller.dependency_summary()
        origins = info.get("origins", {})
        origins = origins if isinstance(origins, Mapping) else {}
        if info.get("uses_provisional", False):
            provisional = ", ".join(
                f"{role}={origin}"
                for role, origin in origins.items()
                if origin == "provisional"
            )
            return (
                "Dependencias provisionales (mocks explícitos"
                + (f": {provisional}" if provisional else "")
                + "). No son evidencia física ni resultados experimentales."
            )
        if info.get("all_real", False):
            return "Dependencias: componentes reales de I1, I2 e I3."
        return "Dependencias: componentes inyectados explícitamente."

    def _dependency_summary(self, info: Mapping[str, Any]) -> str:
        """Texto compacto para la barra de estado (la versión completa va al tooltip)."""
        origins = info.get("origins", {})
        origins = origins if isinstance(origins, Mapping) else {}
        if info.get("uses_provisional", False):
            provisional = ", ".join(
                f"{role}={origin}"
                for role, origin in origins.items()
                if origin == "provisional"
            )
            return (
                "Dependencias provisionales"
                + (f" ({provisional})" if provisional else "")
                + ": no son evidencia física"
            )
        if info.get("all_real", False):
            return "Dependencias reales (I1/I2/I3)"
        return "Dependencias inyectadas explícitamente"

    def _log_dependency_state(self) -> None:
        info = self.controller.dependency_summary()
        full_text = self._dependency_text(info)
        self.dependencies_label.setText(self._dependency_summary(info))
        self.dependencies_label.setToolTip(full_text)
        if info.get("uses_provisional", False):
            self.dependencies_label.setStyleSheet(
                f"color: {PALETTE['warning']}; font-weight: 600;"
            )
        else:
            self.dependencies_label.setStyleSheet(
                f"color: {PALETTE['text_muted']};"
            )

    def _show_alert(self, text: str) -> None:
        clean = " ".join(str(text).split())
        if not clean:
            return
        self.alert_banner.setText(f"⚠ {clean}")
        self.alert_banner.setToolTip(clean)
        self.alert_banner.setVisible(True)

    def _clear_alert(self) -> None:
        self.alert_banner.clear()
        self.alert_banner.setVisible(False)

    def _update_status(self, snapshot: Mapping[str, Any] | None = None) -> None:
        state_label = self.controller.state_label
        if snapshot is None:
            snapshot = self.controller.metrics_snapshot()
        self.status_label.setText(f"Estado: {state_label}")
        if not snapshot.get("prepared", False):
            self.status_label.setToolTip(f"Estado actual: {state_label}")
            return
        shape = "×".join(str(n) for n in (snapshot.get("grid_shape") or ()))
        obstacles = snapshot.get("obstacle_cells") or 0
        fraction = float(snapshot.get("obstacle_fraction") or 0.0) * 100.0
        time_value = snapshot.get("time")
        iteration = snapshot.get("iteration")
        max_iterations = snapshot.get("max_iterations")
        time_text = f"{float(time_value):.4g} s" if time_value is not None else "—"
        iteration_text = (
            f"{int(iteration)}/{int(max_iterations)}"
            if iteration is not None and max_iterations is not None
            else "—"
        )
        source_text = (
            " · fuente térmica permanente"
            if snapshot.get("maintain_hot_temperature", False)
            else ""
        )
        self.status_label.setToolTip(
            f"{state_label} · t={time_text} · iter={iteration_text} · "
            f"campo {shape} · obstáculos: {obstacles} ({fraction:.1f} %)"
            f"{source_text}"
        )

    def append_message(self, text: str, *, level: str = "info") -> None:
        prefix = {
            "error": "[Error] ",
            "warning": "[Advertencia] ",
            "success": "[OK] ",
        }.get(level, "")
        self.messages_view.appendPlainText(f"{prefix}{text}")
        if level == "error":
            self._show_alert(str(text))

    def _on_validated(self, result: Mapping[str, Any]) -> None:
        errors = result.get("errors", [])
        warnings = result.get("warnings", [])
        if not isinstance(errors, (list, tuple)):
            errors = [str(errors)]
        if not isinstance(warnings, (list, tuple)):
            warnings = [str(warnings)]
        if result.get("valid", False):
            self._clear_alert()
            warning_suffix = (
                f" ({len(warnings)} advertencia"
                f"{'s' if len(warnings) != 1 else ''})"
                if warnings
                else ""
            )
            self.validation_label.setText(
                f"Validación: correcta{warning_suffix}"
            )
            self.append_message(
                f"Validación interactiva correcta mediante I2{warning_suffix}.",
                level="success",
            )
        else:
            self.validation_label.setText(
                f"Validación: inválida ({len(errors)} error"
                f"{'es' if len(errors) != 1 else ''})"
            )
            self.append_message(
                "La configuración no es válida; corrija lo siguiente:",
                level="error",
            )
        for message in errors:
            self.append_message(f"Error de configuración: {message}", level="error")
        for message in warnings:
            self.append_message(
                f"Advertencia de configuración: {message}", level="warning"
            )
        derived = result.get("derived_parameters", {})
        if isinstance(derived, Mapping) and derived:
            parts = ", ".join(
                f"{key}={value:g}" if isinstance(value, (int, float)) else f"{key}={value}"
                for key, value in derived.items()
            )
            self.append_message(f"Parámetros derivados: {parts}.")

    def _format_session_info(self, info: Mapping[str, Any]) -> str:
        shape = "×".join(str(n) for n in (info.get("grid_shape") or ()))
        total = info.get("total_cells", 0)
        obstacles = info.get("obstacle_cells", 0)
        fraction = float(info.get("obstacle_fraction", 0.0)) * 100.0
        temp_min = info.get("free_temperature_min")
        temp_max = info.get("free_temperature_max")
        if temp_min is not None and temp_max is not None:
            temperature_text = (
                f"T en celdas libres: {temp_min:.2f}–{temp_max:.2f} °C"
            )
        else:
            temperature_text = "T en celdas libres: —"
        dep_info = info.get("dependency_info")
        dep_text = self._dependency_text(dep_info)
        source_text = (
            " Fuente térmica permanente activa (conservación de energía y "
            "difusividad efectiva no aplicables; fuera del diseño oficial)."
            if info.get("maintain_hot_temperature", False)
            else ""
        )
        return (
            f"Sesión preparada: campo inicial {shape} ({total} celdas); "
            f"máscara de obstáculos: {obstacles} celdas bloqueadas "
            f"({fraction:.1f} %); {temperature_text}; "
            f"t={info.get('time', 0.0):.4g} s; iteración={info.get('iteration', 0)}. "
            f"{dep_text}{source_text}"
        )

    def _on_controller_event(self, event: str, payload: dict[str, Any]) -> None:
        if event == "state_changed":
            self._apply_controller_state()
            return
        if event == "simulation_started":
            self._start_timers()
            speed = float(payload.get("speed", self.controller.speed))
            self.append_message(
                f"Simulación iniciada a velocidad {speed:g}×."
            )
            self._status_feedback("Simulación en ejecución")
            return
        if event == "simulation_paused":
            self._stop_timers()
            self._pause_requested = False
            self._render_simulation(force=True)
            self.append_message("Simulación pausada.")
            self._status_feedback("Simulación pausada")
            return
        if event == "simulation_resumed":
            self._start_timers()
            speed = float(payload.get("speed", self.controller.speed))
            self.append_message(
                f"Simulación reanudada a velocidad {speed:g}×."
            )
            self._status_feedback("Simulación en ejecución")
            return
        if event == "simulation_advanced":
            # La frecuencia de render es independiente de la de calculo.
            self._render_pending = True
            return
        if event == "simulation_step":
            self._render_simulation(force=True)
            self.append_message(
                f"Paso manual: iteración {payload.get('iteration')}, "
                f"t={float(payload.get('time', 0.0)):.4g} s."
            )
            return
        if event == "simulation_finished":
            self._stop_timers()
            self._render_simulation(force=True)
            reason = payload.get("finish_reason") or self.controller.session.finish_reason
            reason_text = {
                "max_time": "tiempo máximo alcanzado",
                "homogenization": "homogenización alcanzada",
                "thermal_range": "rango térmico alcanzado",
            }.get(str(reason), str(reason))
            self.append_message(
                f"Simulación finalizada ({reason_text}) en "
                f"t={float(payload.get('time', 0.0)):.4g} s, "
                f"iteración {payload.get('iteration')}.",
                level="success",
            )
            self._status_feedback("Simulación finalizada")
            return
        if event == "simulation_error":
            self._stop_timers()
            self.append_message(
                str(payload.get("error", "Error durante la simulación.")),
                level="error",
            )
            self._status_feedback("Error durante la simulación")
            return
        if event == "session_reset":
            self._stop_timers()
            self._reset_requested = False
            if (
                self.visualization_panel is not None
                and self.visualization_panel.viewer.is_initialized
            ):
                temperature = self.controller.get_current_temperature()
                if temperature is not None:
                    try:
                        self.visualization_panel.update_temperature(
                            temperature,
                            copy=False,
                            reset_thermal_smoothing=True,
                        )
                    except Exception as exc:  # noqa: BLE001
                        self.append_message(
                            f"No se pudo actualizar la visualización 3D: {exc}",
                            level="error",
                        )
                self.visualization_panel.set_outdated(False)
            self._refresh_metrics(force=True)
            self._update_status()
            self.append_message(
                "Simulación reiniciada: condiciones iniciales recuperadas.",
                level="success",
            )
            self._status_feedback("Simulación reiniciada")
            return
        if event == "session_discarded":
            self._stop_timers()
            self._discard_requested = False
            self._visualization_error_reported = False
            self._clear_alert()
            if self.visualization_panel is not None:
                self.visualization_panel.clear()
            self.metrics_panel.clear()
            self._update_status()
            self.append_message("Sesión descartada.", level="warning")
            self._status_feedback("Sesión descartada")
            return
        if event == "speed_changed":
            speed = float(payload.get("speed", self.controller.speed))
            self.append_message(f"Velocidad de reproducción: {speed:g}×.")
            self._status_feedback(f"Velocidad: {speed:g}×")
            return
        if event == "export_completed":
            output_dir = payload.get("output_dir", "")
            origin = payload.get("origin", "")
            self.append_message(
                f"Resultados exportados en {output_dir} (origen: {origin}).",
                level="success",
            )
            self._status_feedback("Resultados exportados")
            return
        if event == "config_changed":
            self._refresh_from_config()
            self._mark_visualization_outdated()
            if payload.get("invalidated_session"):
                self.metrics_panel.clear()
                self.append_message(
                    "Sesión invalidada: la configuración cambió. "
                    "Vuelva a preparar la simulación.",
                    level="warning",
                )
            return
        if event == "config_loaded":
            self._clear_alert()
            self._refresh_from_config()
            self._mark_visualization_outdated()
            self.metrics_panel.clear()
            self.validation_label.setText("Validación: sin validar")
            self.append_message(
                f"Configuración cargada desde {payload.get('path', '')}."
            )
            if payload.get("invalidated_session"):
                self.append_message(
                    "Sesión invalidada por la carga de la configuración.",
                    level="warning",
                )
            return
        if event == "config_saved":
            self.append_message(
                f"Configuración guardada en {payload.get('path', '')}.",
                level="success",
            )
            self._status_feedback("Configuración guardada")
            return
        if event == "config_reset":
            self._clear_alert()
            self._refresh_from_config()
            self._mark_visualization_outdated()
            self.metrics_panel.clear()
            self.validation_label.setText("Validación: sin validar")
            self.append_message(
                "Configuración restablecida a los valores predeterminados "
                "(baseline)."
            )
            if payload.get("invalidated_session"):
                self.append_message(
                    "Sesión invalidada por el restablecimiento.",
                    level="warning",
                )
            return
        if event == "validated":
            self._on_validated(payload.get("result", {}))
            return
        if event == "session_not_prepared":
            self.metrics_panel.clear()
            self.append_message(
                str(payload.get("error", "No se preparó la sesión.")),
                level="error",
            )
            self._update_status()
            return
        if event == "session_error":
            self.metrics_panel.clear()
            self.append_message(
                str(payload.get("error", "Error al inicializar la sesión.")),
                level="error",
            )
            self._update_status()
            return
        if event == "session_prepared":
            info = payload.get("session_info", {})
            self._clear_alert()
            self._stop_timers()
            self._update_status()
            self.append_message(
                self._format_session_info(info), level="success"
            )
            self._status_feedback("Sesión preparada (t = 0)")
            self.metrics_panel.clear(redraw=False)
            self._initialize_visualization()
            self._refresh_metrics(force=True)
            return
        if event == "session_invalidated":
            self.metrics_panel.clear()
            self._update_status()
            self._mark_visualization_outdated()
            self.append_message("Sesión invalidada.", level="warning")

    # --------------------------------------------------------------- cierre
    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - API Qt
        self._stop_timers()
        self._pause_requested = False
        self._reset_requested = False
        self._discard_requested = False
        thread = self._advance_thread
        if thread is not None:
            try:
                thread.result_ready.disconnect(self._on_async_advance_result)
            except Exception:  # noqa: BLE001 - ya desconectada
                pass
            try:
                thread.wait()
            except Exception:  # noqa: BLE001 - cierre defensivo
                pass
            self._advance_thread = None
        self.controller.remove_listener(self._listener)
        if self.visualization_panel is not None:
            try:
                if hasattr(self.visualization_panel, "release"):
                    self.visualization_panel.release()
                else:
                    self.visualization_panel.close()
            except Exception:  # noqa: BLE001 - cierre defensivo
                pass
        self.metrics_panel.clear()
        super().closeEvent(event)
