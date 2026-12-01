"""Shared page layout, literal search, and stable-identity tables."""
from dataclasses import dataclass, field
from html import escape
import unicodedata

from PySide6.QtCore import QAbstractTableModel, QEvent, QModelIndex, QRect, QSize, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QIcon, QKeySequence, QPalette, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QFrame, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QListView, QMenu, QSizePolicy, QStyle, QStyledItemDelegate,
                               QStyleOptionHeader, QStyleOptionViewItem, QTableView, QVBoxLayout, QWidget)

from ..manifests import parse_time
from .theme import resource


def clock(value, pattern="%Y-%m-%d %H:%M:%S %Z"):
    return parse_time(value).astimezone().strftime(pattern) if value else "—"


def label(text="", role=None, *, wrap=False, selectable=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    if role:
        widget.setProperty("role", role)
    widget.setWordWrap(wrap)
    if selectable:
        widget.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                       | Qt.TextInteractionFlag.TextSelectableByKeyboard)
    return widget


class ElidedText(QLabel):
    """Keep long labels out of the page minimum size while retaining full text."""

    def __init__(self, text="", role=None):
        super().__init__()
        self.full_text = ""
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        if role:
            self.setProperty("role", role)
        self.setText(text)

    def setText(self, text):
        self.full_text = str(text)
        self.setToolTip(f"<qt>{escape(self.full_text)}</qt>" if self.full_text else "")
        self._fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.FontChange:
            self._fit()

    def _fit(self):
        text = " ".join(self.full_text.splitlines())
        width = self.contentsRect().width() - 2
        super().setText(self.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, max(1, width)))


def panel():
    frame = QFrame()
    frame.setProperty("panel", True)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(12, 9, 12, 9)
    layout.setSpacing(6)
    return frame, layout


class Page(QWidget):
    """Fixed chrome and expanding item views. Only the views scroll."""

    def __init__(self, title, subtitle=""):
        super().__init__()
        self.content = self
        self.setObjectName("workspace")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(20, 12, 20, 12)
        self.body.setSpacing(8)
        self.toolbar = QWidget()
        self.heading = QHBoxLayout(self.toolbar)
        self.heading.setContentsMargins(0, 0, 0, 0)
        self.heading.addWidget(label(title, "pageTitle"))
        self.heading.addStretch()
        self.body.addWidget(self.toolbar)
        if subtitle:
            self.body.addWidget(ElidedText(subtitle, "muted"))
        self.search = None

    def focus_search(self):
        if self.search is not None:
            self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
            self.search.selectAll()


class Search(QLineEdit):
    def __init__(self, placeholder):
        super().__init__()
        self.setPlaceholderText(placeholder)
        self.setAccessibleName(placeholder)
        self.setClearButtonEnabled(True)
        pixmap = QPixmap()
        pixmap.loadFromData(resource("search.png").read_bytes())
        self.addAction(QIcon(pixmap), QLineEdit.ActionPosition.LeadingPosition)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.text():
            self.clear()
            event.accept()
            return
        super().keyPressEvent(event)


class Combo(QComboBox):
    def __init__(self, name):
        super().__init__()
        self.setAccessibleName(name)
        self.setView(QListView(self))
        self.view().setUniformItemSizes(True)
        self.setMaxVisibleItems(8)

    def wheelEvent(self, event):
        # Wheel input belongs to the open popup, not a selector under the pointer.
        event.ignore()


def literal(value):
    return unicodedata.normalize("NFKC", str(value)).casefold()


@dataclass(frozen=True)
class Row:
    key: object
    values: tuple
    payload: object = None
    search: tuple = ()
    group: str | None = None
    tags: tuple = ()
    original: tuple = ()
    sort: tuple = ()
    needle: str = field(init=False, compare=False)

    def __post_init__(self):
        object.__setattr__(self, "needle", "\x1f".join(literal(value) for value in (*self.values, *self.search)))


