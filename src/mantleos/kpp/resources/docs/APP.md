# MantleOS 4.0 | mantle.app/1 | authority=NONE

Default finite app delivery is one UTF-8 Name.anchor.md. Bake Target app_only.
A complete file runs offline under Python 3.11–3.14. GUI uses Tk. JSONL and
verification need only the standard library. No compiler install on the receiver.
A file is Python code. Verify with an independent trusted compiler before running.
Isolation mode suppresses environment imports. It provides no sandbox or consent.

From an installed KPP, use the commands below in a new directory.
MantleOS uses the same commands with mantleos in place of kpp.
A checkout supports python -m kpp or python -m mantleos with PYTHONPATH=src.
The portable FULL.py compiler accepts the same app commands.

    kpp app example > recipe.json
    kpp app bake recipe.json
    kpp app verify PocketPad.anchor.md
    kpp app extract PocketPad.anchor.md > next.json
    python3 -I PocketPad.anchor.md --verify
    python3 -I PocketPad.anchor.md --jsonl
    python3 -I PocketPad.anchor.md

Use kpp app demo for the built-in recipe. Existing output paths are refused.
PocketPad edits text, asks before replacing its session snapshot and restores
the last snapshot. Closing discards both buffers. No file or clipboard port.
One JSON object per line drives the same arbiter.

    {"events":{"Command.key":"edit"},"payload":{"draft":"one"}}
    {"events":{"Command.key":"save"}}
    {"events":{"Command.key":"yes"}}
    {"events":{"Command.key":"edit"},"payload":{"draft":"two"}}
    {"events":{"Command.key":"restore"}}

## Recipe

Use app example as the exact editable schema. This compiler input is distinct
from a KPP acceptance recipe, a blueprint, or a Canvas bridge.

* name is an ASCII identifier starting with a letter. Supply 1–64 finite sources
  and 0–64 typed sources as strings. The host reserves BoundaryLaw. Fences and
  triple single quotes are reserved. Use LF. Application limit 64 MiB.
* finite uses the shipped Nucleus grammar. Count boundaries in the 65536 bound.
  Check every tuple, audit reachability, dead symbols and vacuous assertions.
  Mutation coverage describes assertions. Preserve observable successor states
  even when output-only minimization could merge them.
* wire rows are [source,output,destination.input,value]. Bare destination works
  with a sole input. Map every source output once per link. No multiple drivers,
  islands or cycles. State loops are local. Sort each ready layer by Anchor name.
* traces maps every finite name to equal-length rows [inputs...,output,next].
  Start at reset. Enforce upstream mappings on every tick. Route edit, file and
  modal ticks through the arbiter. In PocketPad every non-edit maps to block.
  The full upstream output distinguishes store, cancel and recall despite skip.
* initial holds session fields. dispatch rows are [outputs in graph order...,
  typedName,[argumentKeys],[targetKeys]]. Each route needs a trace. Missing
  routes leave session fields unchanged. Arguments come from session fields or
  exact payload keys. Targets are existing mutable fields. Typed Anchor 2.1
  supports Text, Index, Tokens, Pairs. Encode tuples as arrays. The compiler
  embeds only used Elements. No recipe-supplied Python.
* oracles supplies [payload,expectedSession] per tick. Test full states and
  outputs plus typed session data. External inputs are Anchor.field. observed
  fields read from initial state and cannot be written by dispatch. proposed
  names may receive projected choices. The two sets are disjoint. All remaining
  fields and S2 fallback values must arrive via events.
* surface null selects a JSONL app. The optional text editor binds one input,
  edit and draft, editor field, action buttons, modal state and modal actions.
  The session host accepts no arbitrary native widgets or disk actions.
* s1_schema exposes only proposed domains. The trusted Python caller can pass
  provider=supplier, enabled=True to Application.tick. Use status OK and answers
  keyed by Anchor.field with choice and confidence. Dormant or confidence below
  0.88 falls back to S2. No network or model keys in the app.
* Application(port=...) accepts an explicitly trusted session receiver. Its
  observe, digest, authorize, apply_tx, readback and reconcile methods own world
  facts and effects. Serialize calls. Require a matching digest and epoch before
  commit. Preserve observed effects and halt on uncertain receipts. External
  adapters require separate testing and authorization. Never assume rollback.

The document contains one fenced JSON manifest and one fenced anchor block per
source, finite first. The executable section embeds AST-checked table lookups,
typed functions, the port and the trace harness. app verify rebuilds from data
and compares the whole document without executing the imported body. --verify
runs the reviewed file, checks its integrity seal and replays the supplied oracles.
A digest cannot establish authorship. Neither command records Baker acceptance.

A Baker and Taster may be the same person, group, AI or SELF. The AIOven is
the coding process. Taste the Cake against the Recipe, refine the Recipe and
rebake. Declare missing capabilities and select a suitable AI. RoleLaw is advice.
