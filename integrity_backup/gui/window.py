"""Qt window and review/commit interaction flows."""
from pathlib import Path
import shlex
import shutil

from PySide6.QtCore import QTimer, QUrl, Qt, qVersion
from PySide6.QtGui import QDesktopServices, QFontInfo, QIcon, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QDialog, QDialogButtonBox, QFrame,
                               QHBoxLayout, QLineEdit, QMainWindow, QMenu, QMessageBox, QProgressBar, QPushButton,
                               QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)

from .. import DESKTOP_ID, DISPLAY_NAME, QT_APPLICATION_NAME, SUBTITLE, __version__
from ..desktop import EXPLICIT, DesktopSession
from ..errors import AppError, RepositoryBusy
from ..management import LABELS, suggested_folder
from ..manifests import parse_time
from .dialogs import AddProfile, Folder, Form, ProfileSearch, choose_file, choose_profiles, review_dialog, value_field
from .pages import CHANGE_LABELS, ChangesPage, OverviewPage, ProfilesPage, RecoveryPage
from .theme import Preferences, app_icon, apply_theme, navigation_icon, resource
from .widgets import Combo, ElidedText, Table, clock, label
from .workers import Tasks


class BrandIcon(QWidget):
    def __init__(self, icon, size):
        super().__init__()
        self.icon = icon
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        # Paint at the current screen's device pixel ratio when the window moves.
        painter = QPainter(self)
        self.icon.paint(painter, self.rect())
        painter.end()


