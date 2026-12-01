"""Run one engine request at a time and deliver its result on the UI thread."""
from PySide6.QtCore import QObject, QThread, Signal, Slot


class Job(QThread):
    def __init__(self, action, parent):
        super().__init__(parent)
        self.action = action
        self.value = self.error = None

    def run(self):
        try:
            self.value = self.action()
        except (Exception, KeyboardInterrupt) as exc:
            self.error = exc


class Tasks(QObject):
    busy_changed = Signal(bool)
    settled = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.job = None
        self.callbacks = None

    @property
    def busy(self):
        return self.job is not None

    def submit(self, action, ready, failed):
        if self.busy:
            return False
        self.callbacks = (ready, failed)
        self.job = Job(action, self)
        self.job.finished.connect(self.finished)
        self.busy_changed.emit(True)
        self.job.start()
        return True

    @Slot()
    def finished(self):
        # The receiving QObject lives on the GUI thread. Keep Job alive until
        # finished, including while the user attempts to close the window.
        job = self.job
        ready, failed = self.callbacks
        self.job = self.callbacks = None
        job.deleteLater()
        self.busy_changed.emit(False)
        if job.error is not None:
            failed(job.error)
        else:
            ready(job.value)
        self.settled.emit()
