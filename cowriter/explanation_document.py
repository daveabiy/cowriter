# SPDX-License-Identifier: AGPL-3.0-or-later
"""Validate complete static Explain documents. Plain Markdown needs no envelope."""

import json
import math
import re


FORMAT = ('When a static visualization materially helps, instead of Markdown you may return one JSON object '
          'with schema_version:1 and components (max 24). Each needs a unique short ASCII id, type, title, '
          'and optional source_ids (supplied S aliases only); uncited components are illustrative. '
          'Fields by type: markdown/limitation:content; equation:latex; matrix:values (numeric rows); '
          'table:headers,rows (strings); diagram:nodes (distinct labels),edges (directed label pairs); '
          'function_plot:function (square or reciprocal),domain:[min,max],x_label,y_label,x_unit,y_unit '
          '(use 1 for dimensionless). For interactive_plot use template:scale_gauge, ctf_null or flat_field '
          'and optional parameters (numeric overrides only): respectively r,u,alpha,M; Fr,f,r,t; epsilon_F,A_true,M. '
          'Omit overrides for the illustrative defaults. Never supply code. Otherwise use ordinary Markdown.')


EXPERIMENTS = {
    'scale_gauge': ({'r': (.0001, 1, .01), 'u': (.001, 10, 2), 'alpha': (.25, 4, 1), 'M': (.001, 10, 1)},
                    'r_new = alpha*r; u_new = u/alpha; A_new = r_new*u_new. Reference: r=.01, u=2, alpha=2 gives .02, 1, .02.'),
    'ctf_null': ({'Fr': (.001, .1, .01), 'f': (0, .5, .05), 'r': (.001, .05, .005), 't': (0, .03, .01)},
                 'chi=pi*f^2/Fr; s=sin(chi); c=cos(chi); delta_phi=c*t; delta_A=s*t; F=2*s*phi-2*c*A. '
                 'Reference: Fr=.01, f=.05, r=.005, t=.01 gives signed changes +0.707107%, +141.421356%; contrast change approximately zero.'),
    'flat_field': ({'epsilon_F': (-.99, 1, .01), 'A_true': (0, 1, .001), 'M': (0, 10, 1)},
                   'b=log(1+epsilon_F)/2; A_apparent=A_true+b; relative error (%)=100*b/A_true; ratio bias=b/M. '
                   'Reference: epsilon_F=.01, A_true=.001, M=1 gives b=.00497516543, apparent=.00597516543, relative error=497.5165%.'),
}


def require(condition):
    if not condition:
        raise ValueError('Unsupported scientific component')


def text(value, limit=120):
    require(isinstance(value, str) and 0 < len(value) <= limit and value.strip() and '\x00' not in value)
    value.encode('utf-8')
    return value


def array(value, limit):
    require(type(value) is list and 0 < len(value) <= limit)
    return value


def number(value):
    require(type(value) in (float, int) and abs(value) <= 1e100 and math.isfinite(value))
    return value


