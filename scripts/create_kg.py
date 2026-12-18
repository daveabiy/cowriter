"""Build Cowriter's local index. Exit: 0 complete, 2 partial, 1 failed, 130 cancelled."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'cowriter'))
import knowledge


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, required=True)
    parser.add_argument('--root', default='main.tex', help='TeX path relative to the project')
    parser.add_argument('--offline', action='store_true', help='Local only (always enabled)')
    parser.add_argument('--rebuild', action='store_true', help='Ignore an unchanged index')
    parser.add_argument('--json', action='store_true', help='Print machine-readable coverage')
    args = parser.parse_args()
    try:
        graph = knowledge.Store(args.project, args.root).publish(refresh=not args.rebuild)
        report = knowledge.summary(graph)
        status = 'partial' if report['warnings'] else 'complete'
        if args.json:
            print(json.dumps(dict(report, status=status)))
        else:
            print(f"{status}: {len(report['files'])} TeX files, {report['passages']} passages, "
                  f"{report['uses']} citation uses, {len(report['warnings'])} warnings")
        return 2 if report['warnings'] else 0
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError) as error:
        message = str(error) if isinstance(error, ValueError) else 'Cannot read project or write private index.'
        print(json.dumps({'error': message}) if args.json else message, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())