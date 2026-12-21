"""Anchor 2.1: compile a typed, acyclic composition of pure Elements."""
from hashlib import sha256
from inspect import getsource
import re
from .sequence import splice, revision, match, extent, span, literal_find, literal_replace, journal_record, journal_transfer


def _parts(source):
    if len(source) > 8192:
        raise ValueError("binding source too large")
    rows = [r for line in source.splitlines() if (r := line.partition('#')[0].split())]
    if not rows or len(rows[0]) != 3 or rows[0][::2] != ['anchor', '2.1']:
        raise ValueError("expected anchor NAME 2.1")
    nodes, ports, code, used, elements = {}, [], [], set(), {}

    def declare(name, kind):
        if name in nodes or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', name):
            raise ValueError("invalid or duplicate name")
        var = f'v{len(nodes)}'
        nodes[name] = kind, var
        return var

    if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', rows[0][1]):
        raise ValueError("invalid anchor name")
    for row in rows[1:-1]:
        match row:
            case ['input', name, kind] if not code and kind in ('Text', 'Tokens', 'Pairs', 'Index'):
                ports.append((kind, declare(name, kind)))
            case ['zero', name, kind] if kind in ('Text', 'Tokens', 'Pairs', 'Index'):
                code.append(f"    {declare(name, kind)} = {dict(Text='', Tokens=(), Pairs=(), Index=0)[kind]!r}\n")
            case ['let', name, op, *args] if args and all(a in nodes for a in args):
                kinds, values = zip(*(nodes[a] for a in args))
                k = kinds[0]
                if k not in ('Text', 'Tokens', 'Pairs'):
                    raise ValueError("sequence port required")
                if op == 'record/1' and kinds == ('Text', 'Text', 'Pairs', 'Pairs', 'Index'):
                    fn, result = journal_record, ('Pairs', 'Pairs')
                elif op == 'transfer/1' and kinds == ('Pairs', 'Pairs', 'Index'):
                    fn, result = journal_transfer, ('Pairs', 'Pairs', 'Text', 'Text')
                elif k == 'Pairs':
                    raise ValueError("invalid pair Element")
                elif op == 'splice/1' and kinds == (k, 'Index', 'Index', k):
                    fn, result = splice, k
                elif op == 'span/1' and kinds == (k, 'Index', 'Index'):
                    fn, result = span, k
                elif op == 'extent/1' and kinds == (k,):
                    fn, result = extent, 'Index'
                elif op == 'find/1' and kinds == ('Text', 'Text', 'Index', 'Index', 'Index', 'Index'):
                    fn, result = literal_find, ('Index', 'Index')
                elif op == 'replace/1' and kinds == ('Text', 'Text', 'Text', 'Index'):
                    fn, result = literal_replace, ('Text', 'Index')
                elif op == 'revision/1' and kinds == (k, k, 'Index'):
                    fn, result = revision, 'Index'
                elif op == 'match/1' and len(kinds) == 3 and kinds[1] == kinds[2] and kinds[1] != 'Pairs':
                    fn, result = match, k
                else:
                    raise ValueError("invalid Element or port types")
                elements[op] = fn
                used.update(args)
                results = (result,) if type(result) is str else result
                names = name.split(',')
                if len(names) != len(results):
                    raise ValueError("wrong Element output arity")
                targets = ", ".join(declare(a, t) for a, t in zip(names, results))
                code.append(f'    {targets} = {fn.__name__}({", ".join(values)})\n')
            case _:
                raise ValueError("invalid binding declaration")
    if len(rows[-1]) < 2 or rows[-1][0] != 'output':
        raise ValueError("expected output NAME...")
    outputs = rows[-1][1:]
    if (len(set(outputs)) != len(outputs) or any(o not in nodes for o in outputs)
            or set(nodes) != used | set(outputs)):
        raise ValueError("invalid output or unused binding")
    types = {'Text': 'str', 'Tokens': 'tuple', 'Pairs': 'tuple', 'Index': 'int'}
    checks = ' or '.join(f'type({v}) is not {types[k]}' for k, v in ports)
    direct = [nodes[o] for o in outputs if o not in used]
    port_checks = ''.join(
        f'    if {v} < 0:\n        raise ValueError("negative Index")\n' if k == 'Index' else
        f'    if any(type(x) is not str for x in {v}):\n        raise TypeError("tokens must be strings")\n' if k == 'Tokens' else
        f'    if any(type(e) is not tuple or len(e) != 2 or any(type(x) is not str for x in e) for e in {v}):\n        raise TypeError("ordered text pairs required")\n' if k == 'Pairs' else ''
        for k, v in direct if (k, v) in ports)
    body = ('def apply(' + ', '.join(v for _, v in ports) + '):\n'
            + (f'    if {checks}:\n        raise TypeError("binding port type mismatch")\n' if checks else '')
            + port_checks + ''.join(code) + f'    return {", ".join(nodes[o][1] for o in outputs)}\n')
    return rows[0][1], sha256(source.encode()).hexdigest(), elements, body


def compile_binding(source):
    _, digest, elements, body = _parts(source)
    element = '\n\n'.join(getsource(fn) for fn in elements.values())
    return (f'# Anchor SHA-256: {digest}\n'
            f'# Element SHA-256: {sha256(element.encode()).hexdigest()}\n'
            + element + '\n\n' + body)


def compile_bundle(sources):
    """One standalone module, one copy of each used Element."""
    if not 1 <= len(sources) <= 64:
        raise ValueError("expected 1 to 64 binding sources")
    parts = sorted((_parts(source) for source in sources), key=lambda p: p[0])
    if len({p[0] for p in parts}) != len(parts):
        raise ValueError("duplicate anchor name")
    elements = {op: fn for _, _, ops, _ in parts for op, fn in ops.items()}
    element = '\n\n'.join(getsource(fn) for fn in elements.values())
    return (''.join(f'# Anchor {name} SHA-256: {digest}\n' for name, digest, _, _ in parts)
            + f'# Element SHA-256: {sha256(element.encode()).hexdigest()}\n'
            + element + '\n\n' + '\n\n'.join(body.replace('def apply(', f'def apply_{name}(', 1)
                                               for name, _, _, body in parts))
