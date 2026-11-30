from __future__ import annotations

from PySide6.QtCore import QAbstractAnimation, QEasingCurve, QPoint, QPropertyAnimation, QRect, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from coffe_expo_apk_builder.ui.components import Hairline, IconBadge
from coffe_expo_apk_builder.ui.icons import BrandMark, Icon, render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES


class _StatusDot(QWidget):
    """Small circular status indicator dot."""

    def __init__(self, color: str, size: int = 7, parent=None) -> None:
        super().__init__(parent)
        self._color = color
        self.setFixedSize(size, size)

    def set_color(self, color: str) -> None:
        self._color = color
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self._color))
        painter.drawEllipse(0, 0, self.width(), self.height())


class NavButton(QPushButton):
    """Sidebar navigation item with vector icon, label, and optional right counter pill."""

    def __init__(self, key: str, label: str, icon_name: str, parent=None) -> None:
        super().__init__(parent)
        self.key = key
        self.icon_name = icon_name
        self._active = False
        self._theme = "dark"
        self.setObjectName("NavItem")
        self.setCheckable(True)
        self.setAccessibleName(label)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(36)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 0, 10, 0)
        layout.setSpacing(10)

        self.accent_spacer = QFrame()
        self.accent_spacer.setFixedSize(2, 16)
        self.accent_spacer.setStyleSheet("background: transparent;")
        layout.addWidget(self.accent_spacer)

        self.icon_widget = Icon(icon_name, 15)
        layout.addWidget(self.icon_widget)

        self.text_label = QLabel(label)
        self.text_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.text_label, 1)

        self.badge_label = QLabel("")
        self.badge_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.badge_label.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.badge_label.setFixedHeight(20)
        self.badge_label.setMinimumWidth(22)
        self.badge_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.badge_label.setVisible(False)
        layout.addWidget(self.badge_label, 0, Qt.AlignmentFlag.AlignVCenter)
        self._refresh_visuals()

    def set_count(self, count: int) -> None:
        self.badge_label.setVisible(count > 0)
        if count > 0:
            self.badge_label.setText(str(count))

    def set_active(self, active: bool) -> None:
        self._active = active
        self.setChecked(active)
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self._refresh_visuals()

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self._refresh_visuals()

    def _refresh_visuals(self) -> None:
        c = PALETTES.get(self._theme, PALETTES["dark"])
        self.icon_widget.set_color(c["amber"] if self._active else c["muted"])
        self.text_label.setStyleSheet(
            f"color: {c['text'] if self._active else c['sub']}; font-weight: {'650' if self._active else '500'};"
        )
        self.badge_label.setStyleSheet(
            f"background: {c['surface2']}; color: {c['muted']}; border: 1px solid {c['line']};"
            "border-radius: 6px; padding: 0px 6px; font-size: 7.5pt; font-weight: 700;"
        )


