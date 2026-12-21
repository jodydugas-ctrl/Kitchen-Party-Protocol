"""Finite immunity experiments and AppAI organ portfolio allocation."""
from __future__ import annotations

from collections import Counter, deque
from fractions import Fraction as Q
from functools import cache
from hashlib import sha256
from itertools import combinations, combinations_with_replacement
from pathlib import Path

from .anchor import load, parse
from .continuity import codebook, decode, rank_search
from .supply import synthesize

ROOT = Path(__file__).resolve().parent.parent
ANCHORS_DIR = ROOT / "anchors"
FIXTURES = (
    "parity",
    "remember",
    "rhythm",
    "count-four",
    "fourth",
    "inbox",
    "echo",
    "long-reset",
)
SHIELDS = ("observe", "detect", "repair1", "repair2", "repair3")
PROFILE = "genesis-immunity-v1"
PORTFOLIO_PROFILE = "mantle-organ-immunity-v1"


def width_bound(size, distance):
    if size == 1:
        return 0
    pairs = size * (size - 1) // 2
    capacity = size * size // 4
    return (distance * pairs + capacity - 1) // capacity


@cache
def protection(size, shield):
    if size not in (1, 2, 3, 4) or shield not in SHIELDS[1:]:
        raise ValueError("Expected 1..4 states and a checkpoint policy")
    radius = SHIELDS.index(shield) - 1
    distance = 3 + radius + 1
    if size == 1:
        return ("",), radius
    width = width_bound(size, distance)
    cuts = [
        (0, *col)
        for col in combinations_bits(size - 1)
        if (1 + len(col)) // 2 <= sum(col) <= (size + 1) // 2
    ]
    for columns in combinations_with_replacement(cuts, width):
        words = tuple("".join(str(v) for v in row) for row in zip(*columns))
        if all(
            sum(a != b for a, b in zip(left, right)) >= distance
            for left, right in combinations(words, 2)
        ):
            return words, radius
    raise RuntimeError("No code at the lower bound")


def combinations_bits(width):
    for i in range(1 << width):
        yield tuple(int(bit) for bit in format(i, f"0{width}b"))


def inject(word, positions):
    return "".join(str(1 - int(c)) if i in positions else c for i, c in enumerate(word))


@cache
def fault_survey(size, shield):
    if shield == "legacy":
        book, radius = codebook(size), 1
    else:
        book, radius = protection(size, shield)
    width = len(book[0])
    counts = Counter()
    failures = set()
    witness = None
    for source, word in enumerate(book):
        for weight in range(4):
            for flips in combinations(range(width), weight):
                damaged = inject(word, flips)
                received, _ = decode(book, damaged, radius)
                if received is None:
                    counts["held"] += 1
                elif received == source:
                    counts["right"] += 1
                else:
                    counts["wrong"] += 1
                    mask = tuple(i + 1 for i in flips)
                    failures.add(mask)
                    if witness is None:
                        witness = dict(
                            source=source,
                            original=word,
                            mask=mask,
                            observed=damaged,
                            accepted=received,
                        )
    flowers = []
    for a, b, c in combinations(map(frozenset, sorted(failures)), 3):
        core = a & b
        if core and core == a & c == b & c:
            flowers.append(
                dict(core=sorted(core), masks=[sorted(t) for t in (a, b, c)])
            )
    return dict(
        shield=shield,
        words=book,
        width=width,
        radius=radius,
        right=counts["right"],
        held=counts["held"],
        wrong=counts["wrong"],
        failures=sorted(failures),
        witness=witness,
        sunflowers=len(flowers),
        example=flowers[0] if flowers else None,
    )


def transitions(rows):
    start = tuple(range(len(rows)))
    queue = deque([start])
    graph = {}
    while queue:
        s = queue.popleft()
        if s in graph or len(s) == 1:
            continue
        images = [tuple(sorted({rows[i][x][1] for i in s})) for x in (0, 1)]
        graph[s] = images
        queue.extend(images)
    return graph


def expected_steps(graph):
    states = list(graph)
    equations = [
        [Q(int(i == j)) - Q(graph[s].count(t), 2) for j, t in enumerate(states)]
        + [Q(1)]
        for i, s in enumerate(states)
    ]
    for i in range(len(states)):
        row = equations[i]
        pivot = row[i]
        if not pivot:
            raise RuntimeError("Nonabsorbing state in finite-mean system")
        row = [v / pivot for v in row]
        for j, other in enumerate(equations):
            if i != j:
                equations[j] = [v - other[i] * a for v, a in zip(other, row)]
        equations[i] = row
    return {s: r[-1] for s, r in zip(states, equations)}


