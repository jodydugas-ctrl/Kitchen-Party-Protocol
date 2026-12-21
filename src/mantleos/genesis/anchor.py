"""Nucleus Anchor Code, finite deterministic profile. Pure evaluation, no effects."""
from __future__ import annotations

from collections import deque
from hashlib import sha256
import json
from dataclasses import dataclass
from itertools import product
from math import prod
from pathlib import Path
import re

from .circuits import canonical


from types import MappingProxyType


def finite_domain(items):
    return "in {" + ", ".join(map(str, items)) + "}"


def _domain_tokens(parts):
    text = " ".join(parts)
    match = re.fullmatch(r"in +\{([^{}]+)\}", text)
    if not match:
        raise ValueError("Expected in {value, ...}")
    values = tuple(v.strip() for v in match.group(1).split(","))
    if any(not v or len(v.split()) != 1 or v in {"in", "*", "->"} for v in values):
        raise ValueError("Invalid domain symbol")
    return values


@dataclass(frozen=True)
class Anchor:
    name: str
    inputs: dict
    states: tuple
    outputs: tuple
    table: dict
    boundaries: dict
    bits: int
    gates: int | None
    heart: bool = False
    source: str = ""

    def __post_init__(self):
        for key in ("inputs", "table", "boundaries"):
            object.__setattr__(self, key, MappingProxyType(dict(getattr(self, key))))

    @property
    def assertions(self):
        rows = (line.partition("#")[0].split() for line in self.source.splitlines())
        return tuple(tuple(row[1:]) for row in rows if row[:1] == ["assert"])

    def step(self, state, *values):
        return self.evaluate(*values, state=state)

    def binary(self):
        if list(self.inputs.values()) != [("0", "1")]:
            raise ValueError("Synthesis requires one input with domain 0 1")
        index = {state: i for i, state in enumerate(self.states)}
        rows = []
        for state in self.states:
            row = []
            for x in "01":
                y, target = self.table[state, x]
                if y not in ("0", "1"):
                    raise ValueError(
                        "Synthesis requires binary outputs on binary inputs"
                    )
                row.append((int(y), index[target]))
            rows.append(tuple(row))
        return canonical(rows)

    def evaluate(self, *values: str, state: str | None = None) -> tuple[str, str]:
        """Evaluate one transition deterministically against declared domains."""
        cur_state = self.states[0] if state is None else state
        if cur_state not in self.states:
            raise ValueError(f"Unknown state {cur_state!r} not in {self.states}")
        if len(values) != len(self.inputs):
            raise ValueError(f"Expected {len(self.inputs)} inputs for {self.name}, got {len(values)}")
        for idx, (val, (inp_name, dom)) in enumerate(zip(values, self.inputs.items())):
            valid_boundary = (idx == 0 and len(self.inputs) == 1 and val in self.boundaries)
            if val not in dom and not valid_boundary:
                raise ValueError(f"Invalid value {val!r} for input {inp_name!r} (expected {dom})")
        return self.table[(cur_state, *values)]


