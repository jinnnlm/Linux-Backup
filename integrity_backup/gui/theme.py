"""Semantic Qt palette, local outline navigation artwork, and UI preferences."""
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPalette, QPen, QPixmap

from .. import ICON_RESOURCE
from ..errors import AppError
from ..paths import no_symlinks, plain_file


@dataclass(frozen=True)
class Theme:
    workspace: str
    sidebar: str
    panel: str
    raised: str
    border: str
    text: str
    muted: str
    accent: str
    on_accent: str
    selected: str
    amber: str
    notice: str
    error: str
    success: str


THEMES = {
    "Dark": Theme("#0F1211", "#101513", "#171D1A", "#1D2520", "#2B342E", "#E8ECE9", "#A5B1A9",
                  "#16B665", "#101513", "#173727", "#E8AE42", "#2B2518", "#FFAAA7", "#68D99C"),
    "Light": Theme("#ECEEEF", "#2D3032", "#FFFFFF", "#F2F4F5", "#D3D8DC", "#252D32", "#58656E",
                   "#007DB8", "#FFFFFF", "#E7F2F9", "#784600", "#FFF4D9", "#A42129", "#157045"),
}


def resource(name):
    return files(__package__).joinpath("resources", name)


def app_icon():
    pixmap = QPixmap()
    pixmap.loadFromData(resource(ICON_RESOURCE).read_bytes(), "PNG")
    return QIcon(pixmap)


class Preferences:
    """Keep appearance and Window geometry separate from profile settings."""

    def __init__(self, root):
        self.path = root / "gui-preferences.ini"
        self.store = None
        if self.safe_path():
            self.store = QSettings(str(self.path), QSettings.Format.IniFormat)
            self.store.setFallbacksEnabled(False)

    def safe_path(self):
        try:
            no_symlinks(self.path)
            if self.path.exists():
                plain_file(self.path)
        except (AppError, OSError):
            return False
        return True

    @property
    def theme(self):
        if self.store is None:
            return "Dark"
        value = self.store.value("appearance/theme", "Dark", type=str)
        return value if value in THEMES and self.store.status() == QSettings.Status.NoError else "Dark"

    def set_theme(self, name):
        if self.store is not None and self.safe_path():
            self.store.setValue("appearance/theme", name)
            self.store.sync()

    def load_geometry(self, window):
        if self.store is None:
            return
        value = self.store.value("window/geometry")
        from PySide6.QtCore import QByteArray
        if isinstance(value, QByteArray):
            window.restoreGeometry(value)

    def save_geometry(self, window):
        if self.store is not None and self.safe_path():
            self.store.setValue("window/geometry", window.saveGeometry())
            self.store.sync()


