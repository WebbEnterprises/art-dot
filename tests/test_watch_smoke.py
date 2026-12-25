"""Offline structural privacy/consent fixture; no source lesson text or host runtime."""
import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

def load_watch():
    host = types.ModuleType('art_server')
    host.__path__ = []
    host.jobs = types.ModuleType('jobs')
    host.runs = types.ModuleType('runs')
    module = types.ModuleType('art_server.dot_art_trainer_v1')
    module.__path__ = []
    module.ENGINE = 'fixture'
    publication = types.ModuleType('publication')
    publication.verification = lambda _: 'working_only'
    fastapi = types.ModuleType('fastapi')
    fastapi.HTTPException = type('HTTPException', (Exception,), {})
    fastapi.Request = object
    responses = types.ModuleType('fastapi.responses')
    responses.FileResponse = responses.JSONResponse = object
    modules = {'art_server':host, 'art_server.dot_art_trainer_v1':module,
               'art_server.dot_art_trainer_v1.publication':publication,
               'fastapi':fastapi, 'fastapi.responses':responses}
    spec = importlib.util.spec_from_file_location('art_server.dot_art_trainer_v1.sharing',
                                                 ROOT/'art_server/dot_art_trainer_v1/sharing.py')
    S = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(S)
    return S

S = load_watch()

class WatchFixture(unittest.TestCase):
    def test_consent_and_legacy(self):
        self.assertEqual(S.consent({'confirm_public_practice':True}), 1)
        rich = dict(confirm_public_practice=True, confirm_public_geometry_and_history=True,
                    consent_version=2)
        self.assertEqual(S.consent(rich), 2)
        for bad in [dict(rich,consent_version='2'),dict(rich,extra=True),
                    dict(rich,confirm_public_geometry_and_history=False),{}]:
            self.assertIsNone(S.consent(bad))
        rid = '20000101-000000-aaaa'
        self.assertEqual(S.share_entry(rid),(rid,1))
        self.assertEqual(S.share_entry(dict(rid=rid,consent_version=2)),(rid,2))
        self.assertEqual(S.share_entry(dict(rid=rid,consent_version=2,extra=True)),(None,None))

    def test_projection_and_zero_text_allowlist(self):
        rid = '20000101-000000-aaaa'
        sentinel='SYNTHETIC_OMITTED_META'
        docs={'run.json':{'engine':'fixture'}, 'status.json':{'state':'running','chapter':1},
              'stream.json':{'beat':100,'mode':'lesson','recent':[{'ok':True,'how':'lesson','q':sentinel,'text':sentinel}]},
              'live.json':{'stage':4,'rows':[{'kind':'lesson','state':'right','q':sentinel,'idea':sentinel}]}}
        S.RU.run_dir=lambda _: '.'
        S.RU.read_json=lambda p,default: docs.get(Path(p).name,default)
        with patch.object(S.time,'time',return_value=105):
            basic=S.projection(rid)
            rich=S.projection(rid,expanded=True)
        self.assertEqual(S.PAIRS, ())
        self.assertIsNone(basic['practice'])
        self.assertIsNone(rich['practice'])
        self.assertNotIn('nodes',basic)
        self.assertNotIn('geometry',basic)
        self.assertEqual(rich['nodes']['identity'],'snapshot_local')
        self.assertNotIn(sentinel,json.dumps(rich))
        self.assertIn('const pairs=[];', (ROOT/'art_server/dot_art_trainer_v1/ui/watch.js').read_text())

    def test_recorded_edges_not_unbounded_inference(self):
        rows=[dict(kind='lesson',q='a',idea='fixture',state='fixed'),dict(kind='old',q='b',idea='fixture',state='missed')]
        board={'repairs':[dict(kind='lesson',q='a',state='fixed',ended=5,broke=['b'])]}
        result=S.node_map(rows,board)
        self.assertEqual(len(result['edges']),1)
        self.assertEqual(S.node_map(rows, {})['edges'],[])
        rows.extend(dict(kind='lesson',q=str(n)) for n in range(S._MAX_NODES))
        result=S.node_map(rows,board)
        self.assertFalse(result['complete'])
        self.assertEqual(result['edges'],[])
        self.assertEqual(result['edges_scope'],'suppressed_truncated_nodes')

if __name__=='__main__':unittest.main()
