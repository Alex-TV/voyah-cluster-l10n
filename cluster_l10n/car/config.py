"""Connection settings for reaching the QNX cluster through the head unit.

The cluster's sshd is only reachable from the Android head unit (MM); the tool
forwards a local port to it over adb + a `toybox nc` relay on MM.  Every value
has a default that matches the H97C but can be overridden (UI settings / env).
"""
import os
import shutil


class CarConfig:
    def __init__(self, **kw):
        g = kw.get
        #: adb executable; found on PATH or under ANDROID_HOME if not given.
        self.adb = g('adb') or _find_adb()
        #: QNX guest address on the MM-side network, and its sshd port.
        self.qnx_ip = g('qnx_ip', '172.16.104.41')
        self.qnx_ssh_port = int(g('qnx_ssh_port', 22))
        #: local port forwarded to the guest's sshd.
        self.local_port = int(g('local_port', 2222))
        self.user = g('user', 'root')
        #: private key authorized for root on the guest.
        self.key_path = g('key_path') or os.path.expanduser('~/.ssh/id_ed25519_qnx')
        #: on-guest layout (matches device/devtest.sh).
        self.patches_dir = g('patches_dir', '/var/patches')
        self.theme_dir = g('theme_dir', '/usr/share/theme')
        self.pristine_dir = g('pristine_dir', '/var/stock_pristine')
        self.hook_path = g('hook_path', '/var/devtest.sh')
        self.authorized_keys = g('authorized_keys', '/var/authorized_keys')
        self.connect_timeout = int(g('connect_timeout', 20))


def _find_adb():
    exe = 'adb.exe' if os.name == 'nt' else 'adb'
    found = shutil.which('adb') or shutil.which(exe)
    if found:
        return found
    home = os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT')
    if home:
        cand = os.path.join(home, 'platform-tools', exe)
        if os.path.exists(cand):
            return cand
    return 'adb'