class Window(QMainWindow):
    def __init__(self, session, identity=None):
        super().__init__()
        self.session = session
        self.preferences = Preferences(session.registry.root)
        self.setWindowTitle(DISPLAY_NAME)
        self.setWindowIcon(app_icon())
        self.setMinimumSize(820, 525)
        self.resize(1170, 735)
        self.preferences.load_geometry(self)
        self.actions = []
        self.states = {}
        self.data = None
        self.observations = ()
        self.checked = {}
        self.updating = False
        self._identity = None
        self.recovery_for = None
        self.recovery_dirty = False
        self.files_for = None

        self.tasks = Tasks(self)
        self.tasks.busy_changed.connect(self.update_controls)
        self.tasks.settled.connect(self.schedule_recovery)
        outer = QWidget()
        outer.setObjectName("workspace")
        root = QHBoxLayout(outer)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.setCentralWidget(outer)
        self.tabs = QStackedWidget()
        self.overview = OverviewPage(self)
        self.profiles = ProfilesPage(self)
        self.changes = ChangesPage(self)
        self.recovery = RecoveryPage(self)
        pages = {"Overview": self.overview, "Backup Profiles": self.profiles, "File Changes": self.changes,
                 "Backups & Recovery": self.recovery}
        root.addWidget(self.build_sidebar(pages))

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(20, 8, 20, 5)
        toolbar.addWidget(label("Current profile", "muted"))
        self.profile = QPushButton("Choose profile…")
        self.profile.setObjectName("profilePicker")
        self.profile.setIcon(QIcon(str(resource("search.png"))))
        self.profile.setAccessibleName("Choose Current Profile")
        self.profile.setToolTip("Choose a profile (Alt+P)")
        self.profile.setFixedWidth(245)
        self.profile.clicked.connect(self.pick_profile)
        toolbar.addWidget(self.profile)
        toolbar.addStretch(1)
        self.switch = self.action("Switch to Backup Profiles", self.switch_context, allowed=lambda: self.session.explicit)
        toolbar.addWidget(self.switch)
        toolbar.addWidget(label("Appearance", "muted"))
        self.appearance = Combo("Appearance theme")
        self.appearance.addItems(("Dark", "Light"))
        self.appearance.setFixedWidth(100)
        toolbar.addWidget(self.appearance)
        right.addLayout(toolbar)
        right.addWidget(self.tabs, 1)
        root.addLayout(right, 1)

        self.message = ElidedText("Loading profile metadata…", "muted")
        self.message.setMinimumWidth(250)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Operation in progress")
        self.progress.setFixedWidth(118)
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.hide()
        self.statusBar().addWidget(self.message, 1)
        self.statusBar().addPermanentWidget(self.progress)

        self.appearance.currentTextChanged.connect(self.switch_theme)
        self.switch_theme(self.preferences.theme, persist=False)
        for table in (self.overview.table, self.profiles.table):
            table.current_row_changed.connect(lambda view=table: self.profile_row_changed(view.key))
        for table in self.findChildren(Table):
            table.current_row_changed.connect(self.update_controls)
            table.copied.connect(lambda: self.statusBar().showMessage("Copied", 1600))
        self.overview.activity.open_requested.connect(self.activity_details)
        self.profiles.table.open_requested.connect(self.details)
        self.changes.table.open_requested.connect(self.audit_file_details)
        self.recovery.snapshots.open_requested.connect(self.snapshot_details)
        self.recovery.files.open_requested.connect(self.snapshot_file_details)
        self.recovery.snapshots.current_row_changed.connect(self.snapshot_changed)
        self.tabs.currentChanged.connect(self.schedule_recovery)
        self.find_shortcut = QShortcut(QKeySequence.StandardKey.Find, self)
        self.find_shortcut.activated.connect(lambda: self.tabs.currentWidget().focus_search())
        self.profile_shortcut = QShortcut(QKeySequence("Alt+P"), self)
        self.profile_shortcut.activated.connect(self.pick_profile)
        self.update_controls()
        QTimer.singleShot(0, lambda: self.refresh(preferred=identity, first=True))

    def build_sidebar(self, pages):
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(222)
        box = QVBoxLayout(sidebar)
        box.setContentsMargins(14, 20, 14, 14)
        box.setSpacing(6)
        brand = QHBoxLayout()
        brand.addWidget(BrandIcon(self.windowIcon(), 34))
        brand.addWidget(label(DISPLAY_NAME, "section"))
        brand.addStretch()
        box.addLayout(brand)
        box.addSpacing(16)
        self.navigation = QButtonGroup(self)
        self.nav_buttons = {}
        for title, page in pages.items():
            index = self.tabs.addWidget(page)
            button = QPushButton(title.replace("&", "&&"))
            button.setCheckable(True)
            button.setIcon(navigation_icon(title))
            self.navigation.addButton(button, index)
            self.nav_buttons[page] = button
            box.addWidget(button)
        self.nav_buttons[self.overview].setChecked(True)
        self.navigation.idClicked.connect(self.tabs.setCurrentIndex)
        box.addStretch()
        help_button = QPushButton("Help / About")
        help_button.setIcon(navigation_icon("Help / About"))
        help_button.clicked.connect(self.help)
        box.addWidget(help_button)
        return sidebar

    def action(self, text, callback, *, primary=False, allowed=None):
        button = QPushButton(text)
        button.setProperty("primary", primary)
        button.clicked.connect(callback)
        self.actions.append((button, allowed or (lambda: True)))
        return button

    def action_menu(self, text, commands, *, allowed):
        button = QPushButton(text)
        menu = QMenu(button)
        for title, callback, enabled in commands:
            action = menu.addAction(title, callback)
            self.actions.append((action, enabled))
        button.setMenu(menu)
        self.actions.append((button, allowed))
        return button

    @property
    def identity(self):
        return self._identity

    @property
    def selected(self):
        return self.states.get(self.identity)

    def has_profile(self):
        return self.selected is not None

    def configured(self):
        return self.selected is not None and self.selected.config is not None

    def manageable(self):
        return self.registered() and self.configured()

    def registered(self):
        return not self.session.explicit

    def can_audit_many(self):
        return self.registered() and bool(self.states)

    def update_controls(self, *_):
        busy = self.tasks.busy
        for button, allowed in self.actions:
            button.setEnabled(not busy and allowed())
        self.switch.setVisible(self.session.explicit)
        self.profile.setEnabled(not self.session.explicit and bool(self.states))
        self.progress.setVisible(busy)

    def submit(self, phase, action, done, *, failed=None):
        if self.tasks.busy:
            return False
        self.message.setText(phase)
        return self.tasks.submit(action, done, failed or self.show_error)

    def refresh(self, *, preferred=None, first=False):
        session = self.session
        self.submit("Reading profile and repository metadata…", lambda: session.overview(first=first),
                    lambda data: self.apply_overview(data, preferred), failed=self.refresh_error)

    def refresh_error(self, error):
        self.message.setText("Could not refresh profile metadata.")
        self.overview.show_notice(str(error))
        self.show_error(error)

    def apply_overview(self, data, preferred=None):
        identity = preferred or self.identity
        first_display = self.data is None
        prior_config = self.selected.config if self.selected else None
        self.data = data
        self.states = {item.entry.id: item for item in data.profiles}
        self._identity = identity if identity in self.states else None
        if identity is None and first_display and data.profiles:
            self._identity = data.profiles[0].entry.id
        self.updating = True
        self.overview.render(data, self.file_check, self.session.explicit)
        if identity is not None and identity not in self.states:
            self.overview.show_notice(f"Profile ID {identity} was not found. Choose an existing profile.")
        self.profiles.render(data, self.session.explicit)
        self.updating = False
        self.recovery_dirty = self.identity is not None
        if self.selected and self.selected.config != prior_config:
            self.files_for = None
            self.recovery.files.replace(())
        self.message.setText("Profile metadata refreshed.")
        self.render_audits()
        self.selection_changed()

    def select(self, identity):
        if not self.updating and identity in self.states and identity != self.identity:
            self._identity = identity
            self.selection_changed()

    def pick_profile(self):
        if self.session.explicit or not self.states:
            return
        dialog = ProfileSearch(self, [item.entry for item in self.states.values()], self.select)
        dialog.open()

    def profile_row_changed(self, identity):
        if not self.updating:
            self.select(identity)
            self.overview.show_context(self.selected)

    def selection_changed(self, *_):
        if self.updating:
            return
        self.updating = True
        for table in (self.overview.table, self.profiles.table):
            if table.key != self.identity:
                table.select(self.identity)
        name = (f"Explicit config — {self.session.filename}" if self.identity == EXPLICIT else
                self.selected.entry.name if self.selected else "Choose profile…")
        self.profile.setToolTip(name)
        fitted = self.profile.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, self.profile.width() - 42)
        self.profile.setText(fitted.replace("&", "&&"))
        self.overview.show_context(self.selected)
        self.updating = False
        if self.recovery_for != self.identity:
            self.reset_recovery(self.identity)
        self.update_controls()
        self.schedule_recovery()

    def navigate(self, page):
        self.nav_buttons[page].setChecked(True)
        self.tabs.setCurrentWidget(page)

    def switch_context(self):
        if self.tasks.busy:
            return
        self.session = DesktopSession(registry=self.session.registry)
        self.checked.clear()
        self.observations = ()
        self.states = {}
        self.data = None
        self._identity = None
        self.refresh(first=True)

    def switch_theme(self, name, *, persist=True):
        app = QApplication.instance()
        apply_theme(app, name)
        previous = self.appearance.blockSignals(True)
        self.appearance.setCurrentText(name)
        self.appearance.blockSignals(previous)
        if persist:
            self.preferences.set_theme(name)

    def show_error(self, error):
        if isinstance(error, RepositoryBusy):
            name, code = "Another operation is busy", "Retryable error · exit 3"
        elif isinstance(error, KeyboardInterrupt):
            name, code = "Operation interrupted", "Exit 130"
        elif isinstance(error, (AppError, OSError, ValueError)):
            name, code = "Operation could not finish", "Operational error · exit 1"
        else:
            name, code = "Unexpected application error", type(error).__name__
        self.message.setText(name)
        box = QMessageBox(QMessageBox.Icon.Warning, name, str(error), QMessageBox.StandardButton.Ok, self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setDetailedText(f"{code}\n{type(error).__name__}\n{error}")
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.open()

    def closeEvent(self, event):
        if self.tasks.busy:
            # Keep the event loop and worker alive through verified publication.
            event.ignore()
            self.message.setText("A task is still running. Leave this window open until it finishes.")
            return
        self.preferences.save_geometry(self)
        super().closeEvent(event)

    def submit_form(self, form, phase, action, done):
        form.issue("")
        form.set_working(True)

        def ready(value):
            form.set_working(False)
            done(value)

        def failed(error):
            form.set_working(False)
            form.issue(str(error))
            self.message.setText("Review the highlighted operation details.")

        if not self.submit(phase, action, ready, failed=failed):
            failed(AppError("Wait for the current operation to finish."))

    @staticmethod
    def fields(entry, *, identity=True):
        info = [("Profile", entry.name), ("Source", entry.source), ("Backup repository", entry.repository),
                ("Recovery destination", entry.restore or "Not configured")]
        if identity and entry.id != EXPLICIT:
            info.insert(1, ("Stable ID", entry.id))
        return info

    def details(self):
        if not self.profile_actions_allowed():
            return
        status = self.selected
        fields = self.fields(status.entry)
        if self.session.explicit:
            fields.append(("Configuration file", self.session.filename))
        if status.config is not None:
            fields.extend((("Minimum free space", f"{status.config.minimum_free_mib:g} MiB"),
                           ("Overdue after", f"{status.config.overdue_hours:g} hours")))
        if status.metadata:
            fields.append(("Repository free space", f"{status.metadata['free_mib']:,.1f} MiB"))
        if status.issues:
            fields.append(("Attention", "\n".join(status.issues)))
        review_dialog(self, "Profile Details", "", fields, "Done", lambda: None)

    def profile_actions_allowed(self):
        if self.tasks.busy or not self.has_profile():
            return False
        page = self.tabs.currentWidget()
        return page.current if page in (self.overview, self.profiles) else True

    def activity_details(self):
        event = self.overview.activity.payload
        if event is None or self.tasks.busy:
            return
        fields = [("Profile", event.entry.name)]
        if event.entry.id != EXPLICIT:
            fields.append(("Stable profile ID", event.entry.id))
        fields.extend((("Timestamp (UTC)", event.time),
                       ("Local time", parse_time(event.time).astimezone().isoformat(sep=" ")),
                       ("Activity", event.kind), ("Source", event.entry.source),
                       ("Backup repository", event.entry.repository)))
        if event.snapshot_id:
            fields.append(("Snapshot ID", event.snapshot_id))
        if event.error:
            fields.append(("Failure details", event.error))
        self.show_result("Backup Activity Details", fields)

    def audit_file_details(self):
        selection = self.changes.table.payload
        if selection is None or self.tasks.busy:
            return
        observation, change = selection
        fields = [("Profile", observation.entry.name), ("Relative path", change["path"]),
                  ("Observed at (UTC)", observation.finished),
                  ("Changes", ", ".join(CHANGE_LABELS[key] for key in change["categories"])),
                  ("Approved version", change["recovery"])]
        for key, title in (("snapshot_id", "Snapshot ID"), ("baseline_sha256", "Baseline file SHA-256"),
                           ("snapshot_sha256", "Snapshot file SHA-256")):
            if change.get(key):
                fields.append((title, change[key]))
        self.show_result("Audit File Details", fields)

    def add_profile(self):
        form = AddProfile(self, self.preview_profile)
        form.open()

    def preview_profile(self, form):
        try:
            values = form.values()
        except ValueError as error:
            form.issue(str(error))
            return
        name, identity = form.name.text(), form.identity

        def ready(payload):
            entry, config = payload
            fields = self.fields(entry)
            fields.append(("Backup thresholds", f"{config.minimum_free_mib:g} MiB · {config.overdue_hours:g} hours"))
            review_dialog(form, "Review Backup Profile", "Saving records these settings. Create a baseline "
                          "to approve fingerprints and permissions, then back up to store recoverable files.",
                          fields, "Save Profile", lambda: self.save_profile(form, entry, config))

        self.submit_form(form, "Validating profile paths…",
                         lambda: self.session.preview_add(identity, name, values), ready)

    def save_profile(self, form, entry, config):
        def done(saved):
            form.accept()
            self.navigate(self.overview)
            self.refresh(preferred=saved.id)

        self.submit_form(form, "Saving Backup Profile…", lambda: self.session.add(entry, config), done)

    def baseline(self):
        if not self.profile_actions_allowed():
            return
        identity = self.identity
        self.submit("Reading baseline metadata…", lambda: self.session.review_baseline(identity), self.confirm_baseline)

    def confirm_baseline(self, review):
        existing = bool(review.revision)
        title = "Replace Baseline" if existing else "Create Baseline"
        text = ("This makes the current contents and permissions the new approved reference. "
                if existing else "This approves the current contents and permissions. ")
        review_dialog(self, title, text + "A verified backup is required to recover files.",
                      [("Profile", review.entry.name), ("Source", review.entry.source)], title,
                      lambda: self.submit("Recording approved fingerprints…", lambda: self.session.baseline(review),
                                          lambda _: self.refresh()))

    def backup(self):
        if not self.profile_actions_allowed():
            return
        identity = self.identity
        self.submit(f"Scanning and verifying backup for {self.selected.entry.name}…",
                    lambda: self.session.backup(identity), self.backup_done, failed=self.backup_failed)

    def backup_done(self, result):
        entry, snapshot, time = result
        self.show_result("Verified Backup Published", [("Profile", entry.name), ("Snapshot ID", snapshot),
                                                       ("Time (local)", clock(time))])
        self.refresh()

    def backup_failed(self, error):
        self.show_error(error)
        if not self.tasks.busy:
            self.refresh()

    def show_result(self, title, fields):
        review_dialog(self, title, "", fields, "Done", lambda: None)

    def audit_current(self):
        if self.profile_actions_allowed():
            self.audit((self.identity,))

    def choose_audit(self):
        choose_profiles(self, self.states.values(), self.identity, self.audit)

    def audit(self, identities):
        started_on = self.tabs.currentWidget()
        choices = tuple(identities)

        def done(result):
            self.observations = result
            self.checked.update((item.entry.id, item) for item in result)
            if self.tabs.currentWidget() is started_on:
                self.navigate(self.changes)
            self.refresh()

        self.submit("Checking the selected sources against approval…", lambda: self.session.audit(choices), done)

    def historical(self, item):
        status = self.states.get(item.entry.id)
        if item.result is None:
            return False
        if status is None or not status.metadata or status.config != item.config:
            return True
        current = status.metadata
        observed = item.result
        return (current["baseline_time"] != observed["baseline_time"]
                or (current["latest"] or {}).get("id") != (observed["latest"] or {}).get("id"))

    def file_check(self, identity):
        item = self.checked.get(identity)
        if item is None:
            return "Not checked"
        if item.result is None:
            return "Incomplete" if item.incomplete else "Not evaluated"
        status = "Historical" if self.historical(item) else "Last checked"
        return f"{status} {clock(item.finished)}"

    def render_audits(self, *_):
        self.changes.render(self.observations, self.historical)

    def export_report(self):
        observations = self.observations
        choose_file(self, "Save Audit Report", Path.home(), lambda path: self.submit(
            "Writing a new audit report…", lambda: self.session.export(observations, path),
            lambda saved: self.show_result("Audit Report Saved", [("File", saved)])))

    def go_recovery(self):
        if self.profile_actions_allowed():
            self.navigate(self.recovery)

    def reset_recovery(self, identity):
        self.recovery_for = identity
        self.recovery_dirty = identity is not None
        self.files_for = None
        self.recovery.set_snapshots(())
        self.recovery.set_files(())
        self.recovery.snapshot_id.setText("Select a visible snapshot to browse its files.")
        if identity is None:
            self.recovery.state.setText("Select a profile to view verified backups.")

    def visible_snapshot(self):
        return (self.identity is not None and self.recovery_for == self.identity
                and self.recovery.snapshots.key is not None)

    def visible_recovery_file(self):
        return (self.visible_snapshot() and self.files_for == (self.identity, self.recovery.snapshots.key)
                and self.recovery.files.key is not None)

    def schedule_recovery(self, *_):
        if self.tasks.busy or self.tabs.currentWidget() is not self.recovery:
            return
        identity = self.identity
        if self.recovery_for != identity:
            self.reset_recovery(identity)
        if identity is not None and self.recovery_dirty:
            self.recovery_dirty = False
            self.recovery.state.setText("Reading completed snapshots…")

            def ready(snapshots):
                if self.session is session and self.identity == identity:
                    self.message.setText("Verified snapshot list loaded.")
                    self.recovery.set_snapshots(snapshots)
                else:
                    self.message.setText("Ready.")

            def failed(error):
                if self.session is session and self.identity == identity:
                    # The old snapshot selection is no longer authoritative.
                    # Clearing it also clears any visible file action target.
                    self.recovery.set_snapshots(())
                    self.recovery.state.setText(f"Snapshots unavailable — {error}")
                    self.show_error(error)
                else:
                    self.message.setText("Ready.")

            session = self.session
            self.submit("Reading completed snapshot metadata…", lambda: session.snapshots(identity), ready,
                        failed=failed)
        elif self.visible_snapshot():
            self.snapshot_changed()

    def snapshot_changed(self, *_):
        snapshot = self.recovery.snapshots.key
        identity = self.identity
        key = identity, snapshot
        if self.files_for != key:
            self.files_for = None
            self.recovery.set_files(())
        self.update_controls()
        if not self.visible_snapshot():
            self.recovery.snapshot_id.setText("Select a visible snapshot to browse its files.")
            return
        self.recovery.snapshot_id.setText(f"Snapshot ID  {snapshot}")
        if self.tasks.busy or self.recovery_dirty or self.tabs.currentWidget() is not self.recovery or self.files_for == key:
            return
        session = self.session
        self.files_for = key
        self.recovery.file_count.setText("Reading recorded files…")

        def ready(files):
            # A late worker must match both the profile and the visible
            # snapshot that requested it before publishing any file rows.
            if self.session is session and (self.identity, self.recovery.snapshots.key) == key:
                self.recovery.set_files(files)
                self.message.setText("Recorded file list loaded.")
                self.update_controls()
            else:
                self.message.setText("Ready.")

        def failed(error):
            if self.session is session and (self.identity, self.recovery.snapshots.key) == key:
                self.recovery.file_count.setText("Recorded files are unavailable.")
                self.show_error(error)
            else:
                self.message.setText("Ready.")

        self.submit("Reading recorded snapshot file paths…", lambda: session.recorded_files(identity, snapshot),
                    ready, failed=failed)

    def snapshot_details(self):
        if not self.visible_snapshot() or self.tasks.busy:
            return
        identity, time, count = self.recovery.snapshots.payload
        fields = self.fields(self.selected.entry)
        fields.extend((("Snapshot ID", identity), ("Timestamp (UTC)", time),
                       ("Local time", parse_time(time).astimezone().isoformat(sep=" ")), ("Recorded files", count)))
        self.show_result("Snapshot Details", fields)

    def snapshot_file_details(self):
        if not self.visible_recovery_file() or self.tasks.busy:
            return
        path, digest, mode, size = self.recovery.files.payload
        fields = [("Profile", self.selected.entry.name), ("Snapshot ID", self.recovery.snapshots.key),
                  ("Relative path", path), ("Snapshot file SHA-256", digest), ("Recorded mode", f"{mode:04o}")]
        if size is not None:
            fields.append(("Size (bytes)", size))
        self.show_result("Snapshot File Details", fields)

    def restore_selected(self):
        if self.visible_recovery_file():
            self.select_restore(self.identity, self.recovery.snapshots.key, self.recovery.files.key)

    def restore_approved(self):
        if self.changes.table.payload is not None:
            item, change = self.changes.table.payload
            if change["snapshot_id"]:
                self.select_restore(item.entry.id, change["snapshot_id"], change["path"], item)

    def select_restore(self, identity, snapshot, path, observation=None):
        self.submit("Reading recovery details…", lambda: self.session.restore_context(identity, snapshot, path, observation),
                    self.restore_folder)

    def restore_folder(self, context):
        entry, config, snapshot, file, _ = context
        dialog = Form(self, "Choose Recovery Destination", "The recovered file will be an independent copy.",
                      "Review Restore", lambda: preview())
        for key, value in (("Profile", entry.name), ("Source", entry.source), ("Relative file", file),
                           ("Timestamp (UTC)", snapshot["created_at"]), ("Snapshot ID", snapshot["id"])):
            dialog.fields.addRow(key, value_field(key, value))
        folder = Folder(config.restore_dir or "", title="Choose the destination for the recovered file")
        dialog.fields.addRow("Output folder", folder)

        def preview():
            destination = folder.text

            def ready(review):
                review_dialog(dialog, "Review Restore", "Confirm where to save the verified copy.",
                              [("Profile", review.entry.name), ("Source", review.entry.source),
                               ("Relative file", file), ("Timestamp (UTC)", snapshot["created_at"]),
                               ("Snapshot ID", snapshot["id"]), ("Snapshot file SHA-256", snapshot["files"][file]["sha256"]),
                               ("Actual output file", review.output)], "Restore",
                              lambda: self.submit_form(dialog, "Verifying and restoring the file…",
                                                       lambda: self.session.restore(review), restored))

            self.submit_form(dialog, "Checking the recovery path…",
                             lambda: self.session.review_restore(context, destination), ready)

        def restored(path):
            dialog.accept()
            self.message.setText("Verified file recovered.")
            review_dialog(self, "Verified File Recovered", "", [("Output file", path)], "Open Containing Folder",
                          lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent))))

        dialog.open()

    def manage(self):
        if not self.profile_actions_allowed() or not self.manageable():
            return
        entry = self.selected.entry
        dialog = Form(self, "Manage Profile", entry.name, "Done", lambda: dialog.accept())
        for key, value in self.fields(entry)[1:]:
            dialog.fields.addRow(key, value_field(key, value))
        for title, action in (
            ("Rename Display Name…", lambda: self.rename(entry)),
            ("Move Backup Repository…", lambda: self.move_folder(entry, "repository_dir")),
            ("Change Recovery Destination…", lambda: self.move_folder(entry, "restore_dir")),
        ):
            button = QPushButton(title)
            button.clicked.connect(lambda checked=False, requested=action: (dialog.accept(), requested()))
            dialog.fields.addRow(button)
        dialog.open()

    def rename(self, entry):
        dialog = Form(self, "Rename Display Name", "The stable ID and all saved paths stay the same.",
                      "Rename", lambda: submit())
        name = QLineEdit(entry.name)
        dialog.fields.addRow("New display name", name)

        def submit():
            value = name.text()
            self.submit_form(dialog, "Renaming Backup Profile…", lambda: self.session.rename(entry, value),
                             lambda _: (dialog.accept(), self.refresh()))

        dialog.open()

    def move_folder(self, entry, key):
        dialog = Form(self, LABELS[key], "Choose an existing parent and enter a new final folder name. "
                      "Existing storage must stay on the same filesystem.", "Preview Move", lambda: preview())
        suggestion = suggested_folder(entry, key)
        parent = Folder(suggestion.parent, title="Choose an existing parent directory")
        leaf = QLineEdit(suggestion.name)
        dialog.fields.addRow("Existing parent", parent)
        dialog.fields.addRow("New folder name", leaf)

        def preview():
            basename = leaf.text()
            if not parent.text or basename in ("", ".", "..") or Path(basename).name != basename:
                dialog.issue("Choose an existing parent and enter a single folder name.")
                return
            folder = Path(parent.text) / basename
            self.submit_form(dialog, "Validating one storage relocation…",
                             lambda: self.session.review_move(entry.id, key, folder), confirm)

        def confirm(payload):
            latest, move, plan = payload
            if plan is None:
                dialog.issue("This directory is already configured.")
                return
            fields = [("Profile", latest.name), ("Stable ID", latest.id), ("Source stays at", latest.source),
                      ("Current directory", move.old or "Not configured"), ("New directory", move.new),
                      ("Legacy alias", self.session.registry.legacy if plan.alias is not None else "None")]
            explanation = ("No recovery directory exists yet. Only saved settings will change. "
                           if plan.inode is None else "The directory will be renamed on the same filesystem. ")
            explanation += ("Close older sessions and update scheduled app executables before moving. "
                            "Keep the same application state and profile ID. Update separate config copies "
                            "or log paths that use the old location.")
            review_dialog(dialog, "Review Storage Change", explanation, fields, "Apply Change",
                          lambda: self.submit_form(dialog, "Relocating profile storage…",
                                                   lambda: self.session.move(move, plan),
                                                   lambda _: (dialog.accept(), self.refresh())))

        dialog.open()

    def help(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Help / About — {DISPLAY_NAME}")
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box = QVBoxLayout(dialog)
        brand = QHBoxLayout()
        brand.addWidget(BrandIcon(self.windowIcon(), 68))
        identity = QVBoxLayout()
        identity.addWidget(label(DISPLAY_NAME, "section"))
        identity.addWidget(label(SUBTITLE, "muted"))
        brand.addLayout(identity)
        brand.addStretch(1)
        box.addLayout(brand)
        browser = QTextBrowser()
        browser.setOpenExternalLinks(True)
        browser.setMarkdown(resource("help.md").read_text(encoding="utf-8"))
        box.addWidget(browser, 1)
        box.addWidget(label(f"Version {__version__} · Qt {qVersion()} · {QApplication.instance().platformName()} · "
                            f"{QFontInfo(QApplication.font()).family()}", "muted", wrap=True))
        box.addWidget(label("Application configuration directory", "muted"))
        box.addWidget(value_field("Application configuration directory", self.session.registry.root))
        actions = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        actions.rejected.connect(dialog.reject)
        documentation = actions.addButton("Open Documentation", QDialogButtonBox.ButtonRole.ActionRole)
        documentation.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl("https://github.com/jinnnlm/Linux-Backup#readme")))
        executable = shutil.which("traceback") or shutil.which("linux-backup")
        if executable and self.identity not in (None, EXPLICIT):
            command = shlex.join([executable, "--profile", self.identity, "backup"])
            copy = actions.addButton("Copy Backup Command", QDialogButtonBox.ButtonRole.ActionRole)
            copy.clicked.connect(lambda: QApplication.clipboard().setText(command))
        box.addWidget(actions)
        dialog.resize(650, 500)
        dialog.open()


def run(identity=None, filename=None):
    # Keep the internal Qt name and desktop identity stable across all aliases.
    app = QApplication([DESKTOP_ID])
    app.setApplicationName(QT_APPLICATION_NAME)
    app.setApplicationDisplayName(DISPLAY_NAME)
    app.setApplicationVersion(__version__)
    app.setDesktopFileName(DESKTOP_ID)
    window = Window(DesktopSession(filename), identity)
    app.setWindowIcon(window.windowIcon())
    window.show()
    return app.exec()
