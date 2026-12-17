"""Panel compacto de metricas y graficas temporales (I4 V0.7–V0.9.1).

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
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QProgressBar,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .theme import PALETTE, graph_colors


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
    scientific_below: float | None = None,
) -> str:
    number = _available_number(value)
    if number is None:
        return "—"
    if (
        scientific_below is not None
        and number != 0.0
        and abs(number) < scientific_below
    ):
        text = f"{number:.3e}"
    else:
        text = f"{number:.{decimals}f}"
    return f"{text}{unit}" if unit else text


class MetricsPanel(QFrame):
    """Panel de métricas instantáneas y gráficas de varianza/gradiente."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        graph_interval_s: float = 0.25,
        playback: Any = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("metricsPanel")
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

        # Los indicadores de tiempo/iteración/progreso pertenecen visualmente a
        # la barra de reproducción; aquí se conservan alias para compatibilidad.
        if playback is not None:
            self.time_label = playback.time_label
            self.iteration_label = playback.iteration_label
            self.progress_bar = playback.progress_bar
            self.progress_label = playback.progress_label
        else:
            self.time_label = QLabel("—", self)
            self.iteration_label = QLabel("—", self)
            self.progress_bar = QProgressBar(self)
            self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(0)
            self.progress_bar.setVisible(False)
            self.progress_label = QLabel("—", self)
            for widget in (
                self.time_label,
                self.iteration_label,
                self.progress_bar,
                self.progress_label,
            ):
                widget.setVisible(False)

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        heading = QLabel("MÉTRICAS", self)
        heading.setStyleSheet(
            f"color: {PALETTE['accent']}; font-size: 11px; font-weight: 700;"
            " letter-spacing: 1px;"
        )
        root.addWidget(heading)

        self.source_warning_label = QLabel(
            "Fuente térmica permanente: conservación de energía y difusividad "
            "efectiva no aplicables; no forma parte del diseño oficial.",
            self,
        )
        self.source_warning_label.setObjectName("sourceWarning")
        self.source_warning_label.setWordWrap(True)
        self.source_warning_label.setToolTip(
            "La región caliente se mantiene a temperatura constante en cada "
            "iteración física: la media térmica puede cambiar y la difusividad "
            "efectiva no es equivalente a difusión libre."
        )
        self.source_warning_label.setVisible(False)
        root.addWidget(self.source_warning_label)

        value_font = QFont(self.font())
        try:
            value_font.setFeature(QFont.Tag("tnum"), 1)
        except Exception:  # noqa: BLE001 - Qt sin soporte de features
            pass

        self.temperature_mean_label = QLabel("—", self)
        self.temperature_min_label = QLabel("—", self)
        self.temperature_max_label = QLabel("—", self)
        self.variance_label = QLabel("—", self)
        self.gradient_label = QLabel("—", self)
        self.homogenization_label = QLabel("—", self)
        self.homogenization_time_label = QLabel("—", self)
        self.effective_diffusivity_label = QLabel("No disponible", self)

        for label in (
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
            label.setFont(value_font)
            label.setStyleSheet(
                f"color: {PALETTE['text']}; font-size: 15px; font-weight: 600;"
                " font-family: 'Segoe UI', 'Inter', sans-serif;"
            )

        cards = QGridLayout()
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setHorizontalSpacing(6)
        cards.setVerticalSpacing(6)
        self.metric_cards: dict[str, QFrame] = {}

        def card(
            key: str,
            caption_text: str,
            value_label: QLabel,
            *,
            tooltip: str = "",
            row: int,
            column: int,
            column_span: int = 1,
        ) -> None:
            frame = QFrame(self)
            frame.setObjectName("metricCard")
            frame_layout = QVBoxLayout(frame)
            frame_layout.setContentsMargins(8, 6, 8, 6)
            frame_layout.setSpacing(2)
            caption = QLabel(caption_text.upper(), frame)
            caption.setWordWrap(True)
            caption.setMinimumWidth(0)
            caption.setSizePolicy(
                QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
            )
            caption.setStyleSheet(
                f"color: {PALETTE['text_muted']}; font-size: 10px;"
                " font-weight: 600; letter-spacing: 0.4px;"
            )
            if tooltip:
                frame.setToolTip(tooltip)
                caption.setToolTip(tooltip)
                value_label.setToolTip(tooltip)
            frame_layout.addWidget(caption)
            value_label.setParent(frame)
            frame_layout.addWidget(value_label)
            cards.addWidget(frame, row, column, 1, column_span)
            self.metric_cards[key] = frame

        card(
            "mean",
            "Temperatura media",
            self.temperature_mean_label,
            tooltip="Temperatura media en celdas libres (I3).",
            row=0,
            column=0,
            column_span=2,
        )
        card(
            "min",
            "Temperatura mínima",
            self.temperature_min_label,
            tooltip="Temperatura mínima en celdas libres (I3).",
            row=1,
            column=0,
        )
        card(
            "max",
            "Temperatura máxima",
            self.temperature_max_label,
            tooltip="Temperatura máxima en celdas libres (I3).",
            row=1,
            column=1,
        )
        card(
            "variance",
            "Varianza espacial",
            self.variance_label,
            tooltip="Varianza espacial de la temperatura en celdas libres (I3).",
            row=2,
            column=0,
        )
        card(
            "gradient",
            "Gradiente térmico medio",
            self.gradient_label,
            tooltip="Gradiente térmico medio en celdas libres (I3).",
            row=2,
            column=1,
        )
        card(
            "homogenization",
            "Homogenización",
            self.homogenization_label,
            tooltip="Estado de homogenización según el criterio de I3.",
            row=3,
            column=0,
        )
        card(
            "homogenization_time",
            "t homogenización",
            self.homogenization_time_label,
            tooltip="Tiempo de homogenización registrado por I3.",
            row=3,
            column=1,
        )
        card(
            "diffusivity",
            "Difusividad efectiva",
            self.effective_diffusivity_label,
            tooltip="Difusividad efectiva estimada por I3 (con R² si disponible).",
            row=4,
            column=0,
            column_span=2,
        )
        cards.setColumnStretch(0, 1)
        cards.setColumnStretch(1, 1)
        root.addLayout(cards)

        graph_heading = QLabel("EVOLUCIÓN TEMPORAL", self)
        graph_heading.setStyleSheet(
            f"color: {PALETTE['text_muted']}; font-size: 10px; font-weight: 700;"
            " letter-spacing: 0.8px;"
        )
        root.addWidget(graph_heading)

        colors = graph_colors()
        self.figure = Figure(figsize=(3.0, 3.4), tight_layout=True)
        self.figure.patch.set_facecolor(colors["figure_bg"])
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setMinimumHeight(260)
        self.canvas.setMinimumWidth(0)
        self.canvas.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.canvas.setStyleSheet("background: transparent;")
        self.setMinimumWidth(0)
        self.variance_axes = self.figure.add_subplot(211)
        self.gradient_axes = self.figure.add_subplot(212)
        self.variance_axes.set_title(
            "Varianza espacial (K²)", fontsize=9.2, color=colors["text"]
        )
        self.gradient_axes.set_title(
            "Gradiente térmico medio (K/m)",
            fontsize=9.2,
            color=colors["text"],
        )
        self.gradient_axes.set_xlabel(
            "t (s)", fontsize=8.5, color=colors["muted"]
        )
        for axes in (self.variance_axes, self.gradient_axes):
            axes.tick_params(
                labelsize=7.8, colors=colors["muted"], length=3, width=0.8
            )
            axes.set_facecolor(colors["axes_bg"])
            axes.grid(
                True,
                alpha=0.30,
                linewidth=0.55,
                color=colors["grid"],
            )
            for spine in axes.spines.values():
                spine.set_color(colors["spine"])
                spine.set_linewidth(0.8)
        (self.variance_line,) = self.variance_axes.plot(
            [], [], color=colors["variance"], linewidth=1.6
        )
        (self.gradient_line,) = self.gradient_axes.plot(
            [], [], color=colors["gradient"], linewidth=1.6
        )
        self.variance_empty_text = self.variance_axes.text(
            0.5,
            0.5,
            "Sin datos",
            transform=self.variance_axes.transAxes,
            ha="center",
            va="center",
            fontsize=8,
            color=colors["muted"],
        )
        self.gradient_empty_text = self.gradient_axes.text(
            0.5,
            0.5,
            "Sin datos",
            transform=self.gradient_axes.transAxes,
            ha="center",
            va="center",
            fontsize=8,
            color=colors["muted"],
        )
        self._empty_axes()
        self.canvas.mpl_connect("resize_event", self._on_canvas_resize)
        root.addWidget(self.canvas, 1)

    # ------------------------------------------------------------- limpieza
    def _empty_axes(self) -> None:
        for axes in (self.variance_axes, self.gradient_axes):
            axes.set_xlim(0.0, 1.0)
            axes.set_ylim(0.0, 1.0)
        self.variance_empty_text.set_visible(True)
        self.gradient_empty_text.set_visible(True)

    def _invalidate_background(self) -> None:
        self._blit_background = None

    def _on_canvas_resize(self, _event) -> None:
        self._invalidate_background()

    def _refresh_background(self) -> None:
        """Redibuja ejes/etiquetas una vez y guarda la region para blitting."""
        has_data = self.history_length > 0
        self.variance_empty_text.set_visible(not has_data)
        self.gradient_empty_text.set_visible(not has_data)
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
        self.source_warning_label.setVisible(False)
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
        source_active = bool(snapshot.get("maintain_hot_temperature", False))
        self.source_warning_label.setVisible(source_active)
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
                snapshot.get("temperature_variance"),
                decimals=4,
                unit=" K²",
                scientific_below=1e-3,
            )
        )
        self.gradient_label.setText(
            _format_optional(
                snapshot.get("thermal_gradient"),
                decimals=4,
                unit=" K/m",
                scientific_below=1e-3,
            )
        )

        homogenized = bool(snapshot.get("homogenized", False))
        self.homogenization_label.setText(
            "Homogeneizada" if homogenized else "No homogeneizada"
        )
        self.homogenization_label.setStyleSheet(
            f"color: {PALETTE['success'] if homogenized else PALETTE['text']};"
            " font-size: 15px; font-weight: 600;"
            " font-family: 'Segoe UI', 'Inter', sans-serif;"
        )
        self.homogenization_time_label.setText(
            _format_optional(
                snapshot.get("homogenization_time"),
                decimals=4,
                unit=" s",
                scientific_below=1e-4,
            )
        )
        diffusivity_applicable = bool(
            snapshot.get("effective_diffusivity_applicable", not source_active)
        )
        diffusivity = _available_number(snapshot.get("effective_diffusivity"))
        if not diffusivity_applicable:
            self.effective_diffusivity_label.setText(
                "No aplicable (fuente térmica)"
            )
        elif diffusivity is None:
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
            self.variance_empty_text.set_visible(True)
            self.gradient_empty_text.set_visible(True)
            if self._x_upper is not None or self._variance_ymax is not None:
                self._x_upper = None
                self._variance_ymax = None
                self._gradient_ymax = None
                self._empty_axes()
                self._invalidate_background()
            if self._blit_background is not None:
                self.canvas.draw_idle()
            return

        self.variance_empty_text.set_visible(False)
        self.gradient_empty_text.set_visible(False)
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
