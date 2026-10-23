"""Small ini-backed settings: paths and connection options the UI remembers."""
import configparser
import os

DEFAULTS = {
    'project': '',
    'backup_dir': '',
    'built_dir': '',
    'adb': '',
    'key_path': os.path.expanduser('~/.ssh/id_ed25519_qnx'),
    'qnx_ip': '172.16.104.41',
    'local_port': '2222',
}


class Settings:
    def __init__(self, path='cluster_l10n.ini'):
        self.path = path
        self.cfg = configparser.ConfigParser()
        self.cfg.read(path)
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
