"""GUI interactiva de simulacion y visualizacion 3D (I4 V0.9.3).

PySide6, PyVista y PyVistaQt son dependencias opcionales: importar este
paquete o ``experimentation`` no las requiere. ``launch`` importa la interfaz
grafica y el visor de forma diferida y devuelve un codigo de salida con un
mensaje claro si falta PySide6.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from typing import Any

from .controller import GuiController

__all__ = ["GuiController", "launch"]

MISSING_PYSIDE6_MESSAGE = (
    "PySide6 no está instalado. La GUI es opcional y la ejecución desde "
    "terminal no la necesita. Instálela con: pip install -e \".[gui]\""
)


def launch(
    argv: Sequence[str] | None = None,
    *,
    dependencies: Any = None,
) -> int:
    """Abre la ventana principal y ejecuta el bucle de eventos de Qt.

    Retorna ``0`` al cerrar normalmente o ``1`` si PySide6 no esta instalado.
    """
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print(MISSING_PYSIDE6_MESSAGE)
        return 1

    from .theme import build_stylesheet
    from .window import MainWindow

    app = QApplication.instance()
    if app is None:
        app = QApplication(list(argv) if argv is not None else list(sys.argv))
        app.setApplicationName("Heat Diffusion Modular")
    try:
        app.setStyle("Fusion")
    except Exception:  # noqa: BLE001 - estilo opcional
        pass
    app.setStyleSheet(build_stylesheet())
    window = MainWindow(dependencies=dependencies, auto_prepare=True)
    window.show()
    return int(app.exec())
