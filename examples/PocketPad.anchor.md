# Bake Target · app_only · PocketPad
SPEC = r'''

Run reviewed app with python3 -I PocketPad.anchor.md | --verify | --jsonl

authority=NONE · stateful joint dispatch · S1 DORMANT → S2 · projection ≥0.88

Port observe → authorize → apply_tx → digest + epoch readback → commit. Uncertain effects freeze retries. Session memory only.

Grid column 0 · row 0 expanding cream editor · row 1 teal actions or inline modal.

```json
{
 "dispatch": [
  [
   "change",
   "apply",
   "CopyText",
   [
    "draft"
   ],
   [
    "text"
   ]
  ],
  [
   "store",
   "skip",
   "CopyText",
   [
    "text"
   ],
   [
    "saved"
   ]
  ],
  [
   "recall",
   "skip",
   "CopyText",
   [
    "saved"
   ],
   [
    "text"
   ]
  ]
 ],
 "initial": {
  "saved": "",
  "text": ""
 },
 "name": "PocketPad",
 "observed": [],
 "oracles": [
  [
   {
    "draft": "first"
   },
   {
    "saved": "",
    "text": "first"
   }
  ],
  [
   {},
   {
    "saved": "",
    "text": "first"
   }
  ],
  [
   {},
   {
    "saved": "",
    "text": "first"
   }
  ],
  [
   {},
   {
    "saved": "first",
    "text": "first"
   }
  ],
  [
   {
    "draft": "second"
   },
   {
    "saved": "first",
    "text": "second"
   }
  ],
  [
   {},
   {
    "saved": "first",
    "text": "second"
   }
  ],
  [
   {},
   {
    "saved": "first",
    "text": "second"
   }
  ],
  [
   {},
   {
    "saved": "first",
    "text": "first"
   }
  ]
 ],
 "proposed": [
  "Command.key"
 ],
 "surface": {
  "actions": {
   "Restore": "restore",
   "Save snapshot": "save"
  },
  "draft": "draft",
  "edit": "edit",
  "editor": "text",
  "field": "Command.key",
  "modal": [
   "Command",
   "asking",
   "Replace session snapshot?",
   {
    "Cancel": "no",
    "Save": "yes"
   }
  ],
  "title": "PocketPad · session only"
 },
 "traces": {
  "Command": [
   [
    "edit",
    "change",
    "ready"
   ],
   [
    "save",
    "ask",
    "asking"
   ],
   [
    "edit",
    "hold",
    "asking"
   ],
   [
    "yes",
    "store",
    "ready"
   ],
   [
    "edit",
    "change",
    "ready"
   ],
   [
    "save",
    "ask",
    "asking"
   ],
   [
    "no",
    "cancel",
    "ready"
   ],
   [
    "restore",
    "recall",
    "ready"
   ]
  ],
  "EditGate": [
   [
    "edit",
    "apply",
    "idle"
   ],
   [
    "block",
    "skip",
    "idle"
   ],
   [
    "block",
    "skip",
    "idle"
   ],
   [
    "block",
    "skip",
    "idle"
   ],
   [
    "edit",
    "apply",
    "idle"
   ],
   [
    "block",
    "skip",
    "idle"
   ],
   [
    "block",
    "skip",
    "idle"
   ],
   [
    "block",
    "skip",
    "idle"
   ]
  ]
 },
 "wire": [
  [
   "Command",
   "change",
   "EditGate.tick",
   "edit"
  ],
  [
   "Command",
   "ask",
   "EditGate.tick",
   "block"
  ],
  [
   "Command",
   "store",
   "EditGate.tick",
   "block"
  ],
  [
   "Command",
   "cancel",
   "EditGate.tick",
   "block"
  ],
  [
   "Command",
   "recall",
   "EditGate.tick",
   "block"
  ],
  [
   "Command",
   "hold",
   "EditGate.tick",
   "block"
  ]
 ],
 "profile": "mantle.app/1",
 "finite_count": 2
}
```

```anchor
anchor Command
input key in {edit, save, yes, no, restore}
states in {ready, asking}
outputs in {change, ask, store, cancel, recall, hold}
on ready edit -> change ready
on ready save -> ask asking
on ready yes -> hold ready
on ready no -> hold ready
on ready restore -> recall ready
on asking edit -> hold asking
on asking save -> hold asking
on asking yes -> store ready
on asking no -> cancel ready
on asking restore -> hold asking
assert ready edit -> change ready
assert ready save -> ask asking
assert ready restore -> recall ready
assert ready yes -> hold ready
assert ready no -> hold ready
assert asking yes -> store ready
assert asking no -> cancel ready
assert asking edit -> hold asking
assert asking save -> hold asking
assert asking restore -> hold asking
```

```anchor
anchor EditGate
input tick in {edit, block}
states in {idle}
outputs in {apply, skip}
on idle edit -> apply idle
on idle block -> skip idle
assert idle edit -> apply idle
assert idle block -> skip idle
```

```anchor
anchor CopyText 2.1
input source Text
output source
```

'''

