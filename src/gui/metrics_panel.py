"""Panel compacto de metricas y graficas temporales (I4 V0.7).

Los valores se toman directamente de ``SimulationSession``/I3
(``get_current_metrics``, ``get_metrics_summary`` y ``get_history``); este
modulo no recalcula metricas cientificas. Los valores no disponibles se
muestran como guiones o «No disponible», nunca como cero. La actualizacion de
las graficas se limita mediante un intervalo minimo configurable.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)


def _available_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if not isinstance(value, (int, float)):
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
    number = float(value)
    if not math.isfinite(number):
        return None
    return number


def _format_optional(
    value: Any,
    *,
    decimals: int = 3,
    unit: str = "",
) -> str:
    number = _available_number(value)
    if number is None:
        return "—"
    return f"{number:.{decimals}f}{unit}" if unit else f"{number:.{decimals}f}"


class MetricsPanel(QWidget):
    """Panel de metricas instantaneas y graficas de varianza/gradiente."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        graph_interval_s: float = 0.25,
    ) -> None:
        super().__init__(parent)
        if not math.isfinite(float(graph_interval_s)) or float(graph_interval_s) < 0.0:
            raise ValueError("graph_interval_s debe ser un numero finito no negativo.")
        self.graph_interval_s = float(graph_interval_s)
        self._last_graph_time: float | None = None
        self.graph_update_count = 0
        self.label_update_count = 0
        self.history_length = 0

        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(6)

        info_group = QGroupBox("Métricas de la simulación", self)
        info_layout = QFormLayout(info_group)
        info_layout.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        self.time_label = QLabel("—", info_group)
        self.iteration_label = QLabel("—", info_group)
        progress_container = QWidget(info_group)
        progress_layout = QHBoxLayout(progress_container)
        progress_layout.setContentsMargins(0, 0, 0, 0)
        progress_layout.setSpacing(4)
        self.progress_bar = QProgressBar(progress_container)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_label = QLabel("—", progress_container)
        progress_layout.addWidget(self.progress_bar, 1)
        progress_layout.addWidget(self.progress_label)
        self.temperature_min_label = QLabel("—", info_group)
        self.temperature_max_label = QLabel("—", info_group)
        self.temperature_mean_label = QLabel("—", info_group)
        self.variance_label = QLabel("—", info_group)
        self.gradient_label = QLabel("—", info_group)
        self.homogenization_label = QLabel("—", info_group)
        self.homogenization_time_label = QLabel("—", info_group)
        self.effective_diffusivity_label = QLabel("No disponible", info_group)

        info_layout.addRow("Tiempo físico:", self.time_label)
        info_layout.addRow("Iteración:", self.iteration_label)
        info_layout.addRow("Progreso:", progress_container)
        info_layout.addRow("Temperatura mínima:", self.temperature_min_label)
        info_layout.addRow("Temperatura máxima:", self.temperature_max_label)
        info_layout.addRow("Temperatura promedio:", self.temperature_mean_label)
        info_layout.addRow("Varianza espacial:", self.variance_label)
        info_layout.addRow("Gradiente térmico medio:", self.gradient_label)
        info_layout.addRow("Homogenización:", self.homogenization_label)
        info_layout.addRow("Tiempo homogenización:", self.homogenization_time_label)
        info_layout.addRow("Difusividad efectiva:", self.effective_diffusivity_label)
        for label in (
            self.time_label,
            self.iteration_label,
            self.progress_label,
            self.temperature_min_label,
            self.temperature_max_label,
            self.temperature_mean_label,
            self.variance_label,
            self.gradient_label,
            self.homogenization_label,
            self.homogenization_time_label,
            self.effective_diffusivity_label,
        ):
            label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            label.setWordWrap(True)
        root.addWidget(info_group)

        graph_group = QGroupBox("Evolución temporal (I3)", self)
        graph_layout = QVBoxLayout(graph_group)
        graph_layout.setContentsMargins(4, 4, 4, 4)
        self.figure = Figure(figsize=(3.0, 3.0), tight_layout=True)
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setMinimumHeight(220)
        self.variance_axes = self.figure.add_subplot(211)
        self.gradient_axes = self.figure.add_subplot(212)
        self.variance_axes.set_title("Varianza espacial (K²)", fontsize=8)
        self.gradient_axes.set_title("Gradiente térmico medio (K/m)", fontsize=8)
        self.gradient_axes.set_xlabel("t (s)", fontsize=8)
        for axes in (self.variance_axes, self.gradient_axes):
            axes.tick_params(labelsize=7)
        (self.variance_line,) = self.variance_axes.plot(
            [], [], color="#1f77b4", linewidth=1.2
        )
        (self.gradient_line,) = self.gradient_axes.plot(
            [], [], color="#d62728", linewidth=1.2
        )
        self._empty_axes()
        graph_layout.addWidget(self.canvas, 1)
        root.addWidget(graph_group, 1)

    # ------------------------------------------------------------- limpieza
    def _empty_axes(self) -> None:
        for axes in (self.variance_axes, self.gradient_axes):
            axes.set_xlim(0.0, 1.0)
            axes.set_ylim(0.0, 1.0)

    def clear(self) -> None:
        """Limpia etiquetas y graficas sin representar faltantes como cero."""
        self.time_label.setText("—")
        self.iteration_label.setText("—")
        self.progress_bar.setValue(0)
        self.progress_label.setText("—")
        self.temperature_min_label.setText("—")
        self.temperature_max_label.setText("—")
        self.temperature_mean_label.setText("—")
        self.variance_label.setText("—")
        self.gradient_label.setText("—")
        self.homogenization_label.setText("—")
        self.homogenization_time_label.setText("—")
        self.effective_diffusivity_label.setText("No disponible")
        self.variance_line.set_data([], [])
        self.gradient_line.set_data([], [])
        self._empty_axes()
        self.canvas.draw_idle()
        self._last_graph_time = None
        self.history_length = 0

    # ---------------------------------------------------------- actualizacion
    def update_metrics(
        self,
        snapshot: Mapping[str, Any],
        *,
        history: Sequence[Mapping[str, Any]] | None = None,
        history_provider: Callable[[], Sequence[Mapping[str, Any]]] | None = None,
        force: bool = False,
    ) -> None:
        """Actualiza etiquetas y, con limite de frecuencia, las graficas."""
        self.label_update_count += 1
        if not snapshot.get("prepared", False):
            self.clear()
            return
        time_value = _available_number(snapshot.get("time"))
        max_time = _available_number(snapshot.get("max_time"))
        iteration = _available_number(snapshot.get("iteration"))
        max_iterations = _available_number(snapshot.get("max_iterations"))
        progress = _available_number(snapshot.get("progress"))

        if time_value is not None and max_time is not None:
            self.time_label.setText(f"{time_value:.4f} s / {max_time:.4f} s")
        elif time_value is not None:
            self.time_label.setText(f"{time_value:.4f} s")
        else:
            self.time_label.setText("—")

        if iteration is not None and max_iterations is not None:
            self.iteration_label.setText(f"{int(iteration)} / {int(max_iterations)}")
        elif iteration is not None:
            self.iteration_label.setText(str(int(iteration)))
        else:
            self.iteration_label.setText("—")

        if progress is not None:
            percent = max(0.0, min(1.0, progress)) * 100.0
            self.progress_bar.setValue(int(round(percent)))
            self.progress_label.setText(f"{percent:.1f} %")
        else:
            self.progress_bar.setValue(0)
            self.progress_label.setText("—")

        self.temperature_min_label.setText(
            _format_optional(snapshot.get("temperature_min"), decimals=3, unit=" °C")
        )
        self.temperature_max_label.setText(
            _format_optional(snapshot.get("temperature_max"), decimals=3, unit=" °C")
        )
        self.temperature_mean_label.setText(
            _format_optional(snapshot.get("temperature_mean"), decimals=3, unit=" °C")
        )
        self.variance_label.setText(
            _format_optional(
                snapshot.get("temperature_variance"), decimals=4, unit=" K²"
            )
        )
        self.gradient_label.setText(
            _format_optional(
                snapshot.get("thermal_gradient"), decimals=4, unit=" K/m"
            )
        )

        self.homogenization_label.setText(
            "Homogeneizada" if snapshot.get("homogenized", False) else "No homogeneizada"
        )
        self.homogenization_time_label.setText(
            _format_optional(
                snapshot.get("homogenization_time"), decimals=4, unit=" s"
            )
        )
        diffusivity = _available_number(snapshot.get("effective_diffusivity"))
        if diffusivity is None:
            self.effective_diffusivity_label.setText("No disponible")
        else:
            r2 = _available_number(snapshot.get("effective_diffusivity_r2"))
            if r2 is None:
                self.effective_diffusivity_label.setText(
                    f"{diffusivity:.4g} m²/s"
                )
            else:
                self.effective_diffusivity_label.setText(
                    f"{diffusivity:.4g} m²/s (R² = {r2:.3f})"
                )

        now = time.monotonic()
        due = (
            force
            or self._last_graph_time is None
            or (now - self._last_graph_time) >= self.graph_interval_s
        )
        if not due:
            return
        if history is None and history_provider is not None:
            history = history_provider()
        if history is not None:
            self._update_graphs(history)
            self._last_graph_time = now
            self.graph_update_count += 1

    def _update_graphs(self, history: Sequence[Mapping[str, Any]]) -> None:
        times: list[float] = []
        variances: list[float] = []
        gradients: list[float] = []
        for record in history:
            if not isinstance(record, Mapping):
                continue
            timestamp = _available_number(record.get("time"))
            variance = _available_number(record.get("temperature_variance"))
            gradient = _available_number(record.get("thermal_gradient"))
            if timestamp is None or variance is None or gradient is None:
                continue
            times.append(timestamp)
            variances.append(variance)
            gradients.append(gradient)
        self.history_length = len(times)
        self.variance_line.set_data(times, variances)
        self.gradient_line.set_data(times, gradients)
        for axes in (self.variance_axes, self.gradient_axes):
            if len(times) == 0:
                axes.set_xlim(0.0, 1.0)
                axes.set_ylim(0.0, 1.0)
            else:
                if len(times) == 1:
                    t0 = times[0]
                    axes.set_xlim(t0 - 0.5, t0 + 0.5)
                axes.relim()
                axes.autoscale_view()
        self.canvas.draw_idle()
