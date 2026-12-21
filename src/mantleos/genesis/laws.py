"""The nine experimental policies. Outputs are decisions, never permissions."""
from functools import lru_cache
from .anchor import parse

POLICY_SOURCES = (
    """anchor ScopeLaw
input domain in {finite_within_65536, finite_exceeds_65536, unbounded_world}
input role in {law_or_identity, state_or_effect}
states in {idle}
outputs in {nucleus_anchor, decompose_truths, membrane_port}
on idle finite_within_65536 law_or_identity -> nucleus_anchor idle
on idle finite_within_65536 state_or_effect -> membrane_port idle
on idle finite_exceeds_65536 law_or_identity -> decompose_truths idle
on idle finite_exceeds_65536 state_or_effect -> membrane_port idle
on idle unbounded_world * -> membrane_port idle
assert idle finite_within_65536 law_or_identity -> nucleus_anchor idle
assert idle finite_exceeds_65536 law_or_identity -> decompose_truths idle
assert idle unbounded_world law_or_identity -> membrane_port idle""",
    """anchor BoundaryLaw
input intake in {projected, s1_dormant, s1_low_conf, raw}
input grant in {valid, missing}
input receipt in {matched, mismatch}
states in {idle}
outputs in {commit, reject_raw, escalate_s2, deny_no_grant, rollback_mismatch}
on idle raw * * -> reject_raw idle
on idle s1_dormant * * -> escalate_s2 idle
on idle s1_low_conf * * -> escalate_s2 idle
on idle projected missing * -> deny_no_grant idle
on idle projected valid mismatch -> rollback_mismatch idle
on idle projected valid matched -> commit idle
assert idle raw * * -> reject_raw idle
assert idle s1_dormant * * -> escalate_s2 idle
assert idle s1_low_conf * * -> escalate_s2 idle
assert idle projected missing * -> deny_no_grant idle
assert idle projected valid mismatch -> rollback_mismatch idle
assert idle projected valid matched -> commit idle""",
    """anchor ReleaseLaw
input boundary in {commit, reject_raw, escalate_s2, deny_no_grant, rollback_mismatch}
input change in {bisim_ok, declared_tradeoff, no_gain, regression, unfrozen}
input engine_ran in {yes, no}
states in {idle}
outputs in {verified, experimental_candidate, no_supported_improvement, blocked}
on idle reject_raw * * -> blocked idle
on idle escalate_s2 * * -> blocked idle
on idle deny_no_grant * * -> blocked idle
on idle rollback_mismatch * * -> blocked idle
on idle commit unfrozen * -> blocked idle
on idle commit regression * -> blocked idle
on idle commit no_gain * -> no_supported_improvement idle
on idle commit bisim_ok yes -> verified idle
on idle commit bisim_ok no -> experimental_candidate idle
on idle commit declared_tradeoff yes -> verified idle
on idle commit declared_tradeoff no -> experimental_candidate idle
assert idle reject_raw * * -> blocked idle
assert idle escalate_s2 * * -> blocked idle
assert idle deny_no_grant * * -> blocked idle
assert idle rollback_mismatch * * -> blocked idle
assert idle commit unfrozen * -> blocked idle
assert idle commit regression * -> blocked idle
assert idle commit no_gain * -> no_supported_improvement idle
assert idle commit bisim_ok yes -> verified idle
assert idle commit bisim_ok no -> experimental_candidate idle""",
    """anchor ContinuityLaw
input power in {on, outage}
input fault in {none, within_radius, exceeds_radius}
states in {live, held}
outputs in {step_ok, repair_ok, hold_state, recover_ok, halt_fault}
on live on none -> step_ok live
on live on within_radius -> repair_ok live
on live on exceeds_radius -> halt_fault held
on live outage * -> hold_state held
on held on none -> recover_ok live
on held on within_radius -> recover_ok live
on held on exceeds_radius -> halt_fault held
on held outage * -> hold_state held
assert live on none -> step_ok live
assert live outage * -> hold_state held
assert held on within_radius -> recover_ok live
assert held on exceeds_radius -> halt_fault held""",
    """anchor FacetLaw
input kind in {identity, app}
input behavior in {covered, missing}
input form in {ref_grounded, guessed, missing}
input invariants in {covered, missing}
states in {idle}
outputs in {emit_identity_anchors, emit_app_nucleus_and_port, add_behavior, add_static_form, add_membrane_surface, ground_form_visual_ref, add_invariants}
on idle * missing * * -> add_behavior idle
on idle identity covered missing * -> add_static_form idle
on idle app covered missing * -> add_membrane_surface idle
on idle * covered guessed * -> ground_form_visual_ref idle
on idle * covered ref_grounded missing -> add_invariants idle
on idle identity covered ref_grounded covered -> emit_identity_anchors idle
on idle app covered ref_grounded covered -> emit_app_nucleus_and_port idle
assert idle * missing * * -> add_behavior idle
assert idle identity covered missing * -> add_static_form idle
assert idle app covered missing * -> add_membrane_surface idle
assert idle * covered guessed * -> ground_form_visual_ref idle
assert idle * covered ref_grounded missing -> add_invariants idle
assert idle identity covered ref_grounded covered -> emit_identity_anchors idle
assert idle app covered ref_grounded covered -> emit_app_nucleus_and_port idle""",
    """anchor SurfaceLaw
input payload in {app_only, has_meta_headers}
input layout in {explicit_grid_axes, vague}
input dialogs in {in_window_modal, host_alert}
input routing in {all_via_arbiter, bypassed}
input s1_seam in {dual_wired, s2_only}
states in {idle}
outputs in {surface_ready, strip_meta_headers, specify_grid_axes, use_in_window_modal, route_all_via_arbiter, wire_dual_seam}
on idle has_meta_headers * * * * -> strip_meta_headers idle
on idle app_only vague * * * -> specify_grid_axes idle
on idle app_only explicit_grid_axes host_alert * * -> use_in_window_modal idle
on idle app_only explicit_grid_axes in_window_modal bypassed * -> route_all_via_arbiter idle
on idle app_only explicit_grid_axes in_window_modal all_via_arbiter s2_only -> wire_dual_seam idle
on idle app_only explicit_grid_axes in_window_modal all_via_arbiter dual_wired -> surface_ready idle
assert idle has_meta_headers * * * * -> strip_meta_headers idle
assert idle app_only vague * * * -> specify_grid_axes idle
assert idle app_only explicit_grid_axes host_alert * * -> use_in_window_modal idle
assert idle app_only explicit_grid_axes in_window_modal bypassed * -> route_all_via_arbiter idle
assert idle app_only explicit_grid_axes in_window_modal all_via_arbiter s2_only -> wire_dual_seam idle
assert idle app_only explicit_grid_axes in_window_modal all_via_arbiter dual_wired -> surface_ready idle""",
    """anchor FidelityLaw
input ev in {draft_done, pass_ok, conflict_or_fail, all_clear, alter}
states in {draft, sweep, probe, verified}
outputs in {finish_draft_first, start_monotone_sweep, advance_next_anchor, run_port_probe, min_edit_preserve_prev, emit_final_artifact, apply_min_patch}
on draft draft_done -> start_monotone_sweep sweep
on draft alter -> apply_min_patch draft
on draft pass_ok -> finish_draft_first draft
on draft conflict_or_fail -> finish_draft_first draft
on draft all_clear -> finish_draft_first draft
on sweep pass_ok -> advance_next_anchor sweep
on sweep conflict_or_fail -> min_edit_preserve_prev sweep
on sweep all_clear -> run_port_probe probe
on sweep alter -> apply_min_patch draft
on sweep draft_done -> start_monotone_sweep sweep
on probe pass_ok -> emit_final_artifact verified
on probe conflict_or_fail -> min_edit_preserve_prev sweep
on probe all_clear -> run_port_probe probe
on probe alter -> apply_min_patch draft
on probe draft_done -> start_monotone_sweep sweep
on verified alter -> apply_min_patch draft
on verified conflict_or_fail -> min_edit_preserve_prev sweep
on verified all_clear -> emit_final_artifact verified
on verified pass_ok -> emit_final_artifact verified
on verified draft_done -> start_monotone_sweep sweep
assert draft all_clear -> finish_draft_first draft
assert draft draft_done -> start_monotone_sweep sweep
assert sweep conflict_or_fail -> min_edit_preserve_prev sweep
assert sweep all_clear -> run_port_probe probe
assert probe all_clear -> run_port_probe probe
assert probe pass_ok -> emit_final_artifact verified
assert probe conflict_or_fail -> min_edit_preserve_prev sweep
assert verified alter -> apply_min_patch draft""",
    """anchor CapabilityLaw
input host_cap in {local_matched, external_only, missing}
input adapt in {strict, creative_allowed}
input cost in {bounded, wasteful}
states in {idle}
outputs in {use_local_native, build_external, fail_fast_mismatch, attempt_creative_fit, abort_avoid_waste}
on idle local_matched * bounded -> use_local_native idle
on idle local_matched * wasteful -> abort_avoid_waste idle
on idle external_only * bounded -> build_external idle
on idle external_only * wasteful -> abort_avoid_waste idle
on idle missing strict * -> fail_fast_mismatch idle
on idle missing creative_allowed bounded -> attempt_creative_fit idle
on idle missing creative_allowed wasteful -> abort_avoid_waste idle
assert idle local_matched * bounded -> use_local_native idle
assert idle external_only * bounded -> build_external idle
assert idle missing strict * -> fail_fast_mismatch idle
assert idle missing creative_allowed bounded -> attempt_creative_fit idle
assert idle local_matched * wasteful -> abort_avoid_waste idle
assert idle external_only * wasteful -> abort_avoid_waste idle""",
    """anchor RoleLaw
input mode in {default_author, improve_loop}
input roles in {separated, single_entity}
states in {idle}
outputs in {emit_blueprint, run_optimal_split_loop, run_suboptimal_self_loop}
on idle default_author * -> emit_blueprint idle
on idle improve_loop separated -> run_optimal_split_loop idle
on idle improve_loop single_entity -> run_suboptimal_self_loop idle
assert idle default_author * -> emit_blueprint idle
assert idle improve_loop separated -> run_optimal_split_loop idle
assert idle improve_loop single_entity -> run_suboptimal_self_loop idle""",
)

