"""Theme view over a project + backup, so the UI can show one tab per theme.

A theme is a group of bundles (``0`` = gauge_normal/point_normal/light, …,
``common`` = the shared bundles).  Editing in a theme tab writes a per-bundle
override for exactly that theme's bundles; the "Common" scope edits the default
translation that fills every theme.  Stock text comes from the read-only backup
so the UI can mark which places are edited.
"""
import os

from . import kzb
from .build import bundle_id, iter_bundles

COMMON = 'common'


def theme_of(backup_name):
    return COMMON if backup_name.startswith('common-') else backup_name.split('-', 1)[0]


class ThemeIndex:
    """Which bundles and text places belong to each theme, built from backup."""

    def __init__(self, backup_dir, slot='english', template='russian'):
        self.backup_dir = backup_dir
        self.slot = slot
        self.themes = {}                     # theme -> [bundle_id, ...]
        self.keys = {}                       # theme -> {key, ...}
        self.stock = {}                      # bundle_id -> {key: stock-template text}
        self.source = {}                     # key -> (zh, en) for display
        self._paths = {}                     # bundle_id -> backup path
        self._langs = set()                  # locale names available in bundles
        for name, path in iter_bundles(backup_dir):
            b = kzb.Bundle(open(path, 'rb').read(), name)
            if not b.locale(slot):
                continue
            th, bid = theme_of(name), bundle_id(name)
            self.themes.setdefault(th, []).append(bid)
            self._paths[bid] = path
            self._langs.update(b.locale_names)
            tpl = b.locale(template) or b.locale(slot)
            self.stock[bid] = {k: kzb.strip_prefix(v) for k, v in b.read_table(tpl)}
            zh = {k: kzb.strip_prefix(v) for k, v in b.read_table(b.locale('chinese'))} \
                if b.locale('chinese') else {}
            for key, value in b.read_table(b.locale(slot)):
                if not kzb.is_text(value):
                    continue
                self.keys.setdefault(th, set()).add(key)
                self.source.setdefault(key, (zh.get(key, ''), kzb.strip_prefix(value)))

    def languages(self):
        """Locale names present in the bundles, for the "fill from" picker."""
        skip = {'neutral'}
        return sorted(n for n in self._langs if n not in skip)

    def fill_from_language(self, project, lang, theme=None, only_empty=True):
        """Seed the translation column from a stock language in the bundles.

        theme=None fills the default translation; a theme id fills that theme's
        override.  With only_empty, existing values are kept.  Returns a count.
        """
        bids = self.bundles_of(theme) if theme else list(self._paths)
        filled = 0
        for bid in bids:
            path = self._paths.get(bid)
            if not path:
                continue
            b = kzb.Bundle(open(path, 'rb').read(), bid)
            loc = b.locale(lang)
            if loc is None:
                continue
            for key, value in b.read_table(loc):
                if not kzb.is_text(value) or key not in project.entries:
                    continue
                text = kzb.strip_prefix(value)
                if theme:
                    cur, _ = self.effective(project, key, theme)
                    if only_empty and cur:
                        continue
                    self.set_theme_text(project, key, theme, text)
                else:
                    if only_empty and project.entries[key].translation:
                        continue
                    project.entries[key].translation = text
                filled += 1
        return filled

    def theme_order(self):
        """Common first, then numeric themes in order."""
        nums = sorted((t for t in self.themes if t != COMMON), key=lambda x: int(x))
        return ([COMMON] if COMMON in self.themes else []) + nums

    def bundles_of(self, theme):
        return self.themes.get(theme, [])

    def places(self, theme):
        return sorted(self.keys.get(theme, ()))

    # --- effective text per scope ----------------------------------------

    def effective(self, project, key, theme):
        """The text that will build for this place in this theme.

        Returns (text, mixed): `mixed` is True when the theme's bundles would
        get different text (some overridden, some not).
        """
        e = project.entry(key)
        if e is None:
            return '', False
        vals = set()
        for bid in self.bundles_of(theme):
            if key in self.stock.get(bid, {}):
                vals.add(e.for_bundle(bid))
        if not vals:
            return e.translation, False
        if len(vals) == 1:
            return next(iter(vals)), False
        return e.translation, True

    def set_theme_text(self, project, key, theme, text):
        """Set the place's text for a whole theme (override per bundle)."""
        e = project.entries.get(key) or project.set_translation(key, '') or project.entry(key)
        default = e.translation
        for bid in self.bundles_of(theme):
            if key not in self.stock.get(bid, {}):
                continue
            if text == default:
                e.overrides.pop(bid, None)
            else:
                e.overrides[bid] = text

    def set_default_text(self, project, key, text):
        project.set_translation(key, text)

    # --- status for highlighting -----------------------------------------

    def stock_text(self, key, theme):
        for bid in self.bundles_of(theme):
            if key in self.stock.get(bid, {}):
                return self.stock[bid][key]
        return ''

    def is_edited(self, project, key, theme):
        """True if the effective text differs from the stock template text."""
        text, _ = self.effective(project, key, theme)
        return bool(text) and text != self.stock_text(key, theme)

    def is_cjk(self, text):
        return bool(kzb.CJK.search(text))