def parse(source):
    lines = [line.partition("#")[0].split() for line in source.splitlines()]
    lines = [line for line in lines if line]
    if not lines or len(lines[0]) != 2 or lines[0][0] != "anchor":
        raise ValueError("Expected anchor NAME")
    name = lines[0][1]
    if not re.fullmatch(r"[A-Za-z][A-Za-z_0-9]*", name) or name in set("OHCNKSPFIVWU"):
        raise ValueError("Invalid Anchor identifier")
    inputs, boundaries, declarations = {}, {}, {}
    rules, invariants = [], []
    for command, *args in lines[1:]:
        if command == "input" and len(args) >= 2 and args[0] not in inputs:
            if not re.fullmatch(r"[A-Za-z][A-Za-z_0-9]*", args[0]) or args[0] == "in":
                raise ValueError("Invalid input identifier")
            domain = _domain_tokens(args[1:])
            if "0" in domain and not all(x.isdecimal() for x in domain):
                raise ValueError("0 requires a numeric domain")
            inputs[args[0]] = domain
        elif (
            command in ("states", "outputs", "budget", "supply")
            and command not in declarations
        ):
            declarations[command] = _domain_tokens(args) if command in ("states","outputs") else tuple(args)
        elif (
            command in ("pause", "restart")
            and len(args) == 2
            and args[0] not in boundaries
        ):
            boundaries[args[0]] = (command, args[1])
        elif command in ("on", "assert"):
            (rules if command == "on" else invariants).append(args)
        else:
            raise ValueError(f"Malformed or duplicate declaration: {command} {args}")
    if not inputs or not {"states", "outputs"} <= declarations.keys():
        raise ValueError("Declare inputs, states and outputs")
    states, outputs = declarations["states"], declarations["outputs"]
    domains = [states, *inputs.values()]
    for domain in [*domains, outputs]:
        if not domain or len(set(domain)) != len(domain) or set(domain) & {"*", "->"}:
            raise ValueError(f"Empty, reserved or duplicate domain value: {domain}")
    if prod(map(len, domains)) > 65536:
        raise ValueError("Finite profile limited to 65536 ordinary cases")
    budget = declarations.get("budget", ("2", "3"))
    if (
        len(budget) != 2
        or budget[0] not in ("0", "1", "2")
        or budget[1] not in (*"0123456789", "any")
    ):
        raise ValueError("budget expects memory bits 0..2 and gates 0..9 or any")
    bits = int(budget[0])
    gates = None if budget[1] == "any" else int(budget[1])
    supply = declarations.get("supply", ("none",))
    if supply not in (("none",), ("high",)):
        raise ValueError("supply expects none or high")
    heart = supply == ("high",)
    table = {}
    for assertion, group in [(False, rules), (True, invariants)]:
        for rule in group:
            width = len(domains)
            if len(rule) != width + 3 or rule[width] != "->":
                raise ValueError(f"Bad arity or arrow: {rule}")
            if not assertion and len(states) == 1 and rule[0] == "*":
                raise ValueError("Name the singleton state explicitly")
            choices = []
            for token, domain in zip(rule[:width], domains):
                if token == "*":
                    choices.append(domain)
                elif token in domain:
                    choices.append((token,))
                else:
                    raise ValueError(f"Undeclared pattern value: {token}")
            expected = tuple(rule[-2:])
            for token, domain in zip(expected, (outputs, states)):
                if token not in domain and not (assertion and token == "*"):
                    raise ValueError(f"Undeclared consequence: {token}")
            for point in product(*choices):
                if assertion:
                    if point not in table or any(
                        a != "*" and a != b for a, b in zip(expected, table[point])
                    ):
                        raise ValueError(
                            f"Invariant failed at {point}: expected {expected}, got {table.get(point)}"
                        )
                elif point in table:
                    raise ValueError(f"Overlapping rules at {point}")
                else:
                    table[point] = expected
    for point in product(*domains):
        if point not in table:
            raise ValueError(f"Missing case at {point}")
    if len(table) + len(states) * len(boundaries) > 65536:
        raise ValueError("Boundary expansion exceeds 65536")
    for symbol, (mode, output) in boundaries.items():
        if (
            len(inputs) != 1
            or symbol in domains[1]
            or symbol in ("in", "*", "->")
            or output not in outputs
        ):
            raise ValueError(f"Invalid boundary: {symbol}")
        for state in states:
            table[state, symbol] = (output, state if mode == "pause" else states[0])
    return Anchor(name, inputs, states, outputs, table, boundaries, bits, gates, heart, source)


def load(path):
    return parse(Path(path).read_text(encoding="utf-8-sig"))


def verify(anchor, circuit):
    """BFS over original named states × physical registers. Return a shortest witness."""
    anchor.binary()
    reset = (0,) * len(circuit.wires)
    start = (anchor.states[0], reset)
    queue = deque([(*start, ())])
    seen = {start}
    edges = 0
    while queue:
        state, memory, prefix = queue.popleft()
        for token in ("0", "1", *anchor.boundaries):
            expected, successor = anchor.table[state, token]
            if token in anchor.boundaries:
                mode, actual = anchor.boundaries[token]
                after = memory if mode == "pause" else reset
            else:
                value, after = circuit.step(memory, int(token))
                actual = str(value)
            edges += 1
            if actual != expected:
                return dict(
                    equivalent=False,
                    witness=[*prefix, token],
                    expected=expected,
                    actual=actual,
                )
            if (successor, after) not in seen:
                seen.add((successor, after))
                queue.append((successor, after, (*prefix, token)))
    return dict(equivalent=True, pairs=len(seen), transitions=edges)


