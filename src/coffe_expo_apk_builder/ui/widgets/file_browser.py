from __future__ import annotations

import ctypes
import os
import string
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from coffe_expo_apk_builder.ui.components import Hairline, StatusChip
from coffe_expo_apk_builder.ui.icons import Icon, render_icon
from coffe_expo_apk_builder.ui.theme import PALETTES, stylesheet


@dataclass(frozen=True)
class _EntryRow:
    path: Path
    name: str
    is_dir: bool
    is_expo: bool
    kind_label: str
    modified_label: str


def _is_hidden_windows(path: Path) -> bool:
    if path.name.startswith(".") or path.name.startswith("$"):
        return True
    if os.name == "nt":
        try:
            attrs = ctypes.windll.kernel32.GetFileAttributesW(str(path))
            if attrs != -1 and (attrs & 0x2 or attrs & 0x4):  # FILE_ATTRIBUTE_HIDDEN | SYSTEM
                return True
        except (AttributeError, OSError):
            pass
    return False


def _detect_expo_folder(folder: Path, cache: dict[Path, bool]) -> bool:
    if folder in cache:
        return cache[folder]
    pkg = folder / "package.json"
    result = False
    try:
        if pkg.is_file():
            with pkg.open("r", encoding="utf-8", errors="ignore") as handle:
                snippet = handle.read(16384)
            result = '"expo"' in snippet
    except OSError:
        result = False
    cache[folder] = result
    return result


def _list_quick_places() -> list[tuple[str, str, Path]]:
    home = Path.home()
    candidates = [
        ("Usuário", "home-user", home),
        ("Área de Trabalho", "folder", home / "Desktop"),
        ("Documentos", "folder", home / "Documents"),
        ("Downloads", "download", home / "Downloads"),
    ]
    places = [(label, icon, p) for label, icon, p in candidates if p.is_dir()]
    if os.name == "nt":
        for letter in string.ascii_uppercase:
            drive = Path(f"{letter}:\\")
            if drive.exists():
                places.append((f"Disco ({letter}:)", "hard-drive", drive))
    else:
        places.append(("Raiz (/)", "hard-drive", Path("/")))
    return places


class _BrowserTitleBar(QFrame):
    """Draggable frameless header for the custom file browser."""

    def __init__(self, title: str, mode: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("FileBrowserTitleBar")
        self.setFixedHeight(46)
        self._drag_origin: QPoint | None = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 12, 0)
        layout.setSpacing(10)

        icon_name = "folder" if mode == "directory" else "package" if mode == "open_file" else "download"
        self.icon = Icon(icon_name, 16)
        self.title_label = QLabel(title)
        self.title_label.setProperty("role", "body-strong")
        self.title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.icon)
        layout.addWidget(self.title_label, 1)

        self.close_btn = QPushButton()
        self.close_btn.setObjectName("WinCloseButton")
        self.close_btn.setProperty("role", "win-ctrl")
        self.close_btn.setFixedSize(28, 28)
        self.close_btn.setAccessibleName("Fechar explorador")
        layout.addWidget(self.close_btn)

    def set_theme(self, theme: str) -> None:
        c = PALETTES.get(theme, PALETTES["dark"])
        self.icon.set_color(c["amber"])
        self.close_btn.setIcon(render_icon("close", 13, c["sub"], 1.7))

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