def probability(rows, deadline):
    graph = transitions(rows)
    start = tuple(range(len(rows)))
    best = rank_search(tuple(t for row in rows for _, t in row))
    times = expected_steps(graph) if best["rank"] == 1 else None
    frontier = Counter({start: 1})
    success = []
    for tick in range(deadline + 1):
        success.append((1 << tick) - sum(n for s, n in frontier.items() if len(s) > 1))
        following = Counter()
        for s, count in frontier.items():
            for t in graph.get(s, (s, s)):
                following[t] += count
        frontier = following
    return dict(
        best=best,
        mean=None if times is None else str(times.get(start, 0)),
        expectations=None
        if times is None
        else {"".join(map(str, s)): str(t) for s, t in times.items()},
        recovered_words=success,
    )


def allocate(items, budget, deadline):
    """Maximize sum of state-certainty probabilities. Tie-break on cost, then manifest order."""
    if not items:
        return dict(budget=budget, used=0, deadline=deadline, score=0, maximum=0, selection=[])
    denominator = 1 << deadline
    plans = {0: (0, ())}
    for item in items:
        updated = {}
        natural = item["natural"]["recovered_words"][deadline]
        for cost, (value, choices) in plans.items():
            for index, option in enumerate(item["candidates"]):
                spent = cost + option["width"]
                if spent > budget:
                    continue
                score = value + index * denominator + (4 - index) * natural
                trail = choices + (index,)
                previous = updated.get(spent)
                if (
                    previous is None
                    or score > previous[0]
                    or (score == previous[0] and trail < previous[1])
                ):
                    updated[spent] = (score, trail)
        plans = updated
    used = min(plans, key=lambda c: (-plans[c][0], c))
    best, choices = plans[used]
    return dict(
        budget=budget,
        used=used,
        deadline=deadline,
        score=best,
        maximum=4 * denominator * len(items),
        selection=[SHIELDS[i] for i in choices],
    )


def _assess_parsed(rule, source_name: str, source_bytes: bytes, horizon: int = 64) -> dict:
    rows = rule.binary()
    if len(rows) > 4:
        raise ValueError("Immunity requires at most four distinct states")
    circuit, info = synthesize(rows, rule.bits, rule.gates)
    if circuit is None:
        raise ValueError(info["status"])
    options = [dict(shield="observe", width=0)]
    for shield in SHIELDS[1:]:
        survey = fault_survey(len(rows), shield)
        if survey["wrong"]:
            raise RuntimeError("Unsafe candidate")
        options.append(dict(shield=shield, width=survey["width"]))
    return dict(
        anchor=rule.name,
        source=source_name,
        sha256=sha256(source_bytes).hexdigest(),
        rows=rows,
        wiring=dict(gates=circuit.gates, registers=circuit.wires, output=circuit.out),
        natural=probability(rows, horizon),
        candidates=options,
    )


def assess_source(anchor_source: str, source_name: str = "inline.anchor", horizon: int = 64) -> dict:
    """Assess an inline Nucleus Anchor Code binary machine under fault & deadline Immunity."""
    raw = anchor_source.encode("utf-8")
    return _assess_parsed(parse(anchor_source), source_name, raw, horizon=horizon)


def assess(path, horizon=64):
    p = Path(path)
    return _assess_parsed(load(p), p.name, p.read_bytes(), horizon=horizon)


def certificate(budget=24, deadline=16):
    if not 0 <= budget <= 128 or not 0 <= deadline <= 64:
        raise ValueError("Budget must be 0..128 bits, deadline 0..64 observations")
    items = [assess(ANCHORS_DIR / (name + ".anchor")) for name in FIXTURES]
    codes = {
        str(n): {shield: fault_survey(n, shield) for shield in ("legacy", *SHIELDS[1:])}
        for n in range(1, 5)
    }
    return dict(
        profile=PROFILE,
        codebooks=codes,
        items=items,
        allocation=allocate(items, budget, deadline),
    )


