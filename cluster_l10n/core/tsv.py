"""Import/export a project as TSV (key, zh, en, translation) for external editing.

The translation column uses ``\\n`` for line breaks, matching the on-screen
wrapping of the cluster labels.  The ``key`` column is the place/key-ID the
translation belongs to.
"""
from .project import Project

ESCAPES = {'n': '\n', 't': '\t', '\\': '\\'}


def unescape(s):
    out, i = [], 0
    while i < len(s):
        if s[i] == '\\' and i + 1 < len(s):
            out.append(ESCAPES.get(s[i + 1], s[i + 1]))
            i += 2
        else:
            out.append(s[i])
            i += 1
    return ''.join(out)


def escape(s):
    return s.replace('\\', '\\\\').replace('\t', '\\t').replace('\n', '\\n')


def load_tsv(path, project=None, **meta):
    """Overlay translations from a `key, zh, en, translation` TSV by key-ID."""
    project = project or Project(meta)
    with open(path, encoding='utf-8') as f:
        for line in f:
            if line.startswith('#') or not line.strip():
                continue
            cols = [unescape(c) for c in line.rstrip('\n').split('\t')]
            key = cols[0]
            ru = cols[3] if len(cols) > 3 else ''
            if ru:
                project.set_translation(key, ru)
    return project


def save_tsv(path, project):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('# key\tzh\ten\ttranslation\n')
        for key, e in project.entries.items():
            f.write('\t'.join(escape(x) for x in
                              (key, e.zh, e.en, e.translation)) + '\n')
