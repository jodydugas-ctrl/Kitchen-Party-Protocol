"""Build a directly runnable Markdown application from data and trusted compilers."""
import argparse
import ast
import inspect
import json
import re
import textwrap
from hashlib import sha256
from pathlib import Path

from ..genesis.anchor import parse as parse_finite, audit_anchor_semantics
from ..genesis.nucleus import nucleus_command
from ..genesis.laws import policies, surface, assign_scope
from ..genesis.membrane import (Membrane, Receipt, BoundaryError, PortError,
                                projection, unit_probability, check_boundary)
from .binding import compile_bundle
from .example import example_recipe

HOST = Path(__file__).with_name('host.txt').read_text('utf-8')
FENCE = chr(96)*3
LIMIT = 64*1024*1024


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_json(data):
    def strict(pairs):
        result = dict(pairs)
        require(len(result)==len(pairs), "duplicate key")
        return result
    return json.loads(data, object_pairs_hook=strict)


def organ(rule):
    """Generate a new namespace per immutable source. Keep observable state labels."""
    name = 'Organ_' + rule.name
    source = (f'class {name}:\n    TABLE = {dict(sorted(rule.table.items()))!r}\n'
              f'    def step(state, *values):\n        return {name}.TABLE[state, *values]\n')
    tree = ast.parse(source)
    require(not any(isinstance(n,(ast.Import,ast.ImportFrom,ast.Call)) for n in ast.walk(tree)),
            "impure finite organ")
    require(ast.literal_eval(tree.body[0].body[0].value)==rule.table, "table mismatch")
    return source


def typed_code(sources):
    if not sources:
        return '', {}
    code = compile_bundle(sources)
    for node in ast.walk(ast.parse(code)):
        if isinstance(node,(ast.Import,ast.ImportFrom,ast.Global,ast.Nonlocal)):
            raise ValueError("impure typed organ")
        if isinstance(node,ast.Attribute) and node.attr.startswith('__'):
            raise ValueError("forbidden attribute")
        if isinstance(node,ast.Call) and (not isinstance(node.func,(ast.Name,ast.Attribute))
                or isinstance(node.func,ast.Name) and node.func.id in
                {'open','exec','compile','input','eval','__import__','breakpoint','getattr','globals','locals'}):
            raise ValueError("forbidden call")
    arities = {}
    for source in sources:
        rows = [r for line in source.splitlines() if (r:=line.partition('#')[0].split())]
        arities[rows[0][1]] = sum(r[0]=='input' for r in rows), len(rows[-1])-1
    return code, arities


def graph(recipe, rules):
    grouped = {}
    for src, symbol, dest, value in recipe['wire']:
        name, dot, port = dest.partition('.')
        if not dot:
            ports = rules[name].inputs
            require(len(ports)==1, 'qualify destination input')
            port = next(iter(ports))
        mapping = grouped.setdefault((src,name,port),{})
        require(symbol not in mapping, "duplicate edge")
        mapping[symbol] = value
    edges = [dict(zip(('from','to','input','map'),(*key,m))) for key,m in grouped.items()]
    data = dict(edges=edges, traces=recipe['traces'])
    checked = nucleus_command('bundle',recipe['finite'],data)
    links = {}
    for (src,dest,port), mapping in grouped.items():
        links.setdefault(src,[]).append([dest+'.'+port,mapping])
    ports = checked['wire']
    inputs = {n+'.'+k:list(rules[n].inputs[k]) for n,k in ports['external']}
    return dict(inputs=inputs, order=ports['order'], cases=ports['cases'], links=links,
                reset={n:r.states[0] for n,r in rules.items()},
                ports={n:list(r.inputs) for n,r in rules.items()})


def check_surface(cfg, rules, inputs, initial):
    if cfg is None:
        return 'jsonl'
    require(set(cfg)=={'title','field','editor','draft','edit','actions','modal'},'surface fields')
    name,state,prompt,modal = cfg['modal']
    keys = [cfg['edit'],*cfg['actions'].values(),*modal.values()]
    require(list(inputs)==[cfg['field']] and set(keys)==set(inputs[cfg['field']])
            and len(set(keys))==len(keys) and modal and cfg['actions']
            and state in rules[name].states[1:] and isinstance(initial[cfg['editor']],str)
            and all(isinstance(x,str) and x for x in [cfg['title'],prompt,*modal,*cfg['actions']]),
            'invalid control or modal')
    return surface(application_only=True,explicit_layout=True,modal=True,guarded=True,dual=True)


