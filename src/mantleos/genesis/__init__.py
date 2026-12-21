"""MantleOS-Genesis · Immunity Foundation Layer (Layer 0).

Standard-library-only mathematical foundation providing:
- Nucleus Anchor Code contract parser, invariant checker, and BFS verifier (`anchor`)
- Exact G(a,b) = a*(1-b) clocked circuits & Boolean closure (`circuits`, `closure`)
- Persistent Heart supply (H=1) constructive compiler (`supply`)
- Continuity outage hold, Hamming repair, & observational sync (`continuity`)
- Fault-budget Immunity optimizer & zero-trust auditor (`immunity`, `audit`)
"""
from __future__ import annotations

from .geometry import anchor_tensor, shared_index_price, tensor_plan, rank_coordination, refute_unbounded_plan
from .anchor import Anchor, audit_filtration_paths, compare_anchors, compress_and_certify_anchor, identify_probabilistic_capability, audit_anchor_semantics, learn_mealy_anchor, load, minimize_anchor, parse, verify, verify_inductive_invariant
from .audit import audit_code, audit_machine, audit_times, verify as verify_certificate, verify_document, verify_portfolio
from .circuits import Catalogue, Circuit, G, NAMES, behavior, canonical, distinguish, search, signature
from .closure import audit as audit_closure, by_gate_count, close, complete, materialize, optimal, primary, scalar_rows
from .continuity import list_fault_profile, ReplayIndex, Controller, code_distance, codebook, corrupt, decode, list_decode, paths_from_reset, rank_search, recover, rooted, sqrt_tree_replay
from .immunity import (
    FIXTURES,
    PROFILE,
    SHIELDS,
    allocate,
    assess,
    assess_source,
    certificate,
    check_spectral_anomaly,
    expurgated_codebook,
    expected_steps,
    fault_survey,
    find_sunflower_cores,
    portfolio_certificate,
    probability,
    protection,
    spectral_envelope,
    sunflower_saturation,
    transitions,
    whittle_path_count,
    width_bound,
)
from .supply import accessible, basis, browser_library, census, compile_anchor, construct, describe_circuit, encode, library, survey, synthesize, trace

__all__ = [
    "anchor_tensor", "shared_index_price", "tensor_plan", "rank_coordination", "refute_unbounded_plan",
    "audit_filtration_paths", "compare_anchors", "compress_and_certify_anchor", "expurgated_codebook", "identify_probabilistic_capability", "verify_inductive_invariant", "whittle_path_count", "check_spectral_anomaly", "spectral_envelope", "list_fault_profile",
    "Anchor",
    "Catalogue",
    "Circuit",
    "ReplayIndex",
    "Controller",
    "FIXTURES",
    "G",
    "NAMES",
    "PROFILE",
    "SHIELDS",
    "accessible",
    "allocate",
    "assess",
    "assess_source",
    "audit_anchor_semantics",
    "audit_closure",
    "audit_code",
    "audit_machine",
    "audit_times",
    "basis",
    "behavior",
    "browser_library",
    "by_gate_count",
    "canonical",
    "census",
    "certificate",
    "close",
    "code_distance",
    "codebook",
    "compile_anchor",
    "complete",
    "construct",
    "corrupt",
    "decode",
    "describe_circuit",
    "distinguish",
    "encode",
    "expected_steps",
    "fault_survey",
    "find_sunflower_cores",
    "learn_mealy_anchor",
    "library",
    "list_decode",
    "load",
    "materialize",
    "minimize_anchor",
    "optimal",
    "parse",
    "paths_from_reset",
    "portfolio_certificate",
    "primary",
    "probability",
    "protection",
    "rank_search",
    "recover",
    "rooted",
    "scalar_rows",
    "search",
    "signature",
    "sqrt_tree_replay",
    "sunflower_saturation",
    "survey",
    "synthesize",
    "trace",
    "transitions",
    "verify",
    "verify_certificate",
    "verify_document",
    "verify_portfolio",
    "width_bound",
]