def audit_anchor_semantics(anchor: Anchor) -> dict:
    """Audit an Nucleus Anchor contract for translation-gap defects (arXiv:2610.08144):
    unreachable states, dead outputs, zero-influence dummy inputs, and vacuous invariants.
    """
    alphabet = list(product(*anchor.inputs.values()))
    seen_states = {anchor.states[0]}
    queue = deque([anchor.states[0]])
    seen_outputs = set()
    while queue:
        st = queue.popleft()
        for pt in alphabet:
            out, nxt = anchor.table[(st, *pt)]
            seen_outputs.add(out)
            if nxt not in seen_states:
                seen_states.add(nxt)
                queue.append(nxt)
        for sym in anchor.boundaries:
            b_out, b_nxt = anchor.table[(st, sym)]
            seen_outputs.add(b_out)
            if b_nxt not in seen_states:
                seen_states.add(b_nxt)
                queue.append(b_nxt)

    reachable_states = [s for s in anchor.states if s in seen_states]
    unreachable_states = [s for s in anchor.states if s not in seen_states]
    dead_outputs = [o for o in anchor.outputs if o not in seen_outputs]

    input_names = list(anchor.inputs.keys())
    input_doms = list(anchor.inputs.values())
    input_influence: dict[str, dict] = {}
    dead_inputs: list[str] = []
    for j, (inp_name, dom) in enumerate(zip(input_names, input_doms)):
        other_doms = [d for idx, d in enumerate(input_doms) if idx != j]
        other_tuples = list(product(*other_doms)) if other_doms else [()]
        total_ctx = len(reachable_states) * len(other_tuples)
        influential_ctx = 0
        if len(dom) > 1:
            for st in reachable_states:
                for oth in other_tuples:
                    outcomes = set()
                    for val in dom:
                        full_pt = list(oth[:j]) + [val] + list(oth[j:])
                        outcomes.add(anchor.table[(st, *full_pt)])
                    if len(outcomes) > 1:
                        influential_ctx += 1
        input_influence[inp_name] = {
            "influential_contexts": influential_ctx,
            "total_contexts": total_ctx,
            "ratio": round(influential_ctx / max(1, total_ctx), 4),
        }
        if influential_ctx == 0:
            dead_inputs.append(inp_name)

    domains = [anchor.states, *input_doms]
    assert_rules = []
    if anchor.source:
        raw_lines = [ln.partition("#")[0].split() for ln in anchor.source.splitlines()]
        assert_rules = [ln[1:] for ln in raw_lines if ln and ln[0] == "assert"]

    vacuous_invariants = []
    # Intersect the allowed output/state choices per point. Count each
    # changed consequence once even when multiple assertions overlap.
    constrained = {}
    outcomes = len(anchor.outputs) * len(anchor.states)
    for idx, rule in enumerate(assert_rules):
        choices = [dom if tok == "*" else (tok,) for tok, dom in zip(rule, domains)]
        fixes_output, fixes_state = (token != "*" for token in rule[-2:])
        matches = 0
        for pt in product(*choices):
            if pt[0] not in seen_states:
                continue
            matches += 1
            y, s = constrained.get(pt, (False, False))
            constrained[pt] = (y or fixes_output, s or fixes_state)
        allowed = (1 if fixes_output else len(anchor.outputs)) * (1 if fixes_state else len(anchor.states))
        if not matches or outcomes == allowed:
            vacuous_invariants.append(dict(index=idx, rule=" ".join(rule),
                                           reachable_matches=matches, mutations_killed=0))

    killed = sum(outcomes - (1 if y else len(anchor.outputs)) * (1 if s else len(anchor.states))
                 for y, s in constrained.values())
    total_mutations = len(reachable_states) * len(alphabet) * (outcomes - 1)
    semantically_sound = (
        not unreachable_states
        and not dead_outputs
        and not dead_inputs
        and not vacuous_invariants
    )
    return {
        "name": anchor.name,
        "semantically_sound": semantically_sound,
        "scope": "finite structural checks only",
        "host_intent_verified": False,
        "reachable_states": reachable_states,
        "unreachable_states": unreachable_states,
        "emitted_outputs": [o for o in anchor.outputs if o in seen_outputs],
        "dead_outputs": dead_outputs,
        "input_influence": input_influence,
        "dead_inputs": dead_inputs,
        "invariant_count": len(assert_rules),
        "vacuous_invariants": vacuous_invariants,
        "mutations_killed": killed,
        "mutation_kill_rate": killed / total_mutations if total_mutations else None,
        "total_reachable_mutations": total_mutations,
    }