def portfolio_certificate(named_sources: list[tuple[str, str]], budget: int = 24, deadline: int = 16) -> dict:
    """Generate an independently auditable Immunity Certificate for a dynamic set of BioSoftware Anchors."""
    if not 0 <= budget <= 128 or not 0 <= deadline <= 64:
        raise ValueError("Budget must be 0..128 bits, deadline 0..64 observations")
    if not named_sources:
        return certificate(budget=budget, deadline=deadline)
    items = [assess_source(src, source_name=name) for name, src in named_sources]
    codes = {
        str(n): {shield: fault_survey(n, shield) for shield in ("legacy", *SHIELDS[1:])}
        for n in range(1, 5)
    }
    return dict(
        profile=PORTFOLIO_PROFILE,
        codebooks=codes,
        items=items,
        allocation=allocate(items, budget, deadline),
    )


def sunflower_saturation(
    named_sets: dict[str, set[str] | list[str] | tuple[str, ...]],
    petals: int = 3,
) -> dict:
    """Quantify portfolio shared-core saturation against the classical Erdos-Rado bound
    and a descriptive r^k scale. The classical bound permits an empty core.
    """
    if petals < 3:
        raise ValueError("Sunflower analysis requires petals >= 3")
    unique_sets = {frozenset(v) for v in named_sets.values() if v}
    n_unique = len(unique_sets)
    max_k = max((len(s) for s in unique_sets), default=0)
    fact_k = 1
    for i in range(2, max_k + 1):
        fact_k *= i
    erdos_rado_bound = ((petals - 1) ** max_k) * fact_k if max_k > 0 else 0
    exp_regime_scale = (petals ** max_k) if max_k > 0 else 0
    return {
        "named_members": len([k for k, v in named_sets.items() if v]),
        "distinct_sets": n_unique,
        "max_set_size": max_k,
        "petals": petals,
        "classical_bound_allows_empty_core": True,
        "scale_is_certified_bound": False,
        "exponential_regime_scale": exp_regime_scale,
        "unconditional_erdos_rado_bound": erdos_rado_bound,
        "exponential_saturation_ratio": round(n_unique / max(1, exp_regime_scale), 4) if max_k > 0 else 0.0,
        "sunflower_unconditionally_forced": bool(max_k > 0 and n_unique > erdos_rado_bound),
    }


def _find_disjoint_petals(
    candidates: list[tuple[str, frozenset[str]]],
    target: int,
) -> list[str] | None:
    """Backtracking search for `target` members with pairwise-disjoint residual petals."""
    chosen_names: list[str] = []
    used_elements: set[str] = set()

    def backtrack(start_idx: int) -> bool:
        if len(chosen_names) == target:
            return True
        remaining_needed = target - len(chosen_names)
        if len(candidates) - start_idx < remaining_needed:
            return False
        for idx in range(start_idx, len(candidates)):
            name, residual = candidates[idx]
            if not (residual & used_elements):
                chosen_names.append(name)
                used_elements.update(residual)
                if backtrack(idx + 1):
                    return True
                used_elements.difference_update(residual)
                chosen_names.pop()
        return False

    return list(chosen_names) if backtrack(0) else None


