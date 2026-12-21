"""Host effects require explicit observations, grants and readback."""
from dataclasses import dataclass
from math import isfinite
from .laws import decide


@dataclass(frozen=True)
class Receipt:
    ok: bool
    intent: str
    before: str
    after: str | None
    expected: str | None
    epoch: int
    receiver_epoch: int | None
    effects: tuple
    reason: str
    uncertain: bool = False


class BoundaryError(ValueError):
    def __init__(self, reason, receipt=None):
        super().__init__(reason)
        self.reason = reason
        self.receipt = receipt


class PortError(Exception):
    def __init__(self, reason, effects=()):
        super().__init__(reason)
        self.effects = tuple(effects)


def unit_probability(value):
    if type(value) not in (int,float) or not 0 <= value <= 1 or not isfinite(value):
        raise BoundaryError("reject_raw")
    return float(value)


def projection(rule, response, fields, threshold=0.88):
    """Project model choices only onto declared proposal inputs."""
    floor = unit_probability(threshold)
    if not isinstance(response,dict) or set(response) != {"status","answers"} or response.get("status") != "OK":
        raise BoundaryError("escalate_s2")
    answers = response.get("answers")
    if not isinstance(answers,dict) or set(answers) != set(fields) or not set(fields) <= rule.inputs.keys():
        raise BoundaryError("reject_raw")
    events, scores = {}, {}
    for key, item in answers.items():
        domain = rule.inputs[key]
        if not isinstance(item,dict):
            raise BoundaryError("reject_raw")
        if set(item) == {"choice","confidence"}:
            value, confidence = item["choice"], unit_probability(item["confidence"])
        elif set(item) == {"noul"} and len(domain) == 2:
            score = unit_probability(item["noul"])
            if score == 0.5:
                raise BoundaryError("escalate_s2")
            value, confidence = domain[int(score > 0.5)], max(score,1-score)
        elif set(item) == set(domain):
            probs = {k:unit_probability(v) for k,v in item.items()}
            if abs(sum(probs.values())-1) > 1e-9:
                raise BoundaryError("reject_raw")
            confidence = max(probs.values())
            if list(probs.values()).count(confidence) != 1:
                raise BoundaryError("escalate_s2")
            value = max(probs,key=probs.get)
        else:
            raise BoundaryError("reject_raw")
        if value not in domain:
            raise BoundaryError("reject_raw")
        if confidence < floor:
            raise BoundaryError("escalate_s2")
        events[key], scores[key] = value, confidence
    return events, scores


def check_boundary(intake="projected", granted=True, matched=True):
    if type(granted) is not bool or type(matched) is not bool:
        raise BoundaryError("reject_raw")
    result = decide("BoundaryLaw",intake,"valid" if granted else "missing",
                    "matched" if matched else "mismatch")[0]
    if result != "commit":
        raise BoundaryError(result)
    return result


from inspect import signature as callable_signature


class PlanRejected(ValueError):
    def __init__(self, message, observed_effects=()):
        super().__init__(message)
        self.observed_effects = tuple(observed_effects)


@dataclass(frozen=True)
class Operation:
    call: object
    grants: tuple = ()
    receipt: str = ''
    verify: object = None


