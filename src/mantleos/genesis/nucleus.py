"""Finite policy interface shared by KPP, MantleOS and the two standalone runtimes."""
from pathlib import Path
from hashlib import sha256
import json
from .anchor import parse, audit_anchor_semantics, minimize_anchor, compare_anchors, verify_inductive_invariant
from .laws import policies, decide, assign_scope
from .supply import compile_anchor
from .continuity import recover


def finite_ir(rule):
    return dict(profile="anchor.finite/1", name=rule.name, initial=rule.states[0],
                inputs=list(rule.inputs.items()), states=rule.states, outputs=rule.outputs,
                boundaries=dict(rule.boundaries), assertions=rule.assertions,
                budget=[rule.bits,rule.gates], supply="high" if rule.heart else "none",
                source_sha256=sha256(rule.source.encode()).hexdigest(),
                table=[[*k,*v] for k,v in sorted(rule.table.items())])


def trace_policy(rule, steps):
    state = rule.states[0]
    if type(steps) is not list or not steps or len(steps)>65536:
        raise ValueError("Expected 1..65536 steps")
    for i,row in enumerate(steps):
        if type(row) is not list or len(row) != len(rule.inputs)+2:
            raise ValueError(f"Invalid trace row {i}")
        output,state = rule.step(state,*row[:-2])
        if [output,state] != row[-2:]:
            return {"ok":False, "at":i, "got":[output,state], "expected":row[-2:]}
    return {"ok":True,"steps":len(steps),"end":state}


def wire_policies(rules, edges):
    """One driver per named input, all source symbols mapped, no implicit feedback."""
    by_name = {r.name:r for r in rules}
    if not rules or len(by_name)!=len(rules) or len(rules)>64:
        raise ValueError("Need 1..64 distinct rules")
    incoming = {name:set() for name in by_name}
    used, drivers = set(), {}
    for edge in edges:
        if not isinstance(edge,dict) or set(edge)!={"from","to","input","map"}:
            raise ValueError("Expected from, to, input and map")
        src,dst,port,mapping = (edge[k] for k in ("from","to","input","map"))
        if src not in by_name or dst not in by_name or port not in by_name[dst].inputs:
            raise ValueError("Unknown rule or port")
        if (dst,port) in drivers or type(mapping) is not dict:
            raise ValueError("Invalid or duplicate driver")
        if set(mapping)!=set(by_name[src].outputs) or any(v not in by_name[dst].inputs[port] for v in mapping.values()):
            raise ValueError("Incomplete or invalid output map")
        incoming[dst].add(src)
        drivers[dst,port] = src
        used.update([src,dst])
    if len(rules)>1 and used != set(by_name):
        raise ValueError("Isolated rule")
    order = []
    while incoming:
        ready = sorted(k for k,v in incoming.items() if not v)
        if not ready:
            raise ValueError("Combinational feedback")
        order.extend(ready)
        for name in ready:
            del incoming[name]
        for pending in incoming.values():
            pending.difference_update(ready)
    return dict(order=order, external=[[k,p] for k in order for p in by_name[k].inputs
                if (k,p) not in drivers], cases=sum(len(r.table) for r in rules))


def evaluate_bundle(rules, edges, external, states=None):
    ports = wire_policies(rules,edges)
    by_name = {r.name:r for r in rules}
    if set(external)!={tuple(p) for p in ports["external"]}:
        raise ValueError("Missing or conflicting input")
    if states is not None and set(states)!=set(by_name):
        raise ValueError("Incomplete previous state")
    values, outputs, after = dict(external), {}, {}
    for name in ports["order"]:
        r = by_name[name]
        outputs[name], after[name] = r.step(r.states[0] if states is None else states[name],
                                            *(values[name,p] for p in r.inputs))
        for edge in edges:
            if edge["from"]==name:
                values[edge["to"],edge["input"]] = edge["map"][outputs[name]]
    return {"outputs":outputs,"states":after,"authority":"NONE"}


