"""High-level cluster operations the UI/CLI drive, built on `Connection`.

Every write to the cluster goes through the backup + patches layout that the
on-device boot hook (`device/devtest.sh`) expects, and reports what it did so
the caller can show it and ask for the ignition cycle when one is needed.
"""
import hashlib
import os
import posixpath

from ..core import kzb
from ..core.build import iter_bundles
from .connection import CarError

#: bundles we localize, as (theme-dir, filename) on the cluster.  The theme dir
#: is the number for a theme or 'common' for the shared bundles.
def theme_of(backup_name):
    return 'common' if backup_name.startswith('common-') else backup_name.split('-', 1)[0]


def installed_name(backup_name):
    """Backup files are prefixed (0-gauge_normal.kzb); on the cluster they are
    plain (gauge_normal.kzb for a theme, kanzi-...kzb under common)."""
    if backup_name.startswith('common-'):
        return backup_name[len('common-'):]
    return backup_name.split('-', 1)[1]


def theme_path(cfg, backup_name):
    return posixpath.join(cfg.theme_dir, theme_of(backup_name), installed_name(backup_name))


def patch_path(cfg, backup_name):
    return posixpath.join(cfg.patches_dir, theme_of(backup_name), installed_name(backup_name))


def _md5(data):
    return hashlib.md5(data).hexdigest()


