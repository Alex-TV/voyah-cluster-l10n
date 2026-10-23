"""Bring up the adb->MM->QNX tunnel and run ssh/scp over it with paramiko.

The tunnel (adb forward + a `toybox nc` relay on MM) dies whenever MM reboots,
so `Connection` re-raises it on connect.  paramiko keeps the tool dependency on
a system ssh/scp out of the picture, so it works the same on every OS.
"""
import subprocess

import paramiko

from .config import CarConfig


class CarError(Exception):
    pass


class Connection:
    def __init__(self, config=None):
        self.cfg = config or CarConfig()
        self._ssh = None

    # --- adb / tunnel -----------------------------------------------------

    def _adb(self, *args, check=True, timeout=30):
        try:
            r = subprocess.run([self.cfg.adb, *args], capture_output=True,
                               text=True, timeout=timeout)
        except FileNotFoundError:
            raise CarError('adb not found (%s); set its path in Настройки' % self.cfg.adb)
        except PermissionError:
            raise CarError('cannot run adb at %s (отказано в доступе); check the path '
                           'in Настройки points to adb, not a folder' % self.cfg.adb)
        if check and r.returncode != 0:
            raise CarError('adb %s failed: %s' % (' '.join(args), r.stderr.strip()))
        return r.stdout

    def head_unit_online(self):
        return any(line.endswith('\tdevice')
                   for line in self._adb('devices').splitlines()[1:])

    def raise_tunnel(self):
        """Start the MM-side relay and forward the local port to the guest."""
        if not self.head_unit_online():
            raise CarError('head unit (MM) not visible to adb — is it powered/connected?')
        c = self.cfg
        relay = ('setsid nohup toybox nc -L -p %d toybox nc %s %d >/dev/null 2>&1 &'
                 % (c.local_port, c.qnx_ip, c.qnx_ssh_port))
        self._adb('shell', relay)
        self._adb('forward', 'tcp:%d' % c.local_port, 'tcp:%d' % c.local_port)

    # --- ssh --------------------------------------------------------------

    def connect(self):
        self.raise_tunnel()
        cli = paramiko.SSHClient()
        cli.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        try:
            cli.connect('127.0.0.1', port=self.cfg.local_port, username=self.cfg.user,
                        key_filename=self.cfg.key_path, timeout=self.cfg.connect_timeout,
                        allow_agent=False, look_for_keys=False)
        except Exception as e:
            raise CarError('ssh to the cluster failed: %s' % e)
        self._ssh = cli
        return self

    def close(self):
        if self._ssh:
            self._ssh.close()
            self._ssh = None

    def __enter__(self):
        return self.connect()

    def __exit__(self, *exc):
        self.close()

    # --- commands and files ----------------------------------------------

    def run(self, command, check=True):
        if not self._ssh:
            raise CarError('not connected')
        stdin, stdout, stderr = self._ssh.exec_command(command, timeout=120)
        out = stdout.read().decode('utf-8', 'replace')
        err = stderr.read().decode('utf-8', 'replace')
        rc = stdout.channel.recv_exit_status()
        if check and rc != 0:
            raise CarError('remote command failed (%d): %s\n%s' % (rc, command, err.strip()))
        return out, err, rc

    def _sftp(self):
        return self._ssh.open_sftp()

    def get_bytes(self, remote_path):
        sftp = self._sftp()
        try:
            with sftp.open(remote_path, 'rb') as f:
                return f.read()
        finally:
            sftp.close()

    def file_size(self, remote_path):
        sftp = self._sftp()
        try:
            return sftp.stat(remote_path).st_size
        finally:
            sftp.close()

    def get_range(self, remote_path, offset, length):
        sftp = self._sftp()
        try:
            with sftp.open(remote_path, 'rb') as f:
                f.seek(offset)
                return f.read(length)
        finally:
            sftp.close()

    def put_bytes(self, data, remote_path):
        sftp = self._sftp()
        try:
            with sftp.open(remote_path, 'wb') as f:
                f.write(data)
        finally:
            sftp.close()

    def exists(self, remote_path):
        _, _, rc = self.run('test -e %s' % _q(remote_path), check=False)
        return rc == 0


def _q(path):
    return "'" + path.replace("'", "'\\''") + "'"
