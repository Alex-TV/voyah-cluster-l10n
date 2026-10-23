import pytest

from cluster_l10n.core import kzb
from cluster_l10n.core.build import build, extract
from cluster_l10n.core.project import Project


@pytest.fixture
def project(backup_dir):
    p = Project({'slot': 'english', 'base': 'english', 'donors': '*'})
    return extract(backup_dir, p)


def test_extract_collects_translatable_sources(project):
    assert len(project.entries) > 300
    # a well-known label is present with its english source
    hits = [z for z, e in project.entries.items() if e.get('en') == 'Charging']
    assert hits


def test_build_untranslated_keeps_stock_and_size(tmp_path, backup_dir, project):
    # leave everything untranslated: build must still succeed and keep sizes
    report = build(backup_dir, project, str(tmp_path))
    assert report['bundles']
    for name, meta in report['bundles'].items():
        src = (backup_dir + '/' + name)
        assert meta['size'] == len(open(src, 'rb').read())


def test_build_applies_translation_into_slot(tmp_path, backup_dir, project):
    # translate one string and confirm it lands in the english slot
    zh = next(z for z, e in project.entries.items() if e.get('en') == 'Charging')
    project.set_translation(zh, 'Зарядка')
    build(backup_dir, project, str(tmp_path))
    out = tmp_path / 'common-kanzi-hmi-ignoffstate.kzb'
    if not out.exists():
        pytest.skip('ignoffstate not in backup')
    b = kzb.Bundle(open(out, 'rb').read())
    vals = dict(b.read_table(b.locale('english')))
    assert any(v == 'res-text:///Зарядка' for v in vals.values())