def minimize_anchor(anchor: Anchor) -> dict:
    """Mealy congruence quotient:
    prune unreachable states, collapse bisimilar states, and emit shortest apartness witnesses.
    """
    alphabet = list(product(*anchor.inputs.values()))
    seen = {anchor.states[0]}
    reach_order = [anchor.states[0]]
    queue = deque([anchor.states[0]])
    while queue:
        st = queue.popleft()
        for pt in alphabet:
            _, nxt = anchor.table[(st, *pt)]
            if nxt not in seen:
                seen.add(nxt)
                reach_order.append(nxt)
                queue.append(nxt)

    witnesses: dict[tuple[str, str], tuple[tuple[str, ...], ...]] = {}
    for i, p in enumerate(reach_order):
        for q in reach_order[i + 1:]:
            for x in alphabet:
                if anchor.table[(p, *x)][0] != anchor.table[(q, *x)][0]:
                    witnesses[(p, q)] = (x,)
                    witnesses[(q, p)] = (x,)
                    break

    changed = True
    while changed:
        changed = False
        pending_updates: dict[tuple[str, str], tuple[tuple[str, ...], ...]] = {}
        for i, p in enumerate(reach_order):
            for q in reach_order[i + 1:]:
                if (p, q) in witnesses:
                    continue
                for x in alphabet:
                    np = anchor.table[(p, *x)][1]
                    nq = anchor.table[(q, *x)][1]
                    if np != nq and (np, nq) in witnesses:
                        w = (x, *witnesses[(np, nq)])
                        pending_updates[(p, q)] = w
                        pending_updates[(q, p)] = w
                        break
        if pending_updates:
            witnesses.update(pending_updates)
            changed = True

    assigned = set()
    classes: list[tuple[str, ...]] = []
    state_to_rep: dict[str, str] = {}
    for p in reach_order:
        if p in assigned:
            continue
        cls = tuple(q for q in reach_order if q not in assigned and (p, q) not in witnesses)
        for q in cls:
            assigned.add(q)
            state_to_rep[q] = cls[0]
        classes.append(cls)

    rep_states = tuple(c[0] for c in classes)
    min_bits = anchor.bits  # Keep the authored hardware ceiling.
    gate_tok = "any" if anchor.gates is None else str(anchor.gates)
    lines = [f"anchor {anchor.name}"]
    for inp_name, dom in anchor.inputs.items():
        lines.append(f"input {inp_name} " + finite_domain(dom))
    lines.append("states " + finite_domain(rep_states))
    lines.append("outputs " + finite_domain(anchor.outputs))
    lines.append(f"budget {min_bits} {gate_tok}")
    lines.append(f"supply {'high' if anchor.heart else 'none'}")
    for sym, (mode, b_out) in anchor.boundaries.items():
        lines.append(f"{mode} {sym} {b_out}")
    for rep in rep_states:
        for pt in alphabet:
            out, nxt = anchor.table[(rep, *pt)]
            lines.append(f"on {rep} {' '.join(pt)} -> {out} {state_to_rep[nxt]}")
    assertions = set()
    for line in anchor.source.splitlines():
        fields = line.partition("#")[0].split()
        if fields[:1] != ["assert"]:
            continue
        if fields[1] != "*":
            if fields[1] not in state_to_rep:
                continue
            fields[1] = state_to_rep[fields[1]]
        if fields[-1] != "*":
            fields[-1] = state_to_rep[fields[-1]]
        assertions.add(" ".join(fields))
    lines.extend(sorted(assertions))
    minimized_source = "\n".join(lines) + "\n"
    min_anchor = parse(minimized_source)

    # Product BFS behavioral equivalence proof between original and quotient Mealy machine
    q_prod = deque([(anchor.states[0], min_anchor.states[0])])
    seen_prod = {(anchor.states[0], min_anchor.states[0])}
    while q_prod:
        s_orig, s_min = q_prod.popleft()
        for pt in [*alphabet, *((sym,) for sym in anchor.boundaries)]:
            y1, n1 = anchor.table[(s_orig, *pt)]
            y2, n2 = min_anchor.table[(s_min, *pt)]
            if y1 != y2:
                raise RuntimeError(f"Quotient mismatch at {(s_orig, s_min, pt)}: {y1} != {y2}")
            if (n1, n2) not in seen_prod:
                seen_prod.add((n1, n2))
                q_prod.append((n1, n2))

    apartness_list = []
    for i, c1 in enumerate(classes):
        for c2 in classes[i + 1:]:
            apartness_list.append({
                "states": [c1[0], c2[0]],
                "witness": [" ".join(step) for step in witnesses[(c1[0], c2[0])]],
            })
    return {
        "name": anchor.name,
        "original_states": len(anchor.states),
        "reachable_states": len(reach_order),
        "minimal_states": len(classes),
        "already_minimal": len(classes) == len(anchor.states),
        "equivalence_classes": [list(c) for c in classes],
        "apartness_witnesses": apartness_list,
        "product_pairs_verified": len(seen_prod),
        "equivalent": True,
        "minimized_source": minimized_source,
        "minimized_anchor": min_anchor,
    }


