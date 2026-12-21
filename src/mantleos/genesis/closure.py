"""Exact expressibility with two reset-zero bits and arbitrary finite G networks."""
from __future__ import annotations

from collections import defaultdict
from functools import cache
from itertools import product

from .circuits import Circuit, G, behavior, distinguish, signature


def primary(bits=2, heart=False):
    # Row index = 2 * old state + input. H supplies a fixed column.
    size = 2 << bits
    columns = tuple(
        sum(((i >> j) & 1) << i for i in range(size)) for j in range(bits + 1)
    )
    return columns + ((1 << size) - 1,) if heart else columns


def close(bits=2, heart=False):
    recipes = dict.fromkeys(primary(bits, heart))
    rounds = [len(recipes)]
    while True:
        previous = tuple(recipes)
        for a, b in product(previous, repeat=2):
            recipes.setdefault(a & ~b, (a, b))
        if len(recipes) == len(previous):
            return recipes, rounds
        rounds.append(len(recipes))


def materialize(recipes, columns, heart=False):
    inputs = primary(len(columns) - 1, heart)
    taps = {column: i for i, column in enumerate(inputs)}
    gates = []

    def build(column):
        if column not in taps:
            a, b = recipes[column]
            sources = build(a), build(b)
            gates.append(sources)
            taps[column] = len(inputs) + len(gates) - 1
        return taps[column]

    y, *wires = map(build, columns)
    return Circuit(G, tuple(gates), tuple(wires), y, heart)


def complete():
    recipes, rounds = close()
    examples = {}
    for y, u, v in product(recipes, repeat=3):
        key = behavior((u, v), y)
        if key not in examples:
            examples[key] = materialize(recipes, (y, u, v))
    return examples, rounds


def scalar_rows(circuit):
    memory = len(circuit.wires)
    rows = []
    for n in range(1 << memory):
        state = tuple((n >> i) & 1 for i in range(memory))
        row = []
        for bit in (0, 1):
            y, new = circuit.step(state, bit)
            row.append((y, sum(v << i for i, v in enumerate(new))))
        rows.append(tuple(row))
    return tuple(rows)


def audit(examples):
    for key, circuit in examples.items():
        word = distinguish(key, scalar_rows(circuit))
        if word is not None:
            raise ValueError(f"Scalar replay disagrees with {signature(key)} on {word}")


def by_gate_count(bound=4, bits=2, heart=False):
    """Minimum G count at fixed memory, including designs that leave bits unused.

    Merge prefixes with identical available columns. A repeated column can always
    be replaced by fan-out. The last useful gate must drive at least one tap.
    """
    base = primary(bits, heart)
    frontier = {frozenset(base): dict.fromkeys(base)}
    examples = {}
    totals = []
    for depth in range(bound + 1):
        following = {}
        for available, proof in frontier.items():
            last = next(reversed(proof))
            for columns in product(proof, repeat=bits + 1):
                if depth and last not in columns:
                    continue
                key = behavior(columns[1:], columns[0])
                if key not in examples:
                    examples[key] = materialize(proof, columns, heart)
            if depth < bound:
                for a, b in product(proof, repeat=2):
                    result = a & ~b
                    if result not in available:
                        extended = available | {result}
                        if extended not in following:
                            following[extended] = proof | {result: (a, b)}
        totals.append(len(examples))
        frontier = following
    return examples, totals


@cache
def optimal():
    """Prove the least G count for each behavior by eliminating the last useful gate."""
    recipes, _ = close()
    base = frozenset((170, 204, 240))
    sources = defaultdict(list)
    for a, b in product(recipes, repeat=2):
        result = a & ~b
        if result not in base and result not in (a, b):
            sources[result].append((a, b))

    goals = defaultdict(dict)
    for y, u, v in product(recipes, repeat=3):
        key = behavior((u, v), y)
        goals[key][frozenset((y, u, v)) - base] = (y, u, v)

    @cache
    def plan(needed, remaining):
        if len(needed) > remaining:
            return None
        if not needed:
            return ()
        for result in sorted(needed):
            rest = needed - {result}
            for a, b in sources[result]:
                prior = rest | ({a, b} - base)
                if len(prior) >= remaining:
                    continue
                prefix = plan(prior, remaining - 1)
                if prefix is not None:
                    return prefix + ((result, a, b),)
        return None

    winners = {}
    totals = []
    for depth in range(len(recipes) - len(base) + 1):
        for key, choices in goals.items():
            if key in winners:
                continue
            for needed, columns in choices.items():
                steps = plan(needed, depth)
                if steps is not None:
                    proof = {z: (a, b) for z, a, b in steps}
                    winners[key] = materialize(proof, columns)
                    break
        totals.append(len(winners))
        if len(winners) == len(goals):
            plan.cache_clear()
            return winners, totals
    raise RuntimeError("A reachable behavior has no constructive witness")
