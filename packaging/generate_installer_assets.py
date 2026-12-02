"""Generate branded Windows installer icon and Inno Setup wizard banners for Coffee Expo Apk Builder."""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QApplication

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from coffe_expo_apk_builder import __version__
from coffe_expo_apk_builder.ui.icons import paint_brand_mark
from coffe_expo_apk_builder.ui.theme import PALETTES


def _qimage_to_pil(image: QImage) -> Image.Image:
    rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
    raw = bytes(rgba.constBits())
    return Image.frombytes("RGBA", (rgba.width(), rgba.height()), raw)


def generate_icon(assets_dir: Path) -> Path:
    """Render a multi-resolution Windows .ico file using the coffee-cube brand mark."""
    c = PALETTES["dark"]
    sizes = (16, 24, 32, 48, 64, 128, 256)
    images: list[Image.Image] = []
    for sz in sizes:
        img = QImage(sz, sz, QImage.Format.Format_RGBA8888)
        img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(img)
        paint_brand_mark(painter, float(sz), bg_color=c["amber"], fg_color=c["amber_text"])
        painter.end()
        images.append(_qimage_to_pil(img))

    target = assets_dir / "coffee-icon.ico"
    images[-1].save(target, format="ICO", sizes=[(sz, sz) for sz in sizes])
    return target


def generate_wizard_sidebar(assets_dir: Path, version: str = __version__) -> Path:
    """Render the 164x314 Coffee-themed Inno Setup vertical welcome/finish banner."""
    width, height = 164, 314
    c = PALETTES["dark"]
    img = QImage(width, height, QImage.Format.Format_RGB32)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    grad = QLinearGradient(0, 0, width, height)
    grad.setColorAt(0.0, QColor(c["bg"]))
    grad.setColorAt(0.55, QColor(c["banner_b"]))
    grad.setColorAt(1.0, QColor(c["sidebar"]))
    painter.fillRect(0, 0, width, height, grad)

    center = QPointF(width / 2.0, 96.0)
    ring_base = QColor(c["banner_ring"])
    painter.setBrush(Qt.BrushStyle.NoBrush)
    for idx, radius in enumerate((38.0, 56.0, 74.0, 94.0)):
        ring = QColor(ring_base)
        ring.setAlpha(max(25, 110 - idx * 20))
        painter.setPen(QPen(ring, 1.0))
        painter.drawEllipse(center, radius, radius)

    mark_size = 64.0
    painter.save()
    painter.translate((width - mark_size) / 2.0, 64.0)
    paint_brand_mark(painter, mark_size, bg_color=c["amber"], fg_color=c["amber_text"])
    painter.restore()

    title_font = QFont("Segoe UI", 16, QFont.Weight.ExtraBold)
    painter.setFont(title_font)
    metrics = painter.fontMetrics()
    coffee_w = metrics.horizontalAdvance("Coffee")
    dot_w = metrics.horizontalAdvance(".")
    start_x = int(math.floor((width - (coffee_w + dot_w)) / 2.0))
    painter.setPen(QColor(c["text"]))
    painter.drawText(start_x, 162, "Coffee")
    painter.setPen(QColor(c["amber"]))
    painter.drawText(start_x + coffee_w, 162, ".")

    sub_font = QFont("Segoe UI", 7, QFont.Weight.DemiBold)
    sub_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.1)
    painter.setFont(sub_font)
    painter.setPen(QColor(c["sub"]))
    painter.drawText(QRectF(8, 172, width - 16, 18), Qt.AlignmentFlag.AlignCenter, "EXPO APK BUILDER")

    pill_rect = QRectF(42, 200, width - 84, 22)
    painter.setPen(QPen(QColor(c["amber_border"]), 1.0))
    painter.setBrush(QColor(c["amber_bg"]))
    painter.drawRoundedRect(pill_rect, 11.0, 11.0)
    ver_font = QFont("Segoe UI", 8, QFont.Weight.Bold)
    painter.setFont(ver_font)
    painter.setPen(QColor(c["amber"]))
    painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, f"v{version}")

    line_y = height - 42
    painter.setPen(QPen(QColor(c["line2"]), 1.0))
    painter.drawLine(20, line_y, width - 20, line_y)

    sig_font = QFont("Segoe UI", 7)
    painter.setFont(sig_font)
    painter.setPen(QColor(c["muted"]))
    painter.drawText(QRectF(8, line_y + 8, width - 16, 22), Qt.AlignmentFlag.AlignCenter, "Café - Sistemas & Softwares")

    painter.end()
    target = assets_dir / "wizard-sidebar.bmp"
    _qimage_to_pil(img).convert("RGB").save(target, format="BMP")
    return target


def generate_wizard_header(assets_dir: Path) -> Path:
    """Render the 55x58 Inno Setup small top-right header bitmap."""
    width, height = 55, 58
    c = PALETTES["dark"]
    img = QImage(width, height, QImage.Format.Format_RGB32)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.fillRect(0, 0, width, height, QColor("#ffffff"))

    mark_size = 40.0
    painter.translate((width - mark_size) / 2.0, (height - mark_size) / 2.0)
    paint_brand_mark(painter, mark_size, bg_color=c["amber"], fg_color=c["amber_text"])
    painter.end()

    target = assets_dir / "wizard-header.bmp"
    _qimage_to_pil(img).convert("RGB").save(target, format="BMP")
    return target


def generate_all(assets_dir: Path | None = None, version: str = __version__) -> dict[str, Path]:
    """Generate all Windows installer graphic assets inside packaging/assets."""
    out_dir = assets_dir or (Path(__file__).resolve().parent / "assets")
    out_dir.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    _ = app
    return {
        "icon": generate_icon(out_dir),
        "sidebar": generate_wizard_sidebar(out_dir, version=version),
        "header": generate_wizard_header(out_dir),
    }


if __name__ == "__main__":
    results = generate_all()
    for name, path in results.items():
        print(f"{name}: {path}")
