"""The look: VELQORA's dark ground, its blue, and the ring.

Colours are sampled from Mazen's own banner (``assets/vyra_banner.jpg``) rather
than picked: the bright arc is #2078F8, the deep arc #1050D0, the subtitle cyan
#30D0E8 and the type #F0F0F8. The ground here is a very dark blue-black instead
of the banner's pure black, because a pure black window on a black desktop has
no edge.

Everything visual that is reused lives here: the palette, the stylesheet, the
fonts and the ring mark.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontDatabase,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

from vyra.paths import resource_path

# -- palette ---------------------------------------------------------------

BG = "#05070C"
BG_ALT = "#080C14"
PANEL = "#0B111B"
PANEL_HI = "#101827"
LINE = "#1A2434"
LINE_SOFT = "#141C29"

TEXT = "#F0F0F8"
TEXT_DIM = "#8792A6"
TEXT_FAINT = "#5A6474"

ACCENT = "#2078F8"
ACCENT_DEEP = "#1050D0"
ACCENT_SOFT = "#1A3E86"
CYAN = "#30D0E8"
GOOD = "#3FD8A0"
WARN = "#F2B23C"
DANGER = "#F2564B"

RADIUS = 14

# -- type ------------------------------------------------------------------

_FONT_CANDIDATES = ("Segoe UI Variable Text", "Segoe UI", "Inter", "DejaVu Sans", "Liberation Sans")
_MONO_CANDIDATES = ("Cascadia Mono", "Consolas", "DejaVu Sans Mono", "Liberation Mono")


def _first_available(candidates: tuple[str, ...], fallback: str) -> str:
    families = set(QFontDatabase.families())
    for name in candidates:
        if name in families:
            return name
    return fallback


def ui_font(size: int = 13, weight: int = 400, spacing: float = 0.0) -> QFont:
    font = QFont(_first_available(_FONT_CANDIDATES, "Sans Serif"), size)
    font.setWeight(QFont.Weight(weight))
    if spacing:
        font.setLetterSpacing(QFont.SpacingType.PercentageSpacing, 100 + spacing)
    return font


def mono_font(size: int = 12, weight: int = 400) -> QFont:
    font = QFont(_first_available(_MONO_CANDIDATES, "Monospace"), size)
    font.setWeight(QFont.Weight(weight))
    return font


# -- the ring --------------------------------------------------------------


def ring_pixmap(size: int, line: Optional[float] = None) -> QPixmap:
    """The VYRA ring: his artwork if it is there, drawn if it is not."""

    source = resource_path("assets", "vyra_icon.png")
    if Path(source).is_file():
        pixmap = QPixmap(str(source))
        if not pixmap.isNull():
            return pixmap.scaled(
                size,
                size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )

    return drawn_ring(size, line)


def drawn_ring(size: int, line: Optional[float] = None) -> QPixmap:
    """A flat version of the mark, for when the artwork is missing."""

    scale = 2
    pixmap = QPixmap(size * scale, size * scale)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    thickness = (line or size * 0.17) * scale
    rect = QRectF(
        thickness / 2 + size * 0.06 * scale,
        thickness / 2 + size * 0.06 * scale,
        size * scale - thickness - size * 0.12 * scale,
        size * scale - thickness - size * 0.12 * scale,
    )

    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    gradient.setColorAt(0.0, QColor(ACCENT))
    gradient.setColorAt(0.55, QColor(ACCENT))
    gradient.setColorAt(1.0, QColor(ACCENT_DEEP))

    pen = QPen(gradient, thickness)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.drawArc(rect, 60 * 16, 300 * 16)
    painter.end()

    return pixmap.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def app_icon() -> QIcon:
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(ring_pixmap(size))
    return icon


# -- stylesheet ------------------------------------------------------------

STYLESHEET = f"""
QWidget {{
    background: transparent;
    color: {TEXT};
    font-family: "{_FONT_CANDIDATES[1]}", "{_FONT_CANDIDATES[2]}", sans-serif;
    font-size: 13px;
}}

QLabel {{
    background: transparent;
}}

QToolTip {{
    background: {PANEL_HI};
    color: {TEXT};
    border: 1px solid {LINE};
    padding: 6px 8px;
    border-radius: 8px;
}}

QDialog, #Root {{
    background: {BG};
}}

#Header {{
    background: {BG};
    border-bottom: 1px solid {LINE_SOFT};
}}

#Card {{
    background: {PANEL};
    border: 1px solid {LINE_SOFT};
    border-radius: {RADIUS}px;
}}