def compare_anchors(candidate: Anchor, reference: Anchor, *, allow_renaming: bool = False) -> dict:
    """Exact output equivalence from reset, optionally up to output-label bijection (arXiv:2612.24695)."""
    if (list(candidate.inputs.items()) != list(reference.inputs.items())
            or set(candidate.boundaries) != set(reference.boundaries)):
        raise ValueError("Reference alphabet mismatch")
    alphabet = list(product(*candidate.inputs.values())) + [(s,) for s in sorted(candidate.boundaries)]
    start = (candidate.states[0], reference.states[0])
    parents = {start: None}
    queue = deque([start])
    out_map: dict[str, str] = {}
    inv_map: dict[str, str] = {}
    while queue:
        pair = queue.popleft()
        for x in alphabet:
            y, p = candidate.table[(pair[0], *x)]
            z, q = reference.table[(pair[1], *x)]
            if allow_renaming:
                mapped = out_map.get(y)
                rev = inv_map.get(z)
                if (mapped is not None and mapped != z) or (rev is not None and rev != y):
                    steps = [list(x)]
                    cur = pair
                    while parents[cur] is not None:
                        cur, symbol = parents[cur]
                        steps.append(list(symbol))
                    return dict(equivalent=False, witness=steps[::-1], actual=y, expected=z,
                                output_bijection=dict(out_map))
                out_map[y] = z
                inv_map[z] = y
            elif y != z:
                steps = [list(x)]
                cur = pair
                while parents[cur] is not None:
                    cur, symbol = parents[cur]
                    steps.append(list(symbol))
                return dict(equivalent=False, witness=steps[::-1], actual=y, expected=z)
            if (p, q) not in parents:
                parents[p, q] = (pair, x)
                queue.append((p, q))
    res = dict(equivalent=True, pairs=len(parents), witness=None)
    if allow_renaming:
        res["output_bijection"] = dict(out_map)
    return res


