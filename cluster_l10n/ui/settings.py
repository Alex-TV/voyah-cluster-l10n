"""Small ini-backed settings: paths and connection options the UI remembers."""
import configparser
import os

#: repo root (the folder holding main.py and data/).
APP_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(APP_ROOT, 'data')

DEFAULTS = {
    'project': os.path.join(DATA_DIR, 'projects', 'voyah_h97c_ru.l10n.json'),
    'backup_dir': os.path.join(DATA_DIR, 'backup'),
    'built_dir': os.path.join(DATA_DIR, 'built'),
    'adb': '',
    'key_path': os.path.expanduser('~/.ssh/id_ed25519_qnx'),
    'qnx_ip': '172.16.104.41',
    'local_port': '2222',
    'font_pt': '11',
}


class Settings:
    def __init__(self, path=None):
        self.path = path or os.path.join(APP_ROOT, 'cluster_l10n.ini')
        self.cfg = configparser.ConfigParser()
        self.cfg.read(self.path)
        if 'main' not in self.cfg:
            self.cfg['main'] = {}

    def get(self, key):
        return self.cfg['main'].get(key, DEFAULTS.get(key, ''))

    def set(self, key, value):
        self.cfg['main'][key] = value or ''

    def save(self):
        with open(self.path, 'w', encoding='utf-8') as f:
            self.cfg.write(f)

    def car_config_kwargs(self):
        kw = {}
        for k in ('adb', 'key_path', 'qnx_ip'):
            v = self.get(k)
            if v:
                kw[k] = v
        lp = self.get('local_port')
        if lp:
            kw['local_port'] = int(lp)
        return kw
