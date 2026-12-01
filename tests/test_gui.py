"""Qt widget checks with bounded, signal-driven waits and controlled dialogs."""
import importlib.util
import os
import shutil
import sys
from dataclasses import replace
from hashlib import sha256
from threading import Event
from unittest import skipUnless
from unittest.mock import patch

from integrity_backup.desktop import DesktopSession
from integrity_backup.errors import AppError
from integrity_backup.profiles import new_id, settings
from tests.helpers import TemporarySource

QT = sys.platform.startswith("linux") and importlib.util.find_spec("PySide6") is not None
if QT:
    from PySide6.QtCore import QEventLoop, QPoint, QPointF, QThread, QTimer, Qt
    from PySide6.QtGui import QFontInfo, QPalette, QWheelEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QLabel, QListWidget, QPushButton, QScrollArea

    from integrity_backup.gui.dialogs import AddProfile, ProfileSearch, choose_file
    from integrity_backup.gui.theme import THEMES, resource
    from integrity_backup.gui.widgets import Combo, Search
    from integrity_backup.gui.window import Window


@skipUnless(QT, "Qt widgets need the Linux GUI extra")
class WidgetTests(TemporarySource):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    def setUp(self):
        super().setUp()
        self.session = DesktopSession()
        self.write("file.txt")
        prompt = patch("builtins.input", side_effect=AssertionError("Unexpected terminal prompt in Qt"))
        prompt.start()
        self.addCleanup(prompt.stop)

    def register(self, name, config=None):
        return self.session.add(*self.session.preview_add(new_id(), name, settings(config or self.config)))

    def other(self):
        directory = self.root / "another source"
        directory.mkdir()
        return self.register("Notes", replace(self.config, source_dir=directory,
                             repository_dir=self.root / "other-repo", restore_dir=self.root / "other-restored"))

    def open_window(self, identity=None):
        window = Window(self.session, identity)
        self.addCleanup(window.deleteLater)
        self.addCleanup(window.close)
        window.resize(1280, 720)
        window.show()
        self.wait(window, lambda: window.data is not None)
        return window

    def wait(self, window, predicate):
        if predicate():
            return
        loop = QEventLoop()
        timer = QTimer()
        timer.setSingleShot(True)
        timer.timeout.connect(loop.quit)

        def updated():
            if predicate():
                loop.quit()

        window.tasks.settled.connect(updated)
        try:
            timer.start(8000)
            loop.exec()
        finally:
            timer.stop()
            window.tasks.settled.disconnect(updated)
        self.assertTrue(predicate(), f"Qt task did not settle: {window.message.text()}")

    @staticmethod
    def dialog(window, title):
        return next((dialog for dialog in window.findChildren(QDialog)
                     if dialog.isVisible() and dialog.windowTitle() == title), None)

    def test_empty_dark_default_resources_and_theme_persistence(self):
        window = self.open_window()
        self.assertIn("Add an existing source", window.overview.notice.text())
        self.assertEqual(window.appearance.currentText(), "Dark")
        self.assertFalse(window.windowIcon().isNull())
        self.assertEqual(window.windowTitle(), "TraceBack")
        self.assertTrue(any(widget.text() == "TraceBack" for widget in window.findChildren(QLabel)))
        window.help()
        about = self.dialog(window, "Help / About — TraceBack")
        self.assertIsNotNone(about)
        self.assertTrue(any(widget.text() == "File Integrity, Backup & Recovery" for widget in about.findChildren(QLabel)))
        about.reject()
        self.assertTrue(resource("help.md").is_file())
        self.assertTrue(resource("NOTICE.txt").is_file())
        self.assertEqual(QFontInfo(self.app.font()).family(), "Inter Variable")
        self.assertEqual(QFontInfo(self.app.font()).pixelSize(), 14)
        self.assertTrue(resource("Inter-OFL.txt").is_file())
        window.appearance.setCurrentText("Light")
        self.assertIn(THEMES["Light"].accent, self.app.styleSheet())
        self.assertEqual(window.appearance.currentText(), "Light")
        for page in (window.overview, window.profiles, window.changes, window.recovery):
            self.assertEqual(page.content.objectName(), "workspace")
            self.assertFalse(page.findChildren(QScrollArea))
        self.assertEqual(window.tabs.count(), 4)
        self.assertEqual(sum(combo.accessibleName() == "Appearance theme" for combo in window.findChildren(Combo)), 1)
        window.close()
        again = self.open_window()
        self.assertEqual(again.appearance.currentText(), "Light")
        again.appearance.setCurrentText("Dark")
        self.assertEqual(again.appearance.currentText(), "Dark")

    def test_old_page_preference_falls_back_to_overview_without_writing_profile_state(self):
        entry = self.register("Research")
        cfg = self.session.registry.config_path(entry.id)
        catalog = self.session.registry.catalog
        before = cfg.read_bytes(), catalog.read_bytes()
        prefs = self.session.registry.root / "gui-preferences.ini"
        prefs.write_text("[appearance]\ntheme=Light\n\n[window]\npage=Settings\n", encoding="utf-8")
        window = self.open_window(entry.id)
        self.assertIs(window.tabs.currentWidget(), window.overview)
        self.assertEqual(window.appearance.currentText(), "Light")
        self.assertEqual((cfg.read_bytes(), catalog.read_bytes()), before)

    def test_add_form_validation_and_cancel_keeps_catalog_and_storage_empty(self):
        window = self.open_window()
        window.add_profile()
        form = window.findChild(AddProfile)
        identity = form.identity
        form.name.setText("Research draft")
        self.assertTrue(form.repository.text.endswith("Research-draft-" + identity))
        form.name.setText("Research archive")
        self.assertEqual(form.identity, identity)
        form.source.edit.setText(str(self.root / "missing"))
        form.button.click()
        self.wait(window, lambda: form.problem.isVisible())
        self.assertIn("missing or unavailable", form.problem.text())
        form.source.edit.setText(str(self.source))
        form.repository.edit.setText(str(self.config.repository_dir))
        form.recovery.edit.setText(str(self.config.restore_dir))
        form.button.click()
        self.wait(window, lambda: self.dialog(window, "Review Backup Profile") is not None)
        self.dialog(window, "Review Backup Profile").reject()
        form.reject()
        self.assertFalse(self.session.registry.catalog.exists())
        self.assertFalse(self.config.repository_dir.exists())
        self.assertFalse(self.config.restore_dir.exists())

    def test_stable_selection_survives_sort_and_rename(self):
        profile = self.register("Research")
        other = self.other()
        window = self.open_window(profile.id)
        self.assertEqual(window.identity, profile.id)
        window.overview.table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        window.overview.table.select(other.id)
        self.assertEqual(window.identity, other.id)
        window.select(profile.id)
        self.session.rename(profile, "Archived")
        window.refresh()
        self.wait(window, lambda: not window.tasks.busy)
        self.assertEqual(window.identity, profile.id)
        self.assertEqual(window.overview.title.text(), "Archived")

    def test_many_profiles_literal_search_picker_and_fixed_viewport(self):
        primary = self.register("Research Archive")
        target = None
        for number in range(31):
            root = self.root / f"private folder [{number:02d}]"
            source = root / "working files"
            source.mkdir(parents=True)
            name = f"Research archive {number:02d} · Ångström / Ünicode project with a long title"
            entry = self.register(name, replace(self.config, source_dir=source, repository_dir=root / "repo",
                                                restore_dir=root / "recovered"))
            if number == 17:
                target = entry
        window = self.open_window(primary.id)
        self.assertEqual(window.overview.metrics[0].text(), "32")
        with patch.object(self.session, "overview", side_effect=AssertionError("Search reloaded metadata")):
            window.overview.search.setText("private folder [17]")
            self.assertEqual(window.overview.table.proxy.rowCount(), 1)
            self.assertIsNone(window.overview.table.key)
            self.assertEqual(window.identity, primary.id)
            self.assertEqual(window.overview.metrics[0].text(), "32")
            backup = next(control for control, _ in window.actions if control.text() == "Back Up Now")
            self.assertFalse(backup.isEnabled())
            window.backup()
            self.assertFalse(window.tasks.busy)
            window.overview.search.setText("ÜNICODE PROJ")
            self.assertEqual(window.overview.table.proxy.rowCount(), 31)
            window.overview.search.clear()
            self.assertEqual(window.overview.table.proxy.rowCount(), 32)

            window.navigate(window.profiles)
            window.profiles.search.setText(str(target.restore))
            self.assertEqual(window.profiles.count.text(), "Showing 1 of 32 profiles")
            window.profiles.search.setText(target.id)
            self.assertEqual(window.profiles.table.proxy.rowCount(), 1)
            window.profiles.search.setText("No [literal] * matches")
            self.assertIn("No matching profiles", window.profiles.count.text())
            window.profiles.reset.click()
            self.assertEqual(window.profiles.table.proxy.rowCount(), 32)

            window.pick_profile()
            picker = window.findChild(ProfileSearch)
            picker.search.setText("archive 17 · ångström")
            self.assertEqual(picker.table.proxy.rowCount(), 1)
            self.assertEqual(window.identity, primary.id)
            self.assertFalse(picker.apply.isEnabled())
            QTest.keyClick(picker.search, Qt.Key.Key_Down)
            self.assertEqual(picker.table.key, target.id)
            self.assertEqual(window.identity, primary.id)
            QTest.keyClick(picker.table, Qt.Key.Key_Return)
            self.assertEqual(window.identity, target.id)

        for width, height in ((1280, 720), (1366, 768), (1024, 576), (1536, 864)):
            window.resize(width, height)
            for page in (window.overview, window.profiles, window.changes, window.recovery):
                window.navigate(page)
                self.app.processEvents()
                for button in page.findChildren(QPushButton):
                    if button.isVisible() and button.text():
                        top = button.mapTo(page, button.rect().topLeft())
                        bottom = button.mapTo(page, button.rect().bottomRight())
                        self.assertTrue(page.rect().contains(top) and page.rect().contains(bottom),
                                        f"{button.text()} falls outside {width}x{height}")

        self.wait(window, lambda: not window.tasks.busy)
        window.navigate(window.profiles)
        bar = window.profiles.table.verticalScrollBar()
        bar.setValue(0)
        header_position = window.profiles.toolbar.pos()
        viewport = window.profiles.table.viewport()
        local = QPoint(60, 35)
        event = QWheelEvent(QPointF(local), QPointF(viewport.mapToGlobal(local)), QPoint(), QPoint(0, -480),
                            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.ScrollUpdate, False)
        self.app.sendEvent(viewport, event)
        self.assertGreater(bar.value(), 0)
        self.assertEqual(window.profiles.toolbar.pos(), header_position)
        self.assertEqual(window.identity, target.id)

    def test_audit_selection_review_preserves_checked_hidden_profiles(self):
        one = self.register("Research")
        two = self.other()
        window = self.open_window(one.id)
        with patch.object(window, "audit") as run:
            window.choose_audit()
            dialog = self.dialog(window, "Audit Profiles")
            choices = dialog.findChild(QListWidget)
            for index in range(choices.count()):
                choices.item(index).setCheckState(Qt.CheckState.Checked)
            dialog.findChild(Search).setText("Research")
            self.assertTrue(any(label.text() == "2 selected · 1 hidden by search" for label in dialog.findChildren(QLabel)))
            dialog.button.click()
            run.assert_not_called()
            review = self.dialog(window, "Review Audit Selection")
            review.button.click()
            ids = run.call_args.args[0]
            self.assertEqual(set(ids), {one.id, two.id})
            self.assertEqual(len(ids), 2)

    @skipUnless(shutil.which("rsync"), "requires real rsync")
    def test_restore_widget_uses_the_selected_approved_observation(self):
        profile = self.register("Research")
        other = self.other()
        self.session.baseline(self.session.review_baseline(profile.id))
        approved = self.session.backup(profile.id)[1]
        self.write("file.txt", b"edited source\n")
        (self.source / "file.txt").chmod(0o600)
        latest = self.session.backup(profile.id)[1]
        self.assertNotEqual(approved, latest)
        window = self.open_window(other.id)
        window.audit((profile.id, other.id))
        self.wait(window, lambda: bool(window.observations) and not window.tasks.busy)
        self.assertEqual(window.identity, other.id)
        self.assertIn("Not evaluated", window.changes.summary.proxy.index(0, 2).data())
        changes = window.changes.table
        observations = window.observations
        with patch.object(self.session, "audit", side_effect=AssertionError("Filters ran an audit")):
            page = window.changes
            for category in ("content-modified", "permission-changed"):
                page.category.setCurrentIndex(page.category.findData(category))
                self.assertEqual(changes.proxy.rowCount(), 1)
            page.search.setText("[missing]")
            self.assertIn("No matching results", page.count.full_text)
            page.search.clear()
            page.scope.setCurrentIndex(page.scope.findData(other.id))
            self.assertIn("not evaluated", page.count.full_text)
            page.scope.setCurrentIndex(0)
            page.category.setCurrentIndex(0)
            self.assertIs(window.observations, observations)

        changes.setCurrentIndex(changes.proxy.index(0, 0))
        window.audit_file_details()
        information = self.dialog(window, "Audit File Details")
        digest = sha256(b"approved\n").hexdigest()
        self.copy_from(information, "Baseline file SHA-256", digest)
        self.copy_from(information, "Snapshot file SHA-256", digest)
        self.copy_from(information, "Snapshot ID", approved)
        information.reject()
        window.restore_approved()
        self.wait(window, lambda: self.dialog(window, "Choose Recovery Destination") is not None)
        form = self.dialog(window, "Choose Recovery Destination")
        form.button.click()
        self.wait(window, lambda: self.dialog(window, "Review Restore") is not None)
        self.dialog(window, "Review Restore").button.click()
        self.wait(window, lambda: self.dialog(window, "Verified File Recovered") is not None)
        output = self.config.restore_dir / "file.txt"
        self.assertEqual(output.read_bytes(), b"approved\n")
        self.assertEqual((self.source / "file.txt").read_bytes(), b"edited source\n")
        self.dialog(window, "Verified File Recovered").reject()

        window.restore_approved()
        self.wait(window, lambda: self.dialog(window, "Choose Recovery Destination") is not None)
        form = self.dialog(window, "Choose Recovery Destination")
        form.button.click()
        self.wait(window, lambda: form.problem.isVisible())
        self.assertIn("Output already exists", form.problem.text())
        self.assertEqual(output.read_bytes(), b"approved\n")
        form.reject()

        window.navigate(window.overview)
        self.assertGreaterEqual(window.overview.activity.proxy.rowCount(), 2)
        window.overview.activity.setCurrentIndex(window.overview.activity.proxy.index(0, 2))
        self.assertEqual(window.overview.activity.currentIndex().data(), "Backup verified")
        event = window.overview.activity.payload
        window.overview.activity.setCurrentIndex(window.overview.activity.proxy.index(0, 0))
        QTest.keyClick(window.overview.activity, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(self.app.clipboard().text(), event.time)
        QTest.keyClick(window.overview.activity, Qt.Key.Key_Return)
        activity = self.dialog(window, "Backup Activity Details")
        self.copy_from(activity, "Snapshot ID", event.snapshot_id)
        self.copy_from(activity, "Backup repository", str(self.config.repository_dir))
        self.copy_from(activity, "Timestamp (UTC)", event.time)
        activity.reject()

        window.select(profile.id)
        window.go_recovery()
        self.wait(window, lambda: window.recovery.snapshots.proxy.rowCount() == 2 and not window.tasks.busy)
        window.recovery.snapshots.select(approved)
        self.wait(window, lambda: window.recovery.files.proxy.rowCount() == 1 and not window.tasks.busy)
        window.recovery.files.select("file.txt")
        self.assertTrue(window.visible_recovery_file())
        window.snapshot_file_details()
        file_info = self.dialog(window, "Snapshot File Details")
        self.copy_from(file_info, "Snapshot file SHA-256", digest)
        file_info.reject()
        window.recovery.snapshot_search.setText(latest)
        self.assertEqual(window.recovery.snapshots.proxy.rowCount(), 1)
        self.assertIsNone(window.recovery.snapshots.key)
        self.assertFalse(window.visible_recovery_file())
        self.assertEqual(window.identity, profile.id)

    def copy_from(self, dialog, label, expected):
        button = next(widget for widget in dialog.findChildren(QPushButton)
                      if widget.accessibleName() == f"Copy {label}")
        button.click()
        self.assertEqual(self.app.clipboard().text(), expected)
        self.assertEqual(button.text(), "Copied")

    def test_recovery_sorts_by_instant_and_numeric_metadata(self):
        window = self.open_window()
        recovery = window.recovery
        window.navigate(recovery)
        # The later wall-clock string here represents the earlier instant.
        recovery.set_snapshots((
            ("older", "2026-12-01T10:30:00+02:00", 12),
            ("newer", "2026-12-01T09:00:00+00:00", 2),
        ))
        snapshots = recovery.snapshots
        self.assertEqual(snapshots.item_at(snapshots.proxy.index(0, 0)).key, "newer")
        snapshots.select("older")
        header = snapshots.horizontalHeader()
        point = QPoint(header.sectionViewportPosition(1) + header.sectionSize(1) // 2, header.height() // 2)
        QTest.mouseClick(header.viewport(), Qt.MouseButton.LeftButton, pos=point)
        self.assertEqual(header.sortIndicatorSection(), 1)
        counts = [snapshots.proxy.index(row, 1).data() for row in range(2)]
        self.assertEqual(counts, [2, 12] if header.sortIndicatorOrder() == Qt.SortOrder.AscendingOrder else [12, 2])
        self.assertEqual(snapshots.key, "older")

        recovery.set_files((("larger", "digest", 0o640, 100),
                            ("legacy", "digest", 0o640, None),
                            ("smaller", "digest", 0o640, 9)))
        files = recovery.files
        files.sortByColumn(1, Qt.SortOrder.AscendingOrder)
        keys = [files.item_at(files.proxy.index(row, 0)).key for row in range(3)]
        self.assertEqual(keys, ["legacy", "smaller", "larger"])
        files.setColumnWidth(0, 360)
        window.resize(1366, 768)
        files.filter("smaller")
        files.filter("")
        self.app.processEvents()
        self.assertEqual(files.columnWidth(0), 360)

    def test_failed_snapshot_refresh_clears_stale_recovery_actions(self):
        entry = self.register("Research")
        window = self.open_window(entry.id)
        snapshot = ("practice-snapshot", "2026-12-01T09:00:00+00:00", 1)
        with patch.object(self.session, "snapshots", return_value=(snapshot,)) as snapshots, \
                patch.object(self.session, "recorded_files", return_value=(("file.txt", "digest", 0o640, 4),)), \
                patch.object(window, "show_error") as show_error:
            window.navigate(window.recovery)
            self.wait(window, lambda: bool(window.recovery.snapshots.rows.rows))
            window.recovery.snapshots.select(snapshot[0])
            self.wait(window, lambda: bool(window.recovery.files.rows.rows))
            window.recovery.files.select("file.txt")
            self.assertTrue(window.visible_recovery_file())

            snapshots.side_effect = AppError("Fixture snapshot manifest unreadable")
            window.refresh()
            self.wait(window, lambda: show_error.called and not window.tasks.busy)
            self.assertIn("Snapshots unavailable", window.recovery.state.full_text)
            self.assertFalse(window.visible_snapshot())
            self.assertFalse(window.visible_recovery_file())
            self.assertEqual(window.identity, entry.id)

            snapshots.side_effect = None
            window.refresh()
            self.wait(window, lambda: bool(window.recovery.snapshots.rows.rows))
            self.assertEqual(window.recovery.snapshots.proxy.rowCount(), 1)
            self.assertIsNone(window.recovery.snapshots.key)

    def test_baseline_review_decline_and_replace_confirmation(self):
        profile = self.register("Research")
        window = self.open_window()
        window.baseline()
        self.wait(window, lambda: self.dialog(window, "Create Baseline") is not None)
        self.dialog(window, "Create Baseline").reject()
        self.assertFalse(self.config.repository_dir.exists())
        window.baseline()
        self.wait(window, lambda: self.dialog(window, "Create Baseline") is not None)
        self.dialog(window, "Create Baseline").button.click()
        self.wait(window, lambda: not window.tasks.busy)
        approved = (self.config.repository_dir / "baseline.json").read_bytes()
        self.assertEqual(self.session.snapshots(profile.id), ())
        self.write("file.txt", b"changed contents\n")
        window.baseline()
        self.wait(window, lambda: self.dialog(window, "Replace Baseline") is not None)
        self.dialog(window, "Replace Baseline").reject()
        self.assertEqual((self.config.repository_dir / "baseline.json").read_bytes(), approved)

    def test_worker_prevents_conflicts_keeps_original_context_and_blocks_close(self):
        profile = self.register("Research")
        other = self.other()
        window = self.open_window(profile.id)
        release = Event()
        ready = []
        expected = window.identity

        def work():
            if not release.wait(5):
                raise AssertionError("Test did not release background task")
            return expected

        self.assertTrue(window.submit("Running a test operation", work,
                                      lambda value: ready.append((value, QThread.currentThread()))))
        try:
            self.assertFalse(window.submit("Duplicate", lambda: None, lambda _: None))
            self.assertTrue(all(not button.isEnabled() for button, _ in window.actions))
            window.select(other.id)
            window.overview.search.setText("Research")
            window.overview.table.sortByColumn(0, Qt.SortOrder.DescendingOrder)
            window.appearance.setCurrentText("Light")
            self.assertEqual(window.identity, other.id)
            self.assertFalse(window.close())
            self.assertTrue(window.isVisible())
        finally:
            release.set()
        self.wait(window, lambda: bool(ready))
        self.assertEqual(ready, [(profile.id, self.app.thread())])
        self.assertEqual(window.identity, other.id)
        self.assertTrue(window.close())

    def test_theme_changes_live_popup_palette_without_losing_selection(self):
        entry = self.register("Research")
        window = self.open_window(entry.id)
        window.navigate(window.profiles)
        combo = window.profiles.health
        combo.showPopup()
        self.app.processEvents()
        self.assertTrue(combo.view().isVisible())
        dark = combo.view().palette().color(QPalette.ColorRole.Base)
        combo.hidePopup()
        window.appearance.setCurrentText("Light")
        combo.showPopup()
        self.app.processEvents()
        light = combo.view().palette().color(QPalette.ColorRole.Base)
        combo.hidePopup()
        self.assertLess(dark.lightness(), light.lightness())
        self.assertEqual(window.identity, entry.id)
        self.assertEqual(window.profiles.table.key, entry.id)
        self.assertIs(window.tabs.currentWidget(), window.profiles)
        called = []
        choose_file(window, "Test Folder Picker", self.root, called.append, directory=True)
        picker = self.dialog(window, "Test Folder Picker")
        self.assertTrue(picker.testOption(QFileDialog.Option.DontUseNativeDialog))
        picker.reject()
        self.assertEqual(called, [])