class Rows(QAbstractTableModel):
    ORDER = Qt.ItemDataRole.UserRole + 1

    def __init__(self, headers, numeric_columns, parent):
        super().__init__(parent)
        self.headers = headers
        self.numeric_columns = frozenset(numeric_columns)
        self.rows = ()
        self.positions = {}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.headers)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self.headers):
            if role == Qt.ItemDataRole.DisplayRole:
                return self.headers[section]
            if role == Qt.ItemDataRole.TextAlignmentRole:
                return self.alignment(section)
        return None

    def alignment(self, column):
        horizontal = Qt.AlignmentFlag.AlignRight if column in self.numeric_columns else Qt.AlignmentFlag.AlignLeft
        return int(horizontal | Qt.AlignmentFlag.AlignVCenter)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        item = self.rows[index.row()]
        column = index.column()
        value = item.values[column]
        if role == Qt.ItemDataRole.DisplayRole:
            return value
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return self.alignment(column)
        if role == Qt.ItemDataRole.ToolTipRole:
            # Rich-text escaping keeps names and paths literal in Qt tooltips.
            return f"<qt>{escape(str(item.original[column] if item.original else value))}</qt>"
        if role == self.ORDER:
            return item.sort[column] if item.sort else value
        return None

    def replace(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.positions = {row.key: index for index, row in enumerate(rows)}
        self.endResetModel()


class Filter(QSortFilterProxyModel):
    def __init__(self, parent):
        super().__init__(parent)
        self.criteria = ("", None, None)
        self.setSortCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.setSortRole(Rows.ORDER)

    def filterAcceptsRow(self, source_row, source_parent):
        query, group, tag = self.criteria
        row = self.sourceModel().rows[source_row]
        return query in row.needle and (group is None or group == row.group) and (tag is None or tag in row.tags)

    def configure(self, query, group, tag):
        self.beginFilterChange()
        self.criteria = (literal(query.strip()), group, tag)
        self.endFilterChange(QSortFilterProxyModel.Direction.Rows)


TEXT_INSET = 11
SORT_RESERVE = 15


def paint_text(painter, bounds, text, alignment):
    if bounds.width() > 0:
        line = " ".join(text.splitlines())
        fitted = painter.fontMetrics().elidedText(line, Qt.TextElideMode.ElideRight, bounds.width())
        painter.drawText(bounds, int(alignment) | int(Qt.TextFlag.TextSingleLine), fitted)


class TableHeader(QHeaderView):
    """Keep header text on the same edge as the cells beneath it."""

    def paintSection(self, painter, rect, column):
        option = QStyleOptionHeader()
        self.initStyleOptionForIndex(option, column)
        option.rect = rect
        text, indicator = option.text, option.sortIndicator
        alignment = self.model().headerData(column, Qt.Orientation.Horizontal, Qt.ItemDataRole.TextAlignmentRole)
        alignment = Qt.AlignmentFlag(alignment) if alignment is not None else self.defaultAlignment()
        right = bool(alignment & Qt.AlignmentFlag.AlignRight)

        painter.save()
        option.text = ""
        option.sortIndicator = QStyleOptionHeader.SortIndicator.None_
        self.style().drawControl(QStyle.ControlElement.CE_Header, option, painter, self)

        content = rect.adjusted(TEXT_INSET, 0, -TEXT_INSET, 0)
        if self.isSortIndicatorShown():
            # Reserve the far edge on every sortable section so a sort change
            # leaves the label's anchor unchanged, including numeric columns.
            x = content.left() if right else content.right() - 9
            if indicator != QStyleOptionHeader.SortIndicator.None_:
                option.rect = QRect(x, content.center().y() - 4, 10, 9)
                option.sortIndicator = indicator
                self.style().drawPrimitive(QStyle.PrimitiveElement.PE_IndicatorHeaderArrow, option, painter, self)
            content.adjust(SORT_RESERVE if right else 0, 0, 0 if right else -SORT_RESERVE, 0)
        painter.setFont(self.font())
        painter.setPen(option.palette.color(self.foregroundRole()))
        paint_text(painter, content, text, alignment)
        painter.restore()


class TableCell(QStyledItemDelegate):
    """Use Qt for row chrome and the shared inset for the displayed text."""

    def paint(self, painter, option, index):
        cell = QStyleOptionViewItem(option)
        self.initStyleOption(cell, index)
        text, cell.text = cell.text, ""
        style = cell.widget.style() if cell.widget else QApplication.style()
        painter.save()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, cell, painter, cell.widget)
        role = QPalette.ColorRole.HighlightedText if cell.state & QStyle.StateFlag.State_Selected else QPalette.ColorRole.Text
        painter.setFont(cell.font)
        painter.setPen(cell.palette.color(role))
        paint_text(painter, cell.rect.adjusted(TEXT_INSET, 0, -TEXT_INSET, 0), text, cell.displayAlignment)
        painter.restore()