def apply_theme(app, name):
    theme = THEMES[name]
    if not app.property("linuxBackupFont"):
        app.setStyle("Fusion")
        # Register the variable face once. Qt resolves its regular, medium and
        # semibold weights from the same packaged font.
        try:
            loaded = QFontDatabase.addApplicationFontFromData(resource("InterVariable.ttf").read_bytes())
        except OSError:
            loaded = -1
        families = QFontDatabase.applicationFontFamilies(loaded)
        available = set(QFontDatabase.families())
        family = families[0] if families else next(
            (candidate for candidate in ("Noto Sans", "DejaVu Sans") if candidate in available), "Sans Serif")
        font = QFont(family)
        font.setPixelSize(14)
        app.setFont(font)
        app.setProperty("linuxBackupFont", family)
    palette = QPalette()
    for role, color in {
        "Window": theme.workspace, "WindowText": theme.text, "Base": theme.panel,
        "AlternateBase": theme.raised, "Text": theme.text, "Button": theme.raised,
        "ButtonText": theme.text, "Highlight": theme.selected, "HighlightedText": theme.text,
        "ToolTipBase": theme.raised, "ToolTipText": theme.text, "Link": theme.accent,
        "PlaceholderText": theme.muted, "Mid": theme.border, "Dark": theme.border,
        "Light": theme.raised, "BrightText": theme.text,
    }.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(theme.muted))
    app.setPalette(palette)
    arrow = Path(str(resource(f"chevron-{name.lower()}.png"))).as_posix()
    app.setStyleSheet(f"""
        QMainWindow, QDialog, QWidget#workspace {{ background: {theme.workspace}; color: {theme.text}; }}
        QLabel {{ color: {theme.text}; }}
        QLabel[role="pageTitle"] {{ font-size: 24px; font-weight: 600; }}
        QLabel[role="section"] {{ font-size: 15px; font-weight: 600; }}
        QLabel[role="metric"] {{ font-size: 22px; font-weight: 600; }}
        QLabel[role="muted"] {{ color: {theme.muted}; }}
        QLabel[role="error"] {{ color: {theme.error}; }}
        QLabel[role="success"] {{ color: {theme.success}; }}
        QLabel[role="notice"] {{ background: {theme.notice}; color: {theme.amber}; padding: 5px 8px; border-radius: 6px; }}
        QFrame[panel="true"] {{ background: {theme.panel}; border: 1px solid {theme.border}; border-radius: 6px; }}
        QFrame#sidebar {{ background: {theme.sidebar}; border: none; }}
        #sidebar QLabel {{ color: #E8ECE9; }}
        #sidebar QLabel[role="muted"] {{ color: #BAC4BF; }}
        QPushButton {{ padding: 5px 10px; min-height: 22px; border: 1px solid {theme.border};
                       border-radius: 6px; background: {theme.raised}; color: {theme.text}; }}
        QPushButton:hover {{ border-color: {theme.accent}; }}
        QPushButton[primary="true"] {{ background: {theme.accent}; color: {theme.on_accent};
                                        border-color: {theme.accent}; font-weight: 600; }}
        QPushButton:disabled {{ background: {theme.panel}; color: {theme.muted}; border-color: {theme.border}; }}
        QPushButton:focus, QLineEdit:focus, QComboBox:focus, QTableView:focus {{ border: 1px solid {theme.accent}; }}
        #sidebar QPushButton {{ color: #E8ECE9; background: transparent; border-color: transparent;
                              text-align: left; padding: 8px 10px; }}
        #sidebar QPushButton:checked {{ background: {"#173727" if name == "Dark" else "#3A4A53"};
                                      border-left: 2px solid {theme.accent}; }}
        #sidebar QPushButton:focus {{ border-bottom: 1px solid #B0C1B8; }}
        #sidebar QPushButton:hover {{ background: #36403C; }}
        QPushButton#profilePicker {{ text-align: left; }}
        QLineEdit, QComboBox, QDoubleSpinBox {{ min-height: 22px; padding: 5px 8px; background: {theme.panel};
            color: {theme.text}; border: 1px solid {theme.border}; border-radius: 6px; }}
        QComboBox {{ padding-right: 29px; combobox-popup: 0; }}
        QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: top right; width: 28px; border: 0; }}
        QComboBox::down-arrow {{ image: url("{arrow}"); width: 13px; height: 9px; }}
        QComboBox:disabled, QLineEdit:disabled {{ color: {theme.muted}; background: {theme.raised}; }}
        QComboBox QAbstractItemView {{ background: {theme.panel}; color: {theme.text};
            border: 1px solid {theme.border}; selection-background-color: {theme.selected};
            selection-color: {theme.text}; outline: 0; }}
        QComboBox QAbstractItemView::item {{ min-height: 31px; padding: 2px 7px; }}
        QComboBox QAbstractItemView::item:hover {{ background: {theme.raised}; color: {theme.text}; }}
        QComboBox QAbstractItemView::item:selected {{ background: {theme.selected}; color: {theme.text}; }}
        QTableView, QListWidget, QTextBrowser, QPlainTextEdit {{ background: {theme.panel}; color: {theme.text};
                  alternate-background-color: {theme.raised}; border: 1px solid {theme.border};
                  gridline-color: {theme.border}; selection-background-color: {theme.selected};
                  selection-color: {theme.text}; }}
        QTableView::item:selected {{ border-bottom: 1px solid {theme.accent}; }}
        QHeaderView {{ color: {theme.muted}; font-weight: 500; }}
        QHeaderView::section {{ background: {theme.raised}; border: none;
                                border-bottom: 1px solid {theme.border}; }}
        QScrollArea, QStackedWidget {{ border: none; background: transparent; }}
        QMenu, QToolTip {{ background: {theme.raised}; color: {theme.text}; border: 1px solid {theme.border}; }}
        QMenu::item:selected {{ background: {theme.selected}; }}
        QMenu::item:disabled, QCheckBox:disabled {{ color: {theme.muted}; }}
        QMenu::item {{ padding: 7px 18px; }}
        QSplitter::handle {{ background: {theme.border}; }}
        QScrollBar:vertical {{ background: {theme.panel}; width: 9px; margin: 0; }}
        QScrollBar:horizontal {{ background: {theme.panel}; height: 9px; margin: 0; }}
        QScrollBar::handle {{ background: {theme.muted}; border-radius: 4px; min-height: 20px; min-width: 20px; }}
        QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
        QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
        QProgressBar {{ border: 1px solid {theme.border}; border-radius: 4px; background: {theme.panel}; }}
        QProgressBar::chunk {{ background: {theme.accent}; }}
    """)


STROKES = {
    "Overview": [[(3, 3), (8, 3), (8, 8), (3, 8), (3, 3)], [(12, 3), (17, 3), (17, 8), (12, 8), (12, 3)],
                 [(3, 12), (8, 12), (8, 17), (3, 17), (3, 12)], [(12, 12), (17, 12), (17, 17), (12, 17), (12, 12)]],
    "Backup Profiles": [[(2, 16), (2, 5), (8, 5), (10, 7), (18, 7), (18, 16), (2, 16)]],
    "File Changes": [[(5, 2), (12, 2), (16, 6), (16, 18), (5, 18), (5, 2)], [(8, 9), (13, 9)],
                     [(8, 12), (13, 12)], [(8, 15), (12, 15)]],
    "Backups & Recovery": [[(3, 7), (17, 7), (17, 17), (3, 17), (3, 7)], [(2, 3), (18, 3), (18, 7), (2, 7), (2, 3)],
                           [(8, 11), (12, 11)]],
    "Help / About": [[(10, 2), (16, 4), (18, 10), (16, 16), (10, 18), (4, 16), (2, 10), (4, 4), (10, 2)],
                     [(8, 7), (10, 5), (13, 7), (10, 10), (10, 11)], [(10, 14), (10, 15)]],
}


def navigation_icon(title):
    """Draw original uniform outline icons at high-DPI resolution."""
    pixmap = QPixmap(40, 40)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#CCD6D0"), 1.45, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    for stroke in STROKES[title]:
        for (x1, y1), (x2, y2) in zip(stroke, stroke[1:]):
            painter.drawLine(x1, y1, x2, y2)
    painter.end()
    return QIcon(pixmap)
