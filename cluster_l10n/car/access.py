"""Ensure we have a working root key on the cluster and the boot hook in place.

If a key pair is missing locally it is generated; the public key is authorized
for root and the boot hook (device/devtest.sh) is installed so the key and any
staged patches survive every ignition cycle.  Setting up access on a *fresh*
cluster that has no root entry yet is out of scope here (that first foothold is
the separate, experimental step documented in docs/QNX_ACCESS.md); this assumes
root ssh already works, which is the normal state after the first setup.
"""
import os

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519


def ensure_keypair(key_path):
    """Create an ed25519 key pair at key_path (+.pub) if absent; return pubkey."""
    pub_path = key_path + '.pub'
    if os.path.exists(key_path) and os.path.exists(pub_path):
        return open(pub_path, encoding='utf-8').read().strip()
    os.makedirs(os.path.dirname(key_path) or '.', exist_ok=True)
    key = ed25519.Ed25519PrivateKey.generate()
    priv = key.private_bytes(serialization.Encoding.PEM,
                             serialization.PrivateFormat.OpenSSH,
                             serialization.NoEncryption())
    pub = key.public_key().public_bytes(serialization.Encoding.OpenSSH,
                                        serialization.PublicFormat.OpenSSH)
    pub_line = pub.decode() + ' cluster_l10n'
    with open(key_path, 'wb') as f:
        f.write(priv)
    try:
        os.chmod(key_path, 0o600)
    except OSError:
        pass
    with open(pub_path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(pub_line + '\n')
    return pub_line


# the boot hook installed on the cluster, kept next to this package.
HOOK_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), 'device', 'devtest.sh')
ROLLBACK_FILE = os.path.join(os.path.dirname(HOOK_FILE), 'rollback.sh')


def install_access(cluster, pub_line):
    """Authorize the key for root and install the boot hook + rollback script.

    Requires an already-working root ssh session (cluster.conn connected).
    """
    conn, cfg = cluster.conn, cluster.conn.cfg
    conn.run('mount -u -o rw /')
    conn.put_bytes((pub_line + '\n').encode(), cfg.authorized_keys)
    conn.run('mkdir -p /root/.ssh')
    conn.run('cp -f %s /root/.ssh/authorized_keys' % _q(cfg.authorized_keys))
    conn.run('chmod 700 /root/.ssh; chmod 600 /root/.ssh/authorized_keys')
    if os.path.exists(HOOK_FILE):
        conn.put_bytes(open(HOOK_FILE, 'rb').read().replace(b'\r\n', b'\n'), cfg.hook_path)
        conn.run('chmod 755 %s' % _q(cfg.hook_path))
    if os.path.exists(ROLLBACK_FILE):
        rb = os.path.join(os.path.dirname(cfg.hook_path), 'rollback.sh')
        conn.put_bytes(open(ROLLBACK_FILE, 'rb').read().replace(b'\r\n', b'\n'), rb)
        conn.run('chmod 755 %s' % _q(rb))
    conn.run('sync')


def _q(path):
    return "'" + path.replace("'", "'\\''") + "'"
