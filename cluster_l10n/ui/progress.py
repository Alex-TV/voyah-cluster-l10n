"""A modal progress dialog for long cluster operations.

While the operation runs the dialog blocks the main window and cannot be
closed, so the user can't fire a second car action or interrupt a transfer
half-way (which could leave a partial file).  When it finishes, the Close
button and the window close become available.
"""
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QDialog, QLabel, QPlainTextEdit, QProgressBar,
                             QPushButton, QVBoxLayout)


class ProgressDialog(QDialog):
    def __init__(self, title, warning='', parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(540)
        # no close [x] while running
        self.setWindowFlags((self.windowFlags() | Qt.CustomizeWindowHint)
                            & ~Qt.WindowCloseButtonHint)
        self._running = True
        lay = QVBoxLayout(self)
        if warning:
            w = QLabel(warning)
            w.setWordWrap(True)
            w.setStyleSheet('color:#b22222; font-weight:bold;')
            lay.addWidget(w)
        self.label = QLabel('Подготовка…')
        lay.addWidget(self.label)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)                      # indeterminate while running
        lay.addWidget(self.bar)
        self.console = QPlainTextEdit(readOnly=True)
        self.console.setMaximumHeight(170)
        lay.addWidget(self.console)
        self.close_btn = QPushButton('Закрыть')
        self.close_btn.setEnabled(False)
        self.close_btn.clicked.connect(self.accept)
        lay.addWidget(self.close_btn)

    def on_log(self, line):
        self.label.setText(line)
        self.console.appendPlainText(line)

    def finish(self, ok, message=''):
        self._running = False
        self.bar.setRange(0, 1)
        self.bar.setValue(1)
        if message:
            self.console.appendPlainText(message)
        self.label.setText('Готово' if ok else 'Ошибка')
        self.close_btn.setEnabled(True)

    # block ESC / Alt-F4 / close while the operation is in flight
    def reject(self):
        if not self._running:
            super().reject()

    def keyPressEvent(self, event):
        if self._running and event.key() == Qt.Key_Escape:
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        if self._running:
            event.ignore()
        else:
            event.accept()
