"""G with a shared high input H. Exact counting, construction, supply experiments & Anchor compiler."""
from __future__ import annotations

from collections import Counter
from functools import cache
from itertools import combinations, permutations, product

from .anchor import verify as verify_anchor
from .circuits import G, search, signature
from .closure import audit, by_gate_count, close, materialize, optimal, scalar_rows
from .continuity import rank_search


def accessible(n):
    """Reachable transition graphs, uniquely numbered in BFS order from state 0."""
    for edges in product(range(n), repeat=2 * n):
        known = 1
        for position, target in enumerate(edges):
            if position >= 2 * known or target > known:
                break
            if target == known:
                known += 1
        else:
            if known == n:
                yield edges


def census(n):
    """Count minimal binary Mealy machines. One bit per assignment of output labels."""
    if n not in range(1, 5):
        raise ValueError("Expected 1..4 states")
    pairs = tuple(combinations(range(n), 2))
    assignments = 4**n
    full = (1 << assignments) - 1
    equal = {
        (u, v): sum(
            1 << labels
            for labels in range(assignments)
            if (labels >> (2 * u)) & 3 == (labels >> (2 * v)) & 3
        )
        for u, v in pairs
    }
    graphs = total = retained = indefinite = 0
    ranks = Counter()
    lengths = Counter()
    for edges in accessible(n):
        graphs += 1
        indistinguishable = 0
        for start in pairs:
            pending, visited = [start], {start}
            mask = full
            while pending:
                u, v = pending.pop()
                mask &= equal[u, v]
                for bit in (0, 1):
                    a, b = edges[2 * u + bit], edges[2 * v + bit]
                    pair = (min(a, b), max(a, b))
                    if a != b and pair not in visited:
                        visited.add(pair)
                        pending.append(pair)
            indistinguishable |= mask
        count = assignments - indistinguishable.bit_count()
        total += count
        recovery = rank_search(edges)
        ranks[recovery["rank"]] += count
        if recovery["rank"] == 1:
            lengths[len(recovery["word"])] += count
        after_two = {edges[2 * edges[2 * state]] for state in range(n)}
        if len(after_two) > 1:
            retained += count
        if len({edges[2 * state] for state in after_two}) > 1:
            indefinite += count
    return dict(
        states=n,
        graphs=graphs,
        minimal_behaviors=total,
        retain_after_00=retained,
        retain_indefinitely=indefinite,
        minimum_rank=dict(sorted(ranks.items())),
        reset_lengths=dict(sorted(lengths.items())),
    )


@cache
def library(bits):
    gate_limit = (1, 6, 4)[bits]
    return by_gate_count(gate_limit, bits, True)


@cache
def basis(bits):
    return close(bits, True)


def encode(rows, codes, bits):
    """Truth columns for output, next q0, next q1. Unused states return to zero."""
    columns = [0] * (bits + 1)
    for old, row in enumerate(rows):
        for x, (y, new) in enumerate(row):
            offset = 2 * codes[old] + x
            columns[0] |= y << offset
            for index in range(bits):
                columns[1 + index] |= ((codes[new] >> index) & 1) << offset
    return tuple(columns)


def construct(rows):
    """A total constructive compiler for all minimal machines with up to four states."""
    bits = (len(rows) - 1).bit_length()
    if bits > 2:
        raise ValueError("More than four distinct states")
    recipes, _ = basis(bits)
    candidates = []
    for rest in permutations(range(1, 1 << bits), len(rows) - 1):
        columns = encode(rows, (0, *rest), bits)
        candidates.append(materialize(recipes, columns, True))
    return min(candidates, key=lambda c: len(c.gates))


def synthesize(rows, bits, budget):
    required = (len(rows) - 1).bit_length()
    if required > bits:
        return None, dict(
            status="unrealizable in declared family", minimum_bits=required
        )
    if required < 2:
        small = library(required)[0][rows]
        if budget is None or len(small.gates) <= budget:
            return small, dict(
                minimum_bits=required, minimum_gates_at_minimum_bits=len(small.gates)
            )
    bounded, totals = library(bits)
    if rows in bounded:
        circuit = bounded[rows]
        if budget is None or len(circuit.gates) <= budget:
            return circuit, dict(
                minimum_bits=required, minimum_gates=len(circuit.gates)
            )
        return None, dict(
            status="unrealizable in declared family", minimum_gates=len(circuit.gates)
        )
    if budget is not None and budget < len(totals):
        return None, dict(
            status="unrealizable in declared family", searched_through=budget
        )
    circuit = construct(rows)
    if budget is not None and len(circuit.gates) > budget:
        return None, dict(
            status="undetermined within budget",
            searched_through=len(totals) - 1,
            known_construction=len(circuit.gates),
        )
    return circuit, dict(minimum_bits=required, gate_lower_bound=len(totals))


