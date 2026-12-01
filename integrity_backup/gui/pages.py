"""Fixed-layout desktop pages with in-memory filters and visible action context."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QSplitter, QVBoxLayout, QWidget

from .. import DISPLAY_NAME
from ..manifests import parse_time
from .widgets import Combo, ElidedText, Page, Row, Search, Table, clock, label, panel

CATEGORIES = (
    ("All changes", None), ("Added", "added"), ("Deleted", "deleted"),
    ("Content modified", "content-modified"), ("Permissions changed", "permission-changed"),
)
CHANGE_LABELS = {key: name for name, key in CATEGORIES}


def profile_search(entry):
    return (entry.id, entry.source, entry.repository, entry.restore or "")


def profile_count(table):
    total, shown = len(table.rows.rows), table.proxy.rowCount()
    if total and not shown:
        return f"No matching profiles · 0 of {total}"
    return f"Showing {shown} of {total} profiles"


def time_order(value):
    # Compare instants across UTC offsets and local daylight-saving changes.
    return parse_time(value).timestamp() if value else float("-inf")


class OverviewPage(Page):
    def __init__(self, ui):
        super().__init__("Overview", "Review backup health and the most recent file checks.")
        self.ui = ui
        self.heading.addWidget(ui.action("Refresh", ui.refresh))
        self.heading.addWidget(ui.action("Add Profile", ui.add_profile, primary=True, allowed=ui.registered))
        cards = QHBoxLayout()
        cards.setSpacing(10)
        self.metrics = []
        for name, explanation in (
            ("Backup Profiles", "All profiles in the current application context."),
            ("Recent backups", "Verified snapshots within each profile’s backup interval."),
            ("Needs attention", "Profiles with one or more setup, access, or backup issues."),
        ):
            card, box = panel()
            card.setToolTip(explanation)
            row = QHBoxLayout()
            row.addWidget(label(name, "muted"))
            row.addStretch()
            count = label("—", "metric")
            self.metrics.append(count)
            row.addWidget(count)
            box.addLayout(row)
            cards.addWidget(card, 1)
        self.body.addLayout(cards)
        self.notice = ElidedText("", "notice")
        self.notice.hide()
        self.body.addWidget(self.notice)

        toolbar = QHBoxLayout()
        self.search = Search("Search profiles")
        toolbar.addWidget(self.search, 1)
        self.count = label("", "muted")
        toolbar.addWidget(self.count)
        self.updated = ElidedText("", "muted")
        self.updated.setMinimumWidth(100)
        self.updated.setMaximumWidth(185)
        toolbar.addWidget(self.updated, 1)
        self.body.addLayout(toolbar)
        self.table = Table(("Profile", "Source folder", "Latest backup (local)", "Backup health", "File check"),
                           widths=(138, 147, 208, 148, 112), flex_column=1)
        self.body.addWidget(self.table, 1)
        self.table.content_changed.connect(lambda: self.count.setText(profile_count(self.table)))
        self.search.textChanged.connect(self.table.filter)

        detail, selected = panel()
        self.title = ElidedText("Select a profile", "section")
        self.source = ElidedText("", "muted")
        self.baseline = ElidedText("")
        self.health = ElidedText("", "muted")
        for text in (self.title, self.source, self.baseline, self.health):
            selected.addWidget(text)
        actions = QHBoxLayout()
        actions.addWidget(ui.action("Back Up Now", ui.backup, primary=True, allowed=lambda: self.current and ui.configured()))
        actions.addWidget(ui.action("Run Audit", ui.audit_current, allowed=lambda: self.current and ui.configured()))
        actions.addWidget(ui.action_menu("More actions", (
            ("View Profile Details", ui.details, lambda: self.current),
            ("Restore File", ui.go_recovery, lambda: self.current),
            ("Create / Replace Baseline", ui.baseline, lambda: self.current and ui.configured()),
            ("Manage Profile", ui.manage, lambda: self.current and ui.manageable()),
        ), allowed=lambda: self.current))
        actions.addStretch()
        selected.addLayout(actions)
        selected.addStretch()
        recent, recent_layout = panel()
        activity_bar = QHBoxLayout()
        activity_bar.addWidget(label("Recent backup activity", "section"))
        activity_bar.addStretch()
        activity_bar.addWidget(ui.action("View details", ui.activity_details, allowed=lambda: self.activity.payload is not None))
        recent_layout.addLayout(activity_bar)
        self.activity = Table(("When (local)", "Profile", "Activity"), widths=(116, 101, 126),
                              height=62, sort=False)
        self.activity.setMaximumHeight(105)
        recent_layout.addWidget(self.activity)
        self.no_activity = label("Backup activity appears after the first attempt.", "muted")
        recent_layout.addWidget(self.no_activity)
        recent_layout.addStretch()
        bottom = QHBoxLayout()
        bottom.setSpacing(10)
        bottom.addWidget(detail, 1)
        bottom.addWidget(recent, 1)
        self.body.addLayout(bottom)

    @property
    def current(self):
        return self.ui.identity is not None and self.table.key == self.ui.identity

    def show_context(self, status):
        if status is None or not self.current:
            outside = status and not self.table.index_for(status.entry.id).isValid()
            self.title.setText("Current profile is outside this filter" if outside else "Select a visible profile")
            for item in (self.source, self.baseline, self.health):
                item.setText("")
            return
        self.title.setText(status.entry.name)
        self.source.setText(str(status.entry.source))
        data = status.metadata
        approved = data["baseline_time"] if data else None
        self.baseline.setText(f"Baseline approved {clock(approved)}" if approved
                              else "Baseline missing" if data and not data["baseline_error"] else "Baseline unavailable")
        self.health.setText(status.issues[0] if status.issues else "Recent verified backup")

    def render(self, data, check, explicit):
        for value, count in zip(self.metrics, (len(data.profiles), sum(item.recent for item in data.profiles),
                                              sum(bool(item.issues) for item in data.profiles))):
            value.setText(str(count))
        notes = list(data.notices)
        flagged = [item for item in data.profiles if item.issues]
        if flagged:
            first = flagged[0]
            note = f"{first.entry.name}: {first.issues[0]}"
            if len(flagged) > 1:
                note += f" · {len(flagged) - 1} more profiles need attention"
            notes.append(note)
        if not data.profiles and not explicit:
            notes.append(f"Welcome to {DISPLAY_NAME}. Add an existing source folder to create your first Backup Profile.")
        self.show_notice(" · ".join(notes))

        def profile_row(status):
            latest = status.metadata["latest"] if status.metadata else None
            time = latest["created_at"] if latest else ""
            values = (status.entry.name, str(status.entry.source),
                      clock(time) if time else ("None" if status.metadata else "Unavailable"),
                      status.health, check(status.entry.id))
            return Row(status.entry.id, values, search=profile_search(status.entry),
                       sort=(*values[:2], time_order(time), *values[3:]))

        self.table.replace(profile_row(item) for item in data.profiles)
        self.count.setText(profile_count(self.table))
        self.updated.setText(f"Refreshed {clock(data.refreshed, '%H:%M %Z')}")
        self.updated.setToolTip(f"Refreshed {clock(data.refreshed)}")
        activity = data.activity
        self.activity.replace(Row(event, (clock(event.time, "%d %b %H:%M"), event.entry.name, event.kind), payload=event,
                                  original=(event.time, event.entry.name, event.kind)) for event in activity)
        self.no_activity.setVisible(not activity)
        self.activity.setVisible(bool(activity))

    def show_notice(self, text):
        self.notice.setText(text)
        self.notice.setVisible(bool(text))


class ProfilesPage(Page):
    def __init__(self, ui):
        super().__init__("Backup Profiles", "Each profile protects one existing source with its own saved storage paths.")
        self.ui = ui
        self.heading.addWidget(ui.action("Add Profile", ui.add_profile, primary=True, allowed=ui.registered))
        self.context = ElidedText("", "notice")
        self.context.hide()
        self.body.addWidget(self.context)
        toolbar = QHBoxLayout()
        self.search = Search("Search profile names, paths or IDs")
        toolbar.addWidget(self.search, 1)
        self.health = Combo("Filter profiles by backup health")
        for text, value in (("All health states", None), ("Recent backup", "recent"),
                            ("Needs attention", "attention"), ("Unavailable", "unavailable")):
            self.health.addItem(text, value)
        toolbar.addWidget(self.health)
        self.reset = QPushButton("Clear filters")
        self.reset.clicked.connect(self.clear)
        toolbar.addWidget(self.reset)
        self.body.addLayout(toolbar)
        self.table = Table(("Profile", "Source folder", "Backup repository", "Recovery destination", "Health"),
                           widths=(138, 143, 163, 178, 132), flex_column=2)
        self.body.addWidget(self.table, 1)
        footer = QHBoxLayout()
        self.count = label("", "muted")
        footer.addWidget(self.count, 1)
        footer.addWidget(ui.action("View Details", ui.details, allowed=lambda: self.current))
        footer.addWidget(ui.action("Manage Profile", ui.manage, allowed=lambda: self.current and ui.manageable()))
        self.body.addLayout(footer)
        self.search.textChanged.connect(self.filter)
        self.health.currentIndexChanged.connect(self.filter)
        self.table.content_changed.connect(self.update_count)

    @property
    def current(self):
        return self.ui.identity is not None and self.table.key == self.ui.identity

    def clear(self):
        self.search.clear()
        self.health.setCurrentIndex(0)

    def filter(self, *_):
        self.table.filter(self.search.text(), tag=self.health.currentData())
        self.update_count()

    def update_count(self):
        self.count.setText(profile_count(self.table))
        self.reset.setEnabled(bool(self.search.text() or self.health.currentIndex()))

    def render(self, data, explicit):
        self.context.setText("Explicit configuration · Switch to registered profiles to add or manage a profile.")
        self.context.setVisible(explicit)
        self.table.replace(Row(item.entry.id, (item.entry.name, str(item.entry.source), str(item.entry.repository),
                                             str(item.entry.restore or "Not configured"), item.health),
                               search=profile_search(item.entry),
                               tags=tuple(tag for tag, condition in (("recent", item.recent),
                                          ("attention", item.issues), ("unavailable", item.metadata is None))
                                          if condition)) for item in data.profiles)
        self.update_count()


class ChangesPage(Page):
    def __init__(self, ui):
        super().__init__("File Changes")
        self.heading.addWidget(ui.action("Run Audit", ui.audit_current, primary=True, allowed=ui.configured))
        self.heading.addWidget(ui.action("Audit Profiles…", ui.choose_audit, allowed=ui.can_audit_many))
        self.heading.addWidget(ui.action("Export Report…", ui.export_report, allowed=lambda: bool(ui.observations)))
        self.observations = ()
        self.explanation = ElidedText("No audit yet. Choose Run Audit or Audit Profiles.", "muted")
        self.body.addWidget(self.explanation)
        self.summary = Table(("Audited profile", "Observed (local)", "Result"), widths=(154, 195, 248), height=60)
        self.summary.setFixedHeight(96)
        self.summary.hide()
        self.body.addWidget(self.summary)

        search = QHBoxLayout()
        self.search = Search("Search file paths, profiles or changes")
        self.filter = self.search
        self.scope = Combo("Filter audit results by profile")
        self.scope.setMaximumWidth(195)
        self.scope.addItem("All audited profiles", None)
        self.category = Combo("Filter by change type")
        for text, category in CATEGORIES:
            self.category.addItem(text, category)
        search.addWidget(self.search, 1)
        search.addWidget(self.scope)
        search.addWidget(self.category)
        self.body.addLayout(search)
        self.table = Table(("Profile", "Relative path", "Changes", "Approved version"),
                           widths=(145, 168, 193, 220), flex_column=1)
        self.body.addWidget(self.table, 1)
        footer = QHBoxLayout()
        self.count = ElidedText("", "muted")
        footer.addWidget(self.count, 1)
        footer.addWidget(ui.action("File Details", ui.audit_file_details, allowed=lambda: self.table.payload is not None))
        footer.addWidget(ui.action("Restore Approved Version…", ui.restore_approved, primary=True,
                                   allowed=lambda: bool(self.table.payload and self.table.payload[1]["snapshot_id"])))
        self.body.addLayout(footer)
        self.search.textChanged.connect(self.apply_filters)
        self.scope.currentIndexChanged.connect(self.apply_filters)
        self.category.currentIndexChanged.connect(self.apply_filters)
        self.apply_filters()

    def apply_filters(self, *_):
        scope = self.scope.currentData()
        self.table.filter(self.search.text(), scope, self.category.currentData())
        relevant = [item for item in self.observations if scope is None or item.entry.id == scope]
        total = sum(item.result["changed_paths"] for item in relevant if item.result is not None)
        unavailable = sum(item.result is None for item in relevant)
        shown = self.table.proxy.rowCount()
        if not relevant:
            state = "No audit yet"
        elif unavailable == len(relevant):
            state = "Audit incomplete or not evaluated. See the observation results."
        elif total == 0:
            state = "No changes in completed audit" + (" · Some profiles were not evaluated" if unavailable else "")
        elif shown == 0:
            state = f"No matching results · 0 of {total} changed paths"
        else:
            state = f"Showing {shown} of {total} changed paths"
        self.count.setText(state)

    def render(self, observations, historical):
        def outcome(item):
            if item.incomplete:
                return "Incomplete"
            if item.error is not None:
                return f"Not evaluated — {item.error}"
            result = item.result
            totals = result["totals"]
            summary = (f"{result['changed_paths']} changed paths · {totals['added']} added · {totals['deleted']} deleted · "
                       f"{totals['content-modified']} content · {totals['permission-changed']} permissions")
            return summary + (" · Historical" if historical(item) else "")

        if self.observations != observations:
            self.observations = observations
            scope = self.scope.currentData()
            blocked = self.scope.blockSignals(True)
            self.scope.clear()
            self.scope.addItem("All audited profiles", None)
            for item in observations:
                self.scope.addItem(item.entry.name, item.entry.id)
            index = self.scope.findData(scope)
            self.scope.setCurrentIndex(max(index, 0))
            self.scope.blockSignals(blocked)
            self.table.replace(Row((item.entry.id, change["path"]),
                                   (item.entry.name, change["path"], ", ".join(CHANGE_LABELS[key] for key in change["categories"]),
                                    change["recovery"]), payload=(item, change), group=item.entry.id,
                                   tags=tuple(change["categories"]))
                               for item in observations if item.result is not None for change in item.result["changes"])
        self.explanation.setText(f"Last audit · {len(observations)} profiles · results reflect the recorded observations."
                                 if observations else "No audit yet. Choose Run Audit or Audit Profiles.")
        self.summary.setVisible(bool(observations))
        def summary_row(item):
            result = outcome(item)
            return Row(item.entry.id, (item.entry.name, clock(item.finished), result),
                       original=(item.entry.name, item.finished, result),
                       sort=(item.entry.name, time_order(item.finished), result))

        self.summary.replace(summary_row(item) for item in observations)
        self.apply_filters()


class RecoveryPage(Page):
    def __init__(self, ui):
        super().__init__("Backups & Recovery")
        self.heading.addWidget(ui.action("Refresh", ui.refresh))
        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        self.body.addWidget(split, 1)
        top = self.pane(split)
        self.state = ElidedText("Select a profile to view verified backups.", "muted")
        self.snapshot_search = Search("Search snapshot IDs or dates")
        row = QHBoxLayout()
        row.addWidget(self.snapshot_search, 1)
        row.addWidget(self.state, 1)
        top.addLayout(row)
        self.snapshots = Table(("Verified snapshot (local time)", "Files", "Snapshot ID"),
                               widths=(236, 74, 238), numeric_columns=(1,), height=58)
        self.snapshots.sortByColumn(0, Qt.SortOrder.DescendingOrder)
        top.addWidget(self.snapshots, 1)
        self.snapshot_search.textChanged.connect(self.snapshots.filter)

        lower = self.pane(split)
        self.snapshot_id = ElidedText("Select a visible snapshot to browse its files.", "muted")
        self.search = Search("Search filenames or relative paths")
        row = QHBoxLayout()
        row.addWidget(self.search, 1)
        row.addWidget(self.snapshot_id, 1)
        lower.addLayout(row)
        self.files = Table(("Recorded relative path", "Size (bytes)"), widths=(240, 138),
                           numeric_columns=(1,), flex_column=0, height=58)
        lower.addWidget(self.files, 1)
        self.search.textChanged.connect(self.files.filter)
        split.setStretchFactor(0, 2)
        split.setStretchFactor(1, 3)

        footer = QHBoxLayout()
        self.file_count = ElidedText("", "muted")
        footer.addWidget(self.file_count, 1)
        footer.addWidget(ui.action("Snapshot Details", ui.snapshot_details, allowed=ui.visible_snapshot))
        footer.addWidget(ui.action("File Details", ui.snapshot_file_details, allowed=ui.visible_recovery_file))
        footer.addWidget(ui.action("Restore File…", ui.restore_selected, primary=True, allowed=ui.visible_recovery_file))
        self.body.addLayout(footer)
        self.snapshots.content_changed.connect(self.snapshot_count)
        self.files.content_changed.connect(self.count_files)

    @staticmethod
    def pane(splitter):
        widget = QWidget()
        box = QVBoxLayout(widget)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        splitter.addWidget(widget)
        return box

    def snapshot_count(self):
        initial = len(self.snapshots.rows.rows)
        count = self.snapshots.proxy.rowCount()
        if not initial:
            summary = "No verified snapshots"
        elif not count:
            summary = f"No matching snapshots · 0 of {initial}"
        else:
            summary = f"Showing {count} of {initial} snapshots"
        self.state.setText(summary)

    def count_files(self):
        initial = len(self.files.rows.rows)
        count = self.files.proxy.rowCount()
        self.file_count.setText(f"Showing {count} of {initial} files" if count else
                                f"No matching files · 0 of {initial}" if initial else "")

    def set_snapshots(self, snapshots):
        self.snapshots.replace(Row(identity, (clock(time), count, identity), payload=(identity, time, count),
                                   search=(time,), original=(time, count, identity),
                                   sort=(time_order(time), count, identity)) for identity, time, count in snapshots)
        self.snapshot_count()

    def set_files(self, files):
        self.files.replace(Row(path, (path, size if size is not None else "—"), payload=(path, digest, mode, size),
                               sort=(path, size if size is not None else -1)) for path, digest, mode, size in files)
        self.count_files()
