"""Finite diagonal indices in a Euclidean plane. Prices are in bit-distance units."""
from __future__ import annotations

from hashlib import sha256
from itertools import product
import json
from math import floor, fsum, hypot, isfinite, log2

from .anchor import minimize_anchor


def _tensor_digest(value):
    return sha256(json.dumps(value, ensure_ascii=True, sort_keys=True,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def _summarize_rule_tensor(rule):
    alphabet = list(product(*rule.inputs.values())) + [(k,) for k in sorted(rule.boundaries)]
    states = [rule.states[0]]
    ids = {states[0]: 0}
    edges, symbols, joint = [], set(), set()
    for state in states:
        for i, x in enumerate(alphabet):
            y, target = rule.table[(state, *x)]
            if target not in ids:
                ids[target] = len(states)
                states.append(target)
            edges.append((ids[state], i, y, ids[target]))
            symbols.add(y)
            joint.add((y, ids[target]))
    fingerprint = _tensor_digest([list(rule.inputs.items()), dict(rule.boundaries), edges])
    return dict(
        fingerprint=fingerprint,
        shape=[len(states), len(alphabet), len(symbols), len(states)],
        nonzero_entries=len(edges),
        cardinalities=dict(state=len(states), output=len(symbols), joint=len(joint)),
    )


def anchor_tensor(rule):
    """Summarize the sparse deterministic transition tensor T[state,input,output,next].

    Number states in reset traversal order. Retain input and output semantics,
    including boundary symbols. Also compute the canonical minimized quotient
    fingerprint so quotient-aligned Organ families can be recognized without
    requiring byte-identical state tables. Identical structure alone never
    establishes that two executions have the same input stream or reset epoch.
    """
    raw = _summarize_rule_tensor(rule)
    q_rule = minimize_anchor(rule)["minimized_anchor"]
    quot = _summarize_rule_tensor(q_rule)
    return dict(
        profile="mantle-transition-v1",
        transition_sha256=raw["fingerprint"],
        quotient_sha256=quot["fingerprint"],
        quotient_states=quot["cardinalities"]["state"],
        quotient_cardinalities=quot["cardinalities"],
        shape=raw["shape"],
        nonzero_entries=raw["nonzero_entries"],
        cardinalities=raw["cardinalities"],
    )


def _plane_points(sites):
    if not isinstance(sites, dict) or not sites:
        raise ValueError("Expected named planar sites")
    points = {}
    for name, pt in sites.items():
        if (not isinstance(name, str) or not name.strip()
                or not isinstance(pt, (list, tuple)) or len(pt) != 2
                or any(type(v) is not int or abs(v) > 10**12 for v in pt)):
            raise ValueError("Expected a site name and two integer coordinates within +/-10^12")
        points[name] = tuple(pt)
    return points


def _convex_vertices(points):
    """Andrew monotone chain with exact integer orientation tests."""
    ordered = sorted(set(points))
    if len(ordered) <= 1:
        return ordered

    def chain(seq):
        result = []
        for x, y in seq:
            while len(result) >= 2:
                (a, b), (c, d) = result[-2:]
                if (c-a)*(y-b) > (d-b)*(x-a):
                    break
                result.pop()
            result.append((x, y))
        return result

    return chain(ordered)[:-1] + chain(reversed(ordered))[:-1]


def shared_index_price(sites, cardinality, source):
    """Half-perimeter times log2(d), plus a separate fixed-width fan-out baseline."""
    pts = _plane_points(sites)
    if type(cardinality) is not int or cardinality < 1 or source not in pts:
        raise ValueError("Expected positive integer cardinality and a known source")
    hull = _convex_vertices(pts.values())
    def length(a, b):
        return hypot(a[0]-b[0], a[1]-b[1])
    half = fsum(length(hull[i-1], v) for i, v in enumerate(hull)) / 2
    bits = log2(cardinality)
    width = (cardinality - 1).bit_length()
    direct = fsum(length(pts[source], pt) for pt in pts.values()) * width
    return dict(hull=[list(pt) for pt in hull], half_perimeter=half, cardinality=cardinality,
                log2_cardinality=bits, fixed_width_bits=width,
                geometric_price=half * bits, direct_wire_cost=direct)


def tensor_plan(sites, indices, profiles, uses=1):
    """Price declared streams. Coalesce copies with equal source, stream and tensor.

    When match_quotient is True, indices from distinct Organs that share the same
    canonical minimized quotient (quotient_sha256) and stream are coalesced using
    their quotient-minimal cardinalities. Distinct stream IDs remain separate.
    """
    points = _plane_points(sites)
    if type(uses) is not int or not 1 <= uses <= 10**12:
        raise ValueError("Expected 1..10^12 uses")
    if not isinstance(indices, list) or not indices:
        raise ValueError("Expected a nonempty list of indices")
    fp_key = "quotient_sha256"
    card_key = "quotient_cardinalities"
    groups, separate = {}, []
    for item in indices:
        if not isinstance(item, dict) or set(item) != {"source", "targets", "capability", "stream", "field"}:
            raise ValueError("Each index needs source, targets, capability, stream and field")
        src, cap, stream, field = (item[k] for k in ("source", "capability", "stream", "field"))
        targets = item["targets"]
        if (not all(isinstance(x, str) and x.strip() for x in (src, cap, stream, field))
                or src not in points or cap not in profiles or field not in ("state", "output", "joint")
                or not isinstance(targets, list) or not targets
                or any(not isinstance(t, str) or t not in points or t == src for t in targets)
                or len(set(targets)) != len(targets)):
            raise ValueError("Invalid index field, stream, capability or endpoints")
        profile = profiles[cap]
        fp = profile.get(fp_key, profile["transition_sha256"])
        key = (src, stream, fp)
        group = groups.setdefault(key, dict(state=set(), output=set(), caps=set()))
        group["caps"].add(cap)
        for axis in (("state", "output") if field == "joint" else (field,)):
            group[axis].update(targets)
        separate.append(shared_index_price({k: points[k] for k in [src, *targets]},
                                           profile["cardinalities"][field], src))
    merged = []
    for (src, stream, fingerprint), group in sorted(groups.items()):
        caps = sorted(group["caps"])
        sizes = profiles[caps[0]].get(card_key, profiles[caps[0]]["cardinalities"])
        axes = ("joint",) if group["state"] == group["output"] else ("state", "output")
        for axis in axes:
            targets = sorted(group["state" if axis == "joint" else axis])
            if not targets:
                continue
            cost = shared_index_price({k: points[k] for k in [src, *targets]}, sizes[axis], src)
            merged.append(dict(source=src, targets=targets, stream=stream, capabilities=caps,
                               transition_sha256=fingerprint, field=axis, **cost))

    def totals(items):
        return {key: fsum(i[key] for i in items) * uses
                for key in ("geometric_price", "direct_wire_cost")}
    # Splitting a joint request across unequal recipient sets can cost more.
    # Preserve the original representation whenever fan-out would regress.
    raw, combined = totals(separate), totals(merged)
    prefer_combined = combined["direct_wire_cost"] <= raw["direct_wire_cost"]
    return dict(profile="mantle-sharing-v1", units="bit_distance", uses=uses,
                matching_mode="quotient",
                assumption="same stream means identical reset, inputs and tick",
                separate=raw, grouped=combined, groups=merged,
                representation="grouped" if prefer_combined else "separate",
                planned_wire_cost=min(raw["direct_wire_cost"], combined["direct_wire_cost"]),
                planned_geometric_price=(combined if prefer_combined else raw)["geometric_price"],
                input_sha256=_tensor_digest([sites, indices, profiles, uses]),
                authority="NONE")


def refute_unbounded_plan(geometry, routes, *, available, wire_budget=None,
                          token_budget=None, geometric_budget=None, purpose="snapshot"):
    """Closed-form competing-bounds refutation over unbounded integer uses U >= 1.

    Pairs per-use structural lower bounds (tokens, planar geometric price, direct wire fan-out)
    against hard budget upper bounds to certify exact feasibility ceilings and rule out all
    infeasible horizons U >= min_infeasible_uses in O(1) without enumerating finite traces.
    """
    forms = {"snapshot": "PASSIVE_ENGRAM", "observe": "NETAI_ONE_WAY",
             "delegate": "ACTIVE_PSEUDOPOD"}
    if purpose not in forms or not isinstance(routes, dict) or not routes:
        raise ValueError("Declare a purpose and candidate routes")
    if type(available) is not int or available < 0:
        raise ValueError("Invalid available token balance")
    if token_budget is not None and (type(token_budget) is not int or token_budget < 0):
        raise ValueError("Invalid token budget")
    for budget in (wire_budget, geometric_budget):
        if budget is not None and (type(budget) not in (int, float)
                                   or (type(budget) is float and not isfinite(budget)) or budget < 0):
            raise ValueError("Invalid geometry or wire budget")
    uses = geometry["uses"]
    if type(uses) is not int or uses < 1:
        raise ValueError("Invalid uses in geometry")
    ceiling = min(available, token_budget) if token_budget is not None else available
    per_use_geom = geometry["planned_geometric_price"] / uses
    per_use_wire = geometry["planned_wire_cost"] / uses

    def _cap_float(per_use, budget):
        if budget is None or per_use <= 0:
            return None
        cap = floor(budget / per_use)
        while (cap + 1) * per_use <= budget + 1e-12:
            cap += 1
        while cap > 0 and cap * per_use > budget + 1e-12:
            cap -= 1
        return max(0, cap)

    per_route = {}
    any_feasible_at_uses = False
    for form, costs in sorted(routes.items()):
        if form not in ("LOCAL_REFLEX", *forms.values()) or not isinstance(costs, dict):
            raise ValueError("Unknown coordination form or invalid cost record")
        if (set(costs) != {"setup", "per_use"} or
                any(type(c) is not int or c < 0 for c in costs.values())):
            raise ValueError("Expected nonnegative integer setup and per_use tokens")
        local = form == "LOCAL_REFLEX"
        purpose_ok = local or form == forms[purpose]
        setup, per_tok = costs["setup"], costs["per_use"]
        if not purpose_ok:
            per_route[form] = dict(
                purpose_eligible=False,
                refuted_at_uses=True,
                max_feasible_uses=0,
                min_infeasible_uses=1,
                limiting_bound="purpose_mismatch",
            )
            continue
        caps = []
        if setup > ceiling:
            caps.append(("token_budget", 0, setup, ceiling))
        elif per_tok > 0:
            caps.append(("token_budget", (ceiling - setup) // per_tok, setup + per_tok * uses, ceiling))
        if not local:
            g_cap = _cap_float(per_use_geom, geometric_budget)
            if g_cap is not None:
                caps.append(("geometric_budget", g_cap, per_use_geom * uses, geometric_budget))
            w_cap = _cap_float(per_use_wire, wire_budget)
            if w_cap is not None:
                caps.append(("wire_budget", w_cap, per_use_wire * uses, wire_budget))
        if not caps:
            per_route[form] = dict(
                purpose_eligible=True,
                refuted_at_uses=False,
                max_feasible_uses="unbounded",
                min_infeasible_uses=None,
                limiting_bound=None,
            )
            any_feasible_at_uses = True
        else:
            limiting = min(caps, key=lambda entry: entry[1])
            bound_name, max_u, lb_val, ub_val = limiting
            refuted_here = uses > max_u
            if not refuted_here:
                any_feasible_at_uses = True
            per_route[form] = dict(
                purpose_eligible=True,
                refuted_at_uses=refuted_here,
                max_feasible_uses=max_u,
                min_infeasible_uses=max_u + 1,
                limiting_bound=bound_name,
                lower_bound_at_uses=lb_val,
                upper_bound=ub_val,
            )
    return dict(
        profile="mantle-dual-bound-v1",
        scope="all integer uses U >= 1 (unbounded)",
        requested_uses=uses,
        token_ceiling=ceiling,
        all_routes_refuted=not any_feasible_at_uses,
        routes=per_route,
        authority="NONE",
    )


def rank_coordination(geometry, routes, *, available, net_allowed, activated,
                      wire_budget=None, token_budget=None, geometric_budget=None, purpose="snapshot"):
    """Rank declared functional alternatives, without converting distance into tokens."""
    forms = {"snapshot": "PASSIVE_ENGRAM", "observe": "NETAI_ONE_WAY",
             "delegate": "ACTIVE_PSEUDOPOD"}
    if purpose not in forms or not isinstance(routes, dict) or not routes:
        raise ValueError("Declare a purpose and candidate routes")
    if token_budget is not None and (type(token_budget) is not int or token_budget < 0):
        raise ValueError("Invalid token budget")
    for budget in (wire_budget, geometric_budget):
        if budget is not None and (type(budget) not in (int, float)
                                   or (type(budget) is float and not isfinite(budget)) or budget < 0):
            raise ValueError("Invalid geometry or wire budget")
    ceiling = min(available, token_budget) if token_budget is not None else available
    rows = []
    for form, costs in sorted(routes.items()):
        if form not in ("LOCAL_REFLEX", *forms.values()) or not isinstance(costs, dict):
            raise ValueError("Unknown coordination form or invalid cost record")
        if (set(costs) != {"setup", "per_use"} or
                any(type(c) is not int or c < 0 for c in costs.values())):
            raise ValueError("Expected nonnegative integer setup and per_use tokens")
        local = form == "LOCAL_REFLEX"
        tokens = costs["setup"] + costs["per_use"] * geometry["uses"]
        wire = 0 if local else geometry["planned_wire_cost"]
        price = 0 if local else geometry["planned_geometric_price"]
        reasons = []
        if geometric_budget is not None and price > geometric_budget:
            reasons.append("geometric_budget")
        if not local and form != forms[purpose]:
            reasons.append("purpose_mismatch")
        if form == "NETAI_ONE_WAY" and not net_allowed:
            reasons.append("net_policy")
        if form == "ACTIVE_PSEUDOPOD" and not activated:
            reasons.append("activation_required")
        if wire_budget is not None and wire > wire_budget:
            reasons.append("wire_budget")
        if tokens > ceiling:
            reasons.append("token_budget")
        rows.append(dict(form=form, estimated_tokens=tokens, geometric_price=price,
                         direct_wire_cost=wire, excluded=reasons))
    eligible = [row for row in rows if not row["excluded"]]
    best = min(eligible, key=lambda r: (r["estimated_tokens"], r["direct_wire_cost"],
                                        r["form"] != "LOCAL_REFLEX")) if eligible else None
    refutation = refute_unbounded_plan(
        geometry, routes, available=available, wire_budget=wire_budget,
        token_budget=token_budget, geometric_budget=geometric_budget, purpose=purpose,
    )
    return dict(geometry=geometry, purpose=purpose, candidates=rows, token_ceiling=ceiling,
                recommended_form=best["form"] if best else "HOLD",
                refutation=refutation, authority="NONE",
                effects=[], basis="separate geometric, direct fan-out and caller token budgets")