def describe_circuit(circuit):
    return dict(
        op=circuit.op,
        supply="high" if circuit.heart else "none",
        bits=len(circuit.wires),
        gates=len(circuit.gates),
        equations=circuit.equations(),
        wiring=dict(gates=circuit.gates, registers=circuit.wires, output=circuit.out),
    )


def compile_anchor(anchor, op=G, supply=None):
    """Constructively synthesize and verify a binary circuit from any Nucleus Anchor Code contract."""
    target = anchor.binary()
    powered = anchor.heart if supply is None else supply == "high"
    base = dict(
        anchor=anchor.name,
        signature=signature(target),
        op=op,
        maximum_bits=anchor.bits,
        maximum_gates=anchor.gates,
        supply="high" if powered else "none",
    )
    if powered:
        if op != G:
            raise ValueError("The high supply experiment uses G (0010)")
        circuit, info = synthesize(target, anchor.bits, anchor.gates)
        if circuit is None:
            return dict(**base, **info)
        proof = verify_anchor(anchor, circuit)
        if not proof["equivalent"]:
            raise RuntimeError(f"Heart synthesis mismatch: {proof}")
        return dict(
            **base,
            **info,
            status="verified",
            implementation=describe_circuit(circuit),
            check=proof,
            circuit=circuit,
        )
    if anchor.bits < 2 and (anchor.gates is None or anchor.gates > 3):
        if op != G:
            raise ValueError("Use a finite budget of 0..3 for other operations")
        recipes, _ = close(anchor.bits)
        examples, _ = by_gate_count(len(recipes) - anchor.bits - 1, anchor.bits)
        examples = {
            key: c
            for key, c in examples.items()
            if anchor.gates is None or len(c.gates) <= anchor.gates
        }
    elif anchor.gates is None or anchor.gates > 3:
        if op != G:
            raise ValueError("Use a finite budget of 0..3 for other operations")
        if anchor.gates == 4:
            examples, _ = by_gate_count(4)
        else:
            winners, _ = optimal()
            examples = {
                key: c
                for key, c in winners.items()
                if anchor.gates is None or len(c.gates) <= anchor.gates
            }
    else:
        examples = search(op, anchor.bits, anchor.gates).best
    circuit = examples.get(target)
    if circuit is None:
        return dict(
            **base,
            status="unrealizable in declared family",
            behaviors_checked=len(examples),
        )
    proof = verify_anchor(anchor, circuit)
    if not proof["equivalent"]:
        raise RuntimeError(f"Synthesis mismatch: {proof}")
    return dict(
        **base,
        status="verified",
        implementation=describe_circuit(circuit),
        check=proof,
        circuit=circuit,
    )


def trace(circuit, word, supply):
    """Inject low samples while clocks keep advancing. Compare with the nominal run."""
    if not word or len(word) != len(supply) or set(word + supply) - set("01"):
        raise ValueError("Input and H must be equal-length nonempty binary strings")
    memory = nominal = (0,) * len(circuit.wires)
    expected, observed, states = [], [], []
    for x, h in zip(word, supply):
        correct, nominal = circuit.step(nominal, int(x))
        actual, memory = circuit.step(memory, int(x), int(h))
        expected.append(str(correct))
        observed.append(str(actual))
        states.append(memory)
    return dict(
        input=word,
        supply=supply,
        nominal="".join(expected),
        observed="".join(observed),
        after=states,
        disagreements=[
            i + 1 for i, (a, b) in enumerate(zip(expected, observed)) if a != b
        ],
    )


def survey():
    counts = [census(n) for n in range(1, 5)]
    families = []
    for bits in range(3):
        recipes, rounds = basis(bits)
        if len(recipes) != 2 ** (2 << bits):
            raise RuntimeError("Incomplete Boolean closure")
        for column in recipes:
            circuit = materialize(recipes, [column] + [0] * bits, True)
            truth = sum(
                y << (2 * s + x)
                for s, row in enumerate(scalar_rows(circuit))
                for x, (y, _) in enumerate(row)
            )
            if truth != column:
                raise RuntimeError("Column failed scalar replay")
        circuits, totals = library(bits)
        audit(circuits)
        total = sum(row["minimal_behaviors"] for row in counts[: 1 << bits])
        if bits < 2 and total != len(circuits):
            raise RuntimeError("Census and enumeration disagree")
        families.append(
            dict(
                bits=bits,
                closure=rounds,
                behaviors_by_gate_budget=totals,
                total=total,
                labeled_implementations=len(recipes) ** (bits + 1),
            )
        )
    return dict(
        census=counts,
        families=families,
        retain_after_00=sum(r["retain_after_00"] for r in counts),
        retain_indefinitely=sum(r["retain_indefinitely"] for r in counts),
    )


def browser_library():
    """Compact witnesses for small budgets plus all recipes for the general case."""
    designs = {}
    for bits in range(3):
        for key, circuit in library(bits)[0].items():
            designs.setdefault(
                signature(key), (circuit.gates, circuit.wires, circuit.out)
            )
    return dict(designs=designs, recipes=basis(2)[0])
