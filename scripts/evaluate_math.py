"""Paired, aggregate-only evaluation of mathematical evidence in isolated TeX sections."""

import argparse
import json
import os
import re
import socket
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import evaluate_retrieval as study


HEADINGS = ('chapter', 'section', 'subsection', 'subsubsection', 'paragraph')
HEADING = re.compile(r'\\(' + '|'.join(HEADINGS) + r')\*?\s*\{')
LABEL = re.compile(r'\\label\s*\{([^{}]+)\}')
REFERENCE = re.compile(r'\\(?:ref|eqref|autoref|[cC]ref)\*?\s*\{([^{}]+)\}')
SYMBOL = r'(?:\\[a-zA-Z]+|[a-zA-Z])(?:_(?:\{[a-zA-Z0-9]+\}|[a-zA-Z0-9]))?'
DEFINITION = re.compile(r'(?:\$|\\\()\s*(' + SYMBOL + r')\s*(?:\$|\\\))\s+'
                        r'(?:denotes?|represents?|means|is defined as|is the|is a|stands for)\s+([^.;,\n]+)')
MATH = re.compile(r'\$\$.*?\$\$|(?<!\\)\$.*?(?<!\\)\$|\\\(.*?\\\)|\\\[.*?\\\]|'
                  r'\\begin\{(?:equation|align|gather|multline)\*?\}.*?\\end\{(?:equation|align|gather|multline)\*?\}', re.S)


def clean(text):
    text = re.sub(r'(?<!\\)%[^\n]*', '', text)
    return re.sub(r'\\begin\{(verbatim|lstlisting|minted)\}.*?\\end\{\1\}', '', text, flags=re.S)


def symbols(text):
    for formula in MATH.finditer(text):
        body = re.sub(r'\\(?:begin|end|text|label|ref|eqref|operatorname|mathrm)\{[^{}]*\}', '', formula[0])
        for token in re.findall(SYMBOL, body):
            yield token.replace('{', '').replace('}', '')


def annotate(nodes, sources):
    labels, definitions = defaultdict(list), defaultdict(list)
    passages = {}
    for file, source in sources.items():
        scope = {}
        for node in sorted((item for item in nodes if item['file'] == file), key=lambda item: item['line']):
            ident = node['id']
            text = clean(source[node['start']:node['end']])
            for match in HEADING.finditer(text):
                depth = HEADINGS.index(match[1])
                scope = {level: name for level, name in scope.items() if level < depth}
                scope[depth] = node['line']
            path = (file, *scope.values())
            passages[ident] = (path, text)
            for label in LABEL.findall(text):
                labels[label].append(ident)
            for symbol, meaning in DEFINITION.findall(text):
                key = symbol.replace('{', '').replace('}', '')
                definitions[key].append((path, ident, ' '.join(meaning.lower().split())))
    for node in nodes:
        ident = node['id']
        if ident not in passages or node['kind'] != 'paragraph':
            continue
        path, text = passages[ident]
        used = set(symbols(text))
        refs = {key.strip() for group in REFERENCE.findall(text) for key in group.split(',')}
        if not used and not refs:
            continue
        targets = {labels[key][0] for key in refs if len(labels[key]) == 1} - {ident}
        correct, competing = set(), set()
        for symbol in used:
            local = [entry for entry in definitions[symbol] if entry[0] == path[:len(entry[0])]]
            if not local:
                continue
            nearest = max(len(entry[0]) for entry in local)
            bindings = [entry for entry in local if len(entry[0]) == nearest]
            if len(bindings) != 1:
                continue
            _, target, meaning = bindings[0]
            if target != ident:
                correct.add(target)
            competing.update(other for scope, other, description in definitions[symbol]
                             if scope != path and description != meaning and other != target)
        yield node, targets, correct, competing - correct - targets - {ident}


def score(totals, methods, anchor, refs, definitions, competing):
    minimum = study.size(study.pack([anchor], sys.maxsize)[0])
    for cap in study.BUDGETS:
        row = totals[cap]
        if minimum > cap:
            row['oversized'] += 1
            continue
        row['anchors'] += 1
        row['refs'] += len(refs)
        row['definitions'] += len(definitions)
        row['competing'] += len(competing)
        for name, candidates in methods.items():
            result = study.knowledge.select_evidence(candidates, cap, prioritize=name in ('prioritized', 'formula'))
            ids = {item['id'] for item in result['packet']}
            assert anchor['id'] in ids and study.size(result['packet']) == result['used'] <= cap
            metrics = row['methods'].setdefault(name, Counter())
            proposed = {node['id'] for node in candidates}
            targets = refs | definitions
            metrics.update(refs=len(ids & refs), definitions=len(ids & definitions),
                           competing=len(ids & competing), bytes=result['used'],
                           missing_candidates=len(targets - proposed),
                           conflicts=len(result['incompatible']),
                           target_conflicts=len(targets.intersection(result['incompatible'])),
                           excerpts=sum('start' in item for item in result['packet']),
                           budget_exclusions=len(targets.intersection(result['excluded'])),
                           suppressed=len(targets.intersection(result['redundant'])))
            if name in ('hybrid', 'prioritized', 'formula'):
                direct = {node['id'] for node in candidates if node.get('parent') == anchor['id'] and
                          node.get('reason', '').startswith(('Scoped definition', 'Same-scope formula',
                                                            'Shared definition in formula', 'Related formula across include'))}
                links = direct & ids
                metrics.update(proposed_links=len(direct), direct_links=len(links), target_links=len(links & targets),
                               competing_links=len(links & competing))