# Organs and offline host
if __name__:

    import json, sys
    from dataclasses import dataclass
    from hashlib import sha256
    from math import isfinite
    def decide(law,*values):
        return Organ_BoundaryLaw.step("idle",*values)
    class Organ_Command:
        TABLE = {('asking', 'edit'): ('hold', 'asking'), ('asking', 'no'): ('cancel', 'ready'), ('asking', 'restore'): ('hold', 'asking'), ('asking', 'save'): ('hold', 'asking'), ('asking', 'yes'): ('store', 'ready'), ('ready', 'edit'): ('change', 'ready'), ('ready', 'no'): ('hold', 'ready'), ('ready', 'restore'): ('recall', 'ready'), ('ready', 'save'): ('ask', 'asking'), ('ready', 'yes'): ('hold', 'ready')}
        def step(state, *values):
            return Organ_Command.TABLE[state, *values]
    class Organ_EditGate:
        TABLE = {('idle', 'block'): ('skip', 'idle'), ('idle', 'edit'): ('apply', 'idle')}
        def step(state, *values):
            return Organ_EditGate.TABLE[state, *values]
    class Organ_BoundaryLaw:
        TABLE = {('idle', 'projected', 'missing', 'matched'): ('deny_no_grant', 'idle'), ('idle', 'projected', 'missing', 'mismatch'): ('deny_no_grant', 'idle'), ('idle', 'projected', 'valid', 'matched'): ('commit', 'idle'), ('idle', 'projected', 'valid', 'mismatch'): ('rollback_mismatch', 'idle'), ('idle', 'raw', 'missing', 'matched'): ('reject_raw', 'idle'), ('idle', 'raw', 'missing', 'mismatch'): ('reject_raw', 'idle'), ('idle', 'raw', 'valid', 'matched'): ('reject_raw', 'idle'), ('idle', 'raw', 'valid', 'mismatch'): ('reject_raw', 'idle'), ('idle', 's1_dormant', 'missing', 'matched'): ('escalate_s2', 'idle'), ('idle', 's1_dormant', 'missing', 'mismatch'): ('escalate_s2', 'idle'), ('idle', 's1_dormant', 'valid', 'matched'): ('escalate_s2', 'idle'), ('idle', 's1_dormant', 'valid', 'mismatch'): ('escalate_s2', 'idle'), ('idle', 's1_low_conf', 'missing', 'matched'): ('escalate_s2', 'idle'), ('idle', 's1_low_conf', 'missing', 'mismatch'): ('escalate_s2', 'idle'), ('idle', 's1_low_conf', 'valid', 'matched'): ('escalate_s2', 'idle'), ('idle', 's1_low_conf', 'valid', 'mismatch'): ('escalate_s2', 'idle')}
        def step(state, *values):
            return Organ_BoundaryLaw.TABLE[state, *values]
    # Anchor CopyText SHA-256: 988c62dea5dccf406b2f5ea40bbcb74d344049f7bfe07d02b9f9263baeda38ad
    # Element SHA-256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855


    def apply_CopyText(v0):
        if type(v0) is not str:
            raise TypeError("binding port type mismatch")
        return v0

    STEPS = {'Command':Organ_Command.step,'EditGate':Organ_EditGate.step}
    TYPED = {'CopyText':apply_CopyText}
    ROUTES = {('change', 'apply'): ('CopyText', ['draft'], ['text']), ('store', 'skip'): ('CopyText', ['text'], ['saved']), ('recall', 'skip'): ('CopyText', ['saved'], ['text'])}
    PAYLOAD = set(['draft'])
    CONFIG = {'inputs': {'Command.key': ['edit', 'save', 'yes', 'no', 'restore']}, 'order': ['Command', 'EditGate'], 'cases': 12, 'links': {'Command': [['EditGate.tick', {'change': 'edit', 'ask': 'block', 'store': 'block', 'cancel': 'block', 'recall': 'block', 'hold': 'block'}]]}, 'reset': {'Command': 'ready', 'EditGate': 'idle'}, 'ports': {'Command': ['key'], 'EditGate': ['tick']}, 'observed': [], 'proposed': ['Command.key'], 'initial': {'saved': '', 'text': ''}, 'oracles': [[{'draft': 'first'}, {'saved': '', 'text': 'first'}], [{}, {'saved': '', 'text': 'first'}], [{}, {'saved': '', 'text': 'first'}], [{}, {'saved': 'first', 'text': 'first'}], [{'draft': 'second'}, {'saved': 'first', 'text': 'second'}], [{}, {'saved': 'first', 'text': 'second'}], [{}, {'saved': 'first', 'text': 'second'}], [{}, {'saved': 'first', 'text': 'first'}]], 'traces': {'Command': [['edit', 'change', 'ready'], ['save', 'ask', 'asking'], ['edit', 'hold', 'asking'], ['yes', 'store', 'ready'], ['edit', 'change', 'ready'], ['save', 'ask', 'asking'], ['no', 'cancel', 'ready'], ['restore', 'recall', 'ready']], 'EditGate': [['edit', 'apply', 'idle'], ['block', 'skip', 'idle'], ['block', 'skip', 'idle'], ['block', 'skip', 'idle'], ['edit', 'apply', 'idle'], ['block', 'skip', 'idle'], ['block', 'skip', 'idle'], ['block', 'skip', 'idle']]}, 'surface': {'actions': {'Restore': 'restore', 'Save snapshot': 'save'}, 'draft': 'draft', 'edit': 'edit', 'editor': 'text', 'field': 'Command.key', 'modal': ['Command', 'asking', 'Replace session snapshot?', {'Cancel': 'no', 'Save': 'yes'}], 'title': 'PocketPad · session only'}, 'mutation_kill_rate': {'Command': 1.0, 'EditGate': 1.0}, 'form': 'surface_ready'}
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

    """Functions copied from trusted source into offline applications."""
    def unique(items):
        result = dict(items)
        if len(items) != len(result):
            raise ValueError("duplicate key")
        return result


    def normalized(value):
        if isinstance(value, list):
            return tuple(normalized(x) for x in value)
        if type(value) in (str, int):
            return value
        raise ValueError("invalid typed value")


    def fingerprint(world):
        return sha256(json.dumps(world, ensure_ascii=True, sort_keys=True).encode()).hexdigest()


    def s1_schema():
        return {key:list(Graph.inputs[key]) for key in CONFIG['proposed']}


    def s1_call(provider=None, *, enabled=False):
        if not enabled or provider is None:
            return {'status':'DORMANT','authority':'NONE'}
        return provider(s1_schema())


    class Graph:
        inputs = CONFIG['inputs']
        states = (CONFIG['reset'],)

        @staticmethod
        def step(state, *args):
            values = dict(zip(Graph.inputs, args, strict=True))
            outputs, after = {}, {}
            for name in CONFIG['order']:
                ports = CONFIG['ports'][name]
                args = [values[name+'.'+k] for k in ports]
                outputs[name], after[name] = STEPS[name](state[name], *args)
                for dest, mapping in CONFIG['links'].get(name, []):
                    values[dest] = mapping[outputs[name]]
            return tuple(outputs.items()), after


    class SessionPort:
        """The local receiver owns session data only. Replace explicitly for host effects."""
        def observe(self, world):
            return {key:world[key] for key in CONFIG['observed']}

        digest = staticmethod(fingerprint)

        def authorize(self, world, intent, payload):
            route = ROUTES.get(tuple(v for _,v in intent))
            if set(payload) != (set(route[1])-world.keys() if route else set()):
                raise ValueError('payload does not match dispatch')
            self.prepared = dict(world)
            if route:
                op, args, targets = route
                values = {**world, **payload}
                answer = TYPED[op](*(values[k] for k in args))
                self.prepared.update(zip(targets, (answer,) if len(targets)==1 else answer, strict=True))
            return all(key in STEPS for key, _ in intent)

        def apply_tx(self, world, intent, payload, epoch):
            result = self.prepared
            route = ROUTES.get(tuple(v for _,v in intent))
            return (result, epoch), fingerprint(result), ('session',) if route else ()

        def readback(self, received):
            world, epoch = received
            return self.digest(world), epoch

        def reconcile(self, world, receipt):
            return False


    class Application:
        def __init__(self, port=None):
            self.world = {k:normalized(v) for k,v in CONFIG['initial'].items()}
            self.mem = Membrane(Graph, port if port is not None else SessionPort(),
                                observed=CONFIG['observed'])

        def tick(self, events, payload=None, *, provider=None, enabled=False):
            if type(events) is not dict or set(events) != set(Graph.inputs)-self.mem.observed:
                raise ValueError("expected all S2 inputs")
            if payload is None:
                payload = {}
            if type(payload) is not dict or payload.keys() & self.world.keys() or payload.keys()-PAYLOAD:
                raise ValueError("invalid payload")
            payload = {k:normalized(v) for k,v in payload.items()}
            values = dict(events)
            mode = 's2_only'
            if enabled and CONFIG['proposed']:
                response = s1_call(provider, enabled=True)
                try:
                    choices, _ = projection(Graph, response, CONFIG['proposed'])
                except BoundaryError as error:
                    if error.reason != 'escalate_s2':
                        raise
                else:
                    values.update(choices)
                    mode = 'projected'
            if any(type(x) is not str for x in values.values()):
                raise ValueError("invalid event")
            received, receipt = self.mem.step(self.world, values, payload=payload)
            self.world, _ = received
            return dict(outputs=dict(receipt.intent), states=dict(self.mem.state), world=dict(self.world),
                        epoch=receipt.epoch, mode=mode, authority='NONE')


    def self_test():
        app = Application()
        for i, (payload, expected) in enumerate(CONFIG['oracles']):
            rows = {name:trace[i] for name,trace in CONFIG['traces'].items()}
            events = {name+'.'+k:v for name,row in rows.items()
                      for k,v in zip(CONFIG['ports'][name], row[:-2], strict=True)
                      if name+'.'+k in Graph.inputs and name+'.'+k not in CONFIG['observed']}
            if any(app.world[k] != rows[k.split('.')[0]][CONFIG['ports'][k.split('.')[0]].index(k.split('.')[1])]
                   for k in CONFIG['observed']):
                raise ValueError('observation mismatch')
            result = app.tick(events,payload)
            if (result['outputs'] != {k:r[-2] for k,r in rows.items()}
                    or result['states'] != {k:r[-1] for k,r in rows.items()}
                    or result['world'] != {k:normalized(v) for k,v in expected.items()}):
                raise ValueError(f'oracle mismatch at tick {i}')
        return dict(ok=True, ticks=len(CONFIG['oracles']), cases=CONFIG['cases'],
                    s1=s1_call()['status'], authority='NONE')


    def window():
        import tkinter as tk
        cfg = CONFIG['surface']
        app = Application()
        root = tk.Tk()
        root.title(cfg['title'])
        root.geometry('620x430')
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        editor = tk.Text(root, wrap='word', undo=True, padx=14, pady=14, font='TkFixedFont',
                         bg='#fcfaf4', fg='#172f36', insertbackground='#172f36')
        editor.grid(row=0,column=0,sticky='nsew')
        bar = tk.Frame(root, bg='#173f45', padx=8, pady=6)
        bar.grid(row=1,column=0,sticky='ew')
        name, state, question, modal = cfg['modal']

        def refresh():
            locked = app.mem.state[name] == state
            editor.config(state='normal')
            text = app.world[cfg['editor']]
            if editor.get('1.0','end-1c') != text:
                editor.delete('1.0','end')
                editor.insert('1.0',text)
                editor.edit_reset()
            editor.edit_modified(False)
            if locked:
                editor.config(state='disabled')
            for child in bar.winfo_children():
                child.destroy()
            label = question if locked else f"{len(text)} characters"
            tk.Label(bar,text=label,fg='white',bg='#173f45').pack(side='left')
            for title,key in (modal if locked else cfg['actions']).items():
                tk.Button(bar,text=title,command=lambda k=key: send(k)).pack(side='right',padx=4)

        def send(key):
            app.tick({cfg['field']:key})
            refresh()

        def change(event=None):
            if editor.edit_modified():
                app.tick({cfg['field']:cfg['edit']},{cfg['draft']:editor.get('1.0','end-1c')})
                refresh()

        refresh()
        editor.bind('<<Modified>>', change)
        editor.focus_set()
        return root


    def start():
        if sys.argv[1:]==['--verify']:
            from pathlib import Path
            source, seal = Path(__file__).read_text('utf8').rsplit('# sha256 ',1)
            if sha256(source.encode()).hexdigest()+'\n' != seal:
                raise ValueError('changed application')
            print(json.dumps(self_test()))
        elif sys.argv[1:]==['--jsonl'] or not sys.argv[1:] and not CONFIG['surface']:
            app = Application()
            for line in sys.stdin:
                try:
                    item = json.loads(line,object_pairs_hook=unique)
                    if type(item) is not dict or set(item)-{'events','payload'}:
                        raise ValueError("expected events and optional payload")
                    result = app.tick(item['events'], item.get('payload'))
                except (KeyError, ValueError, TypeError) as error:
                    result = dict(error=str(error),authority='NONE')
                print(json.dumps(result),flush=True)
        elif not sys.argv[1:]:
            window().mainloop()
        else:
            raise SystemExit('expected --verify or --jsonl')

    if __name__ == "__main__":
        start()
# sha256 ba5c4c4562c3053f6c7d50cee53a6e0ef53e4d60d58ac4d8a63e7ed1fb4a9c3f
