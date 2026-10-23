"""Paths and connection settings, saved to the ini."""
import os

from PyQt5.QtWidgets import (QFileDialog, QFormLayout, QHBoxLayout, QLineEdit,
                             QPushButton, QWidget)


class SettingsTab(QWidget):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.fields = {}
        form = QFormLayout(self)
        self._file_row(form, 'project', 'Файл проекта (.l10n.json)', save=True)
        self._dir_row(form, 'backup_dir', 'Папка бэкапа (оригиналы)')
        self._dir_row(form, 'built_dir', 'Папка сборки')
        self._file_row(form, 'adb', 'adb (пусто — найти автоматически)')
        self._file_row(form, 'key_path', 'Приватный ключ QNX')
        self._text_row(form, 'qnx_ip', 'IP приборки')
        self._text_row(form, 'local_port', 'Локальный порт')
        self._text_row(form, 'font_pt', 'Размер шрифта (после перезапуска)')

    def _text_row(self, form, key, label):
        le = QLineEdit(self.settings.get(key))
        le.editingFinished.connect(lambda k=key, w=le: self._save(k, w.text()))
        self.fields[key] = le
        form.addRow(label, le)

    def _file_row(self, form, key, label, save=False):
        self._browse_row(form, key, label, folder=False, save=save)

    def _dir_row(self, form, key, label):
        self._browse_row(form, key, label, folder=True, save=False)

    def _browse_row(self, form, key, label, folder, save):
        le = QLineEdit(self.settings.get(key))
        le.editingFinished.connect(lambda k=key, w=le: self._save(k, w.text()))
        btn = QPushButton('…')
        btn.setFixedWidth(32)
        btn.clicked.connect(lambda _, k=key, w=le, fo=folder, sv=save: self._pick(k, w, fo, sv))
        self.fields[key] = le
        row = QHBoxLayout()
        row.addWidget(le)
        row.addWidget(btn)
        form.addRow(label, row)

    def _pick(self, key, widget, folder, save):
        start = widget.text() or os.getcwd()
        if folder:
            path = QFileDialog.getExistingDirectory(self, 'Выбор папки', start)
        elif save:
            path, _ = QFileDialog.getSaveFileName(self, 'Файл проекта', start,
                                                  'Проект (*.l10n.json)')
        else:
            path, _ = QFileDialog.getOpenFileName(self, 'Выбор файла', start)
        if path:
            widget.setText(path)
            self._save(key, path)

    def _save(self, key, value):
        self.settings.set(key, value)
        self.settings.save()