#CardTitle {{
    color: {TEXT_DIM};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1.4px;
}}

#Hint {{
    color: {TEXT_FAINT};
    font-size: 11px;
}}

#Dim {{
    color: {TEXT_DIM};
}}

#Value {{
    color: {TEXT};
    font-size: 12px;
}}

#BigValue {{
    color: {TEXT};
    font-size: 22px;
    font-weight: 600;
}}

#Wordmark {{
    color: {TEXT};
    font-size: 19px;
    font-weight: 700;
    letter-spacing: 5px;
}}

#Tagline {{
    color: {CYAN};
    font-size: 9px;
    font-weight: 600;
    letter-spacing: 2.2px;
}}

QPushButton {{
    background: {PANEL_HI};
    color: {TEXT};
    border: 1px solid {LINE};
    border-radius: 9px;
    padding: 9px 16px;
    font-weight: 500;
}}

QPushButton:hover {{
    background: #142033;
    border-color: {ACCENT_SOFT};
}}

QPushButton:pressed {{
    background: #0E1725;
}}

QPushButton:disabled {{
    color: {TEXT_FAINT};
    border-color: {LINE_SOFT};
    background: {PANEL};
}}

QPushButton#Primary {{
    background: {ACCENT};
    border: 1px solid {ACCENT};
    color: #FFFFFF;
    font-weight: 600;
}}

QPushButton#Primary:hover {{
    background: #2F86FF;
    border-color: #2F86FF;
}}

QPushButton#Primary:pressed {{
    background: {ACCENT_DEEP};
}}

QPushButton#Ghost {{
    background: transparent;
    border: 1px solid {LINE};
    color: {TEXT_DIM};
}}

QPushButton#Ghost:hover {{
    color: {TEXT};
    border-color: {ACCENT_SOFT};
}}

QPushButton#Danger {{
    background: transparent;
    border: 1px solid #3A1E24;
    color: #E4877F;
}}

QPushButton#Danger:hover {{
    border-color: {DANGER};
    color: #FF9A90;
}}

QSlider::groove:horizontal {{
    height: 4px;
    background: {LINE};
    border-radius: 2px;
}}

QSlider::sub-page:horizontal {{
    background: {ACCENT};
    border-radius: 2px;
}}

QSlider::handle:horizontal {{
    background: {TEXT};
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 7px;
}}

QSlider::handle:horizontal:hover {{
    background: #FFFFFF;
}}

QComboBox {{
    background: {PANEL_HI};
    border: 1px solid {LINE};
    border-radius: 8px;
    padding: 7px 10px;
    min-width: 90px;
}}

QComboBox:hover {{
    border-color: {ACCENT_SOFT};
}}

QComboBox::drop-down {{
    border: none;
    width: 22px;
}}

QComboBox QAbstractItemView {{
    background: {PANEL_HI};
    border: 1px solid {LINE};
    selection-background-color: {ACCENT};
    selection-color: #FFFFFF;
    padding: 4px;
    outline: none;
}}

QCheckBox {{
    spacing: 10px;
    color: {TEXT};
}}

QCheckBox::indicator {{
    width: 34px;
    height: 18px;
    border-radius: 9px;
    background: {LINE};
    border: 1px solid {LINE};
}}

QCheckBox::indicator:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
}}

QScrollArea {{
    border: none;
    background: transparent;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}

QScrollBar::handle:vertical {{
    background: #1E293B;
    border-radius: 4px;
    min-height: 30px;
}}

QScrollBar::handle:vertical:hover {{
    background: #2A3B55;
}}

QScrollBar::add-line, QScrollBar::sub-line {{
    height: 0;
}}

QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent;
}}

QListWidget {{
    background: transparent;
    border: none;
    outline: none;
}}

QListWidget::item {{
    border-radius: 8px;
    padding: 8px 10px;
}}

QListWidget::item:selected {{
    background: {PANEL_HI};
    color: {TEXT};
}}
"""


def pill_stylesheet(colour: str, filled: bool = False) -> str:
    if filled:
        return (
            f"background: {colour}; color: #05070C; border-radius: 9px;"
            " padding: 3px 10px; font-size: 10px; font-weight: 700; letter-spacing: 1.2px;"
        )
    return (
        f"background: transparent; color: {colour}; border: 1px solid {colour};"
        " border-radius: 9px; padding: 3px 10px; font-size: 10px;"
        " font-weight: 700; letter-spacing: 1.2px;"
    )


def rounded_path(rect: QRectF, radius: float) -> QPainterPath:
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    return path
