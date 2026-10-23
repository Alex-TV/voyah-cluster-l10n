import os

import pytest

from cluster_l10n.car.cluster import Cluster, patch_path, theme_path
from cluster_l10n.car.connection import CarError
from cluster_l10n.core.build import build, extract, iter_bundles
from cluster_l10n.core.project import Project
from fakecar import FakeConn


def _stock_project(backup_dir):
    p = Project({'slot': 'english', 'base': 'english', 'template': 'russian'})
    return extract(backup_dir, p)


def _cluster_with_stock(backup_dir, cfg_files=True):
    """A fake cluster whose theme + pristine dirs hold the stock bundles."""
    conn = FakeConn()
    for name, path in iter_bundles(backup_dir):
        data = open(path, 'rb').read()
        conn.files[theme_path(conn.cfg, name)] = data
        conn.files[conn.cfg.pristine_dir + '/' + name] = data
    if cfg_files:
        conn.files[conn.cfg.hook_path] = b'#!/bin/sh\n'
        conn.files[conn.cfg.authorized_keys] = b'ssh-ed25519 x\n'
    return conn, Cluster(conn)


def test_status_labels_stock(backup_dir):
    conn, cl = _cluster_with_stock(backup_dir)
    rows = cl.status(backup_dir)
    assert rows and all(r['live'] == r['stock'] for r in rows.values())


def test_backup_requires_pristine(backup_dir, tmp_path):
    conn = FakeConn()
    conn.files[conn.cfg.hook_path] = b'x'
    cl = Cluster(conn)
    with pytest.raises(CarError):
        cl.backup(str(tmp_path))


def test_install_stages_and_copies(backup_dir, tmp_path):
    project = _stock_project(backup_dir)
    key = next(k for k, e in project.entries.items() if e.en == 'Charging')
    project.set_translation(key, 'ЗАРЯД-ТЕСТ')
    out = tmp_path / 'built'
    build(backup_dir, project, str(out))
    conn, cl = _cluster_with_stock(backup_dir)
    staged = cl.install(str(out))
    assert staged
    # a built bundle is now staged in /var/patches and copied into the theme
    name = staged[0]
    assert patch_path(conn.cfg, name) in conn.files
    assert conn.files[theme_path(conn.cfg, name)] == conn.files[patch_path(conn.cfg, name)]


def test_pull_current_recovers_edits_without_download(backup_dir, tmp_path):
    # build an edited set, put it live, then pull_current from a FRESH project
    project = _stock_project(backup_dir)
    key = next(k for k, e in project.entries.items() if e.en == 'Charging')
    project.set_translation(key, 'ЖИВОЙ ТЕКСТ')
    out = tmp_path / 'built'
    build(backup_dir, project, str(out))
    conn, cl = _cluster_with_stock(backup_dir)
    for name in os.listdir(out):
        conn.files[theme_path(conn.cfg, name)] = open(out / name, 'rb').read()
    fresh = _stock_project(backup_dir)
    loaded = cl.pull_current(backup_dir, fresh, built_dir=str(out))
    assert loaded > 0
    assert fresh.translation(key) == 'ЖИВОЙ ТЕКСТ' or \
        'ЖИВОЙ ТЕКСТ' in fresh.entries[key].overrides.values()


def test_restore_clears_patches(backup_dir, tmp_path):
    project = _stock_project(backup_dir)
    out = tmp_path / 'built'
    build(backup_dir, project, str(out))
    conn, cl = _cluster_with_stock(backup_dir)
    cl.install(str(out))
    assert any(k.startswith(conn.cfg.patches_dir) for k in conn.files)
    cl.restore()
    assert not any(k.startswith(conn.cfg.patches_dir + '/') for k in conn.files)


def test_restore_remove_access_deletes_hook(backup_dir, tmp_path):
    conn, cl = _cluster_with_stock(backup_dir)
    cl.restore(remove_access=True)
    assert conn.cfg.hook_path not in conn.files
    assert conn.cfg.authorized_keys not in conn.files
