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
        #: adb executable; a given path is used only if it is a real file,
        #: otherwise (empty, or a stale folder path) adb is auto-discovered.
        self.adb = _resolve_adb(g('adb'))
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


def _resolve_adb(given):
    if given:
        if os.path.isfile(given):
            return given
        if os.path.isdir(given):                      # a folder: look inside it
            exe = 'adb.exe' if os.name == 'nt' else 'adb'
            for sub in (exe, os.path.join('platform-tools', exe)):
                cand = os.path.join(given, sub)
                if os.path.isfile(cand):
                    return cand
    return _find_adb()


def _find_adb():
    exe = 'adb.exe' if os.name == 'nt' else 'adb'
    found = shutil.which('adb') or shutil.which(exe)
    if found:
        return found
    for cand in _adb_candidates(exe):
        if cand and os.path.isfile(cand):
            return cand
    return 'adb'


def _adb_candidates(exe):
    """Standard SDK locations, so the GUI finds adb without ANDROID_HOME set."""
    roots = [os.environ.get('ANDROID_HOME'), os.environ.get('ANDROID_SDK_ROOT')]
    home = os.path.expanduser('~')
    if os.name == 'nt':
        roots.append(os.path.join(os.environ.get('LOCALAPPDATA',
                     os.path.join(home, 'AppData', 'Local')), 'Android', 'Sdk'))
    else:
        roots += [os.path.join(home, 'Library', 'Android', 'sdk'),  # macOS
                  os.path.join(home, 'Android', 'Sdk'),              # Linux
                  '/usr/local/share/android-sdk']
    return [os.path.join(r, 'platform-tools', exe) for r in roots if r]
