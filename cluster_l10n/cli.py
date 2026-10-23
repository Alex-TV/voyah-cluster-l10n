"""Command-line front end over the core (and, later, the car) modules.

Every step the UI offers is a subcommand here, so the pipeline can run
head-less, in tests, or from CI:

    python -m cluster_l10n.cli extract  <backup_dir> <project.json> [--slot english]
    python -m cluster_l10n.cli import   <backup_dir> <project.json> <strings.tsv>
    python -m cluster_l10n.cli export   <project.json> <strings.tsv>
    python -m cluster_l10n.cli build    <backup_dir> <project.json> <out_dir>
    python -m cluster_l10n.cli status   <project.json>
"""
import argparse
import os
import sys

from .core import tsv
from .core.build import build as build_bundles
from .core.build import extract
from .core.project import Project


def _load(path):
    return Project.load(path) if os.path.exists(path) else Project()


def cmd_extract(args):
    project = _load(args.project)
    if args.slot:
        project.slot = args.slot
    if args.firmware:
        project.firmware = args.firmware
    extract(args.backup, project)
    project.save(args.project)
    print('%d source strings -> %s' % (len(project.entries), args.project))


def cmd_import(args):
    project = _load(args.project)
    extract(args.backup, project)          # refresh sources from the bundles
    tsv.load_tsv(args.tsv, project)         # overlay translations
    project.save(args.project)
    n = sum(1 for e in project.entries.values() if e.get('translation'))
    print('%d entries, %d translated -> %s' % (len(project.entries), n, args.project))


def cmd_export(args):
    tsv.save_tsv(args.tsv, Project.load(args.project))
    print('exported -> %s' % args.tsv)


def cmd_build(args):
    project = Project.load(args.project)
    report = build_bundles(args.backup, project, args.out)
    for name, meta in sorted(report['bundles'].items()):
        print('%-36s %4d pairs %8d B free  %s'
              % (name, meta['pairs'], meta['free'], meta['md5']))
    if report['untranslated']:
        print('\n%d still untranslated (kept template text):' % len(report['untranslated']))
        for s in sorted(report['untranslated'])[:40]:
            print('   ', s.replace('\n', ' / '))


def cmd_status(args):
    project = Project.load(args.project)
    done = sum(1 for e in project.entries.values() if e.get('translation'))
    print('project : %s' % project.name)
    print('slot    : %s   base: %s   template: %s' % (project.slot, project.base, project.template))
    print('firmware: %s' % project.firmware)
    print('strings : %d total, %d translated, %d left'
          % (len(project.entries), done, len(project.entries) - done))


def build_parser():
    p = argparse.ArgumentParser(prog='cluster_l10n')
    sub = p.add_subparsers(dest='cmd', required=True)

    e = sub.add_parser('extract', help='read source strings from backup bundles')
    e.add_argument('backup'); e.add_argument('project')
    e.add_argument('--slot'); e.add_argument('--firmware')
    e.set_defaults(func=cmd_extract)

    i = sub.add_parser('import', help='refresh sources and overlay a TSV of translations')
    i.add_argument('backup'); i.add_argument('project'); i.add_argument('tsv')
    i.set_defaults(func=cmd_import)

    x = sub.add_parser('export', help='write the project out as TSV')
    x.add_argument('project'); x.add_argument('tsv')
    x.set_defaults(func=cmd_export)

    b = sub.add_parser('build', help='build localized bundles into out_dir')
    b.add_argument('backup'); b.add_argument('project'); b.add_argument('out')
    b.set_defaults(func=cmd_build)

    s = sub.add_parser('status', help='summarize a project')
    s.add_argument('project')
    s.set_defaults(func=cmd_status)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == '__main__':
    sys.exit(main())
