from __future__ import annotations

PALETTES = {
    "dark": {
        "bg": "#12171d",
        "sidebar": "#12191e",
        "topbar": "#131a20",
        "surface": "#1a2127",
        "surface2": "#1f282f",
        "surface3": "#253038",
        "input": "#141b21",
        "console": "#10171c",
        "line": "#263038",
        "line2": "#33404a",
        "text": "#f0eee9",
        "sub": "#a9b4ba",
        "muted": "#77858c",
        "amber": "#e3b37e",
        "amber_hover": "#ecc496",
        "amber_text": "#1c150e",
        "amber_bg": "#29251e",
        "amber_border": "#6e5638",
        "green": "#74c9a1",
        "green_bg": "#1d332a",
        "green_border": "#2e5a46",
        "red": "#e58881",
        "red_bg": "#342321",
        "red_border": "#5c3531",
        "blue": "#8cb2d4",
        "blue_bg": "#1e2d3a",
        "blue_border": "#31495c",
        "selection": "#352d22",
        "nav_active_bg": "#22211d",
        "nav_active_border": "#3a3226",
        "banner_a": "#1c2824",
        "banner_b": "#252e28",
        "banner_c": "#2a2d27",
        "banner_ring": "#3d463c",
        "banner_border": "#323d37",
    },
    "light": {
        "bg": "#eef2f0",
        "sidebar": "#f6f8f7",
        "topbar": "#f9fbfa",
        "surface": "#ffffff",
        "surface2": "#f3f6f4",
        "surface3": "#e8eeeb",
        "input": "#f7f9f8",
        "console": "#f2f5f4",
        "line": "#d8e0dc",
        "line2": "#c2cdc8",
        "text": "#162026",
        "sub": "#47575e",
        "muted": "#62737b",
        "amber": "#9a5c1d",
        "amber_hover": "#824b14",
        "amber_text": "#ffffff",
        "amber_bg": "#f6eadc",
        "amber_border": "#d4aa78",
        "green": "#176b49",
        "green_bg": "#dff2ea",
        "green_border": "#9bd2ba",
        "red": "#b23a34",
        "red_bg": "#fae6e4",
        "red_border": "#e0a39e",
        "blue": "#2a5a82",
        "blue_bg": "#e5eff6",
        "blue_border": "#b5cde0",
        "selection": "#ebd8c2",
        "nav_active_bg": "#f3eadf",
        "nav_active_border": "#dfc5a6",
        "banner_a": "#e5efe9",
        "banner_b": "#edf1ea",
        "banner_c": "#f3ede4",
        "banner_ring": "#cfd8d1",
        "banner_border": "#c9d6ce",
    },
}


