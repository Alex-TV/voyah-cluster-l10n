import pytest

from cluster_l10n.core import kzb
from cluster_l10n.core.build import build, extract
from cluster_l10n.core.project import Project


@pytest.fixture
def project(backup_dir):
    p = Project({'slot': 'english', 'base': 'english', 'template': 'russian', 'donors': '*'})
    return extract(backup_dir, p)


def test_extract_keys_by_place(project):
    # places, not collapsed by source: the abbreviated _列 variant is its own key
    assert len(project.entries) > 500
    assert any(k.endswith('_列') for k in project.entries)
    e = next((e for e in project.entries.values() if e.en == 'Charging'), None)
    assert e is not None and e.zh


def test_build_untranslated_keeps_stock_and_size(tmp_path, backup_dir, project):
    report = build(backup_dir, project, str(tmp_path))
    assert report['bundles']
    for name, meta in report['bundles'].items():
        assert meta['size'] == len(open(backup_dir + '/' + name, 'rb').read())


def test_build_applies_translation_to_exact_place(tmp_path, backup_dir, project):
    # translate one place; only that key changes, the rest fall back to stock
    key = next(k for k, e in project.entries.items() if e.en == 'Charging')
    project.set_translation(key, 'Зарядка')
    build(backup_dir, project, str(tmp_path))
    out = tmp_path / 'common-kanzi-hmi-ignoffstate.kzb'
    if not out.exists():
        pytest.skip('ignoffstate not in backup')
    b = kzb.Bundle(open(out, 'rb').read())
    slot = dict(b.read_table(b.locale('english')))
    assert slot[key] == 'res-text:///Зарядка'


def test_empty_project_reproduces_template_text(tmp_path, backup_dir):
    """With nothing translated, the slot shows the template (russian) text."""
    p = Project({'slot': 'english', 'template': 'russian', 'donors': '*'})
    extract(backup_dir, p)
    build(backup_dir, p, str(tmp_path))
    b = kzb.Bundle(open(tmp_path / '0-gauge_normal.kzb', 'rb').read())
    stock = kzb.Bundle(open(backup_dir + '/0-gauge_normal.kzb', 'rb').read())
    slot = dict(b.read_table(b.locale('english')))
    ru = dict(stock.read_table(stock.locale('russian')))
    # every text place now carries its stock russian value (per place)
    for key, value in slot.items():
        if kzb.is_text(value):
            assert value == ru.get(key, value)
