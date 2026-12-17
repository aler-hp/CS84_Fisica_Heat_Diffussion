"""Evaluación visual V0.9.2 con campos reales del simulador.

Genera hojas de contacto (absoluto vs adaptativo) para el caso base y las
distribuciones aleatoria, ordenada y agrupada al 20 % y 30 %, en los tiempos
físicos 0.000, 0.025, 0.050, 0.100, 0.200 y 0.350 s. También verifica cortes
XY/XZ/YZ y conservación de cámara, y escribe un informe JSON con métricas
reales de sesión y opacidades calculadas por el visor.

Uso:
    python scripts/evaluate_visual_diffusion.py \
        --output-dir results/gui_redesign_v092/evaluation
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

TIMES: tuple[float, ...] = (0.000, 0.025, 0.050, 0.100, 0.200, 0.350)
SCENARIOS: tuple[tuple[str, str, float | None], ...] = (
    ("baseline", "baseline", None),
    ("random_20", "random", 0.20),
    ("random_30", "random", 0.30),
    ("ordered_20", "ordered", 0.20),
    ("ordered_30", "ordered", 0.30),
    ("clustered_20", "clustered", 0.20),
    ("clustered_30", "clustered", 0.30),
)


def _wait(app, ms: int = 120) -> None:
    deadline = time.monotonic() + ms / 1000.0
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.005)
    app.processEvents()


def _camera_state(camera) -> list[float]:
    return [
        float(v)
        for v in (
            *camera.position,
            *camera.focal_point,
            *camera.up,
            float(camera.view_angle),
        )
    ]


def _viewer_crop(window, viewer) -> Any:
    from PySide6.QtCore import QPoint, QRect
    from PySide6.QtGui import QImage

    pixmap = window.grab()
    scale = pixmap.width() / max(1, window.width())
    origin = viewer.mapTo(window, QPoint(0, 0))
    rect = QRect(
        int(origin.x() * scale),
        int(origin.y() * scale),
        max(1, int(viewer.width() * scale)),
        max(1, int(viewer.height() * scale)),
    )
    cropped = pixmap.copy(rect)
    return cropped.toImage().convertToFormat(QImage.Format.Format_ARGB32)


def _image_stats(image) -> dict[str, float]:
    width = image.width()
    height = image.height()
    ptr = image.constBits()
    array = np.frombuffer(ptr, dtype=np.uint8).reshape(height, image.bytesPerLine())
    rgb = array[:, : width * 4].reshape(height, width, 4)[:, :, :3].astype(float)
    luminance = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
    return {
        "mean_luminance": round(float(np.mean(luminance)), 3),
        "std_luminance": round(float(np.std(luminance)), 3),
        "max_luminance": round(float(np.max(luminance)), 3),
        "lit_fraction": round(float(np.mean(luminance > 35.0)), 4),
    }


def _make_contact_sheet(
    rows: list[tuple[str, list[Any]]],
    titles: list[str],
    output_path: Path,
    *,
    dark: bool = True,
) -> None:
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QColor, QFont, QImage, QPainter

    columns = len(titles)
    thumb_width = 360
    first = rows[0][1][0]
    aspect = first.height() / max(1, first.width())
    thumb_height = max(180, int(round(thumb_width * aspect)))
    label_height = 24
    margin = 8
    sheet_width = columns * thumb_width + (columns + 1) * margin
    sheet_height = len(rows) * (thumb_height + label_height) + (
        len(rows) + 1
    ) * margin
    sheet = QImage(sheet_width, sheet_height, QImage.Format.Format_ARGB32)
    sheet.fill(QColor("#191D24") if dark else QColor("#f3f4f6"))
    painter = QPainter(sheet)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    font = QFont("Segoe UI", 9)
    font.setBold(True)
    painter.setFont(font)
    for row_index, (row_label, images) in enumerate(rows):
        y = margin + row_index * (thumb_height + label_height + margin)
        for col_index, image in enumerate(images):
            x = margin + col_index * (thumb_width + margin)
            scaled = image.scaled(
                thumb_width,
                thumb_height,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawImage(x, y, scaled)
            painter.setPen(
                QColor("#E1E7EF") if dark else QColor("#1F2937")
            )
            label = (
                f"{row_label} · t = {titles[col_index]} s"
                if row_label
                else f"t = {titles[col_index]} s"
            )
            painter.drawText(
                QRect(x, y + thumb_height, thumb_width, label_height),
                Qt.AlignmentFlag.AlignCenter,
                label,
            )
    painter.end()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(str(output_path))


def _prepare_config(name: str, density: float | None) -> dict[str, Any]:
    config = json.loads(
        (ROOT / "configs" / "demo" / f"{name}.json").read_text(encoding="utf-8")
    )
    if density is not None:
        config["obstacles"]["density"] = float(density)
    return config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "results" / "gui_redesign_v092" / "evaluation",
    )
    parser.add_argument(
        "--scenarios",
        nargs="+",
        default=[entry[0] for entry in SCENARIOS],
        choices=[entry[0] for entry in SCENARIOS],
    )
    parser.add_argument("--show-window", action="store_true")
    args = parser.parse_args(argv)

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    try:
        from gui.theme import build_stylesheet

        app.setStyle("Fusion")
        app.setStyleSheet(build_stylesheet())
    except ImportError:
        pass

    import gui.visualization as viz
    from gui.controller import GuiController
    from gui.window import MainWindow

    output_dir = args.output_dir
    if not output_dir.is_absolute():
        output_dir = ROOT / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    report: dict[str, Any] = {
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": "simulador real I1/I2/I3 via GuiController/SimulationSession",
        "field_cmap": viz.FIELD_CMAP_NAME,
        "field_cmap_colors": list(viz.FIELD_CMAP_COLORS),
        "thermal_opacity_floor": viz.THERMAL_OPACITY_FLOOR,
        "times_s": list(TIMES),
        "scenarios": {},
    }

    selected = set(args.scenarios)
    for scenario_name, config_name, density in SCENARIOS:
        if scenario_name not in selected:
            continue
        print(f"[eval] {scenario_name}...", flush=True)
        config = _prepare_config(config_name, density)
        controller = GuiController(config=config)
        window = MainWindow(
            controller=controller,
            compute_interval_ms=100_000,
            render_interval_ms=100_000,
        )
        window.resize(1440, 900)
        window.show()
        _wait(app, 100)
        prepared = window.prepare_simulation()
        if not prepared.get("ok"):
            print(f"[eval] error preparando {scenario_name}: {prepared}", file=sys.stderr)
            window.close()
            continue
        _wait(app, 200)
        assert window.visualization_panel is not None
        viewer = window.visualization_panel.viewer
        controls = window.visualization_panel.controls
        window.visualization_panel.set_display_mode("thermal")
        window.visualization_panel.set_obstacles_visible(True)
        window.visualization_panel.set_obstacle_opacity(0.55)
        _wait(app, 120)
        camera_initial = _camera_state(viewer.plotter.camera)
        visible_axes_initial = (
            viewer.bounds_axes_actor is not None
            and int(viewer.bounds_axes_actor.GetVisibility()) == 1
        )

        rows_images: list[tuple[str, list[Any]]] = [
            ("Absoluto", []),
            ("Adaptativo", []),
        ]
        scenario_records: dict[str, Any] = {
            "config": config_name,
            "density": density,
            "times": {},
            "camera_preserved": True,
            "axes_visible": visible_axes_initial,
            "slices": {},
        }
        current_step = 0
        slices_images: list[Any] = []
        slices_titles: list[str] = []
        for target_time in TIMES:
            target_step = int(round(target_time / 0.001))
            delta = max(0, target_step - current_step)
            if delta:
                controller.session.step(delta)
            current_step = target_step
            window._render_simulation(force=True)
            _wait(app, 90)
            snapshot = controller.metrics_snapshot()
            temperatures = viewer.current_temperature
            mask = viewer.current_mask
            free = temperatures[~mask]
            raw_min = float(np.min(free))
            raw_max = float(np.max(free))
            mid = 0.5 * (raw_min + raw_max)
            time_record: dict[str, Any] = {
                "time_s": target_time,
                "iteration": int(snapshot.get("iteration") or 0),
                "temperature_min": round(float(snapshot.get("temperature_min") or raw_min), 4),
                "temperature_max": round(float(snapshot.get("temperature_max") or raw_max), 4),
                "temperature_mean": round(float(snapshot.get("temperature_mean") or float(np.mean(free))), 4),
                "variance": snapshot.get("temperature_variance"),
                "gradient": snapshot.get("thermal_gradient"),
                "homogenized": bool(snapshot.get("homogenized", False)),
                "obstacles": int(snapshot.get("obstacle_cells") or 0),
                "raw_contrast": round(raw_max - raw_min, 6),
                "modes": {},
            }
            for row_index, behavior in enumerate(("absolute", "adaptive")):
                window.visualization_panel.set_thermal_behavior(behavior)
                _wait(app, 90)
                camera_now = _camera_state(viewer.plotter.camera)
                camera_ok = bool(
                    np.allclose(camera_now, camera_initial, rtol=0, atol=1e-6)
                )
                scenario_records["camera_preserved"] &= camera_ok
                opacities = viewer.thermal_opacity_for_temperature(
                    np.array([raw_min, mid, raw_max])
                )
                image = _viewer_crop(window, viewer)
                rows_images[row_index][1].append(image)
                stats = _image_stats(image)
                time_record["modes"][behavior] = {
                    "opacity_min_mid_max": [
                        round(float(value), 5) for value in opacities
                    ],
                    "adaptive_reference_contrast": (
                        round(float(viewer.adaptive_reference_contrast), 6)
                        if viewer.adaptive_reference_contrast is not None
                        else None
                    ),
                    "camera_preserved": camera_ok,
                    **stats,
                }
            scenario_records["times"][f"{target_time:.3f}"] = time_record

            if scenario_name == "baseline" and math.isclose(target_time, 0.050):
                for axis, button in (
                    ("XY", controls.view_xy_button),
                    ("XZ", controls.view_xz_button),
                    ("YZ", controls.view_yz_button),
                ):
                    button.click()
                    _wait(app, 90)
                    slices_images.append(_viewer_crop(window, viewer))
                    slices_titles.append(axis)
                    scenario_records["slices"][axis] = {
                        "viewer_mode": viewer.mode,
                        "slice_axis": viewer.slice_axis,
                        "slice_index": viewer.slice_index,
                    }
                controls.view_3d_button.click()
                _wait(app, 80)

        sheet_path = output_dir / f"contact_{scenario_name}.png"
        _make_contact_sheet(
            [(label, images) for label, images in rows_images],
            [f"{value:.3f}" for value in TIMES],
            sheet_path,
        )
        scenario_records["contact_sheet"] = str(
            sheet_path.relative_to(ROOT).as_posix()
        )
        if slices_images:
            slice_path = output_dir / "contact_baseline_slices_t0.050.png"
            _make_contact_sheet(
                [("Cortes", slices_images)],
                slices_titles,
                slice_path,
            )
            scenario_records["slices_contact_sheet"] = str(
                slice_path.relative_to(ROOT).as_posix()
            )
        report["scenarios"][scenario_name] = scenario_records
        window.close()
        app.processEvents()
        _wait(app, 60)

    report_path = output_dir / "evaluation.json"
    report_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("informe", report_path)
    for name, record in report["scenarios"].items():
        print(
            name,
            "camera_preserved=", record["camera_preserved"],
            "times=", len(record["times"]),
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
