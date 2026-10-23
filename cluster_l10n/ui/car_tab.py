"""The cluster panel: live status and the action buttons.

Each action runs on a CarWorker so the window never freezes while adb/ssh work.
Actions that need the driver to do something physical (ignition cycle) pop a
dialog telling them what to do.
"""
import os

from PyQt5.QtWidgets import (QCheckBox, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
                             QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from ..car.cluster import Cluster
from ..car.connection import Connection
from ..core.build import build as build_bundles
from .progress import ProgressDialog
from .workers import CarWorker


def _config(settings):
    from ..car.config import CarConfig
    return CarConfig(**settings.car_config_kwargs())


class CarTab(QWidget):
    def __init__(self, settings, get_project, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.get_project = get_project          # callable -> current Project
        self.worker = None
        self._build_ui()

    def _build_ui(self):
        lay = QVBoxLayout(self)

        actions = QGroupBox('Действия')
        g = QGridLayout(actions)
        self.btn_access = _btn('Установить доступ', self.on_access)
        self.btn_backup = _btn('Бэкап оригиналов', self.on_backup)
        self.btn_pull = _btn('Получить состояние', self.on_pull)
        self.btn_build = _btn('Собрать', self.on_build)
        self.btn_install = _btn('Загрузить на приборку', self.on_install)
        self.btn_restore = _btn('Восстановить', self.on_restore)
        self.chk_deaccess = QCheckBox('и удалить доступ')
        for i, b in enumerate((self.btn_access, self.btn_backup, self.btn_pull,
                               self.btn_build, self.btn_install)):
            g.addWidget(b, i // 2, i % 2)
        g.addWidget(self.btn_restore, 3, 0)
        g.addWidget(self.chk_deaccess, 3, 1)
        lay.addWidget(actions)

        self.status = QLabel('Статус приборки: —')
        lay.addWidget(self.status)
        self.btn_status = _btn('Обновить статус', self.on_status)
        row = QHBoxLayout()
        row.addWidget(self.btn_status)
        row.addStretch(1)
        lay.addLayout(row)

        self.console = QPlainTextEdit(readOnly=True)
        lay.addWidget(self.console, 1)

    # --- helpers ----------------------------------------------------------

    def _log(self, line):
        self.console.appendPlainText(line)

    def _busy(self, on):
        for b in (self.btn_access, self.btn_backup, self.btn_pull, self.btn_build,
                  self.btn_install, self.btn_restore, self.btn_status):
            b.setEnabled(not on)

    def _run(self, fn, on_done):
        self._busy(True)
        self.worker = CarWorker(fn)
        self.worker.log.connect(self._log)
        self.worker.failed.connect(self._on_failed)
        self.worker.done.connect(lambda r: self._on_done(r, on_done))
        self.worker.start()

    def _run_modal(self, fn, title, warning, on_done):
        """Run on a worker behind a modal, non-closable progress dialog."""
        dlg = ProgressDialog(title, warning, self)
        self.worker = CarWorker(fn)
        result = {}
        self.worker.log.connect(dlg.on_log)
        self.worker.log.connect(self._log)
        self.worker.done.connect(lambda r: (result.setdefault('ok', r), dlg.finish(True)))
        self.worker.failed.connect(lambda m: (result.setdefault('err', m), dlg.finish(False)))
        self.worker.start()
        dlg.exec_()
        if 'err' in result:
            self._log('ОШИБКА: ' + result['err'])
            QMessageBox.critical(self, 'Ошибка', result['err'])
        elif on_done:
            on_done(result['ok'])

    def _on_failed(self, msg):
        self._busy(False)
        self._log('ОШИБКА: ' + msg)
        QMessageBox.critical(self, 'Ошибка', msg)

    def _on_done(self, result, cb):
        self._busy(False)
        if cb:
            cb(result)

    def _with_cluster(self, body):
        """Return a callable(log) that connects, runs body(cluster, log), closes."""
        settings = self.settings

        def fn(log):
            conn = Connection(_config(settings)).connect()
            try:
                return body(Cluster(conn), log)
            finally:
                conn.close()
        return fn

    def _need(self, key, label):
        v = self.settings.get(key)
        if not v:
            QMessageBox.warning(self, 'Нужен путь', 'Укажите %s в настройках.' % label)
        return v

    # --- actions ----------------------------------------------------------

    def on_status(self):
        backup = self._need('backup_dir', 'папку бэкапа')
        if not backup:
            return
        built = self.settings.get('built_dir') or None

        def body(cl, log):
            rows = cl.status(backup, built if built and os.path.isdir(built) else None)
            return cl.access_ok(), cl.has_pristine(), rows
        self._run(self._with_cluster(body), self._show_status)

    def _show_status(self, result):
        access, pristine, rows = result
        n_build = sum(1 for r in rows.values() if r['built'] and r['live'] == r['built'])
        n_stock = sum(1 for r in rows.values() if r['live'] == r['stock'])
        self.status.setText('Доступ: %s · бэкап на машине: %s · наша сборка: %d · сток: %d'
                            % (access, pristine, n_build, n_stock))
        for name, r in sorted(rows.items()):
            tag = ('—' if r['live'] is None else 'сток' if r['live'] == r['stock']
                   else 'наша сборка' if r['built'] and r['live'] == r['built'] else 'изменён')
            self._log('  %-34s %s' % (name, tag))

    def on_access(self):
        def body(cl, log):
            from ..car.access import ensure_keypair, install_access
            pub = ensure_keypair(cl.conn.cfg.key_path)
            log('ключ: %s' % cl.conn.cfg.key_path)
            install_access(cl, pub)
            return 'Доступ установлен (хук + ключ root).'
        self._run(self._with_cluster(body), lambda m: self._log(m))

    def on_backup(self):
        backup = self._need('backup_dir', 'папку бэкапа')
        if not backup:
            return

        def body(cl, log):
            pulled = cl.backup(backup, progress=log)
            return len(pulled)
        self._run_modal(self._with_cluster(body),
                        'Бэкап оригиналов',
                        'Идёт скачивание оригиналов с приборки. Не закрывайте окно.',
                        lambda n: self._log('Бэкап: %d бандлов -> %s' % (n, backup)))

    def on_pull(self):
        backup = self._need('backup_dir', 'папку бэкапа')
        project = self.get_project()
        if not backup or project is None:
            return
        built = self.settings.get('built_dir') or None

        def body(cl, log):
            return cl.pull_current(backup, project, progress=log)
        self._run_modal(self._with_cluster(body),
                        'Получить состояние приборки',
                        'Идёт чтение текущего состояния с приборки. Не закрывайте окно.',
                        self._after_pull)

    def _after_pull(self, n):
        self._log('Загружено текущее состояние: %d значений.' % n)
        QMessageBox.information(self, 'Готово',
                                'Текущее состояние приборки загружено в проект (%d значений).' % n)
        self.window().on_project_mutated()

    def on_build(self):
        backup = self._need('backup_dir', 'папку бэкапа')
        built = self._need('built_dir', 'папку сборки')
        project = self.get_project()
        if not (backup and built and project):
            return

        def fn(log):
            rep = build_bundles(backup, project, built)
            return rep
        self._run(fn, self._after_build)

    def _after_build(self, rep):
        n = len(rep['bundles'])
        left = len(rep['untranslated'])
        self._log('Собрано %d бандлов, непереведённых мест: %d.' % (n, left))
        QMessageBox.information(self, 'Сборка готова',
                                'Собрано %d бандлов в папку сборки.\nНепереведённых мест: %d.'
                                % (n, left))

    def on_install(self):
        built = self._need('built_dir', 'папку сборки')
        if not built or not os.path.isdir(built):
            QMessageBox.warning(self, 'Нет сборки', 'Сначала соберите бандлы.')
            return
        if QMessageBox.question(self, 'Загрузить на приборку',
                                'Залить собранные бандлы на приборку?') != QMessageBox.Yes:
            return

        def body(cl, log):
            return cl.install(built, progress=log)
        self._run_modal(self._with_cluster(body),
                        'Загрузка на приборку',
                        'Идёт загрузка бандлов на приборку. НЕ ЗАКРЫВАЙТЕ окно — '
                        'прерывание может повредить файлы на приборке.',
                        self._after_install)

    def _after_install(self, staged):
        self._log('Загружено %d бандлов.' % len(staged))
        QMessageBox.information(self, 'Загружено',
                                'Залито %d бандлов и перезапущены приложения.\n\n'
                                'Если текст не сменился — сделайте цикл зажигания '
                                'или переключите язык в медиасистеме туда-обратно.'
                                % len(staged))

    def on_restore(self):
        deaccess = self.chk_deaccess.isChecked()
        msg = 'Вернуть оригинальные бандлы' + (' и удалить доступ' if deaccess else '') + '?'
        if QMessageBox.question(self, 'Восстановить', msg) != QMessageBox.Yes:
            return

        def body(cl, log):
            cl.restore(remove_access=deaccess)
            return deaccess
        self._run(self._with_cluster(body), self._after_restore)

    def _after_restore(self, deaccess):
        self._log('Восстановлен сток%s.' % (' и удалён доступ' if deaccess else ''))
        QMessageBox.information(self, 'Восстановлено',
                                'Оригиналы возвращены.%s\n\nСделайте цикл зажигания, '
                                'чтобы приборка перечитала бандлы.'
                                % (' Доступ удалён.' if deaccess else ''))


def _btn(label, slot):
    b = QPushButton(label)
    b.clicked.connect(slot)
    return b
