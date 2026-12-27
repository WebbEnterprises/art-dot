"""Model-free checks on the sanitized public overlay, not native training proof."""
import ast, math, os, re, unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]/'art_server'/'dot_art_trainer_v2'
def txt(n):return (ROOT/n).read_text(encoding='utf8')
def functions(n,names,extra=None):
    """Execute only the named pure source functions, not the host module."""
    t=ast.parse(txt(n));x=[node for node in t.body if isinstance(node,ast.FunctionDef) and node.name in names]
    assert len(x)==len(names)
    scope={'os':os,'re':re,'math':math};scope.update(extra or {})
    exec(compile(ast.Module(body=x,type_ignores=[]),str(ROOT/n),'exec'),scope)
    return scope
class V2Public(unittest.TestCase):
    def test_parse(self):
        files=list(ROOT.rglob('*.py'));self.assertGreaterEqual(len(files),30)
        for f in files:ast.parse(f.read_text(encoding='utf8'),filename=str(f))
    def test_no_private_fixtures(self):
        self.assertFalse((ROOT/'reasoning.json').exists());self.assertFalse((ROOT/'local_panel.py').exists())
        self.assertNotIn('reasoning.json',txt('chapter.py'))
        self.assertNotIn('.local_panel import',txt('hot.py'))
        for p in ('hot.py','phase.py'):self.assertIn('Private qualification mode is not distributed.',txt(p))
    def test_allowlists(self):
        self.assertIn('PAIRS=()',txt('sharing.py'));self.assertIn('const pairs=[];',txt('ui/watch.js'))
    def test_origin(self):
        self.assertIn('os.environ.get("ART_RESIDENT_ORIGIN")',txt('routes.py'))
        self.assertNotIn('ART_RESIDENT_ORIGIN","https://',txt('routes.py'))
    def test_geometry_default(self):
        f=functions('geometry_feedback.py',{'configured'})['configured']
        with patch.dict(os.environ,{},clear=True):self.assertFalse(f())
        with patch.dict(os.environ,{'ART_DOT_V2_GEOMETRY':'1'},clear=True):self.assertTrue(f())
        self.assertRegex(txt('hot.py'),r'ART_DOT_V2_GEOMETRY_REVIEW[^\n]*"0"')
    def test_mastery(self):
        f=functions('workflow_policy.py',{'mastery','full_mastery'})
        self.assertFalse(f['mastery'](11,12));self.assertFalse(f['mastery'](0,0))
        self.assertFalse(f['full_mastery'](12,12,17,18,[],[]))
        self.assertFalse(f['full_mastery'](12,12,18,18,[4],[]))
        self.assertTrue(f['full_mastery'](12,12,18,18,[],[]))
    def test_review_and_grace(self):
        f=functions('workflow_policy.py',{'next_exam_allowed','elapsed_review','stop_expired','hold_again'})
        self.assertTrue(f['next_exam_allowed']());self.assertFalse(f['next_exam_allowed'](known_unresolved=True))
        self.assertFalse(f['next_exam_allowed'](grade_pending=True));self.assertFalse(f['next_exam_allowed'](operator_review=True))
        self.assertTrue(f['elapsed_review'](100,100));self.assertFalse(f['elapsed_review'](99,100))
        self.assertFalse(f['stop_expired'](89,0));self.assertTrue(f['stop_expired'](90,0));self.assertFalse(f['stop_expired'](1000,0,True))
    def test_factual_fork(self):
        f=functions('geometry_feedback.py',{'factual_fork'})['factual_fork']
        self.assertEqual(f([2,3,4],[2,3,7],{7},True),{'position':2,'expected':7,'rival':4,'expected_stop':True})
        self.assertIsNone(f([2,3,4],[2,3,7],{7},False))
        self.assertEqual(f([2,3],[2,3,4,7],{7},True,7)['rival'],7)
    def test_actual_vs_proxy(self):
        f=functions('geometry_feedback.py',{'compare'})['compare']
        b={'row':0,'position':2,'expected':7,'rival':4,'prefix_sha':'p','margin':-1.}
        a=b|{'margin':.01};self.assertIsNone(f([b],[a],None)[0]['predicted_gain'])
        o={'frames':[{'row':0,'position':2,'expected':7,'rival':4,'vjp_baseline':-1.005,'predicted_gain':1.2}]}
        self.assertAlmostEqual(f([b],[a],o)[0]['gain_residual'],-.19)
        with self.assertRaises(ValueError):f([b],[a|{'prefix_sha':'changed'}],o)
    def test_publication_and_old_policy(self):
        policy=ast.parse(txt('workflow_policy.py'))
        node=next(n for n in policy.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='VERSION' for t in n.targets))
        v=ast.literal_eval(node.value);f=functions('publication.py',{'complete'},{'VERSION':v})['complete']
        e={'native_working':True,'decision_sha':'f'*64,'of':10,'score':10,'qs':list(range(10)),'hits':[True]*10,'cids':[0]*10,'old_kept':17,'old_of':17}
        r={'status':'passed','exams':[e]};self.assertFalse(f(r));r['workflow_policy_version']=v;self.assertTrue(f(r))
        e['old_kept']=16;self.assertFalse(f(r));e['old_kept']=17;e['score']=9;self.assertFalse(f(r))
if __name__=='__main__':unittest.main(verbosity=2)
