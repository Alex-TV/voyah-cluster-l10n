"""The translation project: a single JSON file the tool reads, edits and builds.

Entries are keyed by the bundle **key-ID** — the identifier the firmware gives
each on-screen place (``制动液位低``, ``3422_1``, ``制动液位低_列``).  Keying by
place is exact: the same message shown full-size and in a narrow ``_列`` column
stays two editable entries, so an abbreviated variant is never lost.

Each place carries a default ``translation`` that fills every theme, plus
optional per-bundle ``overrides`` ({bundle: text}) for the themes whose widget
is a different width or position and needs its own wording or line wrapping.
The UI groups bundles by theme.  The project never stores bundle bytes; the
read-only backup provides them.
"""
import json

SCHEMA = 3


class Entry:
    __slots__ = ('zh', 'en', 'base', 'translation', 'overrides', 'note', 'apps')

    def __init__(self, d=None):
        d = d or {}
        self.zh = d.get('zh', '')
        self.en = d.get('en', '')
        self.base = d.get('base', '')
        self.translation = d.get('translation', '')
        #: per-bundle translation overrides, {bundle-id: text}.
        self.overrides = dict(d.get('overrides', {}))
        self.note = d.get('note', '')
        self.apps = list(d.get('apps', []))

    def for_bundle(self, bundle):
        """The text to use in `bundle`: its override, else the default."""
        return self.overrides.get(bundle) or self.translation

    def to_dict(self):
        out = {'zh': self.zh, 'en': self.en, 'base': self.base,
               'translation': self.translation}
        if self.overrides:
            out['overrides'] = dict(sorted(self.overrides.items()))
        if self.note:
            out['note'] = self.note
        if self.apps:
            out['apps'] = self.apps
        return out


class Project:
    def __init__(self, data=None):
        data = data or {}
        self.name = data.get('name', 'Cluster localization')
        #: Kanzi locale the cluster actually requests and we overwrite.
        self.slot = data.get('slot', 'english')
        #: locale whose text is shown as the "source" to translate from.
        self.base = data.get('base', 'english')
        #: stock locale that seeds the slot: its styles/layout numbers (tuned
        #: for the target script) are kept, and its text is the fallback for
        #: any place left untranslated.  'russian' fits cyrillic targets.
        self.template = data.get('template', 'russian')
        #: firmware/backup identifier the entries were extracted from.
        self.firmware = data.get('firmware', '')
        #: locale tables donated for space; '*' means every unused locale.
        self.donors = data.get('donors', '*')
        #: entries keyed by bundle key-ID.
        self.entries = {k: Entry(v) for k, v in data.get('entries', {}).items()}

    # --- serialization ----------------------------------------------------

    @classmethod
    def load(cls, path):
        with open(path, encoding='utf-8') as f:
            return cls(json.load(f))

    def save(self, path):
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=1)
            f.write('\n')

    def to_dict(self):
        return {
            'schema': SCHEMA,
            'name': self.name,
            'slot': self.slot,
            'base': self.base,
            'template': self.template,
            'firmware': self.firmware,
            'donors': self.donors,
            'entries': {k: e.to_dict() for k, e in self.entries.items()},
        }

    # --- editing ----------------------------------------------------------

    def entry(self, key):
        return self.entries.get(key)

    def translation(self, key, bundle=None):
        e = self.entries.get(key)
        if not e:
            return ''
        return e.for_bundle(bundle) if bundle else e.translation

    def set_translation(self, key, value, bundle=None):
        e = self.entries.setdefault(key, Entry())
        if bundle:
            if value:
                e.overrides[bundle] = value
            else:
                e.overrides.pop(bundle, None)
        else:
            e.translation = value

    def upsert_source(self, key, zh, en, base, app=None):
        """Record/refresh a place's source strings, keeping its translation."""
        e = self.entries.setdefault(key, Entry())
        e.zh, e.en, e.base = zh, en, base
        if app and app not in e.apps:
            e.apps.append(app)

    def is_translated(self, key):
        return bool(self.translation(key))
