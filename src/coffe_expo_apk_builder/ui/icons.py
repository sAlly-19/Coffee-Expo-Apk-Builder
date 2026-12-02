from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget


def draw_icon(
    painter: QPainter,
    name: str,
    size: float,
    color: QColor,
    stroke_width: float = 1.7,
) -> None:
    """Draw a crisp 24x24-normalized vector icon using QPainter."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    scale = size / 24.0
    painter.scale(scale, scale)
    pen = QPen(color, stroke_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    path = QPainterPath()
    if name == "grid":
        for x, y in ((3.5, 3.5), (13.5, 3.5), (3.5, 13.5), (13.5, 13.5)):
            path.addRoundedRect(QRectF(x, y, 7, 7), 1.6, 1.6)
    elif name in {"home", "folder"}:
        path.moveTo(3, 9)
        path.lineTo(9, 9)
        path.lineTo(11, 6)
        path.lineTo(20, 6)
        path.quadTo(21, 6, 21, 8)
        path.lineTo(21, 18)
        path.quadTo(21, 20, 19, 20)
        path.lineTo(5, 20)
        path.quadTo(3, 20, 3, 18)
        path.closeSubpath()
        if name == "folder":
            path.moveTo(3, 9.5)
            path.lineTo(21, 9.5)
    elif name == "layers":
        for offset in (0, 5, 10):
            path.moveTo(12, 3 + offset)
            path.lineTo(21, 7.5 + offset)
            path.lineTo(12, 12 + offset)
            path.lineTo(3, 7.5 + offset)
            if offset == 0:
                path.closeSubpath()
    elif name == "cpu":
        path.addRoundedRect(QRectF(6, 6, 12, 12), 2, 2)
        path.addRoundedRect(QRectF(9.5, 9.5, 5, 5), 1, 1)
        for pos in (9, 15):
            path.moveTo(pos, 3)
            path.lineTo(pos, 6)
            path.moveTo(pos, 18)
            path.lineTo(pos, 21)
            path.moveTo(3, pos)
            path.lineTo(6, pos)
            path.moveTo(18, pos)
            path.lineTo(21, pos)
    elif name == "activity":
        path.moveTo(2.5, 12)
        path.lineTo(6.5, 12)
        path.lineTo(9.5, 5)
        path.lineTo(14.5, 19)
        path.lineTo(17.5, 12)
        path.lineTo(21.5, 12)
    elif name == "history":
        area = QRectF(3, 3, 18, 18)
        path.arcMoveTo(area, 40)
        path.arcTo(area, 40, 295)
        path.moveTo(4, 5.5)
        path.lineTo(4, 10)
        path.lineTo(8.5, 10)
        path.moveTo(12, 7.5)
        path.lineTo(12, 12)
        path.lineTo(15.5, 14)
    elif name == "phone":
        path.addRoundedRect(QRectF(6.5, 2.5, 11, 19), 2.2, 2.2)
        path.moveTo(10.5, 18)
        path.lineTo(13.5, 18)
    elif name == "settings":
        path.addEllipse(QRectF(8.5, 8.5, 7, 7))
        path.addEllipse(QRectF(4.5, 4.5, 15, 15))
        for x1, y1, x2, y2 in (
            (12, 1.5, 12, 4.5), (12, 19.5, 12, 22.5),
            (1.5, 12, 4.5, 12), (19.5, 12, 22.5, 12),
            (4.5, 4.5, 6.8, 6.8), (17.2, 17.2, 19.5, 19.5),
            (17.2, 6.8, 19.5, 4.5), (4.5, 19.5, 6.8, 17.2),
        ):
            path.moveTo(x1, y1)
            path.lineTo(x2, y2)
    elif name == "terminal":
        path.addRoundedRect(QRectF(2.5, 3.5, 19, 17), 3, 3)
        path.moveTo(6.5, 9)
        path.lineTo(10.5, 12.5)
        path.lineTo(6.5, 16)
        path.moveTo(12.5, 16)
        path.lineTo(17.5, 16)
    elif name == "play":
        path.moveTo(7.5, 5.5)
        path.lineTo(18.5, 12)
        path.lineTo(7.5, 18.5)
        path.closeSubpath()
    elif name == "stop":
        path.addRoundedRect(QRectF(5.5, 5.5, 13, 13), 2, 2)
    elif name == "check":
        path.moveTo(4.5, 12.5)
        path.lineTo(9.5, 17.5)
        path.lineTo(19.5, 6.5)
    elif name in {"close", "x"}:
        path.moveTo(6.5, 6.5)
        path.lineTo(17.5, 17.5)
        path.moveTo(17.5, 6.5)
        path.lineTo(6.5, 17.5)
    elif name == "refresh":
        path.arcMoveTo(QRectF(4, 4, 16, 16), 35)
        path.arcTo(QRectF(4, 4, 16, 16), 35, 290)
        path.moveTo(19, 4)
        path.lineTo(20, 9)
        path.lineTo(15, 9)
    elif name == "download":
        path.moveTo(12, 3.5)
        path.lineTo(12, 15)
        path.moveTo(7.5, 11)
        path.lineTo(12, 15.8)
        path.lineTo(16.5, 11)
        path.moveTo(4.5, 19.5)
        path.lineTo(19.5, 19.5)
    elif name == "copy":
        path.addRoundedRect(QRectF(8.5, 8.5, 11.5, 12.5), 2, 2)
        path.moveTo(15, 8.5)
        path.lineTo(15, 5)
        path.quadTo(15, 3.5, 13.5, 3.5)
        path.lineTo(5.5, 3.5)
        path.quadTo(4, 3.5, 4, 5)
        path.lineTo(4, 14)
        path.quadTo(4, 15.5, 5.5, 15.5)
        path.lineTo(8.5, 15.5)
    elif name == "warning":
        path.moveTo(12, 3.5)
        path.lineTo(21.5, 19.5)
        path.lineTo(2.5, 19.5)
        path.closeSubpath()
        path.moveTo(12, 9.5)
        path.lineTo(12, 14)
        path.moveTo(12, 16.8)
        path.lineTo(12, 17.1)
    elif name == "shield":
        path.moveTo(12, 3)
        path.lineTo(19.5, 6)
        path.lineTo(19.5, 12)
        path.quadTo(19.5, 17.5, 12, 21)
        path.quadTo(4.5, 17.5, 4.5, 12)
        path.lineTo(4.5, 6)
        path.closeSubpath()
        path.moveTo(9, 12)
        path.lineTo(11.2, 14.2)
        path.lineTo(15.5, 9.8)
    elif name == "package":
        path.moveTo(12, 2.5)
        path.lineTo(20.5, 7.2)
        path.lineTo(20.5, 16.8)
        path.lineTo(12, 21.5)
        path.lineTo(3.5, 16.8)
        path.lineTo(3.5, 7.2)
        path.closeSubpath()
        path.moveTo(3.5, 7.2)
        path.lineTo(12, 12)
        path.lineTo(20.5, 7.2)
        path.moveTo(12, 12)
        path.lineTo(12, 21.5)
    elif name == "coffee-cube":
        # Coffee cup body + handle using outer stroke, plus open crisp centered cube
        path.moveTo(2.4, 5.2)
        path.lineTo(16.8, 5.2)
        path.lineTo(16.8, 13.4)
        path.quadTo(16.8, 20.2, 11.4, 20.2)
        path.lineTo(7.8, 20.2)
        path.quadTo(2.4, 20.2, 2.4, 13.4)
        path.closeSubpath()
        # Handle on the right
        path.moveTo(16.8, 7.8)
        path.lineTo(19.2, 7.8)
        path.quadTo(21.6, 7.8, 21.6, 11.3)
        path.quadTo(21.6, 14.8, 19.2, 14.8)
        path.lineTo(16.8, 14.8)
        painter.drawPath(path)

        cube = QPainterPath()
        cube.moveTo(9.6, 8.3)
        cube.lineTo(13.6, 10.45)
        cube.lineTo(13.6, 14.75)
        cube.lineTo(9.6, 16.9)
        cube.lineTo(5.6, 14.75)
        cube.lineTo(5.6, 10.45)
        cube.closeSubpath()
        cube.moveTo(5.6, 10.45)
        cube.lineTo(9.6, 12.6)
        cube.lineTo(13.6, 10.45)
        cube.moveTo(9.6, 12.6)
        cube.lineTo(9.6, 16.9)
        cube_pen = QPen(color, max(1.1, stroke_width * 0.76), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(cube_pen)
        painter.drawPath(cube)
        painter.restore()
        return
    elif name == "android":
        path.arcMoveTo(QRectF(5.5, 7, 13, 11), 0)
        path.arcTo(QRectF(5.5, 7, 13, 11), 0, 180)
        path.lineTo(18.5, 12.5)
        path.moveTo(5.5, 12.5)
        path.lineTo(18.5, 12.5)
        path.addRoundedRect(QRectF(5.5, 12.5, 13, 7.5), 1.5, 1.5)
        path.moveTo(8.5, 7.5)
        path.lineTo(6.8, 4.5)
        path.moveTo(15.5, 7.5)
        path.lineTo(17.2, 4.5)
    elif name == "disk":
        path.addRoundedRect(QRectF(3, 4.5, 18, 15), 2.8, 2.8)
        path.moveTo(3, 13)
        path.lineTo(21, 13)
        path.moveTo(7, 16.3)
        path.lineTo(7.4, 16.3)
        path.moveTo(11, 16.3)
        path.lineTo(11.4, 16.3)
    elif name == "arrow-right":
        path.moveTo(4.5, 12)
        path.lineTo(19.5, 12)
        path.moveTo(14, 6.5)
        path.lineTo(19.5, 12)
        path.lineTo(14, 17.5)
    elif name == "external":
        path.moveTo(13.5, 4)
        path.lineTo(20, 4)
        path.lineTo(20, 10.5)
        path.moveTo(20, 4)
        path.lineTo(11, 13)
        path.moveTo(18, 13.5)
        path.lineTo(18, 19.5)
        path.lineTo(4.5, 19.5)
        path.lineTo(4.5, 6)
        path.lineTo(10.5, 6)
    elif name == "info":
        path.addEllipse(QRectF(3, 3, 18, 18))
        path.moveTo(12, 11)
        path.lineTo(12, 16.5)
        path.moveTo(12, 7.5)
        path.lineTo(12, 7.8)
    elif name == "sparkle":
        path.moveTo(12, 3)
        path.lineTo(14.2, 9.8)
        path.lineTo(21, 12)
        path.lineTo(14.2, 14.2)
        path.lineTo(12, 21)
        path.lineTo(9.8, 14.2)
        path.lineTo(3, 12)
        path.lineTo(9.8, 9.8)
        path.closeSubpath()
    elif name == "sun":
        path.addEllipse(QRectF(8, 8, 8, 8))
        for x1, y1, x2, y2 in (
            (12, 2.5, 12, 5), (12, 19, 12, 21.5),
            (2.5, 12, 5, 12), (19, 12, 21.5, 12),
            (5.3, 5.3, 7.1, 7.1), (16.9, 16.9, 18.7, 18.7),
            (16.9, 7.1, 18.7, 5.3), (5.3, 18.7, 7.1, 16.9),
        ):
            path.moveTo(x1, y1)
            path.lineTo(x2, y2)
    elif name == "moon":
        path.moveTo(19.5, 13.8)
        path.cubicTo(17.6, 14.7, 15.2, 14.3, 13.4, 12.6)
        path.cubicTo(11.7, 10.8, 11.3, 8.4, 12.2, 6.5)
        path.cubicTo(8.5, 6.8, 5.5, 9.9, 5.5, 13.7)
        path.cubicTo(5.5, 17.7, 8.8, 21.0, 12.8, 21.0)
        path.cubicTo(16.6, 21.0, 19.7, 18.0, 19.5, 13.8)
    elif name == "minimize":
        path.moveTo(6, 12)
        path.lineTo(18, 12)
    elif name == "maximize":
        path.addRoundedRect(QRectF(6, 6, 12, 12), 1.5, 1.5)
    elif name == "restore":
        path.addRoundedRect(QRectF(5.5, 8.5, 10, 10), 1.2, 1.2)
        path.moveTo(8.5, 8.5)
        path.lineTo(8.5, 5.5)
        path.lineTo(18.5, 5.5)
        path.lineTo(18.5, 15.5)
        path.lineTo(15.5, 15.5)
    elif name == "dots":
        for cx in (6, 12, 18):
            path.addEllipse(QPointF(cx, 12), 1.2, 1.2)
    elif name == "code":
        path.moveTo(8, 7)
        path.lineTo(3.5, 12)
        path.lineTo(8, 17)
        path.moveTo(16, 7)
        path.lineTo(20.5, 12)
        path.lineTo(16, 17)
        path.moveTo(13.5, 4.5)
        path.lineTo(10.5, 19.5)
    elif name == "chevron-left":
        path.moveTo(15, 5.5)
        path.lineTo(8.5, 12)
        path.lineTo(15, 18.5)
    elif name == "chevron-right":
        path.moveTo(9, 5.5)
        path.lineTo(15.5, 12)
        path.lineTo(9, 18.5)
    elif name == "arrow-up":
        path.moveTo(12, 19.5)
        path.lineTo(12, 4.5)
        path.moveTo(6.5, 10)
        path.lineTo(12, 4.5)
        path.lineTo(17.5, 10)
    elif name == "folder-plus":
        path.moveTo(3, 9)
        path.lineTo(9, 9)
        path.lineTo(11, 6)
        path.lineTo(20, 6)
        path.quadTo(21, 6, 21, 8)
        path.lineTo(21, 18)
        path.quadTo(21, 20, 19, 20)
        path.lineTo(5, 20)
        path.quadTo(3, 20, 3, 18)
        path.closeSubpath()
        path.moveTo(12, 11.5)
        path.lineTo(12, 16.5)
        path.moveTo(9.5, 14)
        path.lineTo(14.5, 14)
    elif name == "search":
        path.addEllipse(QRectF(4, 4, 12.5, 12.5))
        path.moveTo(15, 15)
        path.lineTo(20.5, 20.5)
    elif name == "eye":
        path.moveTo(2.5, 12)
        path.quadTo(12, 4.5, 21.5, 12)
        path.quadTo(12, 19.5, 2.5, 12)
        path.addEllipse(QRectF(9.5, 9.5, 5, 5))
    elif name == "eye-off":
        path.moveTo(2.5, 12)
        path.quadTo(12, 4.5, 21.5, 12)
        path.quadTo(12, 19.5, 2.5, 12)
        path.addEllipse(QRectF(9.5, 9.5, 5, 5))
        path.moveTo(4, 4)
        path.lineTo(20, 20)
    elif name == "file":
        path.moveTo(6, 3)
        path.lineTo(14, 3)
        path.lineTo(18.5, 7.5)
        path.lineTo(18.5, 20)
        path.quadTo(18.5, 21, 17.5, 21)
        path.lineTo(6.5, 21)
        path.quadTo(5.5, 21, 5.5, 20)
        path.lineTo(5.5, 4)
        path.quadTo(5.5, 3, 6.5, 3)
        path.moveTo(14, 3)
        path.lineTo(14, 7.5)
        path.lineTo(18.5, 7.5)
    elif name == "hard-drive":
        path.addRoundedRect(QRectF(3, 5, 18, 14), 2.5, 2.5)
        path.moveTo(3, 14)
        path.lineTo(21, 14)
        path.moveTo(16.5, 16.5)
        path.lineTo(17.2, 16.5)
    elif name == "home-user":
        path.moveTo(3.5, 11)
        path.lineTo(12, 3.5)
        path.lineTo(20.5, 11)
        path.moveTo(5.5, 9.5)
        path.lineTo(5.5, 20)
        path.lineTo(18.5, 20)
        path.lineTo(18.5, 9.5)
        path.addRoundedRect(QRectF(9.8, 13.5, 4.4, 6.5), 0.8, 0.8)
    else:
        path.addEllipse(QRectF(5, 5, 14, 14))

    painter.drawPath(path)
    painter.restore()


def render_icon(name: str, size: int, color: str, stroke_width: float = 1.7) -> QIcon:
    """Render a vector icon directly onto a transparent QPixmap with no background box."""
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(2.0)
    painter = QPainter(pixmap)
    draw_icon(painter, name, float(size), QColor(color), stroke_width)
    painter.end()
    return QIcon(pixmap)


class Icon(QWidget):
    """Self-painting transparent vector icon widget."""

    def __init__(self, name: str, size: int = 16, color: str = "", stroke_width: float = 1.7, parent=None) -> None:
        super().__init__(parent)
        self.name = name
        self.icon_size = size
        self.custom_color = color
        self.stroke_width = stroke_width
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_icon(self, name: str, color: str | None = None) -> None:
        self.name = name
        if color is not None:
            self.custom_color = color
        self.update()

    def set_color(self, color: str) -> None:
        self.custom_color = color
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        color = QColor(self.custom_color) if self.custom_color else self.palette().color(self.foregroundRole())
        draw_icon(painter, self.name, float(min(self.width(), self.height())), color, self.stroke_width)


def paint_brand_mark(painter: QPainter, size: float, bg_color: str = "#e3b37e", fg_color: str = "#1a140d") -> None:
    """Paint the Coffee Expo Apk Builder rounded-square emblem with the coffee-cube symbol."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    rect = QRectF(0.5, 0.5, size - 1.0, size - 1.0)
    radius = max(4.0, size * 0.25)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(bg_color))
    painter.drawRoundedRect(rect, radius, radius)
    pad = size * 0.12
    painter.translate(pad, pad)
    draw_icon(painter, "coffee-cube", size - 2.0 * pad, QColor(fg_color), 1.75)
    painter.restore()


