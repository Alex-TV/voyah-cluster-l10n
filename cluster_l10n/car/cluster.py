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


#: bytes of a bundle's start that are enough to hold its resource directory.
DIR_PREFIX = 128 * 1024


def read_live_slot(conn, remote_path, slot):
    """Read one locale table from a live bundle without downloading all of it.

    Fetches the directory prefix, locates the slot table's byte range, and
    fetches only that range — a few hundred KB instead of tens of MB.
    """
    size = conn.file_size(remote_path)
    prefix = conn.get_range(remote_path, 0, min(size, DIR_PREFIX))
    dirb = kzb.Bundle(prefix, remote_path, full=False)
    loc = dirb.locale(slot)
    if loc is None:
        return None
    span = loc.size if dirb.kzbf else loc.size + 4
    if loc.off + span <= len(prefix):
        table = prefix[loc.off:loc.off + span]
    else:
        table = conn.get_range(remote_path, loc.off, span)
    buf = bytearray(size)
    buf[:len(prefix)] = prefix
    buf[loc.off:loc.off + len(table)] = table
    b = kzb.Bundle(buf, remote_path)
    return b.read_table(b.locale(slot))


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

    def backup(self, backup_dir, names=None, progress=None):
        """Pull the pristine originals into `backup_dir` (read-only reference).

        Pulls from /var/stock_pristine, which holds the untouched bundles even
        when the live theme files are already patched.  Files already present
        with a matching md5 are not transferred again.
        """
        if not self.has_pristine():
            raise CarError('cluster has no pristine originals (%s is empty); cannot '
                           'make a trustworthy backup' % self.cfg.pristine_dir)
        os.makedirs(backup_dir, exist_ok=True)
        out, _, _ = self.conn.run('ls %s/*.kzb' % _q(self.cfg.pristine_dir))
        remotes = [r for r in out.split() if not names or posixpath.basename(r) in names]
        pulled = []
        for i, remote in enumerate(remotes, 1):
            base = posixpath.basename(remote)       # already prefixed (0-gauge_normal.kzb)
            if progress:
                progress('скачиваю %d/%d: %s' % (i, len(remotes), base))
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

    def pull_current(self, backup_dir, project, built_dir=None, progress=None):
        """Load the translations currently on the cluster into `project`.

        Reads only each live bundle's slot table (a few hundred KB per bundle,
        not the whole file) and records, per place, the text that differs from
        the stock template as that bundle's value.  Requires the stock backup
        so a modification can be told from an original.
        """
        from ..core.build import bundle_id
        if not _has_backup(backup_dir):
            raise CarError('no stock backup in %s — capture a backup first, otherwise '
                           'the current state cannot be told apart from the originals'
                           % backup_dir)
        bundles = [(n, p) for n, p in iter_bundles(backup_dir)
                   if kzb.Bundle(open(p, 'rb').read(), n).locale(project.slot)]
        loaded = 0
        for i, (name, path) in enumerate(bundles, 1):
            if progress:
                progress('читаю %d/%d: %s' % (i, len(bundles), name))
            stock = kzb.Bundle(open(path, 'rb').read(), name)
            remote = theme_path(self.cfg, name)
            if not self.conn.exists(remote):
                continue
            live_pairs = read_live_slot(self.conn, remote, project.slot)
            if live_pairs is None:
                continue
            ru_stock = dict(stock.read_table(stock.locale(project.template))) \
                if stock.locale(project.template) else {}
            bid = bundle_id(name)
            for key, value in live_pairs:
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

    # --- install / restore ------------------------------------------------

    def install(self, built_dir, names=None, restart=True, progress=None):
        """Stage built bundles in /var/patches and copy them into the themes.

        Bundles whose live copy already matches the built one are skipped, so a
        repeat install transfers nothing.  `progress` is called with a line per
        bundle so a dialog can show what is happening.
        """
        if not self.access_ok():
            raise CarError('no boot hook / key on the cluster; run access setup first')
        files = [n for n in sorted(os.listdir(built_dir))
                 if n.endswith('.kzb') and not (names and n not in names)]
        self.conn.run('mount -u -o rw /')
        staged, sent = [], 0
        for i, name in enumerate(files, 1):
            data = open(os.path.join(built_dir, name), 'rb').read()
            want = _md5(data)
            if self.live_md5(name) == want:
                if progress:
                    progress('уже установлено %d/%d: %s' % (i, len(files), name))
                staged.append(name)
                continue
            # SAFETY: never install a bundle of a different size than the one
            # it replaces — the .kzb format uses absolute offsets, so a size
            # change breaks the cluster.
            tp = theme_path(self.cfg, name)
            if self.conn.exists(tp) and self.conn.file_size(tp) != len(data):
                raise CarError('%s has a different size than the cluster original — '
                               'refusing to install (would break the cluster)' % name)
            if progress:
                progress('загружаю %d/%d: %s' % (i, len(files), name))
            pp = patch_path(self.cfg, name)
            self.conn.run('mkdir -p %s' % _q(posixpath.dirname(pp)))
            self.conn.put_bytes(data, pp)
            if self.live_md5_of(pp) != want:
                raise CarError('upload of %s verified wrong' % name)
            self.conn.run('cp -f %s %s' % (_q(pp), _q(theme_path(self.cfg, name))))
            staged.append(name)
            sent += 1
        self.conn.run('sync')
        if restart and sent:
            if progress:
                progress('перезапускаю приложения приборки…')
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
