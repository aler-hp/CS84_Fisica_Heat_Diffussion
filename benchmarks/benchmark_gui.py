"""Benchmark reproducible de la GUI interactiva (I4 V0.8).

Mide por separado:
- preparacion de la GUI (validacion + sesion + escena + panel de metricas);
- coste de un paso cientifico de ``SimulationSession`` (I1 + I3);
- actualizacion de la temperatura copiada desde la sesion;
- ciclo de renderizado de la ventana (visor + metricas + estado);
- tiempo de actualizacion de graficas con 2000 puntos;
- memoria RSS del proceso antes/despues de preparar la escena.

Genera un JSON en un directorio independiente de los resultados cientificos
(por defecto ``results/gui_benchmarks``). Las pruebas se ejecutan en modo
offscreen; los tiempos de renderizado OpenGL real pueden variar en pantalla.

Uso:
    python benchmarks/benchmark_gui.py --label before --include-stress
    python benchmarks/benchmark_gui.py --label after --include-stress
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import platform
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

MATRICES: tuple[tuple[str, tuple[int, int, int]], ...] = (
    ("25x25x25", (25, 25, 25)),
    ("50x50x50", (50, 50, 50)),
    ("25x50x25", (25, 50, 25)),
    ("100x100x100", (100, 100, 100)),
)


def _memory_info() -> dict[str, float]:
    try:
        import psutil

        process = psutil.Process()
        info = process.memory_info()
        rss = float(getattr(info, "rss", 0))
        peak = float(getattr(info, "peak_wset", rss))
        return {
            "rss_mb": rss / (1024.0 * 1024.0),
            "peak_rss_mb": peak / (1024.0 * 1024.0),
        }
    except Exception:  # noqa: BLE001
        return {"rss_mb": 0.0, "peak_rss_mb": 0.0}


def _time_call(function, *args, **kwargs) -> tuple[float, Any]:
    start = time.perf_counter()
    result = function(*args, **kwargs)
    elapsed = time.perf_counter() - start
    return elapsed, result


def _build_config(
    shape: tuple[int, int, int],
    *,
    distribution: str = "none",
    density: float = 0.0,
    seed: int | None = None,
) -> dict[str, Any]:
    from experimentation import get_default_config, set_resolution

    config = set_resolution(get_default_config("baseline"), *shape, dx=0.001)
    config["run_id"] = f"gui_perf_{shape[0]}x{shape[1]}x{shape[2]}_{distribution}"
    config["experiment_id"] = "gui_performance"
    config["simulation"]["max_time"] = 0.050
    config["obstacles"] = {
        "distribution": distribution,
        "density": density,
        "seed": seed,
        "protect_hot_region": True,
    }
    return config


def _measure_graph_update(app) -> dict[str, float]:
    from gui.metrics_panel import MetricsPanel

    panel = MetricsPanel(graph_interval_s=0.0)
    history = [
        {
            "time": index * 0.001,
            "temperature_variance": max(0.01, 10.0 * (0.999 ** index)),
            "thermal_gradient": max(0.01, 5.0 * (0.999 ** index)),
        }
        for index in range(2000)
    ]
    snapshot = {
        "prepared": True,
        "time": 1.999,
        "max_time": 2.0,
        "iteration": 1999,
        "max_iterations": 2000,
        "progress": 0.9995,
        "temperature_mean": 20.5,
        "temperature_min": 20.0,
        "temperature_max": 25.0,
        "temperature_variance": 0.5,
        "thermal_gradient": 1.0,
        "homogenized": False,
        "homogenization_time": None,
        "effective_diffusivity": None,
        "effective_diffusivity_r2": None,
    }
    panel.show()
    app.processEvents()
    panel.update_metrics(snapshot, history=history, force=True)
    app.processEvents()
    timings: list[float] = []
    for index in range(5):
        updated = dict(snapshot)
        updated["time"] = 1.999 + index * 0.001
        t0 = time.perf_counter()
        panel.update_metrics(updated, history=history, force=True)
        app.processEvents()
        timings.append(time.perf_counter() - t0)
    t0 = time.perf_counter()
    panel._invalidate_background()
    panel._refresh_background()
    full_redraw_ms = 1000.0 * (time.perf_counter() - t0)
    panel.close()
    panel.deleteLater()
    app.processEvents()
    return {
        "graph_update_2000_points_ms": 1000.0 * sum(timings) / len(timings),
        "graph_full_redraw_2000_points_ms": full_redraw_ms,
        "graph_full_redraw_count": int(panel.graph_full_redraw_count),
    }


def _measure_matrix(
    app,
    name: str,
    shape: tuple[int, int, int],
    *,
    distribution: str = "none",
    density: float = 0.0,
    seed: int | None = None,
    render_repetitions: int = 5,
    step_repetitions: int = 5,
) -> dict[str, Any]:
    from gui.controller import GuiController
    from gui.window import MainWindow

    ncells = shape[0] * shape[1] * shape[2]
    config = _build_config(
        shape, distribution=distribution, density=density, seed=seed
    )
    memory_before = _memory_info()
    t0 = time.perf_counter()
    controller = GuiController(config=config)
    window = MainWindow(
        controller=controller,
        compute_interval_ms=1000000,
        render_interval_ms=1000000,
        graph_interval_s=0.25,
    )
    window.show()
    app.processEvents()
    window_creation_ms = 1000.0 * (time.perf_counter() - t0)

    t0 = time.perf_counter()
    prepared = window.prepare_simulation()
    app.processEvents()
    prepare_gui_ms = 1000.0 * (time.perf_counter() - t0)
    if not prepared.get("ok"):
        window.close()
        window.deleteLater()
        app.processEvents()
        raise RuntimeError(f"No se pudo preparar {name}: {prepared.get('error')}")
    memory_after_prepare = _memory_info()

    session = controller.session
    assert session is not None
    scientific_steps: list[float] = []
    for _ in range(step_repetitions):
        t0 = time.perf_counter()
        session.step(1)
        scientific_steps.append(time.perf_counter() - t0)
    step_ms = 1000.0 * sum(scientific_steps) / len(scientific_steps)

    fetch_times: list[float] = []
    render_times: list[float] = []
    snapshot_times: list[float] = []
    for _ in range(render_repetitions):
        t0 = time.perf_counter()
        _temperature = controller.get_current_temperature()
        fetch_times.append(time.perf_counter() - t0)
        t0 = time.perf_counter()
        _snapshot = controller.metrics_snapshot()
        snapshot_times.append(time.perf_counter() - t0)
        t0 = time.perf_counter()
        window._render_simulation(force=False)
        app.processEvents()
        render_times.append(time.perf_counter() - t0)

    # Un bloque de calculo real del controlador (estado running).
    controller.reset()
    controller.set_speed(1.0)
    controller.start()
    t0 = time.perf_counter()
    advanced = controller.advance_running()
    compute_tick_ms = 1000.0 * (time.perf_counter() - t0)
    controller.pause()

    viewer = window.visualization_panel.viewer if window.visualization_panel else None
    memory_after_work = _memory_info()
    result = {
        "name": name,
        "distribution": distribution,
        "shape": list(shape),
        "cells": ncells,
        "window_creation_ms": window_creation_ms,
        "prepare_gui_ms": prepare_gui_ms,
        "scientific_step_ms": step_ms,
        "advance_block_ms": compute_tick_ms,
        "advance_block_iterations": advanced,
        "temperature_fetch_ms": 1000.0 * sum(fetch_times) / len(fetch_times),
        "metrics_snapshot_ms": 1000.0 * sum(snapshot_times) / len(snapshot_times),
        "render_cycle_ms": 1000.0 * sum(render_times) / len(render_times),
        "viewer_scene_ms": (
            viewer.scene_initialization_time_ms
            if viewer is not None and hasattr(viewer, "scene_initialization_time_ms")
            else None
        ),
        "temperature_updates": (
            viewer.temperature_update_count if viewer is not None else None
        ),
        "memory_before_mb": memory_before["rss_mb"],
        "memory_after_prepare_mb": memory_after_prepare["rss_mb"],
        "memory_after_work_mb": memory_after_work["rss_mb"],
        "peak_rss_mb": memory_after_work["peak_rss_mb"],
        "field_cells": (
            int(viewer.field_mesh.n_cells)
            if viewer is not None
            and viewer.field_mesh is not None
            else None
        ),
        "obstacle_cells": (
            int(viewer.obstacle_mesh.n_cells)
            if viewer is not None
            and viewer.obstacle_mesh is not None
            else 0
        ),
    }
    window.close()
    window.deleteLater()
    app.processEvents()
    del window, controller, session, viewer
    gc.collect()
    app.processEvents()
    return result


def run_benchmark(
    *,
    label: str = "run",
    include_stress: bool = False,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("PYVISTA_OFF_SCREEN", "true")
    if str(SRC) not in sys.path:
        sys.path.insert(0, str(SRC))

    from PySide6.QtWidgets import QApplication
    import pyvista as pv

    pv.OFF_SCREEN = True
    app = QApplication.instance() or QApplication([])

    matrix_results: list[dict[str, Any]] = []
    for name, shape in MATRICES:
        if name == "100x100x100" and not include_stress:
            continue
        print(f"[benchmark] {name}...", flush=True)
        matrix_results.append(_measure_matrix(app, name, shape))

    obstacle_results: list[dict[str, Any]] = []
    for distribution, seed in (("random", 42), ("ordered", None), ("grouped", 42)):
        print(f"[benchmark] 25x25x25 {distribution}...", flush=True)
        obstacle_results.append(
            _measure_matrix(
                app,
                f"25x25x25_{distribution}",
                (25, 25, 25),
                distribution=distribution,
                density=0.10,
                seed=seed,
                render_repetitions=3,
            )
        )

    graph_results = _measure_graph_update(app)

    report = {
        "label": label,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "platform": platform.platform(),
            "python": sys.version,
            "process": platform.processor(),
            "offscreen": True,
            "qt_platform": os.environ.get("QT_QPA_PLATFORM"),
        },
        "notes": (
            "Mediciones offscreen de la GUI. scientific_step_ms mide un paso de "
            "SimulationSession (I1+I3) sin renderizado; render_cycle_ms mide "
            "copia de temperatura + actualizacion del visor + metricas + estado. "
            "Los tiempos OpenGL reales pueden variar con la pantalla."
        ),
        "matrices": matrix_results,
        "obstacle_distributions_25": obstacle_results,
        "graphs": graph_results,
    }
    if output_dir is not None:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        target = output_dir / f"gui_performance_{label}.json"
        target.write_text(
            json.dumps(report, ensure_ascii=False, indent=2, default=str) + "\n",
            encoding="utf-8",
        )
        report["output_file"] = str(target)
        print(f"Informe escrito en {target}")
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", default="run", help="Etiqueta del informe.")
    parser.add_argument(
        "--include-stress",
        action="store_true",
        help="Incluye la matriz opcional 100x100x100.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "results" / "gui_benchmarks",
        help="Directorio independiente para el JSON de rendimiento.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = run_benchmark(
        label=args.label,
        include_stress=args.include_stress,
        output_dir=args.output_dir,
    )
    print(json.dumps(report["matrices"], indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