def learn_mealy_anchor(
    name: str,
    input_domains: dict[str, list[str] | tuple[str, ...]],
    oracle_trace,
    *,
    max_states: int = 8,
    probe_depth: int | None = None,
    query_budget: int = 100000,
    extra_test_words: list[tuple[tuple[str, ...], ...]] | None = None,
    gates: int | str = "any",
    supply: str = "high",
) -> dict:
    """Observation table and W-method tests for a deterministic resettable teacher.
    Full coverage is conditional on the caller's state bound. Shorter probes
    are evidence only. Exhausting the budget never returns a partial success.
    """
    if type(query_budget) is not int or query_budget < 1:
        raise ValueError("Expected a positive query budget")
    if type(max_states) is not int or max_states < 1 or (probe_depth is not None and (type(probe_depth) is not int or probe_depth < 1)):
        raise ValueError("State and probe limits must be positive")
    if not input_domains:
        raise ValueError("learn_mealy_anchor requires at least one input domain")
    clean_domains = {str(k): tuple(str(v) for v in vals) for k, vals in input_domains.items()}
    alphabet = list(product(*clean_domains.values()))
    if not alphabet:
        raise ValueError("Empty input alphabet")

    cache_traces: dict[tuple[tuple[str, ...], ...], tuple[str, ...]] = {(): ()}
    oracle_calls = 0

    def query(word: tuple[tuple[str, ...], ...]) -> tuple[str, ...]:
        nonlocal oracle_calls
        if word in cache_traces:
            return cache_traces[word]
        if oracle_calls >= query_budget:
            raise ValueError("Conformance query budget exhausted")
        oracle_calls += 1
        out = tuple(str(y) for y in oracle_trace(list(word)))
        if len(out) != len(word):
            raise ValueError(f"Oracle trace length mismatch: len({out}) != len({word})")
        for k in range(1, len(word) + 1):
            if cache_traces.setdefault(word[:k], out[:k]) != out[:k]:
                raise ValueError("Oracle gave inconsistent outputs on a shared prefix")
        return out

    def eval_suffix(prefix: tuple[tuple[str, ...], ...], suffix: tuple[tuple[str, ...], ...]) -> tuple[str, ...]:
        full = query(prefix + suffix)
        return full[len(prefix):]

    counterexamples = []
    access_prefixes: list[tuple[tuple[str, ...], ...]] = [()]
    suffixes: list[tuple[tuple[str, ...], ...]] = [(a,) for a in alphabet]

    def row_sig(prefix: tuple[tuple[str, ...], ...]) -> tuple[tuple[str, ...], ...]:
        return tuple(eval_suffix(prefix, e) for e in suffixes)

    while True:
        # 1. Close observation table keeping pairwise-apart canonical access prefixes
        while True:
            sig_to_prefix = {row_sig(s): s for s in access_prefixes}
            added = False
            for s in list(access_prefixes):
                for a in alphabet:
                    cand = s + (a,)
                    csig = row_sig(cand)
                    if csig not in sig_to_prefix:
                        if len(access_prefixes) >= max_states:
                            raise ValueError(f"Target exceeds max_states={max_states}")
                        access_prefixes.append(cand)
                        sig_to_prefix[csig] = cand
                        added = True
                        break
                if added:
                    break
            if not added:
                break

        # 2. Construct candidate Mealy machine over S
        sig_to_idx = {row_sig(s): idx for idx, s in enumerate(access_prefixes)}
        n_states = len(access_prefixes)
        trans: list[dict[tuple[str, ...], tuple[str, int]]] = [{} for _ in range(n_states)]
        for idx, s in enumerate(access_prefixes):
            for a in alphabet:
                y = eval_suffix(s, (a,))[0]
                nxt_idx = sig_to_idx[row_sig(s + (a,))]
                trans[idx][a] = (y, nxt_idx)

        def sim_hypothesis(word: tuple[tuple[str, ...], ...]) -> tuple[list[str], list[int]]:
            st = 0
            outs: list[str] = []
            visited = [0]
            for sym in word:
                y, st = trans[st][sym]
                outs.append(y)
                visited.append(st)
            return outs, visited

        # 3. Bounded W-method conformance check + extra_test_words
        required_depth = max_states - n_states + 1
        eff_depth = probe_depth if probe_depth is not None else required_depth
        # Every suffix must distinguish the same rows in the hypothesis and
        # the observation table. Access prefixes are prefix-closed.
        for idx, prefix in enumerate(access_prefixes):
            if sim_hypothesis(prefix)[1][-1] != idx:
                raise ValueError("Invalid state cover")
            for suffix in suffixes:
                predicted = sim_hypothesis(prefix + suffix)[0]
                if tuple(predicted) != query(prefix + suffix):
                    raise ValueError("Inconsistent characterizing suffix")
        counterexample: tuple[tuple[str, ...], ...] | None = None
        for s in access_prefixes:
            for d in range(1, eff_depth + 1):
                for mid in product(alphabet, repeat=d):
                    for e in suffixes:
                        w = s + mid + e
                        hyp_out, _ = sim_hypothesis(w)
                        if tuple(hyp_out) != query(w):
                            counterexample = w
                            break
                    if counterexample is not None:
                        break
                if counterexample is not None:
                    break
            if counterexample is not None:
                break

        if counterexample is None and extra_test_words:
            for raw_w in extra_test_words:
                w = tuple(tuple(str(x) for x in step) for step in raw_w)
                if not w:
                    continue
                if any(a not in trans[0] for a in w):
                    raise ValueError("Test word outside input alphabet")
                hyp_out, _ = sim_hypothesis(w)
                if tuple(hyp_out) != query(w):
                    counterexample = w
                    break

        if counterexample is None:
            break

        counterexamples.append([" ".join(a) for a in counterexample])
        # 4. Rivest-Schapire counterexample breakpoint decomposition -> add distinguishing suffix
        _, states_visited = sim_hypothesis(counterexample)
        m = len(counterexample)
        added_suffix = False
        for t in range(1, m):
            u_t = access_prefixes[states_visited[t]]
            rem = counterexample[t:]
            cur_tail = eval_suffix(u_t, rem)
            # Compare behavior from u_{t-1} + (cex[t-1],) vs u_t on rem
            u_prev_step = access_prefixes[states_visited[t - 1]] + (counterexample[t - 1],)
            step_tail = eval_suffix(u_prev_step, rem)
            if step_tail != cur_tail:
                for k in range(len(rem)):
                    suf = rem[k:]
                    if suf and suf not in suffixes:
                        suffixes.append(suf)
                        added_suffix = True
                break
        if not added_suffix:
            for k in range(m):
                suf = counterexample[k:]
                if suf and suf not in suffixes:
                    suffixes.append(suf)

    # Emit verified stateful Nucleus Anchor Code contract
    pascal = re.sub(r"[^A-Za-z0-9]", "", "".join(p.capitalize() for p in re.split(r"[^A-Za-z0-9]+", name))) or "LearnedMealy"
    if not pascal[0].isalpha():
        pascal = f"Mealy{pascal}"
    state_names = [f"s{i}" for i in range(n_states)]
    emitted_outs: list[str] = []
    for idx in range(n_states):
        for a in alphabet:
            y = trans[idx][a][0]
            if y not in emitted_outs:
                emitted_outs.append(y)
    bits = 0 if n_states == 1 else (1 if n_states == 2 else 2)
    lines = [f"anchor {pascal}"]
    for inp_name, dom in clean_domains.items():
        lines.append(f"input {inp_name} " + finite_domain(dom))
    lines.append("states " + finite_domain(state_names))
    lines.append("outputs " + finite_domain(emitted_outs))
    if n_states <= 4 and list(clean_domains.values()) == [("0", "1")] and set(emitted_outs) <= {"0", "1"}:
        lines.append(f"budget {bits} {gates}")
        lines.append(f"supply {supply}")
    for idx, sname in enumerate(state_names):
        for a in alphabet:
            y, nxt = trans[idx][a]
            lines.append(f"on {sname} {' '.join(a)} -> {y} {state_names[nxt]}")
    # Pin the transitions exercised by the distinguishing suffixes.
    for i, state in enumerate(state_names):
        for step in alphabet:
            y, nxt = trans[i][step]
            lines.append(f"assert {state} {' '.join(step)} -> {y} {state_names[nxt]}")
    anchor_source = "\n".join(lines) + "\n"
    learned_anchor = parse(anchor_source)
    return {
        "name": pascal,
        "states_learned": n_states,
        "conformance": dict(method="W", state_bound=max_states, required_depth=required_depth,
                            tested_depth=eff_depth, complete_under_bound=eff_depth >= required_depth,
                            assumptions="total deterministic resettable Mealy machine within state bound",
                            counterexamples=counterexamples),
        "access_prefixes": [[" ".join(step) for step in p] for p in access_prefixes],
        "distinguishing_suffixes": [[" ".join(step) for step in e] for e in suffixes],
        "oracle_queries": oracle_calls,
        "cached_prefixes": len(cache_traces),
        "anchor_source": anchor_source,
        "anchor": learned_anchor,
    }