def evaluate(sources, *, controls=None):
    if not sources:
        raise ValueError('No sections')
    totals = {cap: dict(anchors=0, oversized=0, refs=0, definitions=0, competing=0, methods={})
              for cap in study.BUDGETS}
    with tempfile.TemporaryDirectory() as directory, patch.object(socket.socket, 'connect', side_effect=RuntimeError('Offline')):
        folder = Path(directory)
        root = folder / 'sample'
        root.mkdir()
        for file, text in sources.items():
            if not re.fullmatch(r'part\d+\.tex', file):
                raise ValueError('Use anonymous section names')
            (root / file).write_text(text, encoding='utf-8')
        (root / 'main.tex').write_text('\n'.join(r'\input{' + file + '}' for file in sources), encoding='utf-8')
        graph = study.knowledge.build(root, 'main.tex')
        if set(graph['files']) != set(sources) | {'main.tex'}:
            raise ValueError('Incomplete file coverage')
        nodes = graph['nodes']
        cases = list(annotate(nodes, sources)) if controls is None else controls(nodes)
        with patch.dict(os.environ, COWRITER_HOME=str(folder / 'profile'), COWRITER_PROJECT=str(root)):
            import server as app
        with patch.object(app, 'THESIS_ROOT', root), patch.object(app, 'STATE_FILE', folder / 'empty.json'), \
                patch.object(app, 'get_grouping_mode', return_value='zoomed'), \
                patch.object(app, 'call_local_llm', side_effect=RuntimeError('Offline')):
            for anchor, refs, definitions, competing in cases:
                methods = study.rankings(app, root, graph, anchor)
                score(totals, methods, anchor, refs, definitions, competing)
        return dict(files=len(sources), warnings=len(graph['warnings']), anchors=len(cases), budgets=totals)


def challenge():
    sections = [
        [r'\section{Wind}', '$v$ denotes speed.', r'\subsection{Probe}', '$v$ denotes voltage.',
         'The probe output follows $b=4v$.', 'The probe conversion gives $c=v/2$.',
         r'\subsection{Weather}', 'The wind estimate is $d=3v$.'],
        [r'\section{Light}', r'$I_1$ denotes incident intensity.', r'$I_2$ denotes reflected intensity.',
         r'$i_1$ denotes detector current.', r'The incident signal is $P=I_{1}/2$.',
         r'$Q=I_2+3$.', r'$J=i_1-1$.'],
        [r'\section{Clocks}', '$t$ denotes elapsed time.', 'The first clock reads $x=t+1$.',
         'For the second clock let $t$ be the remaining time.', 'The second clock reads $z=2t$.'],
        [r'\section{Two trials}', '$k$ denotes conductivity.', '$k$ denotes stiffness.',
         'The symbol $k$ is not disambiguated for this trial.'],
        [r'\section{Flights}', r'$\tau$ denotes the travel time.', r'\subsection{Outbound}',
         r'The outbound flight duration is $T=2\tau$.', r'\section{Electronics}',
         r'$\tau$ denotes the circuit delay.', r'The electronic delay is $D=3\tau$.'],
    ]
    gold = [(0, 4, [5], [3], [1, 7]), (0, 7, [], [1], [3, 4, 5]),
            (1, 4, [], [1], [2, 3, 5, 6]), (2, 4, [], [3], [1, 2]),
            (3, 3, [], [], [1, 2]), (4, 3, [], [1], [5, 6])]

    def cases(nodes):
        result = []
        for number, anchor, formulas, definitions, competing in gold:
            file = f'part{number}.tex'
            passages = [study.at(nodes, (file, 2 * pos + 1)) for pos in range(len(sections[number]))]
            assert len({node['id'] for node in passages}) == len(passages)
            result.append((passages[anchor], *({passages[pos]['id'] for pos in indexes}
                                               for indexes in (formulas, definitions, competing))))
        return result

    return evaluate({f'part{number}.tex': '\n\n'.join(lines) for number, lines in enumerate(sections)}, controls=cases)


def audit(directory):
    files = sorted(file for file in directory.glob('*.tex') if file.is_file() and not file.is_symlink())
    if len(files) > 511 or sum(file.stat().st_size for file in files) > 16 * 1024 * 1024:
        raise ValueError('Collection too large')
    sources = {f'part{number}.tex': file.read_text(encoding='utf-8') for number, file in enumerate(files)}
    return evaluate(sources)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, nargs='?', help='Folder of TeX sections; omit for fixed synthetic controls')
    args = parser.parse_args()
    try:
        print(json.dumps(audit(args.directory) if args.directory else challenge(), indent=2))
    except Exception:
        parser.exit(1, 'Unable to evaluate the isolated sections. No manuscript excerpts exported.\n')