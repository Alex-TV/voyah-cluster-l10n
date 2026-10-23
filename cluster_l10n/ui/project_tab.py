"""The translation editor: one tab per theme, a table of places per tab.

The "Общий" tab edits the default translation that fills every theme; each
theme tab edits that theme's per-bundle override.  Rows are coloured: edited
places (differ from stock) stand out, and any place whose text is still Chinese
is flagged so nothing is missed.
"""
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor
from PyQt5.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout,
                             QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
                             QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout,
                             QWidget)

from ..core.themes import COMMON, ThemeIndex

EDITED = QColor(32, 96, 48)
CJK = QColor(120, 40, 40)
COLS = ['Место', 'Источник (EN)', 'Китайский', 'Текст на приборке']


class ThemeTable(QTableWidget):
    changed = pyqtSignal()

    def __init__(self, scope, index, project, parent=None):
        super().__init__(parent)
        self.scope = scope                 # None = default, else theme id
        self.index = index
        self.project = project
        self.setColumnCount(len(COLS))
        self.setHorizontalHeaderLabels(COLS)
        self.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.verticalHeader().setVisible(False)
        h = self.horizontalHeader()
        for i in range(3):
            h.setSectionResizeMode(i, QHeaderView.Interactive)
        h.setSectionResizeMode(3, QHeaderView.Stretch)
        self._filter = ''
        self._loaded = False
        self.itemChanged.connect(self._on_item_changed)

    def theme(self):
        return self.scope if self.scope else self.index.theme_order()[0]

    def place_keys(self):
        if self.scope:
            return self.index.places(self.scope)
        # default tab: every place, sorted by source for readability
        return sorted(self.index.source, key=lambda k: self.index.source[k][1])

    def populate(self):
        self.blockSignals(True)
        keys = [k for k in self.place_keys() if self._match(k)]
        self.setRowCount(len(keys))
        for row, key in enumerate(keys):
            e = self.project.entry(key)
            zh, en = self.index.source.get(key, ('', ''))
            if self.scope:
                text, _ = self.index.effective(self.project, key, self.scope)
            else:
                text = e.translation if e else ''
            self._set(row, 0, key, editable=False, data=key)
            self._set(row, 1, en, editable=False)
            self._set(row, 2, zh, editable=False)
            self._set(row, 3, _show(text), editable=True, data=key)
            self._colour(row, key, text)
        self.blockSignals(False)
        self._loaded = True

    def _match(self, key):
        if not self._filter:
            return True
        f = self._filter.lower()
        zh, en = self.index.source.get(key, ('', ''))
        e = self.project.entry(key)
        hay = ' '.join([key, en, zh, (e.translation if e else '')]).lower()
        return f in hay

    def set_filter(self, text):
        self._filter = text or ''
        self.populate()

    def _set(self, row, col, text, editable, data=None):
        it = QTableWidgetItem(text)
        if not editable:
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        if data is not None:
            it.setData(Qt.UserRole, data)
        self.setItem(row, col, it)

    def _colour(self, row, key, text):
        edited = (self.index.is_edited(self.project, key, self.scope) if self.scope
                  else bool(text) and text != self.index.stock_text(key, self.theme()))
        cjk = self.index.is_cjk(text)
        for col in range(4):
            it = self.item(row, col)
            if cjk:
                it.setForeground(QBrush(CJK))
            elif edited:
                it.setForeground(QBrush(EDITED))

    def _on_item_changed(self, item):
        if item.column() != 3:
            return
        key = item.data(Qt.UserRole)
        text = _store(item.text())
        if self.scope:
            self.index.set_theme_text(self.project, key, self.scope, text)
        else:
            self.index.set_default_text(self.project, key, text)
        self.blockSignals(True)
        self._colour(item.row(), key, text)
        self.blockSignals(False)
        self.changed.emit()


class ProjectTab(QWidget):
    changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.index = None
        self.project = None
        lay = QVBoxLayout(self)

        fill = QHBoxLayout()
        fill.addWidget(QLabel('Заполнить из языка:'))
        self.lang = QComboBox()
        fill.addWidget(self.lang)
        self.only_empty = QCheckBox('только пустые')
        self.only_empty.setChecked(True)
        fill.addWidget(self.only_empty)
        self.fill_btn = QPushButton('Заполнить колонку')
        self.fill_btn.clicked.connect(self._fill)
        fill.addWidget(self.fill_btn)
        fill.addStretch(1)
        lay.addLayout(fill)

        self.search = QLineEdit(placeholderText='Поиск по тексту, источнику или ключу…')
        self.search.textChanged.connect(self._search)
        lay.addWidget(self.search)
        self.tabs = QTabWidget()
        self.tabs.currentChanged.connect(self._tab_shown)
        lay.addWidget(self.tabs)

    def load(self, project, backup_dir):
        self.project = project
        self.index = ThemeIndex(backup_dir, project.slot, project.template)
        self.lang.clear()
        self.lang.addItems(self.index.languages())
        i = self.lang.findText('russian')
        if i >= 0:
            self.lang.setCurrentIndex(i)
        self.tabs.clear()
        self._add_tab(None, 'Общий')
        for theme in self.index.theme_order():
            label = 'Common' if theme == COMMON else 'Тема %s' % theme
            self._add_tab(theme, label)
        if self.tabs.count():
            self._tab_shown(0)

    def _fill(self):
        if not self.index or not self.project:
            return
        lang = self.lang.currentText()
        if not lang:
            return
        table = self.tabs.currentWidget()
        theme = table.scope if table else None
        where = 'во все темы' if theme is None else ('Common' if theme == COMMON
                                                     else 'в тему %s' % theme)
        only = self.only_empty.isChecked()
        if QMessageBox.question(
                self, 'Заполнить из языка',
                'Заполнить колонку значениями языка «%s» %s%s?'
                % (lang, where, ' (только пустые)' if only else ', перезаписав существующие')
        ) != QMessageBox.Yes:
            return
        n = self.index.fill_from_language(self.project, lang, theme, only_empty=only)
        table.populate()
        self.changed.emit()
        QMessageBox.information(self, 'Готово', 'Заполнено значений: %d.' % n)

    def _add_tab(self, scope, label):
        t = ThemeTable(scope, self.index, self.project)
        t.changed.connect(self.changed)
        self.tabs.addTab(t, label)

    def _tab_shown(self, i):
        t = self.tabs.widget(i)
        if t is not None and not t._loaded:
            t.populate()

    def _search(self, text):
        t = self.tabs.currentWidget()
        if t is not None:
            t.set_filter(text)

    def refresh_current(self):
        t = self.tabs.currentWidget()
        if t is not None:
            t.populate()


def _show(text):
    return text.replace('\n', '\\n')


def _store(text):
    return text.replace('\\n', '\n')
