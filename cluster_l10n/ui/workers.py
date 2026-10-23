"""Run blocking cluster operations off the UI thread.

paramiko/adb calls block for seconds; a CarWorker runs one callable in a
QThread and reports result or error back to the GUI thread via signals.
"""
from PyQt5.QtCore import QThread, pyqtSignal


class CarWorker(QThread):
    done = pyqtSignal(object)      # result of the callable
    failed = pyqtSignal(str)       # error message
    log = pyqtSignal(str)          # progress line

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn(self.log.emit))
        except Exception as e:       # surface any failure to the UI
            self.failed.emit(str(e))