def compress_and_certify_anchor(
    candidate: Anchor,
    reference: Anchor | None = None,
    *,
    allow_renaming: bool = True,
) -> dict:
    """Distill a candidate Anchor to its minimal quotient and certify equivalence.

    Verifies exact self-equivalence against the original candidate and, when an isolated
    canonical reference is provided, verifies bisimulation equivalence (up to output-label
    bijection when allow_renaming=True, per arXiv:2612.24695).
    """
    mini = minimize_anchor(candidate)
    minimized = mini["minimized_anchor"]
    self_eq = compare_anchors(minimized, candidate, allow_renaming=False)
    ref_eq = (
        compare_anchors(minimized, reference, allow_renaming=allow_renaming)
        if reference is not None
        else None
    )
    certified = bool(self_eq["equivalent"] and (ref_eq is None or ref_eq["equivalent"]))
    orig_n = len(candidate.states)
    min_n = len(minimized.states)
    ref_sha = (
        sha256(reference.source.encode("utf-8")).hexdigest()
        if reference is not None and reference.source
        else None
    )
    return {
        "name": candidate.name,
        "verdict": "certified" if certified else "rejected",
        "original_states": orig_n,
        "minimal_states": min_n,
        "compression_ratio": round(orig_n / max(1, min_n), 4),
        "self_equivalence": self_eq,
        "reference_equivalence": ref_eq,
        "reference_sha256": ref_sha,
        "minimized_source": mini["minimized_source"],
        "minimized_anchor": minimized,
        "authority": "NONE",
    }


