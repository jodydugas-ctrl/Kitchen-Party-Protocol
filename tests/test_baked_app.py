import ast
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from mantleos.baker.build import bake, unpack, organ, typed_code
from mantleos.baker.example import example_recipe
from mantleos.genesis.anchor import parse


def load_app(recipe):
    namespace = {'__name__':'test'}
    exec(compile(bake(recipe),'<rebuilt>','exec',dont_inherit=True),namespace)
    return namespace


def heater():
    return dict(name='HeaterGuard',finite=['''anchor HeaterGuard
input cmd in {cool,heat}
states in {cold,hot}
outputs in {off,on,hold}
on * cool -> off cold
on * heat -> on hot
pause - hold
restart ? off
assert hot heat -> on hot'''],typed=[],wire=[],dispatch=[],observed=[],proposed=[],
        initial={},surface=None,traces={'HeaterGuard':[['heat','on','hot'],['-','hold','hot'],['?','off','cold']]},
        oracles=[[{},{}]]*3)


class BakedApp(unittest.TestCase):
    def test_isolated_execution_and_seal(self):
        for item in (example_recipe(),heater()):
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp)/(item['name']+'.anchor.md')
                doc = bake(item)
                self.assertEqual(unpack(doc),item)
                path.write_bytes(doc.encode())
                cmd = [sys.executable,'-I',str(path),'--verify']
                report = json.loads(subprocess.check_output(cmd,cwd=tmp))
                self.assertEqual(report['ticks'],len(item['oracles']))
                path.write_bytes(doc.replace('app_only','altered').encode())
                self.assertNotEqual(subprocess.run(cmd,cwd=tmp,capture_output=True).returncode,0)

    def test_oracles_graph_and_injection(self):
        for case in range(10):
            r = example_recipe()
            if case==0: r['traces']['EditGate'][1]=['edit','apply','idle']
            if case==1: r['oracles'][3][1]['saved']='wrong'
            if case==2: r['wire'].pop()
            if case==3: r['wire'].extend([['EditGate',o,'Command.key','yes'] for o in ('apply','skip')])
            if case==4: r['wire'].append(r['wire'][0])
            if case==5: r['finite'][0]+="\n# '''\n"
            if case==6: r['surface']['modal'][1]='bad'
            if case==7: r['observed']=['Command.key']
            if case==8: r['dispatch'].pop()
            if case==9: r['typed'][0]+='\nimport os'
            with self.subTest(case=case), self.assertRaises(ValueError):
                bake(r)
        with self.assertRaises(ValueError):
            unpack(bake(heater())+'\nraise SystemExit(1)')

    def test_preserve_boundary_state_and_purity(self):
        rule = parse(heater()['finite'][0])
        code = organ(rule)
        self.assertFalse(any(isinstance(n,(ast.Call,ast.Import,ast.ImportFrom))
                             for n in ast.walk(ast.parse(code))))
        ns = load_app(heater())
        for args,expected in rule.table.items():
            self.assertEqual(ns['STEPS'][rule.name](*args),expected)
        self.assertEqual(ns['self_test']()['cases'],8)

    def test_typed_elements_and_bad_payload(self):
        r = example_recipe()
        app = load_app(r)['Application']()
        with self.assertRaises(ValueError):
            app.tick({'Command.key':'edit'})
        self.assertEqual(app.mem.epoch,0)
        result = app.tick({'Command.key':'edit'},{'draft':'📝'})
        self.assertEqual(result['world']['text'],'📝')
        code,_ = typed_code(['anchor Size 2.1\ninput a Text\nlet n extent/1 a\noutput n'])
        env = {}
        exec(code,env)
        self.assertEqual(env['apply_Size']('abc'),3)

    def test_mind_is_dormant_until_enabled_and_projects_only_choices(self):
        ns = load_app(example_recipe())
        app = ns['Application']()
        def provider(schema):
            self.assertEqual(set(schema),{'Command.key'})
            return dict(status='OK',answers={'Command.key':dict(choice='save',confidence=0.95)})
        event = {'Command.key':'no'}
        self.assertEqual(app.tick(event,provider=provider)['mode'],'s2_only')
        self.assertEqual(app.tick(event,enabled=True,provider=lambda s:dict(status='OK',
            answers={'Command.key':dict(choice='save',confidence=0.5)}))['mode'],'s2_only')
        with self.assertRaises(ValueError):
            app.tick(event,enabled=True,provider=lambda s:dict(status='OK',answers={'grant':'yes'}))
        result = app.tick(event,enabled=True,provider=provider)
        self.assertEqual(result['outputs'],{'Command':'ask','EditGate':'skip'})
        self.assertEqual(app.tick(event)['outputs'],{'Command':'cancel','EditGate':'skip'})

    def test_observed_and_authority(self):
        r = heater()
        r.update(observed=['HeaterGuard.cmd'],initial={'HeaterGuard.cmd':'heat'},
                 traces={'HeaterGuard':[['heat','on','hot']]},oracles=[[{},{'HeaterGuard.cmd':'heat'}]])
        ns = load_app(r)
        with self.assertRaises(ValueError):
            ns['Application']().tick({'HeaterGuard.cmd':'cool'})
        class Denied(ns['SessionPort']):
            def authorize(self,*args):
                return False
        with self.assertRaisesRegex(ValueError,'deny_no_grant'):
            ns['Application'](Denied()).tick({})

    def test_unconfirmed_effect_cannot_be_retried(self):
        ns = load_app(example_recipe())
        class Stale(ns['SessionPort']):
            def readback(self,received):
                return self.digest(received[0]),0
        app = ns['Application'](Stale())
        with self.assertRaisesRegex(ValueError,'stale_receipt'):
            app.tick({'Command.key':'edit'},{'draft':'a'})
        self.assertEqual(app.world['text'],'')
        self.assertEqual(app.mem.pending.effects,('session',))
        with self.assertRaisesRegex(ValueError,'reconciliation_required'):
            app.tick({'Command.key':'save'})