def component(raw, aliases, used):
    require(type(raw) is dict)
    kind, identifier = raw['type'], text(raw['id'], 48)
    require(re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', identifier) and identifier not in used)
    refs = raw.get('source_ids', [])
    require(type(refs) is list and len(refs) <= 12 and all(isinstance(ref, str) and ref in aliases for ref in refs))
    item = dict(type=kind, id=identifier, title=text(raw['title']), source_ids=refs)
    if kind in ('markdown', 'limitation', 'equation'):
        key = 'latex' if kind == 'equation' else 'content'
        item[key] = text(raw[key], 6000)
    elif kind in ('matrix', 'table'):
        key = 'values' if kind == 'matrix' else 'rows'
        rows = array(raw[key], 32)
        width = len(array(rows[0], 12))
        if kind == 'table':
            item['headers'] = [text(cell) for cell in array(raw['headers'], 12)]
            require(len(item['headers']) == width)
        item[key] = []
        for row in rows:
            require(type(row) is list and len(row) == width)
            item[key].append([number(cell) if kind == 'matrix' else text(cell, 256) for cell in row])
    elif kind == 'diagram':
        names = [text(name, 80) for name in array(raw['nodes'], 20)]
        require(len(set(names)) == len(names))
        edges = array(raw['edges'], 40)
        require(all(type(edge) is list and len(edge) == 2 and all(name in names for name in edge) for edge in edges))
        item.update(nodes=names, edges=edges)
    elif kind == 'interactive_plot':
        template = raw['template']
        limits, _ = EXPERIMENTS[template]
        supplied = raw.get('parameters', {})
        require(type(supplied) is dict and supplied.keys() <= limits.keys())
        parameters = {}
        for key, (lower, upper, default) in limits.items():
            value = number(supplied.get(key, default))
            require(lower <= value <= upper)
            parameters[key] = value
        item.update(template=template, parameters=parameters)
    elif kind == 'function_plot':
        require(raw['function'] in ('square', 'reciprocal'))
        lower, upper = [number(value) for value in array(raw['domain'], 2)]
        require(lower < upper and not (raw['function'] == 'reciprocal' and lower <= 0 <= upper))
        for key in ('x_label', 'x_unit', 'y_label', 'y_unit'):
            item[key] = text(raw[key], 60)
        points = []
        for index in range(65):
            argument = upper if index == 64 else lower + (upper - lower) * index / 64
            require(not points or argument > points[-1][0])
            result = argument ** 2 if raw['function'] == 'square' else 1 / argument
            points.append([argument, number(result)])
        require(min(point[1] for point in points) < max(point[1] for point in points))
        item.update(function=raw['function'], domain=[lower, upper], points=points)
    else:
        raise ValueError('Unknown component')
    require(set(raw) <= (set(item) - {'points'}))
    used.add(identifier)
    return item


def decode(content, evidence):
    source = content.strip()
    fenced = source.startswith('```json\n')
    if not fenced and not source.startswith('{'):
        return None
    try:
        require(len(source.encode()) <= 100000)
        if fenced:
            require(source.endswith('\n```'))
            source = source[8:-4]
        raw = json.loads(source)
        require(type(raw) is dict and type(raw.get('schema_version')) is int and raw['schema_version'] == 1)
        require(set(raw) <= {'schema_version', 'title', 'components'})
        if 'title' in raw:
            text(raw['title'])
        blocks = array(raw['components'], 24)
    except (ValueError, KeyError, RecursionError):
        return {'schema_version': 1, 'components': [{'type': 'unavailable', 'title': 'Invalid or unsupported visualization document.'}]}
    aliases = {ref['alias'] for ref in evidence if ref.get('excerpt') and ref.get('alias')}
    used, items = set(), []
    for index, block in enumerate(blocks, 1):
        try:
            items.append(component(block, aliases, used))
        except (ValueError, KeyError, TypeError, ArithmeticError, RecursionError):
            items.append({'type': 'unavailable', 'title': f'Component {index} unavailable: invalid or unsupported specification.'})
    return {'schema_version': 1, 'components': items}


def transcript(document):
    sections = []
    for item in document['components']:
        kind = item['type']
        lines = [item['title']]
        if kind != 'unavailable':
            refs = ' '.join(f'[{alias}]' for alias in item['source_ids']) or 'Illustrative'
            lines.append(f"{item['id']} | {kind} | {refs}")
        if kind in ('markdown', 'equation', 'limitation'):
            lines.append(item.get('latex') or item['content'])
        elif kind in ('matrix', 'table'):
            rows = [item['headers'], *item['rows']] if kind == 'table' else item['values']
            lines.extend(' | '.join(map(str, row)) for row in rows)
        elif kind == 'diagram':
            lines.append(', '.join(item['nodes']))
            lines.extend(' -> '.join(edge) for edge in item['edges'])
        elif kind == 'interactive_plot':
            lines.extend([EXPERIMENTS[item['template']][1], 'Initial parameters: ' + json.dumps(item['parameters'], sort_keys=True)])
        elif kind == 'function_plot':
            lines.append(f"Analytic: {item['function']}; {item['x_label']} ({item['x_unit']}) | {item['y_label']} ({item['y_unit']})")
            lines.extend(f'{argument} | {result}' for argument, result in item['points'])
        sections.append('\n'.join('    ' + line for line in '\n'.join(lines).splitlines()))
    return '\n\n'.join(sections)