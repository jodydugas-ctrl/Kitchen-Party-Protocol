"""Controller for a simulated Heart outage. The protected store and input recorder
survive the fault. Only the binary circuit's volatile registers are disposable.
"""
from __future__ import annotations

from collections import deque
from functools import cache
from itertools import combinations

from .laws import decide
from .circuits import distinguish
from .closure import scalar_rows


def rank_search(edges):
    """Shortest input reaching the minimum possible image of all starting states."""
    start = frozenset(range(len(edges) // 2))
    queue = deque([(start, "")])
    seen = {start}
    best = start
    witness = ""
    while queue:
        states, word = queue.popleft()
        if len(states) < len(best):
            best, witness = states, word
        if len(best) == 1:
            break
        for bit in (0, 1):
            image = frozenset(edges[2 * s + bit] for s in states)
            if image not in seen:
                seen.add(image)
                queue.append((image, word + str(bit)))
    return dict(rank=len(best), word=witness, destinations=sorted(best))


@cache
def codebook(size):
    """Search shortest distance-four binary codes. XOR translation fixes label 0."""
    if size not in range(1, 5):
        raise ValueError("Expected one to four states")
    if size == 1:
        return ("",)
    for width in range(4, 7):
        candidates = [v for v in range(1 << width) if v.bit_count() >= 4]
        for selected in combinations(candidates, size - 1):
            if all((a ^ b).bit_count() >= 4 for a, b in combinations(selected, 2)):
                return tuple(format(value, f"0{width}b") for value in (0, *selected))
    raise RuntimeError("Distance-four code missing")


def decode(book, evidence, radius=1):
    if not book[0]:
        return 0, "stateless"
    if evidence is None:
        return None, "missing"
    if len(evidence) != len(book[0]) or set(evidence) - set("01"):
        return None, "invalid"
    for i, word in enumerate(book):
        distance = sum(a != b for a, b in zip(word, evidence))
        if distance <= radius:
            return i, "corrected" if distance else "intact"
    return None, "damaged"


def code_distance(book) -> int:
    """Minimum pairwise Hamming distance of a checkpoint codebook."""
    if len(book) <= 1 or not book[0]:
        return 0
    return min(
        sum(a != b for a, b in zip(w1, w2))
        for w1, w2 in combinations(book, 2)
    )


def list_decode(book, evidence, max_flips: int | None = None):
    """List-decode checkpoint evidence by scanning a finite Hamming ball.
    Guarantees true state inclusion with zero false exclusions whenever actual flips <= max_flips.
    """
    if not book[0]:
        return [0], "stateless"
    if evidence is None:
        return [], "missing"
    if len(evidence) != len(book[0]) or set(evidence) - set("01"):
        return [], "invalid"
    d = code_distance(book)
    eff_radius = max(0, d - 2) if max_flips is None else max_flips
    if type(eff_radius) is not int or eff_radius < 0:
        raise ValueError("Expected a nonnegative integer flip bound")
    candidates = [
        i
        for i, word in enumerate(book)
        if sum(a != b for a, b in zip(word, evidence)) <= eff_radius
    ]
    if not candidates:
        return [], "beyond_list_radius"
    if len(candidates) == 1:
        return candidates, "list_unique"
    return candidates, "list_narrowed"


def list_fault_profile(book, flips, radius):
    """Exhaust the finite checkpoint fault shell, independently of the input trace."""
    if not 0 <= flips <= radius <= 3:
        raise ValueError("Expected flips <= radius <= 3")
    histogram = {}
    excluded = 0
    for state, stored in enumerate(book):
        for mask in combinations(range(len(stored)), min(flips, len(stored))):
            damaged = "".join(str(1-int(b)) if i in mask else b for i, b in enumerate(stored))
            candidates, _ = list_decode(book, damaged, radius)
            excluded += int(state not in candidates)
            size = str(len(candidates))
            histogram[size] = histogram.get(size, 0) + 1
    return dict(flips=flips, radius=radius, trials=sum(histogram.values()),
                candidate_counts=histogram, true_state_exclusions=excluded)


def corrupt(word, fault):
    if fault == "erase":
        return None
    flips = {"none": 0, "single": 1, "double": 2, "triple": 3}[fault]
    return "".join(str(1 - int(c)) if i < flips else c for i, c in enumerate(word))


def paths_from_reset(rows):
    paths = {0: ""}
    queue = deque([0])
    while queue:
        state = queue.popleft()
        for bit, (_, target) in enumerate(rows[state]):
            if target not in paths:
                paths[target] = paths[state] + str(bit)
                queue.append(target)
    return paths


def rooted(rows, start):
    """Relabel a machine so start becomes state zero for product verification."""
    order = [start] + [i for i in range(len(rows)) if i != start]
    positions = {s: i for i, s in enumerate(order)}
    return tuple(tuple((y, positions[t]) for y, t in rows[i]) for i in order)


class Controller:
    """Hold during H=0, verify a fresh circuit, then settle delayed observations."""

    def __init__(self, rows, circuit, shield="legacy", decode_mode="unique"):
        if decode_mode not in ("unique", "list"):
            raise ValueError(f"Unknown decode_mode: {decode_mode!r}")
        self.rows = rows
        self.circuit = circuit
        self.shield = shield
        self.decode_mode = decode_mode
        self.radius = 1
        if shield in ("legacy", "observe"):
            self.book = codebook(len(rows))
        else:
            from .immunity import protection

            self.book, self.radius = protection(len(rows), shield)
        self.paths = paths_from_reset(rows)
        self.checked = {}
        self.memory = self.rebuild(0)
        self.saved = None if shield == "observe" else self.book[0]
        self.possible = {0}
        self.pending = []
        self.down = False
        self.events = []
        self.settlements = {}

    def challenge(self, logical, memory):
        pair = (logical, memory)
        if pair not in self.checked:
            physical = sum(bit << i for i, bit in enumerate(memory))
            witness = distinguish(
                rooted(self.rows, logical), rooted(scalar_rows(self.circuit), physical)
            )
            if witness is not None:
                raise ValueError(f"Restoration refused. Distinguishing input {witness}")
            self.checked[pair] = True

    def rebuild(self, logical):
        """Start with blank registers. No probe output reaches the receiver."""
        memory = (0,) * len(self.circuit.wires)
        for token in self.paths[logical]:
            _, memory = self.circuit.step(memory, int(token))
        self.challenge(logical, memory)
        return memory

    def advance(self, tick, x, now):
        candidates = [self.rows[s][x] for s in sorted(self.possible)]
        after = {t for _, t in candidates}
        values = {y for y, _ in candidates}
        if self.memory is not None:
            y, physical = self.circuit.step(self.memory, x)
            if values != {y} or len(after) != 1:
                raise ValueError("Output disagreement before settlement")
            self.challenge(next(iter(after)), physical)
            self.memory = physical
        elif len(after) == 1:
            for prior in self.possible:
                y, registers = self.circuit.step(self.rebuild(prior), x)
                expected, target = self.rows[prior][x]
                if y != expected:
                    raise ValueError("Recovery output conflict")
                self.challenge(target, registers)
            state = next(iter(after))
            self.memory = self.rebuild(state)
            self.events.append(
                dict(
                    event="synchronized",
                    source=tick,
                    at=now,
                    state=state,
                    path=self.paths[state],
                )
            )
        self.possible = after
        self.saved = (
            self.book[next(iter(after))]
            if len(after) == 1 and self.shield != "observe"
            else None
        )
        if len(values) == 1 and self.memory is not None:
            if tick in self.settlements:
                raise ValueError("Duplicate settlement")
            self.settlements[tick] = (next(iter(values)), now)

    def accept(self, tick, x, high, fault):
        if self.shield == "legacy" and fault == "triple":
            raise ValueError(
                "Three flips exceed the legacy guarantee. Select a tested --shield."
            )
        action, _ = decide("ContinuityLaw", "on" if high else "outage", "none",
                           state="held" if self.down else "live")
        if action == "hold_state":
            if not self.down:
                self.events.append(dict(event="outage", at=tick))
                self.outage_bound = 3 if fault == "triple" else 2
                self.saved = (
                    corrupt(self.saved, fault)
                    if self.saved is not None and self.shield != "observe"
                    else None
                )
                self.possible = set()
                self.memory = None
                self.checked.clear()
                self.down = True
            self.pending.append((tick, x))
            return
        if self.down:
            state, status = decode(self.book, self.saved, self.radius)
            narrowed_list: list[int] | None = None
            if (
                state is None
                and self.decode_mode == "list"
                and self.shield != "observe"
                and self.saved is not None
            ):
                l_cands, l_status = list_decode(
                    self.book, self.saved, max_flips=max(self.radius, self.outage_bound)
                )
                if len(l_cands) == 1:
                    state = l_cands[0]
                    status = "list_unique"
                elif 1 < len(l_cands) < len(self.rows):
                    narrowed_list = l_cands
                    status = l_status
            self.possible = (
                {state}
                if state is not None
                else set(narrowed_list)
                if narrowed_list is not None
                else set(range(len(self.rows)))
            )
            self.events.append(
                dict(
                    event="checkpoint",
                    at=tick,
                    status=status,
                    replay=len(self.pending),
                    state=state,
                    candidates=sorted(self.possible),
                )
            )
            outcome, _ = decide("ContinuityLaw", "on",
                                "exceeds_radius" if state is None else
                                "within_radius" if status == "corrected" else "none", state="held")
            if outcome == "recover_ok" and state is not None:
                self.memory = self.rebuild(state)
            self.down = False
            for earlier, bit in self.pending:
                self.advance(earlier, bit, tick)
            self.pending.clear()
        self.advance(tick, x, tick)


def recover(rows, circuit, word, signal, fault="none", shield="legacy", decode_mode="unique"):
    if not word or len(word) != len(signal) or set(word + signal) - set("01"):
        raise ValueError("Expected equally long nonempty binary input and signal")
    if fault not in ("none", "single", "double", "erase", "triple"):
        raise ValueError("Unknown checkpoint fault")
    controller = Controller(rows, circuit, shield, decode_mode=decode_mode)
    for tick, (x, h) in enumerate(zip(word, signal), 1):
        controller.accept(tick, int(x), int(h), fault)
    expected = []
    raw = []
    logical = 0
    memory = (0,) * len(circuit.wires)
    for x, h in zip(word, signal):
        y, logical = rows[logical][int(x)]
        expected.append(str(y))
        z, memory = circuit.step(memory, int(x), int(h))
        raw.append(str(z))
    accepted = []
    times = []
    for tick in range(1, len(word) + 1):
        value, when = controller.settlements.get(tick, ("?", None))
        accepted.append(str(value))
        times.append(when)
    errors = [
        i + 1 for i, (a, b) in enumerate(zip(accepted, expected)) if a != "?" and a != b
    ]
    return dict(
        input=word,
        signal=signal,
        fault=fault,
        expected="".join(expected),
        unprotected="".join(raw),
        settled="".join(accepted),
        settled_at=times,
        held=[i + 1 for i, v in enumerate(times) if v is None],
        incorrect=errors,
        events=controller.events,
        final="offline"
        if controller.down
        else "verified"
        if controller.memory is not None
        else "ambiguous",
        shield=shield,
        decode_mode=decode_mode,
        **({"list_profile": list_fault_profile(controller.book,
            {"none": 0, "single": 1, "double": 2, "triple": 3}[fault],
            max(controller.radius, 3 if fault == "triple" else 2))}
            if decode_mode == "list" and fault != "erase" and shield != "observe" else {}),
        checkpoint_bits=0 if shield == "observe" else len(controller.book[0]),
        pending=len(controller.pending),
        candidates=sorted(controller.possible),
        best_observation=rank_search(tuple(t for row in rows for _, t in row)),
    )


class ReplayIndex:
    """Build O(sqrt(T)) state maps once, then answer repeated cuts in O(sqrt(T)) time."""

    def __init__(self, rows, word, catalyst=None):
        from math import isqrt
        if not rows or not word or set(word) - set("01"):
            raise ValueError("Expected a machine and a nonempty binary word")
        self.rows = tuple(tuple(row) for row in rows)
        self.word = word
        self.block_size = isqrt(len(word) - 1) + 1
        self.summaries = []
        n = len(rows)
        scratch = [0] * n if catalyst is None else catalyst
        original = tuple(scratch[:n])
        try:
            if len(scratch) < n:
                scratch.extend([0] * (n - len(scratch)))
            for start in range(0, len(word), self.block_size):
                for s in range(n):
                    scratch[s] = s
                for ch in word[start:start + self.block_size]:
                    x = int(ch)
                    for s in range(n):
                        scratch[s] = self.rows[scratch[s]][x][1]
                self.summaries.append(tuple(scratch[:n]))
        finally:
            scratch[:n] = original
        self.restored = tuple(scratch[:n]) == original

    def cuts(self, ticks):
        """Account for one build across all requested cuts."""
        if not ticks:
            raise ValueError("Supply at least one tick")
        cuts = [self.cut(tick) for tick in ticks]
        return dict(build_transitions=len(self.word) * len(self.rows),
                    stored_summaries=len(self.summaries),
                    replay_steps=sum(c["replay_steps"] for c in cuts),
                    cuts=[{k: c[k] for k in ("target_tick", "state_after_tick",
                          "output_at_tick", "replay_steps")} for c in cuts])

    def cut(self, target_tick=None):
        k = len(self.word) if target_tick is None else target_tick
        if not isinstance(k, int) or not 1 <= k <= len(self.word):
            raise ValueError(f"target_tick {k} outside 1..{len(self.word)}")
        block = (k - 1) // self.block_size
        state = 0
        for i in range(block):
            state = self.summaries[i][state]
        start = block * self.block_size
        for pos in range(start, k):
            output, state = self.rows[state][int(self.word[pos])]
        return dict(horizon=len(self.word), target_tick=k, block_size=self.block_size,
                    stored_summaries=len(self.summaries), peak_stored_checkpoints=len(self.summaries),
                    build_transitions=len(self.word) * len(self.rows), replay_steps=block + k - start,
                    output_at_tick=output, state_after_tick=state, catalyst_restored=self.restored)


def sqrt_tree_replay(rows, word: str, target_tick: int | None = None, catalyst=None) -> dict:
    """One-shot build and query. Reuse ReplayIndex for multiple cuts."""
    return ReplayIndex(rows, word, catalyst).cut(target_tick)