def verify_inductive_invariant(
    anchor: Anchor,
    invariant_states,
    unsafe_outputs=(),
) -> dict:
    """Verify a public inductive safety certificate I in O(|I| * |Sigma|) (ZK-HMC pattern, arXiv:2612.24596).

    Checks initiation (s0 in I), consecution (I closed under all transitions), and safety
    (no transition from I emits an unsafe output) without exposing internal circuit wiring.
    """
    inv = tuple(dict.fromkeys(str(s) for s in invariant_states))
    inv_set = set(inv)
    unsafe = set(str(o) for o in unsafe_outputs)
    unknown = [s for s in inv if s not in anchor.states]
    if unknown:
        raise ValueError(f"Unknown invariant states: {unknown}")
    alphabet = list(product(*anchor.inputs.values())) + [(k,) for k in sorted(anchor.boundaries)]
    initiation = anchor.states[0] in inv_set
    consecution = True
    safety = True
    counterexample = None
    if not initiation:
        counterexample = {"kind": "initiation", "initial_state": anchor.states[0]}
    else:
        for st in inv:
            for x in alphabet:
                out, nxt = anchor.table[(st, *x)]
                if nxt not in inv_set:
                    consecution = False
                    counterexample = {"kind": "consecution", "state": st, "input": list(x), "next_state": nxt}
                    break
                if out in unsafe:
                    safety = False
                    counterexample = {"kind": "safety", "state": st, "input": list(x), "output": out}
                    break
            if counterexample is not None:
                break
    verified = initiation and consecution and safety
    cert_digest = sha256(
        json.dumps(
            [anchor.name, list(inv), sorted(unsafe), verified],
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    return {
        "profile": "mantle-inductive-cert-v1",
        "name": anchor.name,
        "verdict": "verified" if verified else "refuted",
        "initiation": initiation,
        "consecution": consecution,
        "safety": safety,
        "invariant_size": len(inv),
        "transitions_checked": len(inv) * len(alphabet),
        "counterexample": counterexample,
        "certificate_sha256": cert_digest,
        "authority": "NONE",
    }


def audit_filtration_paths(
    original: Anchor,
    quotient: Anchor,
    state_map: dict[str, str],
) -> dict:
    """Detect spurious 2-step quotient paths created by state merging (arXiv:2612.24713).

    In a filtration quotient, consecutive edges q1 -> q2 -> q3 may be witnessed by different
    representatives of q2, fabricating a 2-step path absent in the original transition system.
    """
    if set(state_map.keys()) != set(original.states) or not set(state_map.values()) <= set(quotient.states):
        raise ValueError("state_map must map every original state to a valid quotient state")
    alphabet = list(product(*original.inputs.values()))
    orig_edges: set[tuple[str, str]] = set()
    for s in original.states:
        for x in alphabet:
            orig_edges.add((s, original.table[(s, *x)][1]))
    orig_two_step = {
        (state_map[a], state_map[b], state_map[c])
        for (a, b) in orig_edges
        for (b2, c) in orig_edges
        if b == b2
    }
    quot_edges: set[tuple[str, str]] = set()
    for q in quotient.states:
        for x in alphabet:
            quot_edges.add((q, quotient.table[(q, *x)][1]))
    spurious = []
    checked = 0
    for q1, q2 in sorted(quot_edges):
        for q2b, q3 in sorted(quot_edges):
            if q2 != q2b:
                continue
            checked += 1
            if (q1, q2, q3) not in orig_two_step:
                spurious.append({"path": [q1, q2, q3]})
    return {
        "profile": "mantle-filtration-v1",
        "original": original.name,
        "quotient": quotient.name,
        "path_faithful": len(spurious) == 0,
        "two_step_paths_checked": checked,
        "spurious_paths": spurious,
        "authority": "NONE",
    }


def identify_probabilistic_capability(
    hypotheses: dict[str, dict[str, float]],
    probe_fn,
    *,
    confidence: float = 0.95,
    max_samples: int = 200,
) -> dict:
    """Certify a hidden capability in a noisy/probabilistic host via Hoeffding separation (arXiv:2612.24038).

    Selects the most discriminating probe among surviving hypotheses and eliminates models whose
    predicted success rate lies outside the empirical Hoeffding interval until one survives or
    max_samples is exhausted (returning status='uncertain' with zero false certainty).
    """
    from math import isfinite, log, sqrt

    if not hypotheses or len(hypotheses) < 2:
        raise ValueError("Provide at least 2 competing capability hypotheses")
    if not (0.0 < confidence < 1.0) or not isfinite(confidence):
        raise ValueError("confidence must lie strictly in (0, 1)")
    if type(max_samples) is not int or max_samples < 1:
        raise ValueError("max_samples must be a positive integer")
    probes = sorted({p for model in hypotheses.values() for p in model})
    if not probes:
        raise ValueError("Hypotheses must declare at least one probe")
    for h_name, model in hypotheses.items():
        if set(model) != set(probes) or any(not (0.0 <= float(v) <= 1.0) for v in model.values()):
            raise ValueError(f"Hypothesis {h_name!r} must assign probabilities in [0, 1] to all probes")

    counts = {p: 0 for p in probes}
    wins = {p: 0 for p in probes}
    survivors = sorted(hypotheses.keys())
    delta = (1.0 - confidence) / (len(hypotheses) * len(probes))
    samples_used = 0

    while samples_used < max_samples and len(survivors) > 1:
        # Pick probe maximizing minimum pairwise separation among current survivors
        best_probe = max(
            probes,
            key=lambda p: (
                max(hypotheses[h][p] for h in survivors) - min(hypotheses[h][p] for h in survivors),
                -counts[p],
            ),
        )
        outcome = int(bool(probe_fn(best_probe)))
        counts[best_probe] += 1
        wins[best_probe] += outcome
        samples_used += 1

        next_survivors = []
        for h_name in survivors:
            consistent = True
            for p in probes:
                n = counts[p]
                if n == 0:
                    continue
                emp = wins[p] / n
                rad = sqrt(log(2.0 / delta) / (2.0 * n))
                if abs(emp - hypotheses[h_name][p]) > rad:
                    consistent = False
                    break
            if consistent:
                next_survivors.append(h_name)
        survivors = next_survivors

    if len(survivors) == 1:
        status = "certified"
        winner = survivors[0]
    elif len(survivors) == 0:
        status = "all_refuted"
        winner = None
    else:
        status = "uncertain"
        winner = None
    return {
        "profile": "mantle-prob-id-v1",
        "status": status,
        "winner": winner,
        "survivors": survivors,
        "confidence": confidence,
        "samples_used": samples_used,
        "empirical_rates": {p: round(wins[p] / counts[p], 4) for p in probes if counts[p]},
        "authority": "NONE",
    }