class _NavSlider(QFrame):
    """Animated highlight pill sliding behind the active sidebar button."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("NavSlider")
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._bar = QFrame(self)
        self._bar.setFixedSize(2, 16)
        self.set_theme("dark")

    def set_theme(self, theme: str) -> None:
        c = PALETTES.get(theme, PALETTES["dark"])
        self._bar.setStyleSheet(f"background: {c['amber']}; border-radius: 1px; border: none;")

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._bar.move(10, max(0, (self.height() - self._bar.height()) // 2))


class Sidebar(QFrame):
    """Fixed left workspace sidebar with 6 navigation links, active project box, and Café signature."""

    nav_selected = Signal(str)

    def __init__(self, version: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(232)
        self._theme = "dark"
        self._active_key = "overview"
        self._reduced_motion = False
        self._slider_anim: QPropertyAnimation | None = None
        self.buttons: dict[str, NavButton] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        brand_bar = QFrame()
        brand_bar.setObjectName("SidebarBrandHeader")
        brand_bar.setFixedHeight(50)
        brand_layout = QHBoxLayout(brand_bar)
        brand_layout.setContentsMargins(16, 0, 14, 0)
        brand_layout.setSpacing(10)
        self.brand_mark = BrandMark(28)
        brand_layout.addWidget(self.brand_mark)

        brand_text = QVBoxLayout()
        brand_text.setContentsMargins(0, 0, 0, 0)
        brand_text.setSpacing(0)
        self.brand_name = QLabel("coffe.")
        self.brand_name.setStyleSheet("font-size: 12pt; font-weight: 750; letter-spacing: -0.3px;")
        self.brand_sub = QLabel("EXPO APK BUILDER")
        self.brand_sub.setProperty("role", "eyebrow")
        self.brand_sub.setStyleSheet("font-size: 6.8pt; letter-spacing: 1px;")
        brand_text.addWidget(self.brand_name)
        brand_text.addWidget(self.brand_sub)
        brand_layout.addLayout(brand_text, 1)
        root.addWidget(brand_bar)

        body = QVBoxLayout()
        body.setContentsMargins(14, 16, 14, 12)
        body.setSpacing(4)

        nav_caption = QLabel("NAVEGAÇÃO")
        nav_caption.setProperty("role", "eyebrow")
        nav_caption.setStyleSheet("padding: 2px 8px 6px 8px;")
        body.addWidget(nav_caption)

        self.nav_container = QWidget()
        nav_layout = QVBoxLayout(self.nav_container)
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(4)
        self.nav_slider = _NavSlider(self.nav_container)

        items = (
            ("overview", "Visão geral", "grid"),
            ("environment", "Ambiente", "activity"),
            ("builds", "Compilações", "terminal"),
            ("history", "Histórico", "history"),
            ("devices", "Dispositivos", "phone"),
            ("settings", "Configurações", "settings"),
        )
        for key, label, icon_name in items:
            btn = NavButton(key, label, icon_name, parent=self.nav_container)
            btn.clicked.connect(lambda _=False, dest=key: self.nav_selected.emit(dest))
            nav_layout.addWidget(btn)
            self.buttons[key] = btn
        self.nav_slider.lower()
        body.addWidget(self.nav_container)

        body.addSpacing(10)
        body.addWidget(Hairline())
        body.addSpacing(10)

        ws_caption = QLabel("WORKSPACE")
        ws_caption.setProperty("role", "eyebrow")
        ws_caption.setStyleSheet("padding: 0px 8px 6px 8px;")
        body.addWidget(ws_caption)

        self.project_card = QFrame()
        self.project_card.setObjectName("WorkspaceCard")
        card_layout = QVBoxLayout(self.project_card)
        card_layout.setContentsMargins(11, 10, 11, 10)
        card_layout.setSpacing(6)

        card_eyebrow = QLabel("PROJETO SELECIONADO")
        card_eyebrow.setProperty("role", "eyebrow")
        card_eyebrow.setStyleSheet("font-size: 6.8pt;")
        card_layout.addWidget(card_eyebrow)

        proj_row = QHBoxLayout()
        proj_row.setSpacing(8)
        self.project_badge = IconBadge("folder", "amber", 24, 12)
        proj_row.addWidget(self.project_badge)
        self.project_name = QLabel("Nenhum projeto")
        self.project_name.setProperty("role", "body-strong")
        proj_row.addWidget(self.project_name, 1)
        card_layout.addLayout(proj_row)

        self.project_path = QLabel("Selecione uma pasta Expo")
        self.project_path.setProperty("role", "mono")
        self.project_path.setStyleSheet("font-size: 7.8pt;")
        self.project_path.setWordWrap(True)
        card_layout.addWidget(self.project_path)
        body.addWidget(self.project_card)
        body.addStretch(1)
        root.addLayout(body, 1)

        footer = QFrame()
        footer.setObjectName("SidebarFooter")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(16, 10, 16, 12)
        footer_layout.setSpacing(8)

        status_row = QHBoxLayout()
        status_row.setSpacing(7)
        self.local_dot = _StatusDot(PALETTES["dark"]["green"], 7)
        status_row.addWidget(self.local_dot)
        local_text = QLabel("Execução local · sem EAS")
        local_text.setProperty("role", "muted")
        local_text.setStyleSheet("font-size: 8pt;")
        status_row.addWidget(local_text, 1)
        footer_layout.addLayout(status_row)

        footer_layout.addWidget(Hairline())

        meta_row = QHBoxLayout()
        signature = QLabel("Café - Sistemas & Softwares")
        signature.setProperty("role", "muted")
        signature.setStyleSheet("font-size: 7.2pt;")
        version_label = QLabel(f"v{version}")
        version_label.setProperty("role", "mono")
        version_label.setStyleSheet("font-size: 7.2pt;")
        meta_row.addWidget(signature, 1)
        meta_row.addWidget(version_label)
        footer_layout.addLayout(meta_row)
        root.addWidget(footer)

    def set_reduced_motion(self, reduced: bool) -> None:
        self._reduced_motion = reduced
        if reduced and self._slider_anim is not None:
            self._slider_anim.stop()
            self._sync_slider(animate=False)

    def set_active(self, key: str) -> None:
        self._active_key = key
        for item_key, btn in self.buttons.items():
            btn.set_active(item_key == key)
        self._sync_slider(animate=not self._reduced_motion and self.isVisible())

    def _sync_slider(self, animate: bool) -> None:
        target_btn = self.buttons.get(self._active_key)
        if target_btn is None:
            return
        target_geo: QRect = target_btn.geometry()
        if target_geo.width() <= 0 or target_geo.height() <= 0:
            return
        self.nav_slider.show()
        self.nav_slider.lower()
        if not animate or self.nav_slider.geometry().width() <= 0:
            if self._slider_anim is not None:
                self._slider_anim.stop()
            self.nav_slider.setGeometry(target_geo)
            return
        if self._slider_anim is not None:
            self._slider_anim.stop()
        anim = QPropertyAnimation(self.nav_slider, b"geometry", self)
        anim.setDuration(200)
        anim.setStartValue(self.nav_slider.geometry())
        anim.setEndValue(target_geo)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._slider_anim = anim
        anim.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)

    def showEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._sync_slider(animate=False)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._sync_slider(animate=False)

    def set_project(self, name: str, path: str) -> None:
        self.project_name.setText(name)
        self.project_path.setText(path)

    def set_history_count(self, count: int) -> None:
        if "history" in self.buttons:
            self.buttons["history"].set_count(count)

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        c = PALETTES.get(theme, PALETTES["dark"])
        self.brand_mark.set_colors(c["amber"], c["amber_text"])
        self.project_badge.set_state(theme=theme)
        self.local_dot.set_color(c["green"])
        self.nav_slider.set_theme(theme)
        for btn in self.buttons.values():
            btn.set_theme(theme)


class TitleBar(QFrame):
    """Integrated frameless topbar with drag/maximize support, mode pill, theme toggle, and window controls."""

    toggle_theme = Signal()
    minimize_requested = Signal()
    maximize_requested = Signal()
    close_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("TitleBar")
        self.setFixedHeight(50)
        self._theme = "dark"
        self._simulated = False
        self._drag_origin: QPoint | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(22, 0, 14, 0)
        layout.setSpacing(10)

        self.crumb_prefix = QLabel("Workspace")
        self.crumb_prefix.setProperty("role", "muted")
        self.crumb_sep = QLabel("/")
        self.crumb_sep.setProperty("role", "muted")
        self.crumb_page = QLabel("Compilação Android")
        self.crumb_page.setProperty("role", "body-strong")
        for item in (self.crumb_prefix, self.crumb_sep, self.crumb_page):
            item.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(item)

        layout.addStretch(1)

        self.mode_pill = QFrame()
        self.mode_pill.setFixedHeight(26)
        self.mode_pill.setStyleSheet("border-radius: 7px;")
        pill_layout = QHBoxLayout(self.mode_pill)
        pill_layout.setContentsMargins(10, 4, 10, 4)
        pill_layout.setSpacing(6)
        self.mode_dot = _StatusDot(PALETTES["dark"]["amber"], 6)
        self.mode_label = QLabel("BUILD LOCAL")
        self.mode_label.setStyleSheet("font-size: 7.5pt; font-weight: 700; letter-spacing: 0.6px;")
        pill_layout.addWidget(self.mode_dot)
        pill_layout.addWidget(self.mode_label)
        layout.addWidget(self.mode_pill)

        self.theme_button = QPushButton()
        self.theme_button.setProperty("role", "win-ctrl")
        self.theme_button.setAccessibleName("Alternar tema claro e escuro")
        self.theme_button.setToolTip("Alternar para tema claro")
        self.theme_button.setFixedSize(28, 28)
        self.theme_button.clicked.connect(self.toggle_theme)
        layout.addWidget(self.theme_button)

        layout.addSpacing(4)

        self.min_button = QPushButton()
        self.min_button.setProperty("role", "win-ctrl")
        self.min_button.setAccessibleName("Minimizar janela")
        self.min_button.setFixedSize(28, 28)
        self.min_button.clicked.connect(self.minimize_requested)

        self.max_button = QPushButton()
        self.max_button.setProperty("role", "win-ctrl")
        self.max_button.setAccessibleName("Maximizar ou restaurar janela")
        self.max_button.setFixedSize(28, 28)
        self.max_button.clicked.connect(self.maximize_requested)

        self.close_button = QPushButton()
        self.close_button.setObjectName("WinCloseButton")
        self.close_button.setProperty("role", "win-ctrl")
        self.close_button.setAccessibleName("Fechar janela")
        self.close_button.setFixedSize(28, 28)
        self.close_button.clicked.connect(self.close_requested)

        for btn in (self.min_button, self.max_button, self.close_button):
            layout.addWidget(btn)

        self._refresh_styles()

    def set_breadcrumb(self, page_title: str) -> None:
        self.crumb_page.setText(page_title)

    def set_simulated_mode(self, simulated: bool) -> None:
        self._simulated = simulated
        self.mode_label.setText("MODO SIMULADO" if simulated else "BUILD LOCAL")
        self._refresh_styles()

    def set_maximized(self, maximized: bool) -> None:
        c = PALETTES.get(self._theme, PALETTES["dark"])
        self.max_button.setIcon(render_icon("restore" if maximized else "maximize", 13, c["sub"], 1.6))

    def set_theme(self, theme: str) -> None:
        self._theme = theme
        self.theme_button.setToolTip("Alternar para tema claro" if theme == "dark" else "Alternar para tema escuro")
        self._refresh_styles()

    def _refresh_styles(self) -> None:
        c = PALETTES.get(self._theme, PALETTES["dark"])
        if self._simulated:
            self.mode_pill.setStyleSheet(
                f"background: {c['amber_bg']}; border: 1px solid {c['amber_border']}; border-radius: 7px;"
            )
            self.mode_dot.set_color(c["amber"])
            self.mode_label.setStyleSheet(
                f"color: {c['amber']}; font-size: 7.5pt; font-weight: 700; letter-spacing: 0.6px;"
            )
        else:
            self.mode_pill.setStyleSheet(
                f"background: {c['surface2']}; border: 1px solid {c['line']}; border-radius: 7px;"
            )
            self.mode_dot.set_color(c["green"])
            self.mode_label.setStyleSheet(
                f"color: {c['sub']}; font-size: 7.5pt; font-weight: 700; letter-spacing: 0.6px;"
            )
        self.theme_button.setIcon(render_icon("sun" if self._theme == "dark" else "moon", 14, c["amber"], 1.7))
        self.min_button.setIcon(render_icon("minimize", 13, c["sub"], 1.6))
        win = self.window()
        is_max = bool(win and win.isMaximized())
        self.max_button.setIcon(render_icon("restore" if is_max else "maximize", 13, c["sub"], 1.6))
        self.close_button.setIcon(render_icon("close", 13, c["sub"], 1.6))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if not isinstance(child, QPushButton):
                handle = self.window().windowHandle()
                if handle is not None and handle.startSystemMove():
                    event.accept()
                    return
                self._drag_origin = event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._drag_origin is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.window().move(event.globalPosition().toPoint() - self._drag_origin)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        self._drag_origin = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if not isinstance(child, QPushButton):
                self.maximize_requested.emit()
                event.accept()
                return
        super().mouseDoubleClickEvent(event)