class Membrane:
    """Serialized port. The trusted host owns readback, authorization and reconciliation."""
    def __init__(self, rule, port, *, observed, proposed=()):
        self.observed, self.proposed = frozenset(observed), frozenset(proposed)
        if self.observed & self.proposed or not self.observed | self.proposed <= rule.inputs.keys():
            raise ValueError("Overlapping or unknown inputs")
        self.rule, self.port = rule, port
        self.state, self.epoch, self.pending = rule.states[0], 0, None
        self.busy = False

    def reconcile(self, world):
        if not self.pending or self.busy or self.port.reconcile(world,self.pending) is not True:
            raise BoundaryError("reconciliation_required",self.pending)
        self.pending = None

    def step(self, world, events, *, proposal=None, payload=None, threshold=0.88):
        if self.busy or self.pending:
            raise BoundaryError("reconciliation_required",self.pending)
        self.busy = True
        try:
            return self._step(world,events,proposal,payload,threshold)
        finally:
            self.busy = False

    def _step(self, world, events, proposal, payload, threshold):
        p, rule = self.port, self.rule
        facts = dict(p.observe(world))
        if set(facts) != self.observed or not isinstance(events,dict) or set(events) & self.observed:
            raise BoundaryError("reject_raw")
        if set(events) & self.proposed:
            raise BoundaryError("reject_raw")
        if proposal is not None:
            if not self.proposed:
                raise BoundaryError("reject_raw")
            choices, _ = projection(rule,proposal,self.proposed,threshold)
            facts.update(choices)
        facts.update(events)
        if set(facts) != rule.inputs.keys():
            raise BoundaryError("reject_raw")
        intent, successor = rule.step(self.state, *(facts[k] for k in rule.inputs))
        before = p.digest(world)
        if not isinstance(before,str) or not before:
            raise BoundaryError("receiver_unreadable")
        if p.authorize(world,intent,payload) is not True:
            raise BoundaryError("deny_no_grant",Receipt(False,intent,before,before,None,
                                self.epoch,None,(),"deny_no_grant"))
        self.epoch += 1
        epoch = self.epoch
        effects, expected, actual, received = (), None, None, None
        try:
            new, expected, effects = p.apply_tx(world,intent,payload,epoch)
            effects = tuple(effects)
            actual, received = p.readback(new)
            if not isinstance(expected,str) or not expected or not isinstance(actual,str) or not actual or type(received) is not int:
                raise BoundaryError("receiver_unreadable")
            if received != epoch:
                raise BoundaryError("stale_receipt")
            check_boundary(matched=expected == actual)
        except Exception as exc:
            reason = exc.reason if isinstance(exc,BoundaryError) else "port_failure"
            if isinstance(exc,PortError):
                effects, reason = exc.effects, str(exc)
            self.pending = Receipt(False,intent,before,actual,expected,epoch,received,
                                   tuple(effects),reason,True)
            raise BoundaryError(reason,self.pending) from exc
        self.state = successor
        return new, Receipt(True,intent,before,actual,expected,epoch,received,effects,"commit")

    @staticmethod
    def execute_plan(plan, values, operations, grants, result_types):
        """Preflight all references, arities and grants; never resolve code from data.

        Capabilities are trusted; grants constrain declared calls, not arbitrary
        Python behavior. No concurrency, rollback or proof of external effects.
        """
        names, used, steps = set(values), set(), []
        if type(plan) is not dict or set(plan) != {'steps', 'return'} or type(plan['steps']) is not list:
            raise PlanRejected('invalid plan')
        for row in plan['steps']:
            if (type(row) is not list or len(row) < 2 or any(type(v) is not str for v in row)):
                raise PlanRejected('invalid plan step')
            target, op, *args = row
            if not target.isidentifier() or target in names or op not in operations or not set(args) <= names:
                raise PlanRejected('invalid plan reference')
            capability = operations[op]
            try:
                callable_signature(capability.call).bind(*([None] * len(args)))
            except (TypeError, ValueError) as exc:
                raise PlanRejected('invalid plan arity') from exc
            required = set(capability.grants)
            if not required <= grants or required & used:
                raise PlanRejected('plan exceeds or repeats grant')
            used.update(required)
            names.add(target)
            if capability.verify is not None:
                if not required or not capability.receipt or not callable(capability.verify):
                    raise PlanRejected("invalid receiver")
                try:
                    callable_signature(capability.verify).bind(None)
                except (TypeError, ValueError) as exc:
                    raise PlanRejected("invalid receiver arity") from exc
            steps.append((target, capability, tuple(args)))
        result = plan['return']
        if type(result) is not str or result not in names or used != grants:
            raise PlanRejected('invalid plan result or incomplete grants')
        if grants:
            check_boundary(granted=used == grants)
        state, observed = dict(values), []
        for target, capability, args in steps:
            try:
                state[target] = capability.call(*(state[a] for a in args))
            except (TypeError, ValueError) as exc:
                raise PlanRejected(str(exc), (*observed, *getattr(exc, 'observed_effects', ()))) from exc
            if capability.receipt:
                observed.append(capability.receipt)
            if capability.verify is not None:
                try:
                    check_boundary(matched=capability.verify(state[target]) is True)
                except Exception as exc:
                    raise PlanRejected("receiver verification failed",observed) from exc
        if type(state[result]) not in result_types:
            raise PlanRejected("plan result disagrees with declaration", observed)
        return state[result]
