"""Iconos SVG embebidos para la GUI (I4 V0.9.1).

Se dibujan con ``QSvgRenderer`` sobre un ``QPixmap`` transparente, evitando
depender de imágenes externas y permitiendo recolorear según la paleta.
"""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .theme import PALETTE

_SVGS: dict[str, str] = {
    "play": '<polygon points="8,5 19,12 8,19" fill="{color}"/>',
    "pause": (
        '<rect x="6" y="5" width="4" height="14" rx="1" fill="{color}"/>'
        '<rect x="14" y="5" width="4" height="14" rx="1" fill="{color}"/>'
    ),
    "step": (
        '<polygon points="6,5 15,12 6,19" fill="{color}"/>'
        '<rect x="16" y="5" width="2.5" height="14" rx="0.8" fill="{color}"/>'
    ),
    "restart": (
        '<path d="M5 12a7 7 0 1 0 2.2-5.1" fill="none" stroke="{color}" '
        'stroke-width="2" stroke-linecap="round"/>'
        '<path d="M4 5v4.5h4.5" fill="none" stroke="{color}" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "rotate-left": (
        '<path d="M5 12a7 7 0 1 1 2 4.9" fill="none" stroke="{color}" '
        'stroke-width="2" stroke-linecap="round"/>'
        '<path d="M4 7v5h5" fill="none" stroke="{color}" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "rotate-right": (
        '<path d="M19 12a7 7 0 1 0-2 4.9" fill="none" stroke="{color}" '
        'stroke-width="2" stroke-linecap="round"/>'
        '<path d="M20 7v5h-5" fill="none" stroke="{color}" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "zoom-in": (
        '<circle cx="10.5" cy="10.5" r="5.5" fill="none" stroke="{color}" '
        'stroke-width="2"/>'
        '<path d="M15 15l4.5 4.5M8 10.5h5M10.5 8v5" fill="none" stroke="{color}" '
        'stroke-width="2" stroke-linecap="round"/>'
    ),
    "zoom-out": (
        '<circle cx="10.5" cy="10.5" r="5.5" fill="none" stroke="{color}" '
        'stroke-width="2"/>'
        '<path d="M15 15l4.5 4.5M8 10.5h5" fill="none" stroke="{color}" '
        'stroke-width="2" stroke-linecap="round"/>'
    ),
    "home": (
        '<path d="M4 11l8-7 8 7M6 9.5V19h4.5v-5h3v5H18V9.5" fill="none" '
        'stroke="{color}" stroke-width="2" stroke-linecap="round" '
        'stroke-linejoin="round"/>'
    ),
    "export": (
        '<path d="M12 4v10M8 10l4 4 4-4M5 18h14" fill="none" stroke="{color}" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "metrics": (
        '<path d="M5 19V11M10 19V5M15 19v-7M20 19V8" fill="none" '
        'stroke="{color}" stroke-width="2.2" stroke-linecap="round"/>'
    ),
    "log": (
        '<path d="M5 6h14M5 10h14M5 14h9M5 18h11" fill="none" '
        'stroke="{color}" stroke-width="2" stroke-linecap="round"/>'
    ),
    "obstacles": (
        '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3z" fill="none" '
        'stroke="{color}" stroke-width="2" stroke-linejoin="round"/>'
        '<path d="M4 7.5L12 12l8-4.5M12 12v9" fill="none" stroke="{color}" '
        'stroke-width="2" stroke-linejoin="round"/>'
    ),
    "prepare": (
        '<path d="M12 3l2.2 4.6 5 .7-3.6 3.5.9 5-4.5-2.4-4.5 2.4.9-5L4.8 8.3l5-.7L12 3z" '
        'fill="none" stroke="{color}" stroke-width="1.8" stroke-linejoin="round"/>'
    ),
    "reset": (
        '<path d="M4 12a8 8 0 1 0 2.3-5.6" fill="none" stroke="{color}" '
        'stroke-width="2" stroke-linecap="round"/>'
        '<path d="M4 5v4.5h4.5" fill="none" stroke="{color}" stroke-width="2" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "close": (
        '<path d="M6 6l12 12M18 6L6 18" fill="none" stroke="{color}" '
        'stroke-width="2" stroke-linecap="round"/>'
    ),
    "cube": (
        '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3z" fill="none" '
        'stroke="{color}" stroke-width="2" stroke-linejoin="round"/>'
        '<path d="M4 7.5L12 12l8-4.5M12 12v9" fill="none" stroke="{color}" '
        'stroke-width="2" stroke-linejoin="round"/>'
    ),
    "chevron-right": (
        '<path d="M9 5l7 7-7 7" fill="none" stroke="{color}" '
        'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "chevron-down": (
        '<path d="M5 9l7 7 7-7" fill="none" stroke="{color}" '
        'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "grid": (
        '<path d="M4 4h16v16H4zM4 9.3h16M4 14.6h16M9.3 4v16M14.6 4v16" '
        'fill="none" stroke="{color}" stroke-width="1.6" '
        'stroke-linejoin="round"/>'
    ),
    "sidebar": (
        '<rect x="3.5" y="4.5" width="17" height="15" rx="1.8" fill="none" '
        'stroke="{color}" stroke-width="1.8"/>'
        '<path d="M9 4.5v15" fill="none" stroke="{color}" stroke-width="1.8"/>'
    ),
}


def svg_icon(
    name: str,
    *,
    color: str | None = None,
    size: int = 18,
) -> QIcon:
    """Devuelve un QIcon a partir del SVG embebido ``name``."""
    template = _SVGS.get(name, _SVGS["cube"])
    stroke = color or PALETTE["text"]
    body = template.format(color=stroke)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'width="24" height="24">{body}</svg>'
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return QIcon(pixmap)
