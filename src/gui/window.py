"""Ventana principal de la GUI interactiva de I4 (V0.6, PySide6 + PyVistaQt).

Estructura en tres regiones redimensionables mediante ``QSplitter``:
- panel izquierdo: controles de configuracion;
- panel central: visor tridimensional PyVista/PyVistaQt con controles de
  camara, opacidad, obstaculos y cortes XY/XZ/YZ;
- panel inferior: estado de la sesion, validaciones y mensajes.

La ventana solo orquesta widgets y eventos: toda la configuracion, validacion
y preparacion de la sesion se delega en :class:`gui.controller.GuiController`.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .controller import GuiController
from .controls import ConfigurationPanel


def _format_number(value: Any, *, decimals: int | None = None) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "—"
    number = float(value)
    if decimals is not None:
        return f"{number:.{decimals}f}"
    return f"{number:g}"


class MainWindow(QMainWindow):
    """Ventana principal de configuracion e inicializacion de simulaciones."""

    def __init__(
        self,
        controller: GuiController | None = None,
        *,
        dependencies: Any = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if controller is not None and dependencies is not None:
            raise ValueError(
                "Proporcione 'controller' o 'dependencies', no ambos."
            )
        self.controller = controller or GuiController(dependencies=dependencies)
        self._listener = self._on_controller_event
        self.controller.add_listener(self._listener)

        self.setWindowTitle(
            "Difusión térmica 3D — Configuración y visualización"
        )
        self._build_ui()
        self._build_menu()
        self._connect_panel()
        self._refresh_from_config()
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

    # ------------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        central = QWidget(self)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(8, 8, 8, 8)

        self.vertical_splitter = QSplitter(Qt.Orientation.Vertical, central)
        self.vertical_splitter.setChildrenCollapsible(False)
        self.horizontal_splitter = QSplitter(
            Qt.Orientation.Horizontal, self.vertical_splitter
        )
        self.horizontal_splitter.setChildrenCollapsible(False)

        # Panel izquierdo: controles en area desplazable.
        self.config_panel = ConfigurationPanel()
        left_scroll = QScrollArea(self.horizontal_splitter)
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setWidget(self.config_panel)
        self.config_scroll = left_scroll
        self.horizontal_splitter.addWidget(left_scroll)

        # Panel central: visor tridimensional PyVista/PyVistaQt.
        self.visualization_panel = None
        self.visualization_fallback: QFrame | None = None
        self._visualization_error = ""
        try:
            from .visualization import VisualizationPanel

            self.visualization_panel = VisualizationPanel(
                self.horizontal_splitter
            )
            central_widget: QWidget = self.visualization_panel
        except ImportError as exc:
            self._visualization_error = str(exc)
            self.visualization_fallback = QFrame(self.horizontal_splitter)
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
            fallback_label.setStyleSheet("color: gray;")
            fallback_layout.addWidget(fallback_label, 1)
            central_widget = self.visualization_fallback
        self.horizontal_splitter.addWidget(central_widget)
        self.horizontal_splitter.setStretchFactor(0, 0)
        self.horizontal_splitter.setStretchFactor(1, 1)
        self.horizontal_splitter.setSizes([360, 760])
        self.vertical_splitter.addWidget(self.horizontal_splitter)

        # Panel inferior: estado, validaciones y mensajes.
        self.bottom_panel = QGroupBox(
            "Estado, validaciones y mensajes", self.vertical_splitter
        )
        bottom_layout = QVBoxLayout(self.bottom_panel)

        status_row = QHBoxLayout()
        self.status_label = QLabel("Sesión: no preparada", self.bottom_panel)
        self.status_label.setStyleSheet("font-weight: 600;")
        self.validation_label = QLabel(
            "Validación: sin validar", self.bottom_panel
        )
        self.validation_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        status_row.addWidget(self.status_label, 1)
        status_row.addWidget(self.validation_label, 1)
        bottom_layout.addLayout(status_row)

        self.dependencies_label = QLabel(self.bottom_panel)
        self.dependencies_label.setWordWrap(True)
        bottom_layout.addWidget(self.dependencies_label)

        self.messages_view = QPlainTextEdit(self.bottom_panel)
        self.messages_view.setReadOnly(True)
        self.messages_view.setMaximumBlockCount(2000)
        bottom_layout.addWidget(self.messages_view, 1)
        self.vertical_splitter.addWidget(self.bottom_panel)
        self.vertical_splitter.setStretchFactor(0, 3)
        self.vertical_splitter.setStretchFactor(1, 1)
        self.vertical_splitter.setSizes([560, 180])

        root_layout.addWidget(self.vertical_splitter, 1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Listo")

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

    def _connect_panel(self) -> None:
        self.config_panel.distribution_changed.connect(
            self._on_distribution_changed
        )
        self.config_panel.density_changed.connect(self._on_density_changed)
        self.config_panel.seed_changed.connect(self._on_seed_changed)
        self.config_panel.max_time_changed.connect(self._on_max_time_changed)
        self.config_panel.grid_changed.connect(self._on_grid_changed)
        self.config_panel.validate_requested.connect(self.validate_configuration)
        self.config_panel.prepare_requested.connect(self.prepare_simulation)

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
            self.statusBar().showMessage("Error al cargar la configuración")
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
            self.statusBar().showMessage("Error al guardar la configuración")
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

    # ------------------------------------------------------- visualizacion
    def _initialize_visualization(self) -> None:
        if self.visualization_panel is None:
            return
        temperature = self.controller.get_initial_temperature()
        mask = self.controller.get_obstacle_mask()
        grid = self.controller.grid_summary()
        dx = grid.get("dx")
        if temperature is None or mask is None or dx is None:
            return
        try:
            self.visualization_panel.initialize_field(temperature, mask, dx)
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

    def _log_dependency_state(self) -> None:
        info = self.controller.dependency_summary()
        text = self._dependency_text(info)
        self.dependencies_label.setText(text)
        if info.get("uses_provisional", False):
            self.dependencies_label.setStyleSheet("color: #8a5a00;")
        else:
            self.dependencies_label.setStyleSheet("")

    def _update_status(self) -> None:
        info = self.controller.session_info()
        if not info.get("prepared", False):
            self.status_label.setText("Sesión: no preparada")
            return
        shape = "×".join(str(n) for n in (info.get("grid_shape") or ()))
        obstacles = info.get("obstacle_cells", 0)
        fraction = float(info.get("obstacle_fraction", 0.0)) * 100.0
        self.status_label.setText(
            f"Sesión preparada · t={info['time']:.4g} s · "
            f"iter={info['iteration']} · campo {shape} · "
            f"obstáculos: {obstacles} ({fraction:.1f} %)"
        )

    def append_message(self, text: str, *, level: str = "info") -> None:
        prefix = {
            "error": "[Error] ",
            "warning": "[Advertencia] ",
            "success": "[OK] ",
        }.get(level, "")
        self.messages_view.appendPlainText(f"{prefix}{text}")

    def _on_validated(self, result: Mapping[str, Any]) -> None:
        errors = result.get("errors", [])
        warnings = result.get("warnings", [])
        if not isinstance(errors, (list, tuple)):
            errors = [str(errors)]
        if not isinstance(warnings, (list, tuple)):
            warnings = [str(warnings)]
        if result.get("valid", False):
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
        return (
            f"Sesión preparada: campo inicial {shape} ({total} celdas); "
            f"máscara de obstáculos: {obstacles} celdas bloqueadas "
            f"({fraction:.1f} %); {temperature_text}; "
            f"t={info.get('time', 0.0):.4g} s; iteración={info.get('iteration', 0)}. "
            f"{dep_text}"
        )

    def _on_controller_event(self, event: str, payload: dict[str, Any]) -> None:
        if event == "config_changed":
            self._refresh_from_config()
            self._mark_visualization_outdated()
            if payload.get("invalidated_session"):
                self.append_message(
                    "Sesión invalidada: la configuración cambió. "
                    "Vuelva a preparar la simulación.",
                    level="warning",
                )
            return
        if event == "config_loaded":
            self._refresh_from_config()
            self._mark_visualization_outdated()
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
            self.statusBar().showMessage("Configuración guardada")
            return
        if event == "config_reset":
            self._refresh_from_config()
            self._mark_visualization_outdated()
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
            self.append_message(
                str(payload.get("error", "No se preparó la sesión.")),
                level="error",
            )
            self._update_status()
            return
        if event == "session_error":
            self.append_message(
                str(payload.get("error", "Error al inicializar la sesión.")),
                level="error",
            )
            self._update_status()
            return
        if event == "session_prepared":
            info = payload.get("session_info", {})
            self._update_status()
            self.append_message(
                self._format_session_info(info), level="success"
            )
            self.statusBar().showMessage("Sesión preparada (t = 0)")
            self._initialize_visualization()
            return
        if event == "session_invalidated":
            self._update_status()
            self._mark_visualization_outdated()
            self.append_message("Sesión invalidada.", level="warning")

    # --------------------------------------------------------------- cierre
    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - API Qt
        self.controller.remove_listener(self._listener)
        if self.visualization_panel is not None:
            try:
                self.visualization_panel.close()
            except Exception:  # noqa: BLE001 - cierre defensivo
                pass
        super().closeEvent(event)