def render_brand_pixmap(size: int, bg_color: str = "#e3b37e", fg_color: str = "#1a140d", dpr: float = 2.0) -> QPixmap:
    """Render a high-DPI QPixmap of the brand mark at the given logical size."""
    pixel_size = max(16, int(round(size * dpr)))
    pixmap = QPixmap(pixel_size, pixel_size)
    pixmap.fill(Qt.GlobalColor.transparent)
    pixmap.setDevicePixelRatio(dpr)
    painter = QPainter(pixmap)
    paint_brand_mark(painter, float(size), bg_color=bg_color, fg_color=fg_color)
    painter.end()
    return pixmap


def render_brand_icon(bg_color: str = "#e3b37e", fg_color: str = "#1a140d") -> QIcon:
    """Build a multi-resolution QIcon for window titlebars, taskbar, and shortcuts."""
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128, 256):
        icon.addPixmap(render_brand_pixmap(sz, bg_color=bg_color, fg_color=fg_color, dpr=1.0))
    return icon


class BrandMark(QWidget):
    """Warm amber rounded-square emblem with the coffee-cube vector mark."""

    def __init__(self, size: int = 32, bg_color: str = "#e3b37e", fg_color: str = "#1a140d", parent=None) -> None:
        super().__init__(parent)
        self.bg_color = bg_color
        self.fg_color = fg_color
        self.setFixedSize(size, size)

    def set_colors(self, bg_color: str, fg_color: str) -> None:
        self.bg_color = bg_color
        self.fg_color = fg_color
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        paint_brand_mark(painter, float(min(self.width(), self.height())), bg_color=self.bg_color, fg_color=self.fg_color)
