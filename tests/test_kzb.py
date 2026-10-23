import os

import pytest

from cluster_l10n.core import kzb
from conftest import backup_bundles

BUNDLES = backup_bundles()
pytestmark = pytest.mark.skipif(not BUNDLES, reason='no backup bundles')


@pytest.fixture(params=BUNDLES, ids=os.path.basename)
def bundle_path(request):
    return request.param


def test_tables_roundtrip_exactly(bundle_path):
    """Every locale table re-serializes to the exact stock bytes."""
    b = kzb.Bundle(open(bundle_path, 'rb').read(), os.path.basename(bundle_path))
    if not b.locales:
        pytest.skip('no locales')
    for loc in b.locales:
        blob, size = b.build_table(b.read_table(loc))
        assert blob == bytes(b.d[loc.off:loc.off + len(blob)])
        assert size == loc.size
        assert len(blob) == b.table_span(loc)


def test_region_is_contiguous(bundle_path):
    b = kzb.Bundle(open(bundle_path, 'rb').read())
    if not b.locale('english'):
        pytest.skip('no english locale')
    start, end = b.region()  # asserts contiguity internally
    assert end > start


def test_repack_noop_preserves_tables_and_size(bundle_path):
    """Repacking english/chinese unchanged keeps all tables readable, same size."""
    b = kzb.Bundle(open(bundle_path, 'rb').read())
    if not (b.locale('english') and b.locale('chinese') and b.locale('neutral')):
        pytest.skip('needs english+chinese+neutral')
    size = len(b.d)
    before = {n: b.read_table(b.locale(n)) for n in ('english', 'chinese')}
    free = b.repack({'english': before['english']}, keep=('chinese',), alias_to='neutral')
    assert len(b.d) == size
    assert free >= 0
    for n, pairs in before.items():
        assert b.read_table(b.locale(n)) == pairs


def test_slot_swap_shows_other_language(bundle_path):
    """Writing the russian table into the english slot yields russian text."""
    b = kzb.Bundle(open(bundle_path, 'rb').read())
    if not (b.locale('russian') and b.locale('english') and b.locale('neutral')):
        pytest.skip('needs russian')
    ru = b.read_table(b.locale('russian'))
    b.repack({'english': ru}, keep=('chinese',), alias_to='neutral')
    assert b.read_table(b.locale('english')) == ru
