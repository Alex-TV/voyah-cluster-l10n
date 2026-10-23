"""The translation project: a single JSON file the tool reads, edits and builds.

It never stores bundle bytes.  Strings are keyed by the Chinese source text
(stable across every theme), so one entry localizes the same label wherever it
appears.  The backup bundles stay read-only; the project only references them.
"""
import json

SCHEMA = 1


class Project:
    def __init__(self, data=None):
        data = data or {}
        self.name = data.get('name', 'Cluster localization')
        #: which Kanzi locale the cluster actually requests and we overwrite.
        self.slot = data.get('slot', 'english')
        #: locale whose text is shown next to ours as the "source" to diff.
        self.base = data.get('base', 'english')
        #: stock locale that seeds the slot: its styles/layout numbers (tuned
        #: for the target script) are kept verbatim, and its text is the
        #: fallback for strings left untranslated.  'russian' fits cyrillic.
        self.template = data.get('template', 'russian')
        #: firmware/backup identifier the entries were extracted from.
        self.firmware = data.get('firmware', '')
        #: locale tables donated for space; '*' means every unused locale.
        self.donors = data.get('donors', '*')
        #: entries keyed by zh source: {zh: {en, base, translation, note}}
        self.entries = {k: dict(v) for k, v in data.get('entries', {}).items()}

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
            'entries': self.entries,
        }

    # --- editing ----------------------------------------------------------

    def translation(self, zh):
        e = self.entries.get(zh)
        return e.get('translation', '') if e else ''

    def set_translation(self, zh, value):
        self.entries.setdefault(zh, {})['translation'] = value

    def upsert_source(self, zh, en, base):
        """Record/refresh the source strings for a key, keeping its translation."""
        e = self.entries.setdefault(zh, {})
        e['en'], e['base'] = en, base

    def is_translated(self, zh):
        return bool(self.translation(zh))