class FileBrowserDialog(QDialog):
    """Custom Coffe-styled frameless file and directory explorer."""

    def __init__(
        self,
        title: str,
        *,
        mode: str = "directory",
        initial_dir: Path | None = None,
        extensions: tuple[str, ...] = (),
        default_filename: str = "",
        theme: str = "dark",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._mode = mode
        self._extensions = tuple(ext.lower() for ext in extensions)
        self._theme = "light" if theme == "light" else "dark"
        self._show_hidden = False
        self._expo_cache: dict[Path, bool] = {}
        self._history_back: list[Path] = []
        self._history_forward: list[Path] = []
        self._entries: list[_EntryRow] = []
        self._selected_path: Path | None = None

        start_dir = initial_dir if initial_dir and initial_dir.is_dir() else Path.home()
        self.current_dir = start_dir.resolve()

        self.setWindowTitle(title)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setModal(True)
        self.setMinimumSize(820, 540)
        self.resize(880, 560)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        root = QFrame()
        root.setObjectName("FileBrowserRoot")
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        outer.addWidget(root)

        self.titlebar = _BrowserTitleBar(title, mode)
        self.titlebar.close_btn.clicked.connect(self.reject)
        root_layout.addWidget(self.titlebar)

        root_layout.addLayout(self._build_toolbar())
        root_layout.addWidget(self._build_breadcrumb_bar())
        root_layout.addWidget(self._build_new_folder_bar())
        root_layout.addWidget(Hairline())

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self._build_sidebar())
        body.addWidget(self._build_table_pane(), 1)
        root_layout.addLayout(body, 1)

        root_layout.addWidget(self._build_footer(default_filename))

        self.set_theme(self._theme)
        self._navigate(self.current_dir, record_history=False)

    def _build_toolbar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setContentsMargins(14, 10, 14, 6)
        bar.setSpacing(6)

        self.back_btn = QPushButton()
        self.back_btn.setProperty("role", "tool-icon")
        self.back_btn.setFixedSize(30, 30)
        self.back_btn.setToolTip("Voltar")
        self.back_btn.setAccessibleName("Voltar para pasta anterior")
        self.back_btn.clicked.connect(self._go_back)

        self.forward_btn = QPushButton()
        self.forward_btn.setProperty("role", "tool-icon")
        self.forward_btn.setFixedSize(30, 30)
        self.forward_btn.setToolTip("Avançar")
        self.forward_btn.setAccessibleName("Avançar")
        self.forward_btn.clicked.connect(self._go_forward)

        self.up_btn = QPushButton()
        self.up_btn.setProperty("role", "tool-icon")
        self.up_btn.setFixedSize(30, 30)
        self.up_btn.setToolTip("Pasta superior")
        self.up_btn.setAccessibleName("Ir para pasta superior")
        self.up_btn.clicked.connect(self._go_up)

        self.refresh_btn = QPushButton()
        self.refresh_btn.setProperty("role", "tool-icon")
        self.refresh_btn.setFixedSize(30, 30)
        self.refresh_btn.setToolTip("Atualizar")
        self.refresh_btn.setAccessibleName("Atualizar lista")
        self.refresh_btn.clicked.connect(self._refresh)

        self.new_folder_btn = QPushButton("Nova pasta")
        self.new_folder_btn.setProperty("role", "tool-icon")
        self.new_folder_btn.clicked.connect(self._toggle_new_folder_bar)

        self.hidden_btn = QPushButton("Ocultos")
        self.hidden_btn.setProperty("role", "tool-icon")
        self.hidden_btn.setCheckable(True)
        self.hidden_btn.setChecked(False)
        self.hidden_btn.toggled.connect(self._toggle_hidden)

        for btn in (self.back_btn, self.forward_btn, self.up_btn, self.refresh_btn, self.new_folder_btn, self.hidden_btn):
            bar.addWidget(btn)

        bar.addSpacing(6)
        search_box = QFrame()
        search_box.setObjectName("PathInputBar")
        sb_layout = QHBoxLayout(search_box)
        sb_layout.setContentsMargins(10, 2, 8, 2)
        sb_layout.setSpacing(6)
        self.search_icon = Icon("search", 13)
        self.search_input = QLineEdit()
        self.search_input.setStyleSheet("border: none; background: transparent; padding: 4px 0px;")
        self.search_input.setPlaceholderText("Filtrar nesta pasta...")
        self.search_input.textChanged.connect(self._apply_filter)
        sb_layout.addWidget(self.search_icon)
        sb_layout.addWidget(self.search_input, 1)
        bar.addWidget(search_box, 1)
        return bar

    def _build_breadcrumb_bar(self) -> QWidget:
        holder = QWidget()
        layout = QHBoxLayout(holder)
        layout.setContentsMargins(14, 0, 14, 8)
        layout.setSpacing(8)

        self.crumb_frame = QFrame()
        self.crumb_frame.setObjectName("PathInputBar")
        self.crumb_layout = QHBoxLayout(self.crumb_frame)
        self.crumb_layout.setContentsMargins(8, 3, 8, 3)
        self.crumb_layout.setSpacing(2)
        layout.addWidget(self.crumb_frame, 1)

        self.path_editor = QLineEdit()
        self.path_editor.setVisible(False)
        self.path_editor.returnPressed.connect(self._commit_path_edit)
        layout.addWidget(self.path_editor, 1)

        self.edit_path_btn = QPushButton("Digitar caminho")
        self.edit_path_btn.setProperty("role", "tool-icon")
        self.edit_path_btn.clicked.connect(self._toggle_path_edit)
        layout.addWidget(self.edit_path_btn)
        return holder

    def _build_new_folder_bar(self) -> QWidget:
        self.new_folder_bar = QFrame()
        self.new_folder_bar.setVisible(False)
        layout = QHBoxLayout(self.new_folder_bar)
        layout.setContentsMargins(14, 0, 14, 8)
        layout.setSpacing(8)

        lbl = QLabel("Nova pasta:")
        lbl.setProperty("role", "muted")
        self.new_folder_input = QLineEdit()
        self.new_folder_input.setPlaceholderText("Digite o nome da nova pasta...")
        self.new_folder_input.returnPressed.connect(self._create_folder)
        create_btn = QPushButton("Criar")
        create_btn.setProperty("role", "primary")
        create_btn.clicked.connect(self._create_folder)
        cancel_btn = QPushButton("Cancelar")
        cancel_btn.clicked.connect(lambda: self.new_folder_bar.setVisible(False))

        layout.addWidget(lbl)
        layout.addWidget(self.new_folder_input, 1)
        layout.addWidget(create_btn)
        layout.addWidget(cancel_btn)
        return self.new_folder_bar

    def _build_sidebar(self) -> QFrame:
        side = QFrame()
        side.setObjectName("FileBrowserSidebar")
        side.setFixedWidth(196)
        layout = QVBoxLayout(side)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(4)

        cap_places = QLabel("ACESSO RÁPIDO")
        cap_places.setProperty("role", "eyebrow")
        cap_places.setStyleSheet("padding: 2px 6px 4px 6px;")
        layout.addWidget(cap_places)

        self.quick_buttons: list[tuple[QPushButton, str, Path]] = []
        places = _list_quick_places()
        drives_started = False
        for label, icon_name, path in places:
            if icon_name == "hard-drive" and not drives_started:
                drives_started = True
                layout.addSpacing(8)
                layout.addWidget(Hairline())
                layout.addSpacing(8)
                cap_drives = QLabel("UNIDADES")
                cap_drives.setProperty("role", "eyebrow")
                cap_drives.setStyleSheet("padding: 0px 6px 4px 6px;")
                layout.addWidget(cap_drives)
            btn = QPushButton(label)
            btn.setProperty("role", "quick-place")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _=False, dest=path: self._navigate(dest))
            layout.addWidget(btn)
            self.quick_buttons.append((btn, icon_name, path))

        layout.addStretch(1)
        return side

    def _build_table_pane(self) -> QWidget:
        pane = QWidget()
        layout = QVBoxLayout(pane)
        layout.setContentsMargins(12, 10, 14, 10)
        layout.setSpacing(6)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Nome", "Tipo", "Modificado"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 128)
        self.table.setColumnWidth(2, 138)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        self.table.cellDoubleClicked.connect(self._on_double_click)
        layout.addWidget(self.table, 1)

        self.empty_label = QLabel("Esta pasta não possui itens visíveis com os filtros atuais.")
        self.empty_label.setProperty("role", "muted")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setVisible(False)
        layout.addWidget(self.empty_label)
        return pane

    def _build_footer(self, default_filename: str) -> QFrame:
        footer = QFrame()
        footer.setObjectName("FileBrowserFooter")
        layout = QVBoxLayout(footer)
        layout.setContentsMargins(16, 10, 16, 12)
        layout.setSpacing(8)

        if self._mode == "save_file":
            name_row = QHBoxLayout()
            name_row.setSpacing(8)
            lbl = QLabel("Nome do arquivo:")
            lbl.setProperty("role", "muted")
            self.filename_input = QLineEdit(default_filename)
            name_row.addWidget(lbl)
            name_row.addWidget(self.filename_input, 1)
            layout.addLayout(name_row)
        else:
            self.filename_input = None

        row = QHBoxLayout()
        row.setSpacing(10)
        self.status_hint = QLabel("")
        self.status_hint.setProperty("role", "mono")
        row.addWidget(self.status_hint, 1)

        self.cancel_btn = QPushButton("Cancelar")
        self.cancel_btn.clicked.connect(self.reject)

        cta_text = "Selecionar pasta" if self._mode == "directory" else "Selecionar arquivo" if self._mode == "open_file" else "Salvar arquivo"
        self.confirm_btn = QPushButton(cta_text)
        self.confirm_btn.setProperty("role", "primary")
        self.confirm_btn.clicked.connect(self._confirm_selection)

        row.addWidget(self.cancel_btn)
        row.addWidget(self.confirm_btn)
        layout.addLayout(row)
        return footer

    def set_theme(self, theme: str) -> None:
        self._theme = "light" if theme == "light" else "dark"
        self.setStyleSheet(stylesheet(self._theme))
        self.titlebar.set_theme(self._theme)
        c = PALETTES.get(self._theme, PALETTES["dark"])
        self.back_btn.setIcon(render_icon("chevron-left", 14, c["sub"], 1.8))
        self.forward_btn.setIcon(render_icon("chevron-right", 14, c["sub"], 1.8))
        self.up_btn.setIcon(render_icon("arrow-up", 14, c["sub"], 1.8))
        self.refresh_btn.setIcon(render_icon("refresh", 13, c["sub"], 1.7))
        self.new_folder_btn.setIcon(render_icon("folder-plus", 13, c["sub"], 1.7))
        self.hidden_btn.setIcon(render_icon("eye" if self._show_hidden else "eye-off", 13, c["amber"] if self._show_hidden else c["sub"], 1.7))
        self.search_icon.set_color(c["muted"])
        self.confirm_btn.setIcon(render_icon("check", 13, c["amber_text"], 1.9))
        for btn, icon_name, path in self.quick_buttons:
            active = path == self.current_dir
            btn.setIcon(render_icon(icon_name, 14, c["amber"] if active else c["muted"], 1.7))

    def _navigate(self, target: Path, record_history: bool = True) -> None:
        try:
            resolved = target.resolve()
        except OSError:
            resolved = target
        if not resolved.is_dir():
            self.status_hint.setText(f"Pasta inacessível: {target}")
            return
        if record_history and resolved != self.current_dir:
            self._history_back.append(self.current_dir)
            self._history_forward.clear()
        self.current_dir = resolved
        self.new_folder_bar.setVisible(False)
        self.search_input.blockSignals(True)
        self.search_input.clear()
        self.search_input.blockSignals(False)
        self._scan_directory()
        self._rebuild_breadcrumbs()
        self._update_nav_buttons()
        self._update_quick_active()
        self._update_footer_summary()

    def _scan_directory(self) -> None:
        entries: list[_EntryRow] = []
        dir_count = 0
        try:
            with os.scandir(self.current_dir) as it:
                for dirent in it:
                    p = Path(dirent.path)
                    if not self._show_hidden and _is_hidden_windows(p):
                        continue
                    try:
                        is_dir = dirent.is_dir()
                    except OSError:
                        continue
                    if not is_dir and self._mode == "directory":
                        continue
                    if not is_dir and self._extensions and p.suffix.lower() not in self._extensions:
                        continue
                    is_expo = False
                    if is_dir and dir_count < 150:
                        dir_count += 1
                        is_expo = _detect_expo_folder(p, self._expo_cache)
                    kind = "Projeto Expo" if is_expo else ("Pasta" if is_dir else f"Arquivo {p.suffix.upper().lstrip('.') or 'comum'}")
                    try:
                        mtime = datetime.fromtimestamp(dirent.stat().st_mtime).strftime("%d/%m/%Y %H:%M")
                    except OSError:
                        mtime = "—"
                    entries.append(_EntryRow(p, dirent.name, is_dir, is_expo, kind, mtime))
        except OSError as error:
            self.status_hint.setText(f"Sem permissão para listar: {error}")

        entries.sort(key=lambda e: (not e.is_dir, not e.is_expo, e.name.casefold()))
        self._entries = entries
        self._render_rows(entries)

    def _apply_filter(self, text: str) -> None:
        needle = text.strip().casefold()
        if not needle:
            self._render_rows(self._entries)
        else:
            self._render_rows([e for e in self._entries if needle in e.name.casefold()])

    def _render_rows(self, rows: list[_EntryRow]) -> None:
        self._visible_entries = rows
        self.table.setRowCount(len(rows))
        self.empty_label.setVisible(len(rows) == 0)
        c = PALETTES.get(self._theme, PALETTES["dark"])

        for row_idx, entry in enumerate(rows):
            cell = QWidget()
            cell_layout = QHBoxLayout(cell)
            cell_layout.setContentsMargins(8, 2, 8, 2)
            cell_layout.setSpacing(8)

            if entry.is_expo:
                icon_name, icon_color = "package", c["green"]
            elif entry.is_dir:
                icon_name, icon_color = "folder", c["amber"]
            elif entry.path.suffix.lower() == ".apk":
                icon_name, icon_color = "android", c["green"]
            else:
                icon_name, icon_color = "file", c["muted"]

            cell_layout.addWidget(Icon(icon_name, 14, icon_color))
            name_lbl = QLabel(entry.name)
            name_lbl.setStyleSheet(f"color: {c['text']}; font-weight: {'650' if entry.is_expo else '500'};")
            cell_layout.addWidget(name_lbl, 1)
            if entry.is_expo:
                badge = StatusChip("Expo", "green")
                badge.setFixedHeight(18)
                cell_layout.addWidget(badge)

            self.table.setRowHeight(row_idx, 32)
            self.table.setCellWidget(row_idx, 0, cell)
            self.table.setItem(row_idx, 1, QTableWidgetItem(entry.kind_label))
            self.table.setItem(row_idx, 2, QTableWidgetItem(entry.modified_label))

    def _rebuild_breadcrumbs(self) -> None:
        while self.crumb_layout.count():
            item = self.crumb_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        parts = self.current_dir.parts
        accum = Path(parts[0]) if parts else self.current_dir
        for idx, part in enumerate(parts):
            if idx > 0:
                accum = accum / part
                sep = QLabel(">")
                sep.setProperty("role", "muted")
                self.crumb_layout.addWidget(sep)
            btn = QPushButton(part.rstrip("\\") or part)
            btn.setProperty("role", "crumb")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            target = accum
            btn.clicked.connect(lambda _=False, dest=target: self._navigate(dest))
            self.crumb_layout.addWidget(btn)
        self.crumb_layout.addStretch(1)

    def _update_nav_buttons(self) -> None:
        self.back_btn.setEnabled(bool(self._history_back))
        self.forward_btn.setEnabled(bool(self._history_forward))
        self.up_btn.setEnabled(self.current_dir.parent != self.current_dir)

    def _update_quick_active(self) -> None:
        c = PALETTES.get(self._theme, PALETTES["dark"])
        for btn, icon_name, path in self.quick_buttons:
            active = path == self.current_dir
            btn.setProperty("active", "true" if active else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            btn.setIcon(render_icon(icon_name, 14, c["amber"] if active else c["muted"], 1.7))

    def _update_footer_summary(self) -> None:
        selected = self._highlighted_entry()
        if self._mode == "directory":
            target = selected.path if (selected and selected.is_dir) else self.current_dir
            self.status_hint.setText(f"Pasta: {target}")
            self.confirm_btn.setEnabled(True)
        elif self._mode == "open_file":
            if selected and not selected.is_dir:
                self.status_hint.setText(f"Arquivo: {selected.path}")
                self.confirm_btn.setEnabled(True)
            else:
                self.status_hint.setText(f"Local atual: {self.current_dir}")
                self.confirm_btn.setEnabled(False)
        else:
            self.status_hint.setText(f"Destino: {self.current_dir}")
            self.confirm_btn.setEnabled(True)

    def _highlighted_entry(self) -> _EntryRow | None:
        indexes = self.table.selectionModel().selectedRows()
        if not indexes:
            return None
        row = indexes[0].row()
        if 0 <= row < len(self._visible_entries):
            return self._visible_entries[row]
        return None

    def _on_selection_changed(self) -> None:
        entry = self._highlighted_entry()
        if entry and not entry.is_dir and self.filename_input is not None:
            self.filename_input.setText(entry.name)
        self._update_footer_summary()

    def _on_double_click(self, row: int, _col: int) -> None:
        if not (0 <= row < len(self._visible_entries)):
            return
        entry = self._visible_entries[row]
        if entry.is_dir:
            self._navigate(entry.path)
        elif self._mode in {"open_file", "save_file"}:
            self._confirm_selection()

    def _confirm_selection(self) -> None:
        entry = self._highlighted_entry()
        if self._mode == "directory":
            self._selected_path = entry.path if (entry and entry.is_dir) else self.current_dir
            self.accept()
            return
        if self._mode == "open_file":
            if entry and entry.is_dir:
                self._navigate(entry.path)
                return
            if entry and not entry.is_dir:
                self._selected_path = entry.path
                self.accept()
            return
        # save_file mode
        name = self.filename_input.text().strip() if self.filename_input else ""
        if not name:
            self.status_hint.setText("Informe um nome de arquivo para salvar.")
            return
        target = self.current_dir / name
        if self._extensions and target.suffix.lower() not in self._extensions:
            target = target.with_suffix(self._extensions[0])
        self._selected_path = target
        self.accept()

    def selected_path(self) -> Path | None:
        return self._selected_path

    def _go_back(self) -> None:
        if self._history_back:
            self._history_forward.append(self.current_dir)
            prev = self._history_back.pop()
            self._navigate(prev, record_history=False)

    def _go_forward(self) -> None:
        if self._history_forward:
            self._history_back.append(self.current_dir)
            nxt = self._history_forward.pop()
            self._navigate(nxt, record_history=False)

    def _go_up(self) -> None:
        if self.current_dir.parent != self.current_dir:
            self._navigate(self.current_dir.parent)

    def _refresh(self) -> None:
        self._expo_cache.clear()
        self._scan_directory()
        self._update_footer_summary()

    def _toggle_hidden(self, checked: bool) -> None:
        self._show_hidden = checked
        c = PALETTES.get(self._theme, PALETTES["dark"])
        self.hidden_btn.setIcon(render_icon("eye" if checked else "eye-off", 13, c["amber"] if checked else c["sub"], 1.7))
        self._scan_directory()

    def _toggle_new_folder_bar(self) -> None:
        visible = not self.new_folder_bar.isVisible()
        self.new_folder_bar.setVisible(visible)
        if visible:
            self.new_folder_input.clear()
            self.new_folder_input.setFocus()

    def _create_folder(self) -> None:
        name = self.new_folder_input.text().strip()
        if not name:
            return
        target = self.current_dir / name
        try:
            target.mkdir(parents=False, exist_ok=False)
        except OSError as error:
            self.status_hint.setText(f"Não foi possível criar a pasta: {error}")
            return
        self.new_folder_bar.setVisible(False)
        self._scan_directory()

    def _toggle_path_edit(self) -> None:
        editing = not self.path_editor.isVisible()
        self.crumb_frame.setVisible(not editing)
        self.path_editor.setVisible(editing)
        self.edit_path_btn.setText("Usar barra" if editing else "Digitar caminho")
        if editing:
            self.path_editor.setText(str(self.current_dir))
            self.path_editor.selectAll()
            self.path_editor.setFocus()

    def _commit_path_edit(self) -> None:
        raw = self.path_editor.text().strip()
        if raw:
            self._navigate(Path(raw))
        self._toggle_path_edit()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.key() == Qt.Key.Key_Escape:
            if self.path_editor.isVisible():
                self._toggle_path_edit()
                return
            if self.new_folder_bar.isVisible():
                self.new_folder_bar.setVisible(False)
                return
            self.reject()
            return
        if event.key() == Qt.Key.Key_Backspace and not any(
            w.hasFocus() for w in (self.search_input, self.path_editor, self.new_folder_input)
        ) and not (self.filename_input and self.filename_input.hasFocus()):
            self._go_up()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.table.hasFocus():
            entry = self._highlighted_entry()
            if entry and entry.is_dir:
                self._navigate(entry.path)
            else:
                self._confirm_selection()
            return
        super().keyPressEvent(event)


def choose_directory(parent, title: str, initial_dir: Path | None = None, *, theme: str = "dark") -> Path | None:
    """Open the custom Coffe directory explorer and return the chosen folder."""
    dialog = FileBrowserDialog(title, mode="directory", initial_dir=initial_dir, theme=theme, parent=parent)
    return dialog.selected_path() if dialog.exec() == QDialog.DialogCode.Accepted else None


def choose_open_file(
    parent,
    title: str,
    initial_dir: Path | None = None,
    *,
    extensions: tuple[str, ...] = (),
    theme: str = "dark",
) -> Path | None:
    """Open the custom Coffe file explorer and return the chosen file."""
    dialog = FileBrowserDialog(
        title,
        mode="open_file",
        initial_dir=initial_dir,
        extensions=extensions,
        theme=theme,
        parent=parent,
    )
    return dialog.selected_path() if dialog.exec() == QDialog.DialogCode.Accepted else None


def choose_save_file(
    parent,
    title: str,
    initial_dir: Path | None = None,
    *,
    default_name: str = "",
    extensions: tuple[str, ...] = (),
    theme: str = "dark",
) -> Path | None:
    """Open the custom Coffe save explorer and return the destination file path."""
    dialog = FileBrowserDialog(
        title,
        mode="save_file",
        initial_dir=initial_dir,
        extensions=extensions,
        default_filename=default_name,
        theme=theme,
        parent=parent,
    )
    return dialog.selected_path() if dialog.exec() == QDialog.DialogCode.Accepted else None
