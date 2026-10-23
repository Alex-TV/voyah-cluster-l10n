import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

#: read-only stock bundles captured from the car; tests skip if absent.
BACKUP_DIR = os.environ.get(
    'CLUSTER_BACKUP_DIR',
    os.path.join('D:\\', 'Projects', 'Android', 'MM', '6.11.1', 'firmware',
                 'langpack', 'stock_backup', 'all'),
)


def backup_bundles():
    if not os.path.isdir(BACKUP_DIR):
        return []
    return [os.path.join(BACKUP_DIR, f) for f in sorted(os.listdir(BACKUP_DIR))
            if f.endswith('.kzb')]


@pytest.fixture(scope='session')
def backup_dir():
    if not os.path.isdir(BACKUP_DIR):
        pytest.skip('no backup bundles at %s' % BACKUP_DIR)
    return BACKUP_DIR