def stylesheet(theme: str) -> str:
    c = PALETTES.get(theme, PALETTES["dark"])
    return f"""
    * {{ font-family: 'Segoe UI', sans-serif; }}
    QMainWindow, QWidget#AppRoot {{ background: {c['bg']}; color: {c['text']}; }}
    QWidget {{ color: {c['text']}; font-size: 9.5pt; }}
    QLabel {{ background: transparent; }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollArea > QWidget > QWidget {{ background: transparent; }}

    QFrame#Sidebar {{
        background: {c['sidebar']};
        border-right: 1px solid {c['line']};
    }}
    QFrame#SidebarBrandHeader {{
        background: transparent;
        border-bottom: 1px solid {c['line']};
    }}
    QFrame#TitleBar {{
        background: {c['topbar']};
        border-bottom: 1px solid {c['line']};
    }}
    QFrame#WorkspaceCard {{
        background: {c['surface']};
        border: 1px solid {c['line']};
        border-radius: 10px;
    }}
    QFrame#SidebarFooter {{
        background: transparent;
        border-top: 1px solid {c['line']};
    }}

    QFrame#Panel {{
        background: {c['surface']};
        border: 1px solid {c['line']};
        border-radius: 12px;
    }}
    QFrame#SubPanel {{
        background: {c['surface2']};
        border: 1px solid {c['line']};
        border-radius: 9px;
    }}
    QFrame#ConsoleBox {{
        background: {c['console']};
        border: 1px solid {c['line']};
        border-radius: 9px;
    }}
    QFrame#ConsoleHeader {{
        background: {c['input']};
        border-bottom: 1px solid {c['line']};
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
    }}
    QFrame#PathInputBar {{
        background: {c['input']};
        border: 1px solid {c['line']};
        border-radius: 8px;
    }}
    QFrame#PathInputBar:hover {{
        border-color: {c['line2']};
    }}
    QFrame#Hairline {{
        background: {c['line']};
        max-height: 1px;
        min-height: 1px;
        border: none;
    }}

    QFrame#SegmentedRail {{
        background: {c['input']};
        border: 1px solid {c['line']};
        border-radius: 9px;
    }}
    QPushButton[role='segment'] {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 5px 12px;
        min-height: 16px;
        color: {c['muted']};
        font-size: 8.5pt;
        font-weight: 500;
    }}
    QPushButton[role='segment']:hover {{
        color: {c['text']};
        background: {c['surface2']};
    }}
    QPushButton[role='segment'][active='true'] {{
        background: {c['amber_bg']};
        border: 1px solid {c['amber_border']};
        color: {c['amber']};
        font-weight: 650;
    }}

    QFrame#ArchCard {{
        background: {c['surface2']};
        border: 1px solid {c['line']};
        border-radius: 10px;
    }}
    QFrame#ArchCard:hover {{
        border-color: {c['line2']};
        background: {c['surface3']};
    }}
    QFrame#ArchCard[selected='true'] {{
        background: {c['amber_bg']};
        border: 1.5px solid {c['amber_border']};
    }}

    QFrame#CalloutCard[tone='red'] {{
        background: {c['red_bg']};
        border: 1px solid {c['red_border']};
        border-radius: 10px;
    }}
    QFrame#CalloutCard[tone='amber'] {{
        background: {c['amber_bg']};
        border: 1px solid {c['amber_border']};
        border-radius: 10px;
    }}
    QFrame#ArtifactInnerCard {{
        background: {c['green_bg']};
        border: 1px solid {c['green_border']};
        border-radius: 9px;
    }}
    QFrame#InfoStrip {{
        background: {c['input']};
        border: 1px solid {c['line']};
        border-radius: 8px;
    }}
    QFrame#DashedDeviceBox {{
        background: {c['input']};
        border: 1px dashed {c['line2']};
        border-radius: 9px;
    }}
    QFrame#ToastCard {{
        background: {c['surface2']};
        border: 1px solid {c['line2']};
        border-radius: 10px;
    }}
    QFrame#ToastCard[tone='green'] {{ border-color: {c['green_border']}; }}
    QFrame#ToastCard[tone='amber'] {{ border-color: {c['amber_border']}; }}
    QFrame#ToastCard[tone='red'] {{ border-color: {c['red_border']}; }}

    QLabel[role='title'] {{ font-size: 19pt; font-weight: 700; color: {c['text']}; }}
    QLabel[role='eyebrow'] {{ color: {c['muted']}; font-size: 7.5pt; font-weight: 700; letter-spacing: 0.9px; }}
    QLabel[role='section'] {{ font-size: 11pt; font-weight: 650; color: {c['text']}; }}
    QLabel[role='subtitle'] {{ color: {c['sub']}; font-size: 9.5pt; }}
    QLabel[role='body-strong'] {{ font-weight: 650; color: {c['text']}; }}
    QLabel[role='muted'] {{ color: {c['muted']}; font-size: 8.5pt; }}
    QLabel[role='mono'] {{ font-family: 'Cascadia Code', 'Consolas', monospace; font-size: 8.5pt; color: {c['sub']}; }}
    QLabel[role='mono-strong'] {{ font-family: 'Cascadia Code', 'Consolas', monospace; font-size: 9pt; font-weight: 650; color: {c['text']}; }}
    QLabel[role='timer'] {{ font-family: 'Cascadia Code', 'Consolas', monospace; font-size: 16pt; font-weight: 700; color: {c['text']}; }}

    QLabel[tone='green'] {{
        color: {c['green']}; background: {c['green_bg']};
        border: 1px solid {c['green_border']}; border-radius: 9px;
        padding: 2px 8px; font-size: 7.5pt; font-weight: 700;
    }}
    QLabel[tone='red'] {{
        color: {c['red']}; background: {c['red_bg']};
        border: 1px solid {c['red_border']}; border-radius: 9px;
        padding: 2px 8px; font-size: 7.5pt; font-weight: 700;
    }}
    QLabel[tone='amber'] {{
        color: {c['amber']}; background: {c['amber_bg']};
        border: 1px solid {c['amber_border']}; border-radius: 9px;
        padding: 2px 8px; font-size: 7.5pt; font-weight: 700;
    }}
    QLabel[tone='blue'] {{
        color: {c['blue']}; background: {c['blue_bg']};
        border: 1px solid {c['blue_border']}; border-radius: 9px;
        padding: 2px 8px; font-size: 7.5pt; font-weight: 700;
    }}
    QLabel[tone='neutral'] {{
        color: {c['sub']}; background: {c['surface2']};
        border: 1px solid {c['line']}; border-radius: 9px;
        padding: 2px 8px; font-size: 7.5pt; font-weight: 700;
    }}

    QPushButton {{
        background: {c['surface2']};
        border: 1px solid {c['line2']};
        border-radius: 8px;
        padding: 7px 13px;
        min-height: 18px;
        color: {c['text']};
        font-size: 9pt;
        font-weight: 500;
    }}
    QPushButton:hover {{ background: {c['surface3']}; border-color: {c['muted']}; }}
    QPushButton:pressed {{ background: {c['line']}; }}
    QPushButton:focus {{ border: 1.5px solid {c['amber']}; }}
    QPushButton:disabled {{ color: {c['muted']}; background: {c['surface']}; border-color: {c['line']}; }}

    QPushButton[role='primary'] {{
        background: {c['amber']};
        color: {c['amber_text']};
        border: 1px solid {c['amber']};
        font-weight: 700;
        padding: 8px 16px;
    }}
    QPushButton[role='primary']:hover {{ background: {c['amber_hover']}; border-color: {c['amber_hover']}; }}
    QPushButton[role='primary']:disabled {{ background: {c['surface2']}; color: {c['muted']}; border-color: {c['line']}; }}

    QPushButton[role='danger'] {{
        color: {c['red']};
        border: 1px solid {c['red_border']};
        background: {c['red_bg']};
        font-weight: 600;
    }}
    QPushButton[role='danger']:hover {{ border-color: {c['red']}; }}

    QPushButton[role='link'] {{
        color: {c['amber']};
        background: transparent;
        border: 1px solid transparent;
        padding: 2px 6px;
        font-size: 8.5pt;
        font-weight: 600;
    }}
    QPushButton[role='link']:hover {{ background: {c['surface2']}; border-color: {c['line']}; }}

    QPushButton[role='ghost'] {{
        background: transparent;
        border: 1px solid transparent;
        padding: 4px 8px;
        color: {c['muted']};
        font-size: 8.5pt;
    }}
    QPushButton[role='ghost']:hover {{ color: {c['text']}; background: {c['surface2']}; }}

    QPushButton[role='win-ctrl'] {{
        background: transparent;
        border: none;
        border-radius: 6px;
        padding: 4px;
        min-height: 24px;
        min-width: 28px;
    }}
    QPushButton[role='win-ctrl']:hover {{ background: {c['surface2']}; }}
    QPushButton#WinCloseButton:hover {{ background: #b23a34; }}

    QPushButton#NavItem {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 8px;
        text-align: left;
        padding: 8px 10px;
        color: {c['sub']};
        font-size: 9pt;
    }}
    QPushButton#NavItem:hover {{ background: {c['surface2']}; color: {c['text']}; }}
    QPushButton#NavItem[active='true'] {{
        background: transparent;
        border: 1px solid transparent;
        color: {c['text']};
        font-weight: 650;
    }}
    QPushButton#NavItem[active='true']:hover {{
        background: transparent;
    }}
    QFrame#NavSlider {{
        background: {c['nav_active_bg']};
        border: 1px solid {c['nav_active_border']};
        border-radius: 8px;
    }}

    QLineEdit, QComboBox {{
        background: {c['input']};
        border: 1px solid {c['line2']};
        border-radius: 7px;
        padding: 7px 10px;
        color: {c['text']};
        selection-background-color: {c['selection']};
    }}
    QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus, QTableWidget:focus {{
        border: 1.5px solid {c['amber']};
    }}
    QCheckBox {{
        spacing: 9px;
        color: {c['text']};
        font-size: 9pt;
    }}
    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 5px;
        border: 1.5px solid {c['line2']};
        background: {c['input']};
    }}
    QCheckBox::indicator:hover {{
        border-color: {c['amber']};
    }}
    QCheckBox::indicator:checked {{
        background: {c['amber']};
        border-color: {c['amber']};
    }}
    QComboBox QAbstractItemView {{
        background: {c['surface']};
        selection-background-color: {c['selection']};
        border: 1px solid {c['line2']};
    }}
    QPlainTextEdit {{
        background: {c['console']};
        border: none;
        border-bottom-left-radius: 8px;
        border-bottom-right-radius: 8px;
        padding: 10px 12px;
        color: {c['sub']};
        selection-background-color: {c['selection']};
        font-family: 'Cascadia Code', 'Consolas', monospace;
        font-size: 8.5pt;
    }}
    QTableWidget {{
        background: {c['surface']};
        alternate-background-color: {c['surface2']};
        border: 1px solid {c['line']};
        border-radius: 8px;
        gridline-color: {c['line']};
        selection-background-color: {c['blue_bg']};
        selection-color: {c['text']};
        outline: 0;
    }}
    QHeaderView::section {{
        background: {c['surface2']};
        color: {c['muted']};
        border: 0;
        border-bottom: 1px solid {c['line']};
        padding: 8px 10px;
        font-size: 7.5pt;
        font-weight: 700;
    }}
    QTableWidget::item {{ padding: 6px 10px; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
    QScrollBar::handle:vertical {{ background: {c['line2']}; min-height: 28px; border-radius: 4px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 8px; margin: 2px; }}
    QScrollBar::handle:horizontal {{ background: {c['line2']}; min-width: 28px; border-radius: 4px; }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
    QToolTip {{ background: {c['surface2']}; color: {c['text']}; border: 1px solid {c['line2']}; padding: 5px 8px; border-radius: 6px; }}
    QDialog {{ background: {c['surface']}; border: 1px solid {c['line2']}; border-radius: 12px; }}

    QFrame#FileBrowserRoot {{
        background: {c['bg']};
        border: 1px solid {c['line2']};
        border-radius: 12px;
    }}
    QFrame#FileBrowserTitleBar {{
        background: {c['topbar']};
        border-bottom: 1px solid {c['line']};
        border-top-left-radius: 11px;
        border-top-right-radius: 11px;
    }}
    QFrame#FileBrowserSidebar {{
        background: {c['sidebar']};
        border-right: 1px solid {c['line']};
    }}
    QFrame#FileBrowserFooter {{
        background: {c['topbar']};
        border-top: 1px solid {c['line']};
        border-bottom-left-radius: 11px;
        border-bottom-right-radius: 11px;
    }}
    QPushButton[role='quick-place'] {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 7px;
        text-align: left;
        padding: 6px 10px;
        color: {c['sub']};
        font-size: 8.8pt;
    }}
    QPushButton[role='quick-place']:hover {{
        background: {c['surface2']};
        color: {c['text']};
    }}
    QPushButton[role='quick-place'][active='true'] {{
        background: {c['amber_bg']};
        border: 1px solid {c['amber_border']};
        color: {c['amber']};
        font-weight: 650;
    }}
    QPushButton[role='crumb'] {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 5px;
        padding: 3px 6px;
        min-height: 16px;
        color: {c['sub']};
        font-size: 8.5pt;
    }}
    QPushButton[role='crumb']:hover {{
        background: {c['surface2']};
        color: {c['text']};
    }}
    QPushButton[role='tool-icon'] {{
        background: {c['surface2']};
        border: 1px solid {c['line']};
        border-radius: 7px;
        padding: 4px 8px;
        min-height: 20px;
        color: {c['sub']};
        font-size: 8.5pt;
    }}
    QPushButton[role='tool-icon']:hover {{
        background: {c['surface3']};
        border-color: {c['line2']};
        color: {c['text']};
    }}
    QPushButton[role='tool-icon']:checked {{
        background: {c['amber_bg']};
        border-color: {c['amber_border']};
        color: {c['amber']};
    }}
    """