def plan(recipe):
    require(type(recipe) is dict and type(recipe.get('initial')) is dict, 'expected object and initial state')
    require(set(recipe)==set(example_recipe()),"expected app recipe fields")
    require(re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,95}',recipe['name']),"invalid app name")
    require(all(type(recipe[k]) is list for k in
                ('finite','typed','wire','dispatch','proposed','observed','oracles')), 'expected arrays')
    require(1<=len(recipe['finite'])<=64 and len(recipe['typed'])<=64, 'invalid source count')
    rules = {}
    audits = {}
    for source in recipe['finite']:
        r = parse_finite(source)
        require(r.name not in rules and r.name!='BoundaryLaw', 'duplicate or reserved name')
        require(assign_scope(len(r.table))=='nucleus_anchor','decompose')
        rules[r.name] = r
        audit = audit_anchor_semantics(r)
        require(audit['semantically_sound'], 'audit failed '+r.name)
        audits[r.name] = audit['mutation_kill_rate']
    cfg = graph(recipe,rules)
    require(len(recipe['oracles'])==len(next(iter(recipe['traces'].values()))),'oracle length')
    proposed,observed = map(set,(recipe['proposed'],recipe['observed']))
    require(len(proposed|observed)==len(recipe['proposed'])+len(recipe['observed'])
            and proposed|observed <= cfg['inputs'].keys() and observed <= recipe['initial'].keys(),
            'invalid input ownership')
    typed, arities = typed_code(recipe['typed'])
    require(not rules.keys() & arities.keys(), 'conflicting organ names')
    used, routes, payload = set(), {}, set()
    for row in recipe['dispatch']:
        *joint, op, args, targets = row
        require(type(args) is list and type(targets) is list and
                (len(args),len(targets))==arities[op] and len(set(targets))==len(targets)
                and set(targets)<=recipe['initial'].keys()-observed
                and all(type(k) is str for k in args+targets), 'invalid typed routing')
        require(tuple(joint) not in routes and len(joint)==len(rules)
                and all(v in rules[n].outputs for n,v in zip(cfg['order'],joint)), 'invalid dispatch')
        routes[tuple(joint)] = op,args,targets
        used.add(op)
        payload.update(set(args)-recipe['initial'].keys())
    traced = set(zip(*( [row[-2] for row in recipe['traces'][n]] for n in cfg['order'] )))
    require(routes.keys() <= traced, 'untested dispatch')
    require(used==arities.keys(),'unused typed organ')
    form = check_surface(recipe['surface'],rules,cfg['inputs'],recipe['initial'])
    if recipe['surface']:
        require(recipe['surface']['draft'] in payload and not observed, 'invalid editor field')
    cfg.update({k:recipe[k] for k in ('observed','proposed','initial','oracles','traces','surface')})
    cfg.update(mutation_kill_rate=audits, form=form)
    code = ''.join(organ(rule) for rule in [*rules.values(),policies()['BoundaryLaw']])
    code += typed + '\nSTEPS = {' + ','.join(f'{n!r}:Organ_{n}.step' for n in rules) + '}\n'
    code += 'TYPED = {' + ','.join(f'{n!r}:apply_{n}' for n in arities) + '}\n'
    code += f'ROUTES = {routes!r}\nPAYLOAD = set({sorted(payload)!r})\n'
    return cfg,code


def receiver_code():
    # Use the installed verifier and receipt path verbatim. Omit the unrelated plan executor.
    parts = [inspect.getsource(obj) for obj in (Receipt,BoundaryError,PortError,unit_probability,
                                               projection,check_boundary,Membrane)]
    return '\n'.join(parts).split('    @staticmethod\n    def execute_plan')[0]


