"""Nonblocking forms and explicit review dialogs for desktop operations."""
from pathlib import Path

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QTextOption
from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from ..config import DEFAULT_MINIMUM_FREE_MIB, DEFAULT_OVERDUE_HOURS
from ..profiles import new_id, suggested_storage
from .widgets import Row, Search, Table, label, literal


def choose_file(parent, title, start, callback, *, directory=False):
    dialog = QFileDialog(parent, title, str(start))
    # Use Qt's own picker so its location selector and list use the app palette.
    dialog.setOption(QFileDialog.Option.DontUseNativeDialog)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    if directory:
        dialog.setFileMode(QFileDialog.FileMode.Directory)
        dialog.setOption(QFileDialog.Option.ShowDirsOnly)
    else:
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setNameFilter("Text reports (*.txt)")
        dialog.setDefaultSuffix("txt")
        dialog.setOption(QFileDialog.Option.DontConfirmOverwrite)
    dialog.fileSelected.connect(callback)
    dialog.open()


class Folder(QWidget):
    def __init__(self, value="", *, title="Choose a directory"):
        super().__init__()
        box = QHBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit(str(value))
        self.setFocusProxy(self.edit)
        box.addWidget(self.edit, 1)
        browse = QPushButton("Browse…")
        browse.setAccessibleName(title)
        browse.clicked.connect(lambda: choose_file(self, title, self.text or Path.home(),
                                                   self.edit.setText, directory=True))
        box.addWidget(browse)

    @property
    def text(self):
        return self.edit.text()


class Form(QDialog):
    """Keep form values available after validation errors; never block the worker."""

    def __init__(self, parent, title, description, action, submit, *, transient=True):
        super().__init__(parent)
        self.setWindowTitle(title)
        if transient:
            self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(470)
        self.body = QVBoxLayout(self)
        self.body.setSpacing(12)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        content = QWidget()
        area = QVBoxLayout(content)
        area.setContentsMargins(0, 0, 4, 0)
        if description:
            area.addWidget(label(description, wrap=True))
        self.fields = QFormLayout()
        self.fields.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        area.addLayout(self.fields)
        area.addStretch()
        self.scroll.setWidget(content)
        self.body.addWidget(self.scroll, 1)
        self.problem = label("", "error", wrap=True, selectable=True)
        self.problem.hide()
        self.body.addWidget(self.problem)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.button = self.buttons.addButton(action, QDialogButtonBox.ButtonRole.AcceptRole)
        self.button.setProperty("primary", True)
        self.button.setAutoDefault(False)
        self.buttons.accepted.connect(submit)
        self.buttons.rejected.connect(self.reject)
        self.body.addWidget(self.buttons)
        self.working = False

    def open(self):
        screen_height = self.parentWidget().screen().availableGeometry().height()
        natural = self.scroll.widget().sizeHint().height() + 72
        self.resize(560, max(195, min(natural, int(screen_height * 0.82))))
        super().open()

    def issue(self, text):
        self.problem.setText(text)
        self.problem.setVisible(bool(text))

    def set_working(self, value):
        self.working = value
        self.setEnabled(not value)

    def reject(self):
        if not self.working:
            super().reject()


class AddProfile(Form):
    def __init__(self, parent, review):
        super().__init__(parent, "Add Backup Profile",
                         "Choose an existing source folder. Your original working files stay there.",
                         "Review Profile", lambda: review(self))
        self.identity = new_id()
        self.name = QLineEdit()
        self.source = Folder(title="Choose the existing source folder")
        self.repository = Folder(title="Choose the backup repository")
        self.recovery = Folder(title="Choose the recovery destination")
        self.fields.addRow("Display name", self.name)
        self.fields.addRow("Source folder", self.source)
        self.fields.addRow("Backup repository", self.repository)
        self.fields.addRow("Recovery destination", self.recovery)
        explanation = label("Snapshots and approval live in the repository. The recovery destination holds "
                            "independent restored copies.", "muted", wrap=True)
        self.fields.addRow(explanation)
        advanced = QGroupBox("Advanced settings")
        form = QFormLayout(advanced)
        self.free = QLineEdit(str(DEFAULT_MINIMUM_FREE_MIB))
        self.overdue = QLineEdit(str(DEFAULT_OVERDUE_HOURS))
        form.addRow("Minimum free space (MiB)", self.free)
        form.addRow("Overdue after (hours)", self.overdue)
        self.fields.addRow(advanced)
        self.name.textChanged.connect(self.suggest)
        self.suggestions = ("", "")
        self.suggest("")

    def suggest(self, name):
        suggestions = tuple(str(path) for path in suggested_storage(name, self.identity))
        for field, previous, proposed in zip((self.repository, self.recovery), self.suggestions, suggestions):
            if field.text in ("", previous):
                field.edit.setText(proposed)
        self.suggestions = suggestions

    def values(self):
        values = {"source_dir": self.source.text, "repository_dir": self.repository.text,
                  "restore_dir": self.recovery.text}
        for widget, key, name in ((self.free, "minimum_free_mib", "Minimum free space"),
                                  (self.overdue, "overdue_hours", "Overdue interval")):
            try:
                values[key] = float(widget.text())
            except ValueError:
                widget.setFocus()
                raise ValueError(f"{name} must be a number.") from None
        return values


def value_field(title, value):
    """Wrap the displayed value and copy the original string verbatim."""
    original = str(value)
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    text = QPlainTextEdit()
    text.setAccessibleName(title)
    text.setReadOnly(True)
    text.setPlainText(original)
    text.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    lines = min(3, max(1, len(original) // 46 + 1, len(original.splitlines())))
    text.setFixedHeight(lines * 19 + 10)
    layout.addWidget(text, 1)
    copy = QPushButton("Copy")
    copy.setAccessibleName(f"Copy {title}")
    copy.setFixedWidth(72)

    def clicked():
        QApplication.clipboard().setText(original)
        copy.setText("Copied")

    copy.clicked.connect(clicked)
    layout.addWidget(copy, alignment=Qt.AlignmentFlag.AlignTop)
    return row


def review_dialog(parent, title, description, details, action, accept):
    """Review plain resolved values and act only after the named confirmation."""
    dialog = Form(parent, title, description, action, lambda: dialog.accept())
    for key, value in details:
        dialog.fields.addRow(key, value_field(key, value))
    dialog.accepted.connect(accept)
    dialog.open()
    return dialog


def choose_profiles(parent, profiles, selected, run):
    dialog = Form(parent, "Audit Profiles", "Select the profiles to check against their baselines.",
                  "Review Selection", lambda: complete())
    choices = QListWidget()
    search = Search("Find profiles to include")
    count = label("", "muted")
    dialog.fields.addRow(search)
    controls = QHBoxLayout()
    for title, state in (("Select all", Qt.CheckState.Checked), ("Clear", Qt.CheckState.Unchecked)):
        button = QPushButton(title)
        button.clicked.connect(lambda checked=False, target=state: set_checks(target))
        controls.addWidget(button)
    controls.addStretch()
    dialog.fields.addRow(controls)
    entries = {profile.entry.id: profile.entry for profile in profiles}
    for entry in entries.values():
        item = QListWidgetItem(entry.name + " — " + str(entry.source))
        item.setData(Qt.ItemDataRole.UserRole, entry.id)
        item.setData(Qt.ItemDataRole.UserRole + 1, literal(f"{entry.name}\x1f{entry.source}\x1f{entry.id}"))
        item.setCheckState(Qt.CheckState.Checked if entry.id == selected else Qt.CheckState.Unchecked)
        choices.addItem(item)
    dialog.fields.addRow(choices)
    dialog.fields.addRow(count)

    def items():
        return (choices.item(row) for row in range(choices.count()))

    def set_checks(state):
        # Select all / Clear deliberately includes every profile in this dialog.
        blocked = choices.blockSignals(True)
        try:
            for item in items():
                item.setCheckState(state)
        finally:
            choices.blockSignals(blocked)
        update_count()

    def update_count(*_):
        selected = [item for item in items() if item.checkState() == Qt.CheckState.Checked]
        hidden = sum(item.isHidden() for item in selected)
        count.setText(f"{len(selected)} selected" + (f" · {hidden} hidden by search" if hidden else ""))

    def filter_choices(text):
        for item in items():
            item.setHidden(literal(text.strip()) not in item.data(Qt.ItemDataRole.UserRole + 1))
        update_count()

    search.textChanged.connect(filter_choices)
    choices.itemChanged.connect(update_count)
    update_count()

    def complete():
        ids = [item.data(Qt.ItemDataRole.UserRole) for item in items()
               if item.checkState() == Qt.CheckState.Checked]
        if not ids:
            dialog.issue("Select at least one profile.")
            return
        def confirmed():
            dialog.accept()
            run(ids)

        review_dialog(dialog, "Review Audit Selection",
                      f"{len(ids)} profiles will be evaluated separately in the order shown.",
                      [(entries[identity].name, identity) for identity in ids], "Run Audit", confirmed)

    dialog.open()
    search.setFocus()


class ProfileSearch(QDialog):
    """Choose a registered profile with a deliberate click, Enter or double-click."""

    def __init__(self, parent, profiles, activate):
        super().__init__(parent)
        self.setWindowTitle("Choose Current Profile")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.resize(515, 374)
        box = QVBoxLayout(self)
        self.search = Search("Search profile names, paths or IDs")
        box.addWidget(self.search)
        self.table = Table(("Profile", "Source folder"), widths=(184,))
        box.addWidget(self.table, 1)
        self.count = label("", "muted")
        box.addWidget(self.count)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.apply = buttons.addButton("Switch Profile", QDialogButtonBox.ButtonRole.AcceptRole)
        self.apply.setProperty("primary", True)
        self.apply.setAutoDefault(False)
        box.addWidget(buttons)
        self.activate = activate
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.choose)
        self.table.open_requested.connect(self.choose)
        self.table.current_row_changed.connect(self.update_selection)
        self.table.content_changed.connect(self.update_selection)
        self.search.textChanged.connect(self.table.filter)
        self.search.installEventFilter(self)
        self.table.replace(Row(entry.id, (entry.name, str(entry.source)),
                               search=(entry.id, entry.repository, entry.restore or "")) for entry in profiles)
        self.update_selection()

    def update_selection(self):
        count = self.table.proxy.rowCount()
        self.count.setText(f"{count} matching profiles" if count else "No matching profiles. Clear or change your search.")
        self.apply.setEnabled(self.table.key is not None)

    def choose(self):
        selected = self.table.key
        if selected is not None:
            self.accept()
            self.activate(selected)

    def open(self):
        super().open()
        self.search.setFocus(Qt.FocusReason.PopupFocusReason)

    def eventFilter(self, watched, event):
        if (watched is self.search and event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Down
                and self.table.proxy.rowCount()):
            self.table.setCurrentIndex(self.table.proxy.index(0, 0))
            self.table.setFocus()
            return True
        return super().eventFilter(watched, event)
