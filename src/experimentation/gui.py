"""Punto de entrada historico de la GUI dentro del paquete ``experimentation``.

La implementacion V0.5 vive en el paquete ``gui`` (``src/gui/``). Este modulo
mantiene la compatibilidad de ``experimentation.launch`` y realiza una
importacion perezosa para que ni ``experimentation`` ni la ejecucion por
terminal requieran PySide6.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any


def launch(
    argv: Sequence[str] | None = None,
    *,
    dependencies: Any = None,
) -> int:
    """Delegacion perezosa en :func:`gui.launch`."""
    from gui import launch as _launch

    return _launch(argv, dependencies=dependencies)