def nucleus_command(op, sources, data=None, operator="0010"):
    rules = [parse(s) for s in sources]
    if op == "laws" and not rules:
        return {name:finite_ir(a) for name,a in policies().items()}
    if op in ("wire","bundle"):
        if not isinstance(data,dict) or not set(data)<= {"edges","traces"}:
            raise ValueError("Expected edges and optional traces")
        wiring = wire_policies(rules,data["edges"])
        if op=="wire":
            return wiring
        traces = data.get("traces",{})
        if not isinstance(traces,dict) or set(traces)!={r.name for r in rules}:
            raise ValueError("Each rule needs a trace")
        results = {a.name:trace_policy(a,traces[a.name]) for a in rules}
        if any(not t["ok"] for t in results.values()):
            raise ValueError("Trace disagreement")
        if len({len(t) for t in traces.values()}) != 1:
            raise ValueError("Trace lengths differ")
        # Even valid local traces can disagree on the value carried by an edge.
        by_name = {r.name:r for r in rules}
        for edge in data["edges"]:
            src,dst = edge["from"],edge["to"]
            index = list(by_name[dst].inputs).index(edge["input"])
            for a,b in zip(traces[src],traces[dst]):
                if edge["map"][a[-2]] != b[index]:
                    raise ValueError("Trace disagrees with wiring")
        return dict(rules=list(map(finite_ir,rules)),wire=wiring,edges=data["edges"],traces=traces)
    if op=="compare" and len(rules)==2:
        return compare_anchors(*rules)
    if len(rules)!=1:
        raise ValueError("Expected one finite source")
    rule = rules[0]
    if op=="induct":
        if not isinstance(data,dict) or set(data)!={"safe","unsafe_outputs"} or any(
                type(v) is not list or any(type(item) is not str for item in v) for v in data.values()):
            raise ValueError("Expected safe states and unsafe_outputs arrays")
        if not set(data["unsafe_outputs"]) <= set(rule.outputs):
            raise ValueError("Unknown unsafe output")
        proof=verify_inductive_invariant(rule,data["safe"],data["unsafe_outputs"])
        return dict(proof,ok=proof["verdict"]=="verified")
    if op=="ir":
        return finite_ir(rule)
    if op=="trace":
        return trace_policy(rule,data)
    if op=="audit":
        return audit_anchor_semantics(rule)
    if op=="check":
        return dict(name=rule.name,cases=len(rule.table),scope=assign_scope(len(rule.table)),
                    audit=audit_anchor_semantics(rule))
    if op=="minimize":
        report=minimize_anchor(rule)
        report.pop("minimized_anchor")
        return report
    if op in ("recover","compile"):
        if operator not in ("0010","0110"):
            raise ValueError("Unsupported operator")
        result=compile_anchor(rule,operator)
        circuit=result.pop("circuit",None)
        if circuit is None or result["status"]!="verified":
            raise ValueError("No verified circuit within budget")
        if op=="compile":
            return result
        if not isinstance(data,dict) or not set(data)<={"word","signal","fault","shield"}:
            raise ValueError("Expected word, signal, optional fault and shield")
        return recover(rule.binary(),circuit,data["word"],data["signal"],
                       data.get("fault","none"),data.get("shield","repair3"))
    raise ValueError("Unknown operation")


def nucleus_main(argv):
    import argparse
    cli=argparse.ArgumentParser(prog="nucleus")
    cli.add_argument("operation", choices="check induct audit minimize compare wire trace bundle compile recover laws ir".split())
    cli.add_argument("sources",nargs="*")
    cli.add_argument("--data",type=Path)
    cli.add_argument("--operator",default="0010")
    args=cli.parse_args(argv)
    try:
        paths=list(map(Path,args.sources))
        if len(paths)>64 or any(p.stat().st_size>8388608 for p in paths+([args.data] if args.data else [])):
            raise ValueError("Oversized input")
        data=json.loads(args.data.read_bytes()) if args.data else None
        result=nucleus_command(args.operation,[p.read_text(encoding="utf-8-sig") for p in paths],
                               data,args.operator)
        print(json.dumps(dict(result=result,authority="NONE"),ensure_ascii=False,allow_nan=False))
        return int(result.get("ok") is False or result.get("equivalent") is False
                   or (args.operation=="recover" and bool(result["incorrect"] or result["held"])))
    except (KeyError,TypeError,ValueError,OSError,RuntimeError) as exc:
        print(json.dumps(dict(error=str(exc),authority="NONE")))
        return 2


