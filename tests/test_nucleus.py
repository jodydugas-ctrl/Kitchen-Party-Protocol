"""Exhaustive regression gates for the finite decision profile."""
from collections import Counter
from hashlib import sha256
from itertools import product
from pathlib import Path
import json
import tempfile
import unittest

from mantleos.genesis.anchor import parse
from mantleos.genesis.laws import POLICY_SOURCES, policies, assign_scope, review_change, decide
from mantleos.genesis.membrane import Membrane, PortError, BoundaryError, projection
from mantleos.genesis.nucleus import evaluate_bundle, wire_policies, nucleus_command
from mantleos.genesis.immunity import fault_survey
from mantleos.kpp.anchor import inspect_file, run_file
from mantleos.kpp.core import KPPError


class Nucleus(unittest.TestCase):
    def test_all_policy_cells_and_contradictions(self):
        self.assertEqual(sha256('\n'.join(POLICY_SOURCES).encode()).hexdigest(),
                         '49638822e8e297ded34a7ae50f14d54d68003e281095aaa8266c2403a311be14')
        self.assertEqual(len(policies()),9)
        count=0
        for rule in policies().values():
            with self.assertRaises(TypeError):
                rule.table['oops']=()
            for key,expected in rule.table.items():
                self.assertEqual(rule.step(*key),expected)
                wrong=next(o for o in rule.outputs if o!=expected[0])
                with self.assertRaisesRegex(ValueError,'Invariant failed'):
                    parse(rule.source+'\nassert '+' '.join(key)+' -> '+wrong+' '+expected[1])
                count+=1
        self.assertEqual(count,176)

    def test_release_product(self):
        b,r=policies()['BoundaryLaw'],policies()['ReleaseLaw']
        edge={'from':b.name,'to':r.name,'input':'boundary','map':{o:o for o in b.outputs}}
        stages=[b,r]
        drivers=wire_policies(stages,[edge])['external']
        totals=Counter()
        for values in product(*(policies()[name].inputs[p] for name,p in drivers)):
            result=evaluate_bundle(stages,[edge],dict(zip(map(tuple,drivers),values)))
            got=result['outputs'][r.name]
            expected='blocked'
            if values[:3]==('projected','valid','matched'):
                if values[3]=='no_gain':
                    expected='no_supported_improvement'
                elif values[3] in ('bisim_ok','declared_tradeoff'):
                    expected='verified' if values[-1]=='yes' else 'experimental_candidate'
            self.assertEqual(got,expected)
            self.assertEqual(result['authority'],'NONE')
            totals[got]+=1
        self.assertEqual(totals,dict(blocked=154,verified=2,experimental_candidate=2,no_supported_improvement=2))
        for edges in [[],[edge,edge],[dict(edge,map={'commit':'commit'})],[dict(edge,input='unknown')],
                      [edge,{'from':r.name,'to':b.name,'input':'grant','map':{o:'valid' for o in r.outputs}}]]:
            with self.assertRaises(ValueError):
                wire_policies(stages,edges)
        traces={b.name:[['raw','valid','matched','reject_raw','idle']],
                r.name:[['commit','bisim_ok','yes','verified','idle']]}
        with self.assertRaisesRegex(ValueError,'wiring'):
            nucleus_command('bundle',[b.source,r.source],dict(edges=[edge],traces=traces))
        traces[r.name][0]=['reject_raw','bisim_ok','yes','blocked','idle']
        nucleus_command('bundle',[b.source,r.source],dict(edges=[edge],traces=traces))

    def test_scope_and_authority(self):
        self.assertEqual(assign_scope(65536),'nucleus_anchor')
        self.assertEqual(assign_scope(65537),'decompose_truths')
        self.assertEqual(assign_scope(None),'membrane_port')
        self.assertEqual(assign_scope(1,True),'membrane_port')
        self.assertEqual(review_change('commit','bisim_ok',True),dict(technical_status='verified',authority='NONE'))
        self.assertEqual(decide('RoleLaw','improve_loop','single_entity')[0],'run_suboptimal_self_loop')

    def test_cap_and_grammar(self):
        domain='in {'+', '.join(map(str,range(256)))+'}'
        s=f'anchor Limit\ninput a {domain}\ninput b {domain}\nstates in {{idle}}\noutputs in {{yes}}\non idle * * -> yes idle'
        self.assertEqual(len(parse(s).table),65536)
        for bad in [s.replace('idle}', 'idle, next}'), s.replace('Limit','Limit 2.0'),
                    s.replace('idle}', 'idle, idle}'), s.replace('on idle','on *'),
                    s.replace('-> yes','-> no'), s.replace('on idle','always idle'),
                    s+'\non idle 0 0 -> yes idle',s.replace(' * *',' * 0'),s.replace('in {yes}', 'yes')]:
            with self.assertRaises(ValueError):
                parse(bad)

    def test_entry(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'role.anchor'
            s=policies()['RoleLaw'].source
            p.write_text(s)
            self.assertEqual(inspect_file(p)['authority'],'NONE')
            r=json.loads(run_file(p,dict(inputs=dict(mode='improve_loop',roles='single_entity'))))
            self.assertEqual(r['authority'],'NONE')
            with self.assertRaises(KPPError):
                run_file(p,dict(inputs={},authority=True))
            self.assertFalse(nucleus_command('induct',[s],dict(safe=['idle'],unsafe_outputs=['emit_blueprint']))['ok'])

    def test_zero_wrong_decodes(self):
        for shield in ('detect','repair1','repair2','repair3'):
            for n in range(2,5):
                audit=fault_survey(n,shield)
                self.assertEqual(audit['wrong'],0)
                if shield=='repair3':
                    self.assertEqual(audit['held'],0)

    def test_confidence(self):
        r=policies()['RoleLaw']
        for value in [True, float('nan'), float('inf'), -1, 1.1, .5, .8]:
            with self.assertRaises(BoundaryError):
                projection(r,dict(status='OK',answers=dict(mode=dict(noul=value))),{'mode'})
        for status in ('ERR','DORMANT'):
            with self.assertRaises(BoundaryError):
                projection(r,dict(status=status,answers=dict(mode=dict(noul=.99))),{'mode'})
        self.assertEqual(projection(r,dict(status='OK',answers=dict(mode=dict(noul=.99))),{'mode'})[0],
                         {'mode':'improve_loop'})

    def test_receipts(self):
        class Host:
            mode='ok'
            def observe(self,w): return {'roles':'single_entity'}
            def digest(self,w): return 'old'
            def authorize(self,*a): return self.mode!='deny'
            def apply_tx(self,w,intent,payload,epoch):
                if self.mode=='exception':
                    raise PortError('partial',['written'])
                return epoch,'expected',['written']
            def readback(self,epoch):
                return ('other' if self.mode=='mismatch' else 'expected',0 if self.mode=='stale' else epoch)
            def reconcile(self,w,failed): return w=='inspected'
        h=Host()
        m=Membrane(policies()['RoleLaw'],h,observed=['roles'],proposed=['mode'])
        intent={'mode':'improve_loop'}
        with self.assertRaises(BoundaryError):
            m.step(0,dict(intent,roles='separated'))
        with self.assertRaises(BoundaryError):
            m.step(0,intent)
        proposal=dict(status='OK',answers=dict(mode=dict(choice='improve_loop',confidence=1)))
        h.mode='deny'
        with self.assertRaises(BoundaryError) as refusal:
            m.step(0,{},proposal=proposal)
        self.assertEqual(refusal.exception.reason,'deny_no_grant')
        self.assertEqual(m.epoch,0)
        for h.mode in ('stale','mismatch','exception'):
            with self.assertRaises(BoundaryError) as error:
                m.step(0,{},proposal=proposal)
            self.assertEqual(error.exception.receipt.effects,('written',))
            self.assertTrue(m.pending.uncertain)
            with self.assertRaises(BoundaryError):
                m.step(0,{},proposal=proposal)
            with self.assertRaises(BoundaryError):
                m.reconcile('no')
            m.reconcile('inspected')
        h.mode='ok'
        new,receipt=m.step(0,{},proposal=dict(status='OK',answers=dict(mode=dict(noul=.99))))
        self.assertTrue(receipt.ok)
        self.assertEqual(new,4)
