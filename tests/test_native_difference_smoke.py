"""Source-only evidence gate and Watch privacy fixture. No model or Torch."""
import ast
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from test_watch_smoke import load_watch

ROOT=Path(__file__).resolve().parents[1]/'art_server/dot_art_trainer_v1'
tree=ast.parse((ROOT/'native.py').read_text())
node=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Difference')
scope={}
exec(compile(ast.Module(body=[node],type_ignores=[]),'native.py','exec'),scope)
Difference=scope['Difference']

class NativeDifferenceFixture(unittest.TestCase):
    def test_evidence_requires_exact_prefix_and_stop(self):
        observer=Difference(SimpleNamespace(),{'tokens':[10,20,30],'ids':[7]},[7])
        observer.index=4
        observer.sample=dict(index=1,target=20,winner=21,rival=21,rank=2,gap=-0.5)
        good={'tokens':[10,21,30],'stop':True}
        self.assertEqual(observer.evidence(good,0)['rank'],2)
        self.assertIsNone(observer.evidence(dict(good,stop=False),0))
        self.assertIsNone(observer.evidence(dict(good,tokens=[11,21,30]),0))
        self.assertIsNone(observer.evidence(dict(good,tokens=[10,22,30]),0))
        self.assertIsNone(observer.evidence(dict(good,tokens=[10,21]),0))
        observer.valid=False
        self.assertIsNone(observer.evidence(good,0))
    def test_actual_stop_and_proposal_are_distinct(self):
        row={'week_target':[10,20],'tokens':[99],'ids':[7]}
        observer=Difference(SimpleNamespace(),row,[7])
        observer.index=2
        observer.sample=dict(index=1,target=20,winner=0,rival=0,rank=2,gap=-1.0)
        evidence=observer.evidence({'tokens':[10],'stop':True},0)
        self.assertTrue(evidence['proposal'])
        self.assertTrue(evidence['eos'])
        self.assertFalse(Difference(SimpleNamespace(),row,[8]).valid)
    def test_watch_excludes_owner_event_contents(self):
        S=load_watch()
        sentinel='SYNTHETIC_NATIVE_PRIVATE'
        docs={'run.json':{'engine':'fixture'},'status.json':{'state':'running'},
              'stream.json':{'beat':100},
              'live.json':{'stage':4,'events':[{'kind':'native_difference','at':123,'q':sentinel,'text':sentinel,'reply':sentinel}]}}
        S.RU.run_dir=lambda _:'.'
        S.RU.read_json=lambda p,default:docs.get(Path(p).name,default)
        with patch.object(S.time,'time',return_value=105):
            for expanded in (False,True):
                public=S.projection('20000101-000000-aaaa',expanded)
                data=json.dumps(public)
                self.assertEqual(public['events'],[])
                self.assertNotIn(sentinel,data)
                self.assertNotIn('native_difference',data)

if __name__=='__main__':unittest.main()
