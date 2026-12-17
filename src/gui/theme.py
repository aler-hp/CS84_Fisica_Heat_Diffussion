"""Paleta y hoja de estilos QSS centralizada (I4 V0.9.1).

Todos los componentes de la GUI toman sus colores de ``PALETTE`` y del QSS
construido por :func:`build_stylesheet`. Las gráficas de Matplotlib usan las
mismas claves para mantener consistencia con el tema oscuro.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

ASSETS_DIR = Path(__file__).resolve().parent / "assets"

PALETTE: dict[str, str] = {
    "bg": "#191D24",
    "panel": "#232932",
    "viewer": "#10151D",
    "control": "#303844",
    "border": "#38414D",
    "text": "#E1E7EF",
    "text_muted": "#A5B0BF",
    "accent": "#79ADF0",
    "primary": "#376EB5",
    "primary_hover": "#4A82C9",
    "primary_pressed": "#2C5A97",
    "panel_alt": "#1F252E",
    "card": "#2B323D",
    "danger": "#E06C75",
    "danger_bg": "#3A2027",
    "warning": "#E5B567",
    "warning_bg": "#3A3020",
    "success": "#8CCF7E",
    "grid": "#38414D",
    "plot_bg": "#1C222B",
    "plot_line_var": "#79ADF0",
    "plot_line_grad": "#E5B567",
}


def _asset_url(name: str) -> str:
    return (ASSETS_DIR / name).as_posix()


def build_stylesheet() -> str:
    """Construye el QSS global del tema oscuro."""
    p = PALETTE
    up_arrow = _asset_url("chevron-up.svg")
    down_arrow = _asset_url("chevron-down.svg")
    check_icon = _asset_url("check.svg")
    return f"""
    QMainWindow, QDialog {{
        background-color: {p['bg']};
        color: {p['text']};
    }}
    QWidget {{
        color: {p['text']};
        selection-background-color: {p['primary']};
        selection-color: #FFFFFF;
    }}
    QMenuBar {{
        background-color: {p['bg']};
        color: {p['text_muted']};
        border-bottom: 1px solid {p['border']};
        padding: 2px 4px;
    }}
    QMenuBar::item {{
        background: transparent;
        padding: 5px 10px;
        border-radius: 4px;
    }}
    QMenuBar::item:selected, QMenuBar::item:pressed {{
        background-color: {p['control']};
        color: {p['text']};
    }}
    QMenu {{
        background-color: {p['panel']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 6px;
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 22px 6px 12px;
        border-radius: 4px;
    }}
    QMenu::item:selected {{
        background-color: {p['primary']};
        color: #FFFFFF;
    }}
    QMenu::separator {{
        height: 1px;
        background: {p['border']};
        margin: 4px 8px;
    }}
    QToolTip {{
        background-color: {p['control']};
        color: {p['text']};
        border: 1px solid {p['accent']};
        padding: 4px 6px;
        border-radius: 4px;
    }}
    QStatusBar {{
        background-color: {p['panel_alt']};
        color: {p['text_muted']};
        border-top: 1px solid {p['border']};
        min-height: 26px;
    }}
    QStatusBar::item {{ border: none; }}
    QScrollArea {{
        background-color: transparent;
        border: none;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {p['border']};
        border-radius: 4px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{ background: {p['accent']}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 10px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {p['border']};
        border-radius: 4px;
        min-width: 24px;
    }}
    QScrollBar::handle:horizontal:hover {{ background: {p['accent']}; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
    QGroupBox {{
        border: 1px solid {p['border']};
        border-radius: 6px;
        margin-top: 12px;
        padding-top: 8px;
        font-weight: 600;
        background-color: {p['panel_alt']};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 4px;
        color: {p['text_muted']};
    }}
    QLabel {{ background: transparent; }}
    QPushButton, QToolButton {{
        background-color: {p['control']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 5px;
        padding: 5px 9px;
    }}
    QPushButton:hover, QToolButton:hover {{
        border-color: {p['accent']};
        background-color: #36404E;
    }}
    QPushButton:pressed, QToolButton:pressed {{
        background-color: {p['primary_pressed']};
    }}
    QPushButton:disabled, QToolButton:disabled {{
        color: #6E7886;
        background-color: #262C35;
        border-color: #303844;
    }}
    QPushButton#primaryButton {{
        background-color: {p['primary']};
        color: #FFFFFF;
        border: 1px solid {p['primary']};
        font-weight: 600;
        padding: 8px 12px;
    }}
    QPushButton#primaryButton:hover {{
        background-color: {p['primary_hover']};
        border-color: {p['accent']};
    }}
    QPushButton#primaryButton:pressed {{ background-color: {p['primary_pressed']}; }}
    QPushButton#primaryButton:disabled {{
        background-color: #2A3442;
        color: #7F8A99;
        border-color: #303844;
    }}
    QToolButton#playButton {{
        background-color: {p['primary']};
        border: 1px solid {p['primary']};
        border-radius: 17px;
        padding: 7px;
    }}
    QToolButton#playButton:hover {{
        background-color: {p['primary_hover']};
        border-color: {p['accent']};
    }}
    QToolButton#playButton:disabled {{
        background-color: #2A3442;
        border-color: #303844;
    }}
    QToolButton#viewButton {{
        padding: 3px 6px;
        min-width: 26px;
        font-size: 11px;
        font-weight: 600;
    }}
    QToolButton#viewButton:checked {{
        background-color: {p['primary']};
        border-color: {p['accent']};
        color: #FFFFFF;
    }}
    QToolButton#viewButton:checked:hover {{
        background-color: {p['primary_hover']};
    }}
    QToolButton#iconButton {{
        padding: 3px;
    }}
    QToolButton#iconButton:checked {{
        background-color: {p['primary']};
        border-color: {p['accent']};
    }}
    QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {{
        background-color: {p['control']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 4px;
        padding: 4px 7px;
        selection-background-color: {p['primary']};
    }}
    QComboBox:hover, QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover {{
        border-color: {p['accent']};
    }}
    QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border-color: {p['accent']};
    }}
    QComboBox:disabled, QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {{
        color: #6E7886;
        background-color: #262C35;
        border-color: #303844;
    }}
    QComboBox::drop-down {{
        border: none;
        width: 20px;
    }}
    QComboBox::down-arrow {{
        image: url({down_arrow});
        width: 10px;
        height: 10px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p['panel']};
        color: {p['text']};
        border: 1px solid {p['border']};
        selection-background-color: {p['primary']};
        outline: none;
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        width: 16px;
        border-left: 1px solid {p['border']};
        border-bottom: 1px solid {p['border']};
        border-top-right-radius: 4px;
        background-color: transparent;
    }}
    QSpinBox::down-button, QDoubleSpinBox::down-button {{
        subcontrol-origin: border;
        subcontrol-position: bottom right;
        width: 16px;
        border-left: 1px solid {p['border']};
        border-bottom-right-radius: 4px;
        background-color: transparent;
    }}
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
        image: url({up_arrow});
        width: 8px;
        height: 8px;
    }}
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
        image: url({down_arrow});
        width: 8px;
        height: 8px;
    }}
    QCheckBox {{ spacing: 6px; color: {p['text_muted']}; }}
    QCheckBox::indicator {{
        width: 14px;
        height: 14px;
        border-radius: 3px;
        border: 1px solid {p['border']};
        background-color: {p['control']};
    }}
    QCheckBox::indicator:checked {{
        background-color: {p['primary']};
        border-color: {p['accent']};
        image: url({check_icon});
    }}
    QCheckBox:disabled {{ color: #5E6875; }}
    QCheckBox::indicator:disabled {{
        background-color: #262C35;
        border-color: #303844;
    }}
    QCheckBox::indicator:checked:disabled {{
        background-color: #34404F;
        border-color: #44505E;
        image: url({check_icon});
    }}
    QSlider::groove:horizontal {{
        height: 4px;
        background: {p['border']};
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {p['accent']};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: {p['text']};
        border: 1px solid {p['accent']};
        width: 12px;
        height: 12px;
        margin: -5px 0;
        border-radius: 6px;
    }}
    QSlider::handle:horizontal:hover {{ background: #FFFFFF; }}
    QSlider::handle:horizontal:disabled {{ background: #5E6875; border-color: #4A5563; }}
    QSlider::sub-page:horizontal:disabled {{ background: #46505D; }}
    QProgressBar {{
        border: 1px solid {p['border']};
        border-radius: 4px;
        background: {p['control']};
        height: 8px;
        text-align: center;
    }}
    QProgressBar::chunk {{
        background-color: {p['accent']};
        border-radius: 3px;
    }}
    QPlainTextEdit, QTextEdit {{
        background-color: {p['viewer']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 5px;
        padding: 4px;
        font-family: Consolas, "Cascadia Mono", monospace;
        font-size: 11px;
    }}
    QSplitter::handle {{
        background-color: {p['border']};
    }}
    QSplitter::handle:horizontal {{ width: 3px; }}
    QSplitter::handle:vertical {{ height: 3px; }}
    QSplitter::handle:hover {{ background-color: {p['accent']}; }}
    QFrame#leftPanel, QFrame#centerPanel, QFrame#metricsPanel {{
        background-color: {p['panel']};
        border: 1px solid {p['border']};
        border-radius: 8px;
    }}
    QFrame#playbackBar {{
        background-color: {p['panel_alt']};
        border: 1px solid {p['border']};
        border-radius: 8px;
    }}
    QFrame#metricCard {{
        background-color: {p['card']};
        border: 1px solid {p['border']};
        border-radius: 5px;
    }}
    QFrame#logPanel {{
        background-color: {p['panel_alt']};
        border: 1px solid {p['border']};
        border-radius: 6px;
    }}
    QLabel#alertBanner {{
        background-color: {p['danger_bg']};
        color: #FFD7DB;
        border: 1px solid {p['danger']};
        border-radius: 5px;
        padding: 5px 8px;
    }}
    QLabel#outdatedBanner {{
        background-color: {p['warning_bg']};
        color: {p['warning']};
        border: 1px solid {p['warning']};
        border-radius: 5px;
        padding: 4px 8px;
    }}
    QLabel#emptyOverlay {{
        color: {p['text_muted']};
        background-color: transparent;
        padding: 8px;
    }}
    QLabel#adaptiveBadge {{
        background-color: {p['warning_bg']};
        color: {p['warning']};
        border: 1px solid {p['warning']};
        border-radius: 4px;
        padding: 2px 6px;
    }}
    QLabel#sourceBadge, QLabel#sourceWarning {{
        background-color: {p['warning_bg']};
        color: {p['warning']};
        border: 1px solid {p['warning']};
        border-radius: 5px;
        padding: 5px 7px;
        font-weight: 600;
    }}
    QLabel#statusPill {{
        background-color: {p['control']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 4px;
        padding: 2px 6px;
        font-weight: 600;
    }}
    QLabel#mutedLabel {{ color: {p['text_muted']}; }}
    QToolButton#flatToggle {{
        background: transparent;
        border: none;
        color: {p['text_muted']};
        padding: 3px 4px;
    }}
    QToolButton#flatToggle:hover {{ color: {p['text']}; }}
    """


def graph_colors() -> dict[str, Any]:
    """Colores del tema para las gráficas Matplotlib."""
    return {
        "figure_bg": PALETTE["panel"],
        "axes_bg": PALETTE["plot_bg"],
        "text": PALETTE["text"],
        "muted": PALETTE["text_muted"],
        "grid": PALETTE["grid"],
        "spine": PALETTE["border"],
        "variance": PALETTE["plot_line_var"],
        "gradient": PALETTE["plot_line_grad"],
    }
