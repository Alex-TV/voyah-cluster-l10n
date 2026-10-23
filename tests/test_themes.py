import pytest

from cluster_l10n.core.build import extract
from cluster_l10n.core.project import Project
from cluster_l10n.core.themes import ThemeIndex


@pytest.fixture
def idx_project(backup_dir):
    p = Project({'slot': 'english', 'base': 'english', 'template': 'russian'})
    extract(backup_dir, p)
    return ThemeIndex(backup_dir, p.slot, p.template), p


def test_theme_order_common_first(idx_project):
    idx, _ = idx_project
    order = idx.theme_order()
    assert order and order[0] == 'common'
    assert all(t == 'common' or t.isdigit() for t in order)


def test_default_vs_theme_override_independent(idx_project):
    idx, p = idx_project
    key = next(k for k, e in p.entries.items() if e.en == 'Charging')
    idx.set_default_text(p, key, 'DEF')
    idx.set_theme_text(p, key, '0', 'T0')
    assert idx.effective(p, key, '0') == ('T0', False)
    other = next(t for t in idx.theme_order() if t not in ('0', 'common') and key in idx.keys[t])
    assert idx.effective(p, key, other) == ('DEF', False)


def test_theme_text_equal_to_default_clears_override(idx_project):
    idx, p = idx_project
    key = next(k for k, e in p.entries.items() if e.en == 'Charging')
    idx.set_default_text(p, key, 'SAME')
    idx.set_theme_text(p, key, '0', 'OTHER')
    assert p.entries[key].overrides
    idx.set_theme_text(p, key, '0', 'SAME')      # back to default -> no override
    assert not p.entries[key].overrides


def test_edited_flag_tracks_stock(idx_project):
    idx, p = idx_project
    key = next(k for k, e in p.entries.items() if e.en == 'Charging')
    theme = next(t for t in idx.theme_order() if key in idx.keys.get(t, ()))
    idx.set_default_text(p, key, idx.stock_text(key, theme))
    assert not idx.is_edited(p, key, theme)
    idx.set_default_text(p, key, 'ДРУГОЕ')
    assert idx.is_edited(p, key, theme)
