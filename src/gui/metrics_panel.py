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
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QGridLayout,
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
        self.graph_full_redraw_count = 0
        self.label_update_count = 0
        self.history_length = 0
        self._blit_background = None
        self._x_upper: float | None = None
        self._variance_ymax: float | None = None
        self._gradient_ymax: float | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        root.setSpacing(6)

        info_group = QGroupBox("Métricas de la simulación", self)
        info_layout = QGridLayout(info_group)
        info_layout.setContentsMargins(8, 8, 8, 6)
        info_layout.setHorizontalSpacing(8)
        info_layout.setVerticalSpacing(4)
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
        self.progress_bar.setMaximumHeight(14)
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

        def caption(text: str, tooltip: str = "") -> QLabel:
            label = QLabel(text, info_group)
            label.setStyleSheet("color: #475569; font-weight: 600;")
            if tooltip:
                label.setToolTip(tooltip)
            return label

        info_layout.addWidget(caption("Tiempo físico"), 0, 0)
        info_layout.addWidget(self.time_label, 0, 1)
        info_layout.addWidget(caption("Iteración"), 0, 2)
        info_layout.addWidget(self.iteration_label, 0, 3)
        info_layout.addWidget(caption("Progreso"), 1, 0)
        info_layout.addWidget(progress_container, 1, 1, 1, 3)
        info_layout.addWidget(caption("T mínima"), 2, 0)
        info_layout.addWidget(self.temperature_min_label, 2, 1)
        info_layout.addWidget(caption("T máxima"), 2, 2)
        info_layout.addWidget(self.temperature_max_label, 2, 3)
        info_layout.addWidget(caption("T media"), 3, 0)
        info_layout.addWidget(self.temperature_mean_label, 3, 1)
        info_layout.addWidget(caption("Varianza"), 3, 2)
        info_layout.addWidget(self.variance_label, 3, 3)
        info_layout.addWidget(caption("Gradiente medio"), 4, 0)
        info_layout.addWidget(self.gradient_label, 4, 1, 1, 3)
        info_layout.addWidget(caption("Homogenización"), 5, 0)
        info_layout.addWidget(self.homogenization_label, 5, 1)
        info_layout.addWidget(caption("t homogenización"), 5, 2)
        info_layout.addWidget(self.homogenization_time_label, 5, 3)
        info_layout.addWidget(caption("Difusividad efectiva"), 6, 0)
        info_layout.addWidget(self.effective_diffusivity_label, 6, 1, 1, 3)
        info_layout.setColumnStretch(1, 1)
        info_layout.setColumnStretch(3, 1)

        fixed_font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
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
            label.setFont(fixed_font)
        root.addWidget(info_group)

        graph_group = QGroupBox("Evolución temporal (I3)", self)
        graph_layout = QVBoxLayout(graph_group)
        graph_layout.setContentsMargins(4, 4, 4, 4)
        self.figure = Figure(figsize=(3.0, 3.0), tight_layout=True)
        self.figure.patch.set_facecolor("#ffffff")
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setMinimumHeight(200)
        self.variance_axes = self.figure.add_subplot(211)
        self.gradient_axes = self.figure.add_subplot(212)
        self.variance_axes.set_title("Varianza espacial (K²)", fontsize=8.5)
        self.gradient_axes.set_title(
            "Gradiente térmico medio (K/m)", fontsize=8.5
        )
        self.gradient_axes.set_xlabel("t (s)", fontsize=8)
        for axes in (self.variance_axes, self.gradient_axes):
            axes.tick_params(labelsize=7)
            axes.set_facecolor("#fbfcfe")
            axes.grid(True, alpha=0.25, linewidth=0.5)
        (self.variance_line,) = self.variance_axes.plot(
            [], [], color="#2563eb", linewidth=1.3
        )
        (self.gradient_line,) = self.gradient_axes.plot(
            [], [], color="#dc2626", linewidth=1.3
        )
        self._empty_axes()
        self.canvas.mpl_connect("resize_event", self._on_canvas_resize)
        graph_layout.addWidget(self.canvas, 1)
        root.addWidget(graph_group, 1)

    # ------------------------------------------------------------- limpieza
    def _empty_axes(self) -> None:
        for axes in (self.variance_axes, self.gradient_axes):
            axes.set_xlim(0.0, 1.0)
            axes.set_ylim(0.0, 1.0)

    def _invalidate_background(self) -> None:
        self._blit_background = None

    def _on_canvas_resize(self, _event) -> None:
        self._invalidate_background()

    def _refresh_background(self) -> None:
        """Redibuja ejes/etiquetas una vez y guarda la region para blitting."""
        self.variance_line.set_visible(False)
        self.gradient_line.set_visible(False)
        self.canvas.draw()
        self._blit_background = self.canvas.copy_from_bbox(self.figure.bbox)
        self.variance_line.set_visible(True)
        self.gradient_line.set_visible(True)
        self.graph_full_redraw_count += 1
        try:
            self.canvas.restore_region(self._blit_background)
            self.variance_axes.draw_artist(self.variance_line)
            self.gradient_axes.draw_artist(self.gradient_line)
            self.canvas.blit(self.figure.bbox)
        except Exception:  # noqa: BLE001 - respaldo sin blitting
            self._invalidate_background()

    def clear(self, *, redraw: bool = True) -> None:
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
        self._x_upper = None
        self._variance_ymax = None
        self._gradient_ymax = None
        self._invalidate_background()
        if redraw:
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
            self._update_graphs(history, max_time=max_time)
            self._last_graph_time = now
            self.graph_update_count += 1

    def _update_graphs(
        self,
        history: Sequence[Mapping[str, Any]],
        *,
        max_time: float | None = None,
    ) -> None:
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

        if len(times) == 0:
            if self._x_upper is not None or self._variance_ymax is not None:
                self._x_upper = None
                self._variance_ymax = None
                self._gradient_ymax = None
                self._empty_axes()
                self._invalidate_background()
            return

        # Escalas estables: crecen solo si es necesario; el eje X usa max_time.
        x_candidate = max(
            [float(max_time or 0.0), float(times[-1]), 1e-12]
        )
        x_upper = self._x_upper
        if x_upper is None or x_candidate > x_upper * 1.001:
            x_upper = max(x_candidate, 1e-12)
            if max_time and x_upper > float(max_time) * 1.05:
                x_upper = float(max_time)
        variance_max_data = max(variances) if variances else 0.0
        gradient_max_data = max(gradients) if gradients else 0.0
        variance_ymax = self._variance_ymax
        if variance_ymax is None or variance_max_data > variance_ymax * 0.98:
            variance_ymax = max(variance_max_data * 1.08, 1.0)
            if variance_max_data == 0.0:
                variance_ymax = 1.0
        gradient_ymax = self._gradient_ymax
        if gradient_ymax is None or gradient_max_data > gradient_ymax * 0.98:
            gradient_ymax = max(gradient_max_data * 1.08, 1.0)
            if gradient_max_data == 0.0:
                gradient_ymax = 1.0

        limits_changed = (
            self._x_upper != x_upper
            or self._variance_ymax != variance_ymax
            or self._gradient_ymax != gradient_ymax
        )
        if limits_changed:
            self._x_upper = x_upper
            self._variance_ymax = variance_ymax
            self._gradient_ymax = gradient_ymax
            self.variance_axes.set_xlim(0.0, x_upper)
            self.variance_axes.set_ylim(0.0, variance_ymax)
            self.gradient_axes.set_xlim(0.0, x_upper)
            self.gradient_axes.set_ylim(0.0, gradient_ymax)
            self._invalidate_background()

        if self._blit_background is None:
            self._refresh_background()
        else:
            try:
                self.canvas.restore_region(self._blit_background)
                self.variance_axes.draw_artist(self.variance_line)
                self.gradient_axes.draw_artist(self.gradient_line)
                self.canvas.blit(self.figure.bbox)
            except Exception:  # noqa: BLE001 - respaldo ante backend sin blit
                self._invalidate_background()
                self._refresh_background()
        self.canvas.flush_events()