@lru_cache(maxsize=1)
def policies():
    from types import MappingProxyType
    rules = [parse(s) for s in POLICY_SOURCES]
    result = {rule.name: rule for rule in rules}
    if len(result) != 9:
        raise ValueError("Policy inventory changed")
    return MappingProxyType(result)


def decide(law, *values, state=None):
    return policies()[law].evaluate(*values, state=state)


def assign_scope(cases, effects=False):
    if cases is None:
        size = "unbounded_world"
    elif type(cases) is not int or cases < 1:
        raise ValueError("Invalid case count")
    else:
        size = "finite_within_65536" if cases <= 65536 else "finite_exceeds_65536"
    return decide("ScopeLaw", size, "state_or_effect" if effects else "law_or_identity")[0]


def review_change(boundary, change, engine_ran):
    if type(engine_ran) is not bool:
        raise ValueError("Expected a measured execution result")
    result, _ = decide("ReleaseLaw", boundary, change, "yes" if engine_ran else "no")
    return {"technical_status":result, "authority":"NONE"}


def fidelity(events):
    state, actions = "draft", []
    for event in events:
        action, state = decide("FidelityLaw", event, state=state)
        actions.append(action)
    return {"state":state, "actions":actions}


def surface(*, application_only, explicit_layout, modal, guarded, dual):
    flags = (application_only, explicit_layout, modal, guarded, dual)
    if any(type(flag) is not bool for flag in flags):
        raise ValueError("Expected measured surface facts")
    options = (("app_only","has_meta_headers"),("explicit_grid_axes","vague"),
               ("in_window_modal","host_alert"),("all_via_arbiter","bypassed"),
               ("dual_wired","s2_only"))
    return decide("SurfaceLaw", *(pair[0 if flag else 1] for flag,pair in zip(flags,options)))[0]