class Table(QTableView):
    """Resolve selection through the proxy; a filtered-out key cannot act."""

    current_row_changed = Signal()
    content_changed = Signal()
    copied = Signal()
    open_requested = Signal()

    def __init__(self, headers, *, widths=(), numeric_columns=(), flex_column=None, height=68, sort=True):
        super().__init__()
        self._updating = False
        self._sizing = False
        self._manual_width = False
        self._flex_column = len(headers) - 1 if flex_column is None else flex_column
        self._flex_minimum = 0
        self.rows = Rows(headers, numeric_columns, self)
        self.proxy = Filter(self)
        self.proxy.setSourceModel(self.rows)
        header = TableHeader(Qt.Orientation.Horizontal, self)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        header.setSectionsClickable(sort)
        header.setFixedHeight(33)
        self.setHorizontalHeader(header)
        self.setItemDelegate(TableCell(self))
        self.setModel(self.proxy)
        self.setSortingEnabled(sort)
        if sort:
            self.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setWordWrap(False)
        self.setShowGrid(False)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(30)
        header.setMinimumSectionSize(56)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for column, width in enumerate(widths):
            self.setColumnWidth(column, width)
        self._flex_minimum = self.columnWidth(self._flex_column)
        header.sectionResized.connect(self.column_resized)
        self.setMinimumHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAccessibleName(", ".join(headers))
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self.copy_menu)
        self.selectionModel().currentChanged.connect(self._changed)
        self.doubleClicked.connect(lambda _: self.open_requested.emit())

    def sizeHint(self):
        return QSize(360, 110)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit_flexible_column()

    def column_resized(self, column, old, new):
        if not self._sizing:
            if column == self._flex_column:
                self._manual_width = True
            else:
                self.fit_flexible_column()

    def fit_flexible_column(self):
        if self._manual_width or self._sizing or not self._flex_minimum:
            return
        # Only a viewport resize or a section adjustment runs this, so filters
        # and refreshes preserve the chosen widths and avoid measuring rows.
        fixed = sum(self.columnWidth(column) for column in range(self.rows.columnCount())
                    if column != self._flex_column)
        width = max(self._flex_minimum, self.viewport().width() - fixed)
        if width != self.columnWidth(self._flex_column):
            self._sizing = True
            try:
                self.setColumnWidth(self._flex_column, width)
            finally:
                self._sizing = False

    def _changed(self, *_):
        if not self._updating:
            self.current_row_changed.emit()

    def item_at(self, index):
        # Qt's display row changes under sorting and filtering. The source row
        # contains the stable key, structured data, and original copy value.
        source = self.proxy.mapToSource(index)
        return self.rows.rows[source.row()] if source.isValid() else None

    @property
    def item(self):
        return self.item_at(self.currentIndex())

    @property
    def payload(self):
        item = self.item
        return (item.payload if item.payload is not None else item.key) if item is not None else None

    @property
    def key(self):
        item = self.item
        return item.key if item is not None else None

    def index_for(self, key):
        row = self.rows.positions.get(key)
        return self.proxy.mapFromSource(self.rows.index(row, 0)) if row is not None else QModelIndex()

    def select(self, key, *, column=0):
        index = self.index_for(key)
        if not index.isValid():
            self.clearSelection()
        self.setCurrentIndex(index.siblingAtColumn(column) if column > 0 else index)

    def replace(self, rows):
        rows = tuple(rows)
        if rows == self.rows.rows:
            return
        self._update(lambda: self.rows.replace(rows))

    def filter(self, query="", group=None, tag=None):
        if (literal(query.strip()), group, tag) != self.proxy.criteria:
            self._update(lambda: self.proxy.configure(query, group, tag))

    def _update(self, change):
        selected = self.key
        column = self.currentIndex().column()
        self._updating = True
        try:
            change()
            # A hidden selection clears instead of falling through to the first
            # visible row. Keep the key only if it maps to a visible proxy index.
            self.select(selected, column=column)
        finally:
            self._updating = False
        self.content_changed.emit()
        if self.key != selected:
            self.current_row_changed.emit()

    def copy_value(self, index):
        item = self.item_at(index)
        if item is not None:
            original = item.original or item.values
            self.copy_text(original[index.column()])

    def copy_text(self, value):
        QApplication.clipboard().setText(str(value))
        self.copied.emit()

    def copy_menu(self, position):
        index = self.indexAt(position)
        item = self.item_at(index)
        if item is None:
            return
        menu = QMenu(self)
        # Capture the value, since a metadata refresh can move the index while
        # the menu is open.
        value = (item.original or item.values)[index.column()]
        menu.addAction("Copy cell", lambda: self.copy_text(value))
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self.viewport().mapToGlobal(position))

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Copy):
            self.copy_value(self.currentIndex())
            event.accept()
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.item is not None:
            self.open_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)
