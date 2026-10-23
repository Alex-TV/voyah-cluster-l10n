"""Main window: project editor (theme tabs), cluster panel, settings."""
import os

from PyQt5.QtWidgets import (QAction, QFileDialog, QLabel, QMainWindow, QMessageBox,
                             QTabWidget)

from ..core.build import extract
from ..core.project import Project
from .car_tab import CarTab
from .project_tab import ProjectTab
from .settings import Settings
from .settings_tab import SettingsTab


class MainWindow(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings or Settings()
        self.project = None
        self.setWindowTitle('Cluster L10n — перевод приборки')
        self.resize(1100, 720)

        self.tabs = QTabWidget()
        self.project_tab = ProjectTab()
        self.project_tab.changed.connect(self._mark_dirty)
        self.car_tab = CarTab(self.settings, lambda: self.project)
        self.settings_tab = SettingsTab(self.settings)
        self.tabs.addTab(self.project_tab, 'Перевод')
        self.tabs.addTab(self.car_tab, 'Приборка')
        self.tabs.addTab(self.settings_tab, 'Настройки')
        self.setCentralWidget(self.tabs)

        self._dirty = False
        self._build_menu()
        self.statusBar().addWidget(QLabel(''))
        self._load_last()

    # --- menu -------------------------------------------------------------

    def _build_menu(self):
        m = self.menuBar().addMenu('Проект')
        self._act(m, 'Открыть…', self.open_project)
        self._act(m, 'Создать из бэкапа…', self.new_from_backup)
        self._act(m, 'Сохранить', self.save_project, 'Ctrl+S')
        m.addSeparator()
        self._act(m, 'Импорт TSV…', self.import_tsv)
        self._act(m, 'Экспорт TSV…', self.export_tsv)

    def _act(self, menu, label, slot, shortcut=None):
        a = QAction(label, self)
        a.triggered.connect(slot)
        if shortcut:
            a.setShortcut(shortcut)
        menu.addAction(a)

    # --- project lifecycle ------------------------------------------------

    def _load_last(self):
        path = self.settings.get('project')
        if path and os.path.exists(path):
            self._open(path)

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Открыть проект', '',
                                              'Проект (*.l10n.json)')
        if path:
            self._open(path)

    def _open(self, path):
        backup = self.settings.get('backup_dir')
        if not backup or not os.path.isdir(backup):
            QMessageBox.warning(self, 'Нет бэкапа',
                                'Укажите папку бэкапа в настройках — из неё берутся '
                                'исходные строки и темы.')
            self.tabs.setCurrentWidget(self.settings_tab)
            return
        self.project = Project.load(path)
        self.settings.set('project', path)
        self.settings.save()
        self.project_tab.load(self.project, backup)
        self._dirty = False
        self._title(path)

    def new_from_backup(self):
        backup = self.settings.get('backup_dir')
        if not backup or not os.path.isdir(backup):
            QMessageBox.warning(self, 'Нет бэкапа', 'Сначала укажите папку бэкапа.')
            self.tabs.setCurrentWidget(self.settings_tab)
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Новый проект', '',
                                              'Проект (*.l10n.json)')
        if not path:
            return
        p = Project({'slot': 'english', 'base': 'english', 'template': 'russian'})
        extract(backup, p)
        p.save(path)
        self._open(path)

    def save_project(self):
        if not self.project:
            return
        path = self.settings.get('project')
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, 'Сохранить проект', '',
                                                  'Проект (*.l10n.json)')
            if not path:
                return
            self.settings.set('project', path)
            self.settings.save()
        self.project.save(path)
        self._dirty = False
        self._title(path)

    def import_tsv(self):
        if not self.project:
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Импорт TSV', '', 'TSV (*.tsv)')
        if path:
            from ..core.tsv import load_tsv
            load_tsv(path, self.project)
            self.on_project_mutated()

    def export_tsv(self):
        if not self.project:
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Экспорт TSV', '', 'TSV (*.tsv)')
        if path:
            from ..core.tsv import save_tsv
            save_tsv(path, self.project)

    # --- notifications from tabs -----------------------------------------

    def on_project_mutated(self):
        """A tab changed the project wholesale (pull/import): refresh editor."""
        self.project_tab.refresh_current()
        self._mark_dirty()

    def _mark_dirty(self):
        self._dirty = True
        self._title(self.settings.get('project'))

    def _title(self, path):
        name = os.path.basename(path) if path else 'без имени'
        self.setWindowTitle('Cluster L10n — %s%s' % (name, ' *' if self._dirty else ''))

    def closeEvent(self, event):
        if self._dirty and self.project:
            r = QMessageBox.question(self, 'Сохранить?', 'Сохранить изменения проекта?',
                                     QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
            if r == QMessageBox.Cancel:
                event.ignore()
                return
            if r == QMessageBox.Yes:
                self.save_project()
        event.accept()
