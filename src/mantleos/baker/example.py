"""Local scratchpad. Save means a session snapshot, never disk access."""
def example_recipe():
    command = """anchor Command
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
assert asking restore -> hold asking"""
    gate = """anchor EditGate
input tick in {edit, block}
states in {idle}
outputs in {apply, skip}
on idle edit -> apply idle
on idle block -> skip idle
assert idle edit -> apply idle
assert idle block -> skip idle"""
    copy = """anchor CopyText 2.1
input source Text
output source"""
    cmd = [['edit','change','ready'],['save','ask','asking'],['edit','hold','asking'],
           ['yes','store','ready'],['edit','change','ready'],['save','ask','asking'],
           ['no','cancel','ready'],['restore','recall','ready']]
    outputs = ['change','ask','store','cancel','recall','hold']
    return dict(name='PocketPad', finite=[command,gate], typed=[copy],
        wire=[['Command',o,'EditGate.tick','edit' if o=='change' else 'block'] for o in outputs],
        traces={'Command':cmd,'EditGate':[['edit','apply','idle'] if o=='change' else
                                          ['block','skip','idle'] for _,o,_ in cmd]},
        initial={'text':'','saved':''}, proposed=['Command.key'], observed=[],
        dispatch=[['change','apply','CopyText',['draft'],['text']],['store','skip','CopyText',['text'],['saved']],
                  ['recall','skip','CopyText',['saved'],['text']]],
        oracles=[[payload,dict(text=t,saved=s)] for payload,t,s in [[{'draft':'first'},'first',''],[{},'first',''],[{},'first',''],
                 [{},'first','first'],[{'draft':'second'},'second','first'],
                 [{},'second','first'],[{},'second','first'],[{},'first','first']]],
        surface=dict(title='PocketPad · session only', field='Command.key', editor='text',
                     draft='draft', edit='edit', actions={'Save snapshot':'save','Restore':'restore'},
                     modal=['Command','asking','Replace session snapshot?',{'Save':'yes','Cancel':'no'}]))
