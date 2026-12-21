"""Exact single-operation search over clocked binary circuits. No external packages."""

from collections import Counter, deque
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import product

G = "0010"  # truth bits in 00, 01, 10, 11 order
NAMES = (
    "zero",
    "AND",
    "a AND NOT b",
    "a",
    "b AND NOT a",
    "b",
    "XOR",
    "OR",
    "NOR",
    "XNOR",
    "NOT b",
    "b implies a",
    "NOT a",
    "a implies b",
    "NAND",
    "one",
)


def canonical(rows):
    """Minimize a complete binary Mealy machine, then number from reset in BFS order."""
    groups = (0,) * len(rows)
    while True:
        labels = {}
        new_groups = []
        for row in rows:
            label = tuple((y, groups[t]) for y, t in row)
            new_groups.append(labels.setdefault(label, len(labels)))
        if tuple(new_groups) == groups:
            break
        groups = tuple(new_groups)

    pending = deque([0])
    seen = {groups[0]: 0}
    result = []
    while pending:
        edges = []
        for output, target in rows[pending.popleft()]:
            if groups[target] not in seen:
                seen[groups[target]] = len(seen)
                pending.append(target)
            edges.append((output, seen[groups[target]]))
        result.append(tuple(edges))
    return tuple(result)


def signature(rows):
    return ".".join("".join(f"{y}{t}" for y, t in row) for row in rows)


def distinguish(left, right):
    """Shortest distinguishing word, or None for observational equivalence."""
    pending = deque([(0, 0, "")])
    seen = {(0, 0)}
    while pending:
        a, b, word = pending.popleft()
        for bit in (0, 1):
            y, u = left[a][bit]
            z, v = right[b][bit]
            extended = word + str(bit)
            if y != z:
                return extended
            if (u, v) not in seen:
                seen.add((u, v))
                pending.append((u, v, extended))
    return None


@dataclass(frozen=True)
class Circuit:
    op: str
    gates: tuple
    wires: tuple
    out: int
    heart: bool = False

    @property
    def cost(self):
        return len(self.gates) + len(self.wires)

    def step(self, state, bit, high=1):
        # Scalar interpreter used by the checker, independent of bit-parallel search.
        values = [bit, *state]
        if self.heart:
            if high not in (0, 1):
                raise ValueError("H must be a bit")
            values.append(high)
        for a, b in self.gates:
            values.append(int(self.op[2 * values[a] + values[b]]))
        return values[self.out], tuple(values[w] for w in self.wires)

    def equations(self):
        names = ["x"] + [f"q{i}" for i in range(len(self.wires))]
        if self.heart:
            names.append("H")
        result = []
        for i, (a, b) in enumerate(self.gates):
            result.append(f"g{i} = F({names[a]}, {names[b]})")
            names.append(f"g{i}")
        result.append(f"y = {names[self.out]}")
        result.extend(f"q{i}' = {names[w]}" for i, w in enumerate(self.wires))
        return result


def gate_columns(op, columns, count, gates=()):
    """One bit per (old memory, input) case. Gate sources are earlier columns only."""
    if len(gates) == count:
        yield gates, columns
        return
    base_inputs = len(columns) - len(gates)
    mask = (1 << (1 << base_inputs)) - 1
    for i, a in enumerate(columns):
        for j, b in enumerate(columns):
            result = 0
            for include, term in zip(op, (~a & ~b, ~a & b, a & ~b, a & b)):
                if include == "1":
                    result |= term
            yield from gate_columns(
                op, columns + (result & mask,), count, gates + ((i, j),)
            )


@lru_cache(maxsize=100000)
def behavior(wires, output):
    rows = []
    for state in range(1 << len(wires)):
        row = []
        for bit in (0, 1):
            index = 2 * state + bit
            target = sum(((wire >> index) & 1) << i for i, wire in enumerate(wires))
            row.append(((output >> index) & 1, target))
        rows.append(tuple(row))
    return canonical(rows)


@dataclass
class Catalogue:
    best: dict = field(default_factory=dict)
    counts: Counter = field(default_factory=Counter)
    original: Counter = field(default_factory=Counter)
    layers: list = field(default_factory=list)


def search(op=G, bits=2, gates=2):
    if op not in {f"{i:04b}" for i in range(16)} or not (
        0 <= bits <= 2 and 0 <= gates <= 3
    ):
        raise ValueError("Expected four truth bits, 0..2 memory bits and 0..3 gates")
    book = Catalogue()
    for m, k in product(range(bits + 1), range(gates + 1)):
        size = 2 << m
        columns = tuple(
            sum(((n >> i) & 1) << n for n in range(size)) for i in range(m + 1)
        )
        taps = range(1 + m + k)
        distinct = set()
        count = 0
        for layout, values in gate_columns(op, columns, k):
            for wires in product(taps, repeat=m):
                next_columns = tuple(values[i] for i in wires)
                for out, column in enumerate(values):
                    key = behavior(next_columns, column)
                    count += 1
                    distinct.add(key)
                    book.counts[key] += 1
                    if (m, k, out) == (2, 2, 4):
                        book.original[key] += 1
                    if key not in book.best or book.best[key].cost > m + k:
                        book.best[key] = Circuit(op, layout, wires, out)
        book.layers.append(
            dict(bits=m, gates=k, wirings=count, behaviors=len(distinct))
        )
    return book
