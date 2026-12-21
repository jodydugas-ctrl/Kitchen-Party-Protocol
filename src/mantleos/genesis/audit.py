"""Replay a Genesis Immunity certificate without calling its search or selection code."""
from __future__ import annotations

from fractions import Fraction
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path

from .anchor import load, parse

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "anchors"
ORDER = (
    "parity",
    "remember",
    "rhythm",
    "count-four",
    "fourth",
    "inbox",
    "echo",
    "long-reset",
)
POLICIES = ("observe", "detect", "repair1", "repair2", "repair3")


def check(ok, message):
    if not ok:
        raise ValueError("Certificate rejected: " + message)


def fields(record, names):
    check(
        type(record) is dict and set(record) == set(names.split()),
        "unexpected or missing fields",
    )


def exact_values(node):
    if isinstance(node, dict):
        for value in node.values():
            exact_values(value)
    elif isinstance(node, list):
        for value in node:
            exact_values(value)
    else:
        check(node is None or type(node) in (str, int), "nonexact JSON value")


def rational(text):
    check(
        isinstance(text, str)
        and len(text) <= 80
        and all(part.isdigit() for part in text.split("/")),
        "rational",
    )
    return Fraction(text)


def audit_code(n, policy, record):
    fields(
        record,
        "shield words width radius right held wrong failures witness sunflowers example",
    )
    check(record["shield"] == policy, "policy name")
    words = record["words"]
    r = 1 if policy == "legacy" else POLICIES.index(policy) - 1
    d = 4 if policy == "legacy" else r + 4
    width = record["width"]
    check(type(width) is int and 0 <= width <= 11 and len(words) == n, "code shape")
    check(all(len(w) == width and set(w) <= set("01") for w in words), "alphabet")
    check(record["radius"] == r, "decode radius")
    if n > 1:
        demand = n * (n - 1) // 2 * d
        capacity = n * n // 4
        check(capacity * (width - 1) < demand <= capacity * width, "width lower bound")
    else:
        check(width == 0, "stateless storage")
    labels = [int(w or "0", 2) for w in words]
    check(all((a ^ b).bit_count() >= d for a, b in combinations(labels, 2)), "distance")
    right = held = wrong = 0
    failures = set()
    for i, x in enumerate(labels):
        for y in range(1 << width):
            mask = x ^ y
            if mask.bit_count() > 3:
                continue
            matches = [j for j, a in enumerate(labels) if (a ^ y).bit_count() <= r]
            if matches == [i]:
                right += 1
            elif not matches:
                held += 1
            else:
                wrong += 1
                failures.add(
                    tuple(j + 1 for j in range(width) if mask & (1 << (width - 1 - j)))
                )
    check(policy == "legacy" or wrong == 0, "wrong recovery")
    check(
        (right, held, wrong) == tuple(record[k] for k in ("right", "held", "wrong")),
        "fault counts",
    )
    check(sorted(failures) == [tuple(x) for x in record["failures"]], "failure sets")
    witness = record["witness"]
    if failures:
        fields(witness, "source original mask observed accepted")
        i = witness["source"]
        check(0 <= i < n, "witness index")
        mask = tuple(witness["mask"])
        check(mask in failures and words[i] == witness["original"], "source witness")
        y = labels[i] ^ sum(1 << (width - j) for j in mask)
        target = witness["accepted"]
        check(
            witness["observed"] == format(y, f"0{width}b")
            and 0 <= target < n
            and target != i
            and (y ^ labels[target]).bit_count() <= r,
            "witness destination",
        )
    else:
        check(witness is None, "spurious witness")
    flowers = []
    for triple in combinations(sorted(failures), 3):
        counts = [sum(bit in mask for mask in triple) for bit in range(1, width + 1)]
        if 3 in counts and 2 not in counts:
            flowers.append(
                dict(
                    core=[i + 1 for i, v in enumerate(counts) if v == 3],
                    masks=[list(m) for m in triple],
                )
            )
    check(
        len(flowers) == record["sunflowers"]
        and (flowers[0] if flowers else None) == record["example"],
        "common cores",
    )
    return right + held + wrong


def _audit_anchor_obj(item, a, raw_bytes: bytes, source_name: str):
    fields(item, "anchor source sha256 rows wiring natural candidates")
    fields(item["wiring"], "gates registers output")
    fields(item["natural"], "best mean expectations recovered_words")
    check(
        item["source"] == source_name
        and item["sha256"] == sha256(raw_bytes).hexdigest()
        and item["anchor"] == a.name,
        "fixture identity",
    )
    rows = item["rows"]
    check(rows == json.loads(json.dumps(a.binary())), "canonical machine")
    wiring = item["wiring"]
    wires = wiring["registers"]
    gates = wiring["gates"]
    check(
        len(wires) <= a.bits and (a.gates is None or len(gates) <= a.gates),
        "wiring budget",
    )
    queue = [(a.states[0], (0,) * len(wires))]
    reached = set()
    for state, memory in queue:
        if (state, memory) in reached:
            continue
        reached.add((state, memory))
        for bit in (0, 1):
            values = [bit, *memory, 1]
            for i, j in gates:
                check(
                    0 <= i < len(values) and 0 <= j < len(values), "forward reference"
                )
                values.append(values[i] & (1 - values[j]))
            check(
                all(0 <= i < len(values) for i in [*wires, wiring["output"]]),
                "output reference",
            )
            y, next_state = a.table[state, str(bit)]
            check(str(values[wiring["output"]]) == y, "Anchor output")
            queue.append((next_state, tuple(values[i] for i in wires)))
    return len(reached)


