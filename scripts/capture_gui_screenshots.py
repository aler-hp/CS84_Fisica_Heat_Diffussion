"""Captura capturas de la GUI para revisión visual (I4 V0.9.1).

Uso típico (con pantalla real y tema aplicado)::

    python scripts/capture_gui_screenshots.py --output-dir results/gui_redesign/after --prefix after

El script no forma parte de las pruebas automáticas ni modifica resultados
científicos: solo abre la GUI con configuraciones de demostración, prepara la
sesión, avanza unas iteraciones para pausar el caso base y guarda imágenes PNG.
Puede apuntar ``--src`` a otra copia del proyecto para capturar la versión
anterior del rediseño.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMOS = ("baseline", "random", "ordered", "clustered")


def _wait(app, ms: int = 250) -> None:
    deadline = time.monotonic() + ms / 1000.0
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--src",
        type=Path,
        default=ROOT / "src",
        help="Directorio src/ de la copia del proyecto a capturar.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="Directorio de salida para las imágenes PNG.",
    )
    parser.add_argument("--prefix", default="after")
    parser.add_argument(
        "--demos",
        nargs="+",
        default=list(DEMOS),
        choices=list(DEMOS),
    )
    parser.add_argument(
        "--pause-steps",
        type=int,
        default=380,
        help="Iteraciones a avanzar antes de capturar el caso base pausado.",
    )
    args = parser.parse_args(argv)

    src = args.src.resolve()
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))

    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    try:
        from gui.theme import build_stylesheet

        app.setStyle("Fusion")
        app.setStyleSheet(build_stylesheet())
    except ImportError:
        pass

    from gui.controller import GuiController
    from gui.window import MainWindow

    output_dir = args.output_dir
    if not output_dir.is_absolute():
        output_dir = ROOT / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    prefix = args.prefix
    for name in args.demos:
        config_path = ROOT / "configs" / "demo" / f"{name}.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        controller = GuiController(config=config)
        window = MainWindow(
            controller=controller,
            compute_interval_ms=100_000,
            render_interval_ms=100_000,
        )
        window.resize(1440, 900)
        window.show()
        _wait(app, 150)
        prepared = window.prepare_simulation()
        if not prepared.get("ok"):
            print(f"[{name}] no se pudo preparar: {prepared}", file=sys.stderr)
            window.close()
            continue
        _wait(app, 300)

        # En la versión rediseñada se usa el modo térmico con obstáculos
        # semi-transparentes para poder apreciar el campo interno.
        panel = getattr(window, "visualization_panel", None)
        controls = panel.controls if panel is not None else None
        if panel is not None and hasattr(panel, "set_display_mode"):
            panel.set_display_mode("thermal")
            if name != "baseline" and hasattr(panel, "set_obstacle_opacity"):
                panel.set_obstacle_opacity(0.42)
            elif name != "baseline" and hasattr(controls, "obstacle_opacity_slider"):
                controls.obstacle_opacity_slider.setValue(42)
            _wait(app, 250)

        path = output_dir / f"{prefix}_{name}_prepared.png"
        window.grab().save(str(path))
        print("guardado", path)

        if name == "baseline" and args.pause_steps > 0:
            window.start_simulation()
            app.processEvents()
            controller.advance_running(
                max_iterations=args.pause_steps, time_budget_s=1.5
            )
            window.pause_simulation()
            app.processEvents()
            _wait(app, 300)
            if panel is not None and hasattr(panel, "set_thermal_behavior"):
                # En etapas avanzadas el comportamiento adaptativo permite
                # inspeccionar el contraste térmico restante sin alterar la escala.
                panel.set_thermal_behavior("adaptive")
                _wait(app, 300)
            paused_path = output_dir / f"{prefix}_{name}_paused.png"
            window.grab().save(str(paused_path))
            print("guardado", paused_path)

        window.close()
        app.processEvents()
        _wait(app, 80)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
