"""Turn backup bundles + a project into localized bundles, size-unchanged.

Extraction reads the backup set and fills a project's source strings; building
writes the project's translations into the chosen slot of every bundle that has
both the slot locale and a donor to borrow space from.  Every build verifies
the result parses back to exactly what went in and that nothing outside the
locale region or the resource directory changed.
"""
import hashlib
import os

from . import kzb


def _app_of(filename):
    name = filename[:-4] if filename.endswith('.kzb') else filename
    if name.startswith('common-'):
        return name[len('common-'):]
    return name.split('-', 1)[-1].split('_')[0]


def iter_bundles(backup_dir):
    for name in sorted(os.listdir(backup_dir)):
        if name.endswith('.kzb'):
            yield name, os.path.join(backup_dir, name)


def extract(backup_dir, project):
    """Fill `project.entries` from the backup bundles' slot/base/chinese text."""
    for name, path in iter_bundles(backup_dir):
        b = kzb.Bundle(open(path, 'rb').read(), name)
        slot, base = b.locale(project.slot), b.locale(project.base)
        chinese = b.locale('chinese')
        if not (slot and base and chinese):
            continue
        zh = dict(b.read_table(chinese))
        base_tbl = dict(b.read_table(base))
        for key, value in b.read_table(slot):
            if not kzb.is_text(value):
                continue
            z = kzb.strip_prefix(zh.get(key, ''))
            if z and not kzb.CJK.search(z):
                continue  # key with no distinct chinese source; skip as unmappable
            project.upsert_source(z, kzb.strip_prefix(value),
                                  kzb.strip_prefix(base_tbl.get(key, value)))
    return project


def donors_for(bundle, project):
    """Locales kept real: chinese, the base, the slot, minus the ones donated."""
    if project.donors == '*':
        keep = {'chinese', project.base}
    else:
        all_names = set(bundle.locale_names)
        keep = all_names - set(project.donors)
    keep.discard(project.slot)
    keep.add('chinese')
    return keep


def translation_index(project):
    """Three lookups, mirroring the match precedence: (zh,en) -> zh -> en."""
    by_zh, by_en = {}, {}
    for zh, e in project.entries.items():
        ru = e.get('translation')
        if not ru:
            continue
        by_zh[zh] = ru
        en = e.get('en', '')
        if en and not kzb.CJK.search(en):
            by_en.setdefault(en, ru)
    return by_zh, by_en


def build_one(path, project, report, index=None):
    name = os.path.basename(path)
    b = kzb.Bundle(open(path, 'rb').read(), name)
    if not (b.locale(project.slot) and b.locale('chinese')):
        return None
    by_zh, by_en = index or translation_index(project)
    stock = bytes(b.d)
    zh = dict(b.read_table(b.locale('chinese')))
    # the template (e.g. russian stock) seeds the slot: its styles and layout
    # numbers are kept, and its text is the fallback for untranslated strings.
    template = b.locale(project.template) or b.locale(project.base)
    seed = dict(b.read_table(template))
    pairs = []
    for key, value in b.read_table(b.locale(project.slot)):
        fallback = seed.get(key, value)
        if kzb.is_text(value):
            z = kzb.strip_prefix(zh.get(key, ''))
            en = kzb.strip_prefix(value)
            ru = by_zh.get(z) or by_en.get(en)
            if ru:
                pairs.append((key, kzb.TEXT_PREFIX + ru))
                continue
            if kzb.CJK.search(kzb.strip_prefix(fallback)):
                report['untranslated'].add(z or en)
            pairs.append((key, fallback))
        else:
            pairs.append((key, fallback))
    start, end = b.region()
    keep = donors_for(b, project)
    alias = 'neutral' if 'neutral' in b.locale_names else next(iter(keep))
    free = b.repack({project.slot: pairs}, keep=keep | {project.base}, alias_to=alias)
    _verify(b, stock, {project.slot: pairs}, start, end, name)
    return bytes(b.d), free, len(pairs)


def _verify(b, stock, tables, start, end, name):
    assert len(b.d) == len(stock), '%s: size changed' % name
    for locale_name, pairs in tables.items():
        assert b.read_table(b.locale(locale_name)) == pairs, '%s: %s mismatch' % (name, locale_name)
    recs = sorted(l.rec for l in b.locales)
    lo, hi = recs[0], recs[-1] + 32
    cur = bytes(b.d)
    chunk = 1 << 16
    for i in range(0, len(stock), chunk):
        a, c = stock[i:i + chunk], cur[i:i + chunk]
        if a == c:
            continue
        for j in range(len(a)):
            p = i + j
            if a[j] != c[j] and not (start <= p < end or lo <= p < hi):
                raise AssertionError('%s: byte 0x%x changed outside locale data' % (name, p))


def build(backup_dir, project, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    report = {'untranslated': set(), 'bundles': {}}
    index = translation_index(project)
    for name, path in iter_bundles(backup_dir):
        res = build_one(path, project, report, index)
        if res is None:
            continue
        data, free, n = res
        open(os.path.join(out_dir, name), 'wb').write(data)
        report['bundles'][name] = {
            'md5': hashlib.md5(data).hexdigest(), 'size': len(data), 'pairs': n, 'free': free,
        }
    return report