def audit_machine(item, stem):
    path = BASE / (stem + ".anchor")
    a = load(path)
    return _audit_anchor_obj(item, a, path.read_bytes(), path.name)


def audit_times(item):
    rows = item["rows"]
    evidence = item["natural"]
    start = "".join(str(i) for i in range(len(rows)))
    graph = {}
    queue = [(start, "")]
    best = (start, "")
    for states, word in queue:
        if states in graph:
            continue
        if len(states) < len(best[0]):
            best = states, word
        graph[states] = [
            "".join(sorted({str(rows[int(s)][x][1]) for s in states})) for x in range(2)
        ]
        queue.extend((t, word + str(x)) for x, t in enumerate(graph[states]))
    check(
        evidence["best"]
        == dict(rank=len(best[0]), word=best[1], destinations=list(map(int, best[0]))),
        "reset evidence",
    )
    counts = {s: int(len(s) == 1) for s in graph}
    check(len(evidence["recovered_words"]) == 65, "horizon")
    for count in evidence["recovered_words"]:
        check(type(count) is int and count == counts[start], "deadline evidence")
        counts = {s: counts[a] + counts[b] for s, (a, b) in graph.items()}
    if len(best[0]) != 1:
        check(
            evidence["mean"] is None and evidence["expectations"] is None,
            "impossible reset",
        )
        return
    E = {s: rational(t) for s, t in evidence["expectations"].items()}
    check(set(E) == {s for s in graph if len(s) > 1}, "expectation domain")
    for s, v in E.items():
        check(
            v >= 1 and 2 * v == 2 + sum(E.get(t, 0) for t in graph[s]),
            "mean-time equation",
        )
    check(rational(evidence["mean"]) == E.get(start, 0), "mean time")


def _audit_portfolio_core(doc, source_pairs: list[tuple] | None = None):
    fields(doc, "profile codebooks items allocation")
    exact_values(doc)
    fields(doc["codebooks"], "1 2 3 4")
    for book in doc["codebooks"].values():
        fields(book, "legacy detect repair1 repair2 repair3")
    profile = doc["profile"]
    check(profile in ("genesis-immunity-v1", "mantle-organ-immunity-v1"), "profile")
    codes = doc["codebooks"]
    cases = sum(
        audit_code(n, p, codes[str(n)][p])
        for n in range(1, 5)
        for p in ("legacy", *POLICIES[1:])
    )
    allocation = doc["allocation"]
    deadline = allocation["deadline"]
    budget = allocation["budget"]
    check(
        type(deadline) is int
        and 0 <= deadline <= 64
        and type(budget) is int
        and 0 <= budget <= 128,
        "resource limits",
    )
    scale = 1 << deadline
    items = doc["items"]
    if source_pairs is None:
        check(profile == "genesis-immunity-v1" and len(items) == len(ORDER), "suite")
        pairs = sum(audit_machine(item, stem) for item, stem in zip(items, ORDER))
    else:
        check(len(items) == len(source_pairs) and len(items) >= 1, "portfolio suite")
        pairs = 0
        for item, (src_name, src_text) in zip(items, source_pairs):
            pairs += _audit_anchor_obj(item, parse(src_text), src_text.encode("utf-8"), src_name)

    choices = []
    for item in items:
        audit_times(item)
        natural = item["natural"]["recovered_words"][deadline]
        c_profile = codes[str(len(item["rows"]))]
        costs = [0] + [c_profile[p]["width"] for p in POLICIES[1:]]
        check(
            item["candidates"]
            == [dict(shield=p, width=c) for p, c in zip(POLICIES, costs)],
            "costs",
        )
        choices.append(
            [
                (cost, sum(scale if weight < index else natural for weight in range(4)))
                for index, cost in enumerate(costs)
            ]
        )
    best = (-1, 0)
    winner = None
    for variants in product(*choices):
        used = sum(c for c, _ in variants)
        if used > budget:
            continue
        score = sum(v for _, v in variants)
        if (score, -used) > best:
            best = (score, -used)
            winner = variants
    check(winner is not None, "no feasible portfolio allocation")
    policy = [POLICIES[options.index(pick)] for options, pick in zip(choices, winner)]
    check(
        allocation
        == dict(
            budget=budget,
            deadline=deadline,
            score=best[0],
            used=-best[1],
            maximum=4 * scale * len(items),
            selection=policy,
        ),
        "allocation",
    )
    return dict(
        verdict="verified",
        profile=profile,
        anchor_pairs=pairs,
        code_trials=cases,
        allocations=5 ** len(items),
        scope="binary G+H, 0..3 flips, fair independent inputs",
        authority="NONE",
    )


def verify_document(doc):
    return _audit_portfolio_core(doc, source_pairs=None)


def verify_portfolio(doc, source_pairs: list[tuple[str, str]] | None = None):
    """Independently audit either the baseline 8-Anchor certificate or a dynamic AppAI organ certificate."""
    try:
        clean = json.loads(json.dumps(doc, allow_nan=False))
        return _audit_portfolio_core(clean, source_pairs=source_pairs)
    except (KeyError, TypeError, IndexError, AttributeError, ArithmeticError, ValueError) as exc:
        if str(exc).startswith("Certificate rejected"):
            raise
        raise ValueError("Malformed certificate") from exc


def verify(doc):
    try:
        res = _audit_portfolio_core(json.loads(json.dumps(doc, allow_nan=False)), source_pairs=None)
        res.pop("profile", None)
        return res
    except (KeyError, TypeError, IndexError, AttributeError, ArithmeticError) as exc:
        raise ValueError("Malformed certificate") from exc