from .geometry import anchor_tensor
from .immunity import protection
from .continuity import codebook, paths_from_reset


def binary_policy(rule):
    return list(rule.inputs.values()) == [('0','1')] and all(
        rule.table[s,x][0] in ('0','1') for s in rule.states for x in ('0','1'))


def emit_organ(rule, capability, *, circuit=None, signature=None, shield=None,
               provenance=None, helpers='', tests=''):
    """One executable table. Only a matching binary proof can carry hardware."""
    hardware = ''
    probe = ''
    if circuit is not None:
        rows = rule.binary()
        book, radius = ((codebook(len(rows)),1) if shield in ('observe','legacy')
                        else protection(len(rows), shield))
        wiring = dict(gates=circuit.gates, wires=circuit.wires, out=circuit.out,
                      heart=circuit.heart, m=len(circuit.wires), operator=circuit.op)
        hardware = f'''
ROWS = {rows!r}
GATE_SPEC = {wiring!r}
CODEBOOK = {tuple(book)!r}
RADIUS = {radius!r}
RESET_PATHS = {paths_from_reset(rows)!r}
class CompiledCircuit:
    def __init__(self) -> None:
        self.state = [0] * int(GATE_SPEC["m"])

    def step(self, bit: int, high: int = 1) -> int:
        y, next_state = self.step_with_state(tuple(self.state), bit, high)
        self.state = list(next_state)
        return y

    @staticmethod
    def step_with_state(state: tuple[int, ...], bit: int, high: int = 1) -> tuple[int, tuple[int, ...]]:
        if bit not in (0, 1) or high not in (0, 1):
            raise ValueError(f"Invalid circuit inputs: bit={{bit}}, high={{high}}")
        values = [bit, *state]
        if GATE_SPEC.get("heart"):
            values.append(high)
        for i, j in GATE_SPEC["gates"]:
            values.append(int(GATE_SPEC["operator"][2*values[i]+values[j]]))
        out_val = values[int(GATE_SPEC["out"])]
        return out_val, tuple(values[idx] for idx in GATE_SPEC["wires"])


def _decode_checkpoint(evidence: str | None) -> tuple[int | None, str]:
    if not CODEBOOK[0]:
        return 0, "stateless"
    if evidence is None:
        return None, "missing"
    for i, word in enumerate(CODEBOOK):
        dist = sum(a != b for a, b in zip(word, evidence))
        if dist <= RADIUS:
            return i, "corrected" if dist else "intact"
    return None, "damaged"


class ProtectedController:
    """Continuity Controller holding on H=0 and recovering via Hamming shield or observations."""

    def __init__(self) -> None:
        self.possible = {{0}}
        self.memory = self._rebuild(0)
        self.saved = None if SHIELD == "observe" else CODEBOOK[0]
        self.pending: list[tuple[int, int]] = []
        self.down = False
        self.settlements: dict[int, tuple[int, int]] = {{}}

    @staticmethod
    def _rebuild(logical: int) -> tuple[int, ...]:
        mem = (0,) * int(GATE_SPEC["m"])
        for tok in RESET_PATHS[logical]:
            _, mem = CompiledCircuit.step_with_state(mem, int(tok), 1)
        return mem

    def _advance(self, tick: int, x: int, now: int) -> None:
        cands = [ROWS[s][x] for s in sorted(self.possible)]
        after = {{t for _, t in cands}}
        vals = {{y for y, _ in cands}}
        if self.memory is not None:
            y, phys = CompiledCircuit.step_with_state(self.memory, x, 1)
            if vals != {{y}} or len(after) != 1:
                raise ValueError("Output disagreement before settlement")
            self.memory = phys
        elif len(after) == 1:
            for prior in self.possible:
                y, _ = CompiledCircuit.step_with_state(self._rebuild(prior), x, 1)
                if y != ROWS[prior][x][0]:
                    raise ValueError("Recovery output conflict")
            self.memory = self._rebuild(next(iter(after)))
        self.possible = after
        self.saved = CODEBOOK[next(iter(after))] if len(after) == 1 and SHIELD != "observe" else None
        if len(vals) == 1 and self.memory is not None:
            self.settlements[tick] = (next(iter(vals)), now)

    def accept(self, tick: int, x: int, high: int, flips: int = 0) -> None:
        if not high:
            if not self.down:
                if self.saved is not None and SHIELD != "observe":
                    self.saved = "".join(str(1 - int(c)) if i < flips else c for i, c in enumerate(self.saved))
                self.possible = set()
                self.memory = None
                self.down = True
            self.pending.append((tick, x))
            return
        if self.down:
            st, _ = _decode_checkpoint(self.saved)
            self.possible = set(range(len(ROWS))) if st is None else {{st}}
            if st is not None:
                self.memory = self._rebuild(st)
            self.down = False
            for earlier, bit in self.pending:
                self._advance(earlier, bit, tick)
            self.pending.clear()
        self._advance(tick, x, tick)


'''
        probe = '''
    # 2. Exhaustive BFS equivalence between ROWS and CompiledCircuit
    q = deque([(0, (0,) * int(GATE_SPEC["m"]))])
    seen = {(0, (0,) * int(GATE_SPEC["m"]))}
    while q:
        st, mem = q.popleft()
        for b in (0, 1):
            exp_y, next_st = ROWS[st][b]
            act_y, next_mem = CompiledCircuit.step_with_state(mem, b, 1)
            if act_y != exp_y: raise ValueError( f"Circuit mismatch at st={st}, b={b}: {act_y} != {exp_y}")
            if (next_st, next_mem) not in seen:
                seen.add((next_st, next_mem))
                q.append((next_st, next_mem))

    # 3. Continuity ProtectedController outage & Hamming recovery check
    ctrl = ProtectedController()
    word, signal = "1000001000", "1110111111"
    flips = RADIUS if SHIELD != "observe" else 0
    logical = 0
    expected_seq = []
    for tick, (ch, hh) in enumerate(zip(word, signal), 1):
        exp_y, logical = ROWS[logical][int(ch)]
        expected_seq.append(exp_y)
        ctrl.accept(tick, int(ch), int(hh), flips=flips)
    for tick, (val, _at) in ctrl.settlements.items():
        if val != expected_seq[tick - 1]: raise ValueError("Continuity mismatch")

'''
    return f'''from __future__ import annotations
import sys, json
from collections import deque
CAPABILITY = {capability!r}
PROVENANCE = {provenance or {}!r}
ANCHOR_SOURCE = {rule.source!r}
TRANSITION_TENSOR = {anchor_tensor(rule)!r}
INITIAL = {rule.states[0]!r}
ARITY = {len(rule.inputs)}
EXPECTED = {tuple(sorted(rule.table.items()))!r}
TABLE = dict(EXPECTED)
SHIELD = {shield!r}
EXPECTED_SIGNATURE = {signature!r}

def step(state,*values):
    try:
        return TABLE[(state,*values)]
    except (KeyError,TypeError) as exc:
        raise ValueError("Invalid state or inputs") from exc

def evaluate_anchor(*values, state=None):
    return step(INITIAL if state is None else state,*values)[0]
{hardware}
{helpers}
def self_test():
    if len(TABLE) != len(EXPECTED):
        raise ValueError("Duplicate transition")
    for key,expected in EXPECTED:
        if step(*key)!=expected:
            raise ValueError("Transition mismatch")
    try:
        step(INITIAL)
    except ValueError:
        pass
    else:
        raise ValueError("Invalid arity accepted")
    seen = ()
{probe}
{tests}
    return dict(verified=True,biosoftware=True,self_test=True,authority="NONE",
                transition_tensor=TRANSITION_TENSOR,organ=CAPABILITY,shield=SHIELD,
                cases=len(TABLE),anchor_points_checked=len(TABLE),bfs_pairs_checked=len(seen),
                circuit_signature=EXPECTED_SIGNATURE,primer_sha256=PROVENANCE.get("primer_sha256"))

if __name__=="__main__":
    if sys.argv[1:2] in (["--eval"],["--step"]):
        args=sys.argv[2:]
        state=args.pop(0) if sys.argv[1]=="--step" and args else INITIAL
        output,after=step(state,*args)
        report=dict(organ=CAPABILITY,args=args,output=output,state=after,route="LOCAL",tokens_used=0,authority="NONE")
    else:
        report=self_test()
    print(json.dumps(report,ensure_ascii=False))
'''