def find_sunflower_cores(
    named_sets: dict[str, set[str] | list[str] | tuple[str, ...]],
    petals: int = 3,
) -> list[dict]:
    """Kernelized r-petal sunflower fragility-core detector across named dependency or fault sets.
    Prunes elements with frequency < petals before extracting shared cores with pairwise-disjoint residuals.
    """
    if petals < 3:
        raise ValueError("Sunflower core detection requires petals >= 3")
    normalized = {k: frozenset(v) for k, v in sorted(named_sets.items()) if v}
    if len(normalized) < petals:
        return []

    # Frequency kernelization: only elements appearing in >= petals sets can inhabit a non-empty r-sunflower core
    freq = Counter(el for s in normalized.values() for el in s)
    high_freq = {el for el, cnt in freq.items() if cnt >= petals}
    if not high_freq:
        return []
    active_keys = [k for k, s in normalized.items() if s & high_freq]
    if len(active_keys) < petals:
        return []

    candidate_cores: set[tuple[str, ...]] = set()
    for ka, kb in combinations(active_keys, 2):
        inter = (normalized[ka] & normalized[kb]) & high_freq
        if inter:
            # Exact pairwise intersection sa & sb (must match full intersection, not just high_freq projection)
            full_inter = normalized[ka] & normalized[kb]
            if full_inter <= high_freq:
                candidate_cores.add(tuple(sorted(full_inter)))

    results: list[dict] = []
    for core_key in sorted(candidate_cores):
        core_set = frozenset(core_key)
        containing = [
            (k, normalized[k] - core_set)
            for k in active_keys
            if core_set <= normalized[k]
        ]
        if len(containing) < petals:
            continue
        witness = _find_disjoint_petals(containing, petals)
        if witness is None:
            continue
        # Retain an independently checkable nonempty-core certificate.
        if any(normalized[a] & normalized[b] != core_set for a, b in combinations(witness, 2)):
            raise RuntimeError("Invalid sunflower certificate")
        entry = dict(core=list(core_key), petals=petals, example_petals=witness,
                     residuals={name: sorted(normalized[name] - core_set) for name in witness},
                     distinct_sets=len({normalized[name] for name in witness}),
                     verified_pairs=petals * (petals - 1) // 2)
        if petals == 3:
            # Count triangles in the disjointness graph with forward bitsets.
            forward = [0] * len(containing)
            total = 0
            for i in reversed(range(len(containing))):
                for j in range(len(containing) - 1, i, -1):
                    if containing[i][1].isdisjoint(containing[j][1]):
                        total += (forward[i] & forward[j]).bit_count()
                        forward[i] |= 1 << j
            entry["triples"] = total
        results.append(entry)
    return results


def _second_eigenvalue_modulus(matrix: list[list[float]]) -> float:
    """Compute |lambda_2| of a small row-stochastic transition matrix (n <= 16, stdlib-only)."""
    n = len(matrix)
    if n <= 1:
        return 0.0
    if n == 2:
        # Trace = 1 + lambda_2 for any 2x2 row-stochastic matrix
        return abs((matrix[0][0] + matrix[1][1]) - 1.0)
    # Find stationary left-eigenvector via Cesaro power iteration, then deflate rank-1 Perron mode
    pi = [1.0 / n] * n
    acc = [0.0] * n
    steps = 120
    for _ in range(steps):
        nxt = [sum(pi[i] * matrix[i][j] for i in range(n)) for j in range(n)]
        pi = nxt
        for j in range(n):
            acc[j] += pi[j]
    total = sum(acc) or 1.0
    pi = [v / total for v in acc]
    # Deflated matrix B = P - 1 * pi^T has eigenvalues {0, lambda_2, ..., lambda_n}
    deflated = [[matrix[i][j] - pi[j] for j in range(n)] for i in range(n)]
    # Estimate spectral radius of B via normalized power iteration on basis vectors + A^k norm
    best = 0.0
    for start in range(n):
        vec = [1.0 if i == start else 0.0 for i in range(n)]
        for _ in range(60):
            nxt = [sum(deflated[i][j] * vec[j] for j in range(n)) for i in range(n)]
            norm = sum(v * v for v in nxt) ** 0.5
            if norm < 1e-12:
                vec = [0.0] * n
                break
            vec = [v / norm for v in nxt]
        nxt = [sum(deflated[i][j] * vec[j] for j in range(n)) for i in range(n)]
        ratio = sum(v * v for v in nxt) ** 0.5
        if ratio > best:
            best = ratio
    return min(1.0, round(best, 6))


def spectral_envelope(rows, horizon: int = 32, confidence_sigma: float = 3.0) -> dict:
    """Compute exact finite-horizon output bounds and Markov spectral gap for a binary Mealy machine.

    Uses exact DP for deterministic reachable [min, max] output counts and exact finite-horizon
    first/second moments under fair independent inputs, paired with the transfer-matrix spectral
    gap (1 - |lambda_2|). Analogous to an explicit-formula baseline + error envelope.
    """
    from math import exp, isfinite, sqrt

    if not rows or not isinstance(rows, (list, tuple)) or len(rows) > 16:
        raise ValueError("Expected a binary Mealy machine with 1..16 states")
    if type(horizon) is not int or not 1 <= horizon <= 10000:
        raise ValueError("Expected integer horizon in 1..10000")
    if type(confidence_sigma) not in (int, float) or not isfinite(confidence_sigma) or confidence_sigma <= 0:
        raise ValueError("Expected positive finite confidence_sigma")
    n = len(rows)
    P = [[0.0] * n for _ in range(n)]
    for s, row in enumerate(rows):
        if len(row) != 2:
            raise ValueError("Expected binary input transitions (0 and 1)")
        for y, nxt in row:
            if y not in (0, 1) or not (0 <= nxt < n):
                raise ValueError("Expected binary outputs and valid state indices")
            P[s][nxt] += 0.5

    # Exact deterministic min/max output count over `horizon` ticks starting from state 0
    dp_min = [None] * n
    dp_max = [None] * n
    dp_min[0] = 0
    dp_max[0] = 0
    # Exact probability mass p[s], first moment m1[s] = E[Y_t * 1_{S=s}], second moment m2[s] = E[Y_t^2 * 1_{S=s}]
    prob = [0.0] * n
    m1 = [0.0] * n
    m2 = [0.0] * n
    prob[0] = 1.0
    for _ in range(horizon):
        nxt_min = [None] * n
        nxt_max = [None] * n
        nxt_p = [0.0] * n
        nxt_m1 = [0.0] * n
        nxt_m2 = [0.0] * n
        for s in range(n):
            if dp_min[s] is not None:
                for y, t in rows[s]:
                    cand_lo = dp_min[s] + y
                    cand_hi = dp_max[s] + y
                    if nxt_min[t] is None or cand_lo < nxt_min[t]:
                        nxt_min[t] = cand_lo
                    if nxt_max[t] is None or cand_hi > nxt_max[t]:
                        nxt_max[t] = cand_hi
            ps = prob[s]
            if ps > 0.0:
                s1 = m1[s]
                s2 = m2[s]
                for y, t in rows[s]:
                    nxt_p[t] += 0.5 * ps
                    nxt_m1[t] += 0.5 * (s1 + y * ps)
                    nxt_m2[t] += 0.5 * (s2 + 2.0 * y * s1 + (y * y) * ps)
        dp_min, dp_max = nxt_min, nxt_max
        prob, m1, m2 = nxt_p, nxt_m1, nxt_m2

    det_min = min(v for v in dp_min if v is not None)
    det_max = max(v for v in dp_max if v is not None)
    mean = sum(m1)
    second = sum(m2)
    variance = max(0.0, second - mean * mean)
    std = sqrt(variance)
    lam2 = _second_eigenvalue_modulus(P)
    gap = round(max(0.0, 1.0 - lam2), 6)
    spec_low = max(float(det_min), mean - confidence_sigma * std)
    spec_high = min(float(det_max), mean + confidence_sigma * std)
    return {
        "profile": "mantle-spectral-v1",
        "states": n,
        "horizon": horizon,
        "confidence_sigma": float(confidence_sigma),
        "second_eigenvalue_modulus": lam2,
        "spectral_gap": gap,
        "expected_ones": round(mean, 6),
        "variance": round(variance, 6),
        "std_dev": round(std, 6),
        "hard_bounds": [det_min, det_max],
        "spectral_bounds": [round(spec_low, 6), round(spec_high, 6)],
        "bernstein_tail_bound": (
            0.0
            if std <= 1e-12
            else round(
                min(
                    1.0,
                    2.0
                    * exp(
                        -(max(gap, 1.0 / horizon) * (confidence_sigma * std) ** 2)
                        / max(1e-12, 2.0 * (variance + (confidence_sigma * std) / 3.0))
                    ),
                ),
                8,
            )
        ),
        "authority": "NONE",
    }


def check_spectral_anomaly(rows, observed_outputs: str, confidence_sigma: float = 3.0) -> dict:
    """Evaluate an observed binary output stream against exact hard bounds and spectral envelope."""
    if not isinstance(observed_outputs, str) or not observed_outputs or set(observed_outputs) - set("01"):
        raise ValueError("Expected a nonempty binary observed_outputs string")
    env = spectral_envelope(rows, horizon=len(observed_outputs), confidence_sigma=confidence_sigma)
    ones = observed_outputs.count("1")
    det_min, det_max = env["hard_bounds"]
    spec_low, spec_high = env["spectral_bounds"]
    impossible = not (det_min <= ones <= det_max)
    breach = impossible or not (spec_low - 1e-9 <= ones <= spec_high + 1e-9)
    std = env["std_dev"]
    mean = env["expected_ones"]
    if std > 1e-12:
        z_score = round(abs(ones - mean) / std, 4)
    else:
        z_score = 0.0 if abs(ones - mean) < 1e-9 else None
    if impossible:
        status = "impossible_under_spec"
        pain_delta = 8
    elif breach:
        status = "envelope_breach"
        pain_delta = 4
    else:
        status = "within_envelope"
        pain_delta = 0
    return {
        "observed_length": len(observed_outputs),
        "observed_ones": ones,
        "status": status,
        "impossible_under_spec": impossible,
        "envelope_breach": breach,
        "z_score": z_score,
        "recommended_pain_delta": pain_delta,
        "envelope": env,
        "authority": "NONE",
    }


def _exact_det_fraction(mat: list[list[Fraction]]) -> Fraction:
    n = len(mat)
    if n == 0:
        return Q(1)
    a = [list(row) for row in mat]
    det = Q(1)
    for col in range(n):
        pivot = None
        for r in range(col, n):
            if a[r][col] != 0:
                pivot = r
                break
        if pivot is None:
            return Q(0)
        if pivot != col:
            a[col], a[pivot] = a[pivot], a[col]
            det = -det
        pv = a[col][col]
        det *= pv
        for r in range(col + 1, n):
            factor = a[r][col] / pv
            if factor != 0:
                for c in range(col, n):
                    a[r][c] -= factor * a[col][c]
    return det


def whittle_path_count(transition_counts: list[list[int]], start: int, end: int) -> int:
    """Exact combinatorial count of directed paths from start to end with transition matrix F (Whittle/BEST, arXiv:2605.09113)."""
    from math import factorial

    n = len(transition_counts)
    if n == 0 or any(len(row) != n for row in transition_counts):
        raise ValueError("Expected a nonempty square transition-count matrix")
    if not (0 <= start < n and 0 <= end < n):
        raise ValueError("start and end must be valid state indices")
    if any(type(v) is not int or v < 0 for row in transition_counts for v in row):
        raise ValueError("Transition counts must be nonnegative integers")

    out_deg = [sum(transition_counts[i]) for i in range(n)]
    in_deg = [sum(transition_counts[i][j] for i in range(n)) for j in range(n)]
    total_edges = sum(out_deg)
    if total_edges == 0:
        return 1 if start == end else 0
    for i in range(n):
        expected_diff = (1 if i == start else 0) - (1 if i == end else 0)
        if out_deg[i] - in_deg[i] != expected_diff:
            return 0

    # Add a single virtual closing edge end -> start so every valid start->end path corresponds
    # bijectively to an Eulerian tour starting at `start` and finishing with the virtual edge.
    aug = [list(row) for row in transition_counts]
    aug[end][start] += 1
    active = [i for i in range(n) if sum(aug[i]) > 0]
    if start not in active or end not in active:
        return 0
    idx = {v: k for k, v in enumerate(active)}
    m = len(active)
    deg = [sum(aug[v]) for v in active]
    lap = [
        [
            Q(deg[i] - aug[active[i]][active[j]]) if i == j else Q(-aug[active[i]][active[j]])
            for j in range(m)
        ]
        for i in range(m)
    ]
    root = idx[start]
    minor = [
        [lap[r][c] for c in range(m) if c != root]
        for r in range(m)
        if r != root
    ]
    arborescences = _exact_det_fraction(minor)
    if arborescences <= 0:
        return 0
    num = arborescences
    for d in deg:
        num *= factorial(d - 1)
    den = 1
    for i in range(n):
        for j in range(n):
            den *= factorial(transition_counts[i][j])
    result = num / den
    if result.denominator != 1:
        raise RuntimeError(f"Non-integer Whittle path count: {result}")
    return int(result)


def expurgated_codebook(size: int, min_distance: int, width: int) -> tuple[str, ...]:
    """Construct a binary error-correcting codebook via bad-pair graph expurgation (arXiv:2605.09113)."""
    if type(size) is not int or size < 1:
        raise ValueError("Expected positive integer codebook size")
    if type(min_distance) is not int or min_distance < 1:
        raise ValueError("Expected positive min_distance")
    if type(width) is not int or not 1 <= width <= 14:
        raise ValueError("Expected width in 1..14")
    if size == 1:
        return ("0" * width,)
    # Greedy independent-set extraction on the complement of the bad-pair graph (anchored at 0)
    chosen = [0]
    for cand in range(1, 1 << width):
        if all((cand ^ prev).bit_count() >= min_distance for prev in chosen):
            chosen.append(cand)
            if len(chosen) == size:
                return tuple(format(v, f"0{width}b") for v in chosen)
    raise ValueError(f"Cannot expurgate {size} codewords of width {width} at distance >= {min_distance}")
