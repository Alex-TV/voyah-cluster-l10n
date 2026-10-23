"""Import/export a project as TSV (zh, en, translation) for external editing.

The translation column uses ``\\n`` for line breaks, matching the on-screen
wrapping of the cluster labels.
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
    project = project or Project(meta)
    with open(path, encoding='utf-8') as f:
        for line in f:
            if line.startswith('#') or not line.strip():
                continue
            cols = [unescape(c) for c in line.rstrip('\n').split('\t')]
            zh, en = cols[0], cols[1] if len(cols) > 1 else ''
            ru = cols[2] if len(cols) > 2 else ''
            project.upsert_source(zh, en, en)
            if ru:
                project.set_translation(zh, ru)
    return project


def save_tsv(path, project):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('# zh\ten\ttranslation\n')
        for zh, e in project.entries.items():
            f.write('\t'.join(escape(x) for x in
                              (zh, e.get('en', ''), e.get('translation', ''))) + '\n')