class Cluster:
    def __init__(self, conn):
        self.conn = conn
        self.cfg = conn.cfg

    # --- status -----------------------------------------------------------

    def access_ok(self):
        c = self.conn
        return c.exists(self.cfg.hook_path) and c.exists(self.cfg.authorized_keys)

    def has_pristine(self):
        """True if the cluster still holds the untouched originals."""
        out, _, rc = self.conn.run('ls %s/*.kzb 2>/dev/null | wc -l'
                                   % _q(self.cfg.pristine_dir), check=False)
        try:
            return int(out.strip()) > 0
        except ValueError:
            return False

    def live_md5(self, backup_name):
        out, _, rc = self.conn.run('md5 %s 2>/dev/null' % _q(theme_path(self.cfg, backup_name)),
                                   check=False)
        return out.split()[0] if rc == 0 and out.split() else None

    def status(self, backup_dir, built_dir=None):
        """Per bundle: md5 live / stock / built, so the UI can label each as
        stock, our-build, or unknown."""
        rows = {}
        for name, path in iter_bundles(backup_dir):
            stock = _md5(open(path, 'rb').read())
            built = None
            if built_dir and os.path.exists(os.path.join(built_dir, name)):
                built = _md5(open(os.path.join(built_dir, name), 'rb').read())
            rows[name] = {'live': self.live_md5(name), 'stock': stock, 'built': built}
        return rows

    # --- backup -----------------------------------------------------------

    def backup(self, backup_dir, names=None):
        """Pull the pristine originals into `backup_dir` (read-only reference).

        Pulls from /var/stock_pristine, which holds the untouched bundles even
        when the live theme files are already patched.
        """
        if not self.has_pristine():
            raise CarError('cluster has no pristine originals (%s is empty); cannot '
                           'make a trustworthy backup' % self.cfg.pristine_dir)
        os.makedirs(backup_dir, exist_ok=True)
        out, _, _ = self.conn.run('ls %s/*.kzb' % _q(self.cfg.pristine_dir))
        pulled = []
        for remote in out.split():
            base = posixpath.basename(remote)       # already prefixed (0-gauge_normal.kzb)
            if names and base not in names:
                continue
            local = os.path.join(backup_dir, base)
            want = self.live_md5_of(remote)
            if os.path.exists(local) and want and _md5(open(local, 'rb').read()) == want:
                data = open(local, 'rb').read()     # already have it, skip transfer
            else:
                data = self.conn.get_bytes(remote)
                open(local, 'wb').write(data)
            pulled.append((base, len(data), _md5(data)))
        self._write_sums(backup_dir, pulled)
        return pulled

    def _write_sums(self, backup_dir, pulled):
        with open(os.path.join(backup_dir, 'SHA256SUMS.txt'), 'w', newline='\n') as f:
            for base, _, _ in pulled:
                h = hashlib.sha256(open(os.path.join(backup_dir, base), 'rb').read()).hexdigest()
                f.write('%s  %s\n' % (h, base))

    # --- read the live, deployed state -----------------------------------

    def pull_current(self, backup_dir, project, built_dir=None):
        """Load the translations currently on the cluster into `project`.

        Reads each live bundle's slot table and records, per place, the text
        that differs from the stock backup as that bundle's value.  Requires
        the stock backup so a modification can be told from an original.

        Fast path: when a live bundle's md5 matches a locally built one (the
        car is running our build) or the stock one, its bytes are taken from
        disk instead of downloaded, so the common case needs no transfer.
        """
        from ..core.build import bundle_id
        if not _has_backup(backup_dir):
            raise CarError('no stock backup in %s — capture a backup first, otherwise '
                           'the current state cannot be told apart from the originals'
                           % backup_dir)
        loaded = 0
        for name, path in iter_bundles(backup_dir):
            stock_bytes = open(path, 'rb').read()
            stock = kzb.Bundle(stock_bytes, name)
            if not stock.locale(project.slot):
                continue
            live_md5 = self.live_md5(name)
            if live_md5 is None:
                continue
            live_raw = self._local_or_download(name, live_md5, stock_bytes, path, built_dir)
            if live_raw is None:
                continue
            live = kzb.Bundle(live_raw, name)
            ru_stock = dict(stock.read_table(stock.locale(project.template))) \
                if stock.locale(project.template) else {}
            bid = bundle_id(name)
            for key, value in live.read_table(live.locale(project.slot)):
                if not kzb.is_text(value):
                    continue
                text = kzb.strip_prefix(value)
                if kzb.TEXT_PREFIX + text == ru_stock.get(key):
                    continue  # equals stock template -> not a real edit
                e = project.entries.get(key)
                if e is None:
                    continue
                if text != e.translation:
                    e.overrides[bid] = text
                loaded += 1
        _collapse_overrides(project)
        return loaded

    def _local_or_download(self, name, live_md5, stock_bytes, stock_path, built_dir):
        """Bytes of the live bundle, taken from disk when md5 already matches."""
        if live_md5 == _md5(stock_bytes):
            return stock_bytes
        if built_dir:
            bp = os.path.join(built_dir, name)
            if os.path.exists(bp):
                data = open(bp, 'rb').read()
                if _md5(data) == live_md5:
                    return data
        return _try_get(self.conn, theme_path(self.cfg, name))

    # --- install / restore ------------------------------------------------

    def install(self, built_dir, names=None, restart=True):
        """Stage built bundles in /var/patches and copy them into the themes."""
        if not self.access_ok():
            raise CarError('no boot hook / key on the cluster; run access setup first')
        self.conn.run('mount -u -o rw /')
        staged = []
        for name in sorted(os.listdir(built_dir)):
            if not name.endswith('.kzb') or (names and name not in names):
                continue
            data = open(os.path.join(built_dir, name), 'rb').read()
            pp = patch_path(self.cfg, name)
            self.conn.run('mkdir -p %s' % _q(posixpath.dirname(pp)))
            self.conn.put_bytes(data, pp)
            remote_md5 = self.live_md5_of(pp)
            if remote_md5 != _md5(data):
                raise CarError('upload of %s verified wrong (%s != %s)'
                               % (name, remote_md5, _md5(data)))
            self.conn.run('cp -f %s %s' % (_q(pp), _q(theme_path(self.cfg, name))))
            staged.append(name)
        self.conn.run('sync')
        if restart:
            self.restart_apps()
        return staged

    def live_md5_of(self, remote_path):
        out, _, rc = self.conn.run('md5 %s 2>/dev/null' % _q(remote_path), check=False)
        return out.split()[0] if rc == 0 and out.split() else None

    def restart_apps(self, apps=('gauge', 'point', 'light')):
        for a in apps:
            self.conn.run('slay %s 2>/dev/null; true' % a, check=False)

    def restore(self, remove_access=False):
        """Return the cluster to stock bundles; optionally remove our access.

        Clears /var/patches so the boot hook stops reinstalling, then runs the
        on-device rollback.  With remove_access, also deletes the hook, the
        authorized key and the pristine copies (full factory-ish state).
        """
        self.conn.run('mount -u -o rw /')
        self.conn.run('rm -rf %s/*' % _q(self.cfg.patches_dir), check=False)
        rollback = posixpath.join(posixpath.dirname(self.cfg.hook_path), 'rollback.sh')
        if self.conn.exists(rollback):
            self.conn.run('sh %s' % _q(rollback), check=False)
        self.restart_apps()
        if remove_access:
            self.conn.run('rm -f %s' % _q(self.cfg.hook_path), check=False)
            self.conn.run('rm -f %s' % _q(self.cfg.authorized_keys), check=False)
            self.conn.run('rm -f /root/.ssh/authorized_keys', check=False)
            self.conn.run('rm -rf %s' % _q(self.cfg.pristine_dir), check=False)
        self.conn.run('sync')


def _q(path):
    return "'" + path.replace("'", "'\\''") + "'"


def _has_backup(backup_dir):
    return os.path.isdir(backup_dir) and any(f.endswith('.kzb') for f in os.listdir(backup_dir))


def _try_get(conn, remote_path):
    try:
        return conn.get_bytes(remote_path)
    except Exception:
        return None


def _collapse_overrides(project):
    """If every bundle of a place got the same override and there's no other
    default, promote it to the default and drop the per-bundle copies."""
    for e in project.entries.values():
        if e.overrides and not e.translation and len(set(e.overrides.values())) == 1:
            e.translation = next(iter(e.overrides.values()))
            e.overrides.clear()