def bake(recipe):
    recipe = read_json(json.dumps(recipe,sort_keys=True,allow_nan=False))
    cfg, code = plan(recipe)
    name = recipe['name']
    sources = recipe['finite'] + recipe['typed']
    meta = {k:v for k,v in recipe.items() if k not in ('finite','typed')}
    meta.update(profile='mantle.app/1',finite_count=len(recipe['finite']))
    data = json.dumps(meta,ensure_ascii=False,allow_nan=False,indent=1)
    blocks = ''.join(f'\n{FENCE}anchor\n{s}\n{FENCE}\n' for s in sources)
    require(all(FENCE not in s and "'''" not in s and '\r' not in s and '\0' not in s
                for s in [data,*sources]),"unsafe Markdown delimiter")
    intro = (f'# Bake Target · app_only · {name}\n'
             "SPEC = r'''\n\n"
             f'Run reviewed app with python3 -I {name}.anchor.md | --verify | --jsonl\n\n'
             'authority=NONE · stateful joint dispatch · S1 DORMANT → S2 · projection ≥0.88\n\n'
             'Port observe → authorize → apply_tx → digest + epoch readback → commit. '
             'Uncertain effects freeze retries. Session memory only.\n\n'
             + ('Grid column 0 · row 0 expanding cream editor · row 1 teal actions or inline modal.\n\n'
                if cfg['surface'] else 'Stream grid · one event per line · JSON input and receipt.\n\n')
             + f'{FENCE}json\n{data}\n{FENCE}\n{blocks}\n'
             + "'''\n\n# Organs and offline host\nif __name__:\n\n")
    host = HOST
    if not cfg['surface']:
        host = host[:host.index('def window():')] + host[host.index('def start():'):]
        host = host.replace("    elif not sys.argv[1:]:\n        window().mainloop()\n","")
    body = ('import json, sys\nfrom dataclasses import dataclass\nfrom hashlib import sha256\n'
            'from math import isfinite\n'
            'def decide(law,*values):\n    return Organ_BoundaryLaw.step("idle",*values)\n'
            + code + f'CONFIG = {cfg!r}\n' + receiver_code() + host)
    result = intro + textwrap.indent(body,'    ') + '\n    if __name__ == "__main__":\n        start()\n'
    result += '# sha256 ' + sha256(result.encode()).hexdigest() + '\n'
    require(len(result.encode())<=LIMIT,"oversized app")
    # Execute only the canonical emitter output. No imported Markdown or Python fragments.
    namespace = {'__name__':'reviewed_app'}
    ast.parse(result)
    exec(compile(body,'<baked app>','exec',dont_inherit=True),namespace)
    namespace['self_test']()
    return result


def unpack(document):
    require(len(document.encode())<=LIMIT,'oversized app')
    data = document.split(FENCE+'json\n',1)[1].split('\n'+FENCE,1)[0]
    meta = read_json(data)
    require(meta.pop('profile')=='mantle.app/1','unsupported profile')
    parts = [block.split('\n'+FENCE,1)[0] for block in document.split(FENCE+'anchor\n')[1:]]
    n = meta.pop('finite_count')
    require(type(n) is int and 1<=n<=len(parts), 'bad finite count')
    meta.update(finite=parts[:n],typed=parts[n:])
    require(bake(meta)==document,'noncanonical or modified app')
    return meta


def app_main(argv=None):
    parser = argparse.ArgumentParser(prog='app')
    parser.add_argument('action',choices=['example','demo','bake','verify','extract'])
    parser.add_argument('path',nargs='?',type=Path)
    args = parser.parse_args(argv)
    try:
        require((args.path is None)==(args.action in ('example','demo')),'check path argument')
        if args.path:
            require(args.path.stat().st_size<=LIMIT,'oversized input')
            data = args.path.read_text('utf-8')
            recipe = read_json(data) if args.action=='bake' else unpack(data)
        else:
            recipe = example_recipe()
        if args.action in ('example','extract'):
            print(json.dumps(recipe,indent=2))
            return 0
        if args.action in ('demo','bake'):
            data = bake(recipe)
            path = Path(recipe['name']+'.anchor.md')
            with path.open('x',encoding='utf-8',newline='\n') as out:
                out.write(data)
        else:
            path = args.path
        print(json.dumps(dict(app=str(path),sha256=sha256(data.encode()).hexdigest(),
                              ticks=len(recipe['oracles']),authority='NONE')))
        return 0
    except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError,SyntaxError,RecursionError) as exc:
        print(json.dumps(dict(error=str(exc),authority='NONE')))
        return 2
