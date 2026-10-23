"""An in-memory stand-in for a Connection, serving a dict of remote files.

Lets the car-layer logic (status, pull_current, install, restore) be tested
without a real cluster.
"""
import hashlib
import posixpath

from cluster_l10n.car.config import CarConfig


class FakeConn:
    def __init__(self, files=None):
        self.cfg = CarConfig(adb='adb', key_path='x')
        self.files = dict(files or {})     # remote path -> bytes
        self.commands = []

    # file ops
    def get_bytes(self, path):
        return self.files[path]

    def file_size(self, path):
        return len(self.files[path])

    def get_range(self, path, offset, length):
        return self.files[path][offset:offset + length]

    def put_bytes(self, data, path):
        self.files[path] = bytes(data)

    def exists(self, path):
        return path in self.files or any(k.startswith(path.rstrip('/') + '/') for k in self.files)

    # command shim: understands just enough shell for the car layer
    def run(self, command, check=True):
        self.commands.append(command)
        if command.startswith('md5 '):
            path = _unq(command.split(' ', 1)[1].split(' 2>')[0])
            if path in self.files:
                return '%s %s\n' % (hashlib.md5(self.files[path]).hexdigest(), path), '', 0
            return '', '', 1
        if 'ls ' in command and '/*.kzb' in command and 'wc -l' in command:
            d = _unq(command.split('ls ', 1)[1].split('/*.kzb')[0])
            n = sum(1 for k in self.files if k.startswith(d + '/') and k.endswith('.kzb'))
            return '%d\n' % n, '', 0
        if command.startswith('ls ') and command.endswith('.kzb'):
            d = _unq(command[3:].rsplit('/*.kzb', 1)[0])
            hits = sorted(k for k in self.files if k.startswith(d + '/') and k.endswith('.kzb'))
            return '\n'.join(hits) + '\n', '', 0
        if command.startswith('cp -f '):
            src, dst = (_unq(x) for x in command[len('cp -f '):].split(' ', 1))
            self.files[dst] = self.files[src]
            return '', '', 0
        if command.startswith('rm -rf ') or command.startswith('rm -f '):
            arg = command.split(' ', 2)[2].split(' 2>')[0]
            target = arg.replace("'", '').replace('\\', '').rstrip('/*')  # shell-ish glob
            for k in [k for k in self.files if k == target or k.startswith(target + '/')]:
                del self.files[k]
            return '', '', 0
        if command.startswith('sh ') and 'rollback' in command:
            return '', '', 0
        # mount, mkdir, sync, slay, test -e handled trivially
        return '', '', 0


def _unq(s):
    s = s.strip()
    if s.startswith("'") and s.endswith("'"):
        return s[1:-1].replace("'\\''", "'")
    return s
