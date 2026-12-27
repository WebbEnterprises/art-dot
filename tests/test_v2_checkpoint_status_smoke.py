"""Model-free R4.2 checkpoint display/mastery tests using actual source functions.
Host job identity and runs are synthetic stand-ins; no model, provider or worker.
"""
import ast,hashlib,json,os,re,stat,sys,tempfile,types,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]/'art_server'/'dot_art_trainer_v2'
def txt(n):return (ROOT/n).read_text(encoding='utf8')
def funcs(n,names,scope):
    t=ast.parse(txt(n));nodes=[x for x in t.body if isinstance(x,ast.FunctionDef) and x.name in names]
    assert len(nodes)==len(names)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(ROOT/n),'exec'),scope)
    return scope
def fixture():
    jobs=types.SimpleNamespace(running_identity=lambda rid,st:True,pid_start=lambda pid:987)
    pkg=types.ModuleType('art_server');pkg.jobs=jobs;pkg.__path__=[]
    sub=types.ModuleType('art_server.dot_art_trainer_v2');sub.__path__=[]
    scope={'Path':Path,'os':os,'json':json,'hashlib':hashlib,'re':re,'stat':stat,'MARKER':'v2.quarantine','__package__':'art_server.dot_art_trainer_v2'}
    w=ast.parse(txt('workflow_policy.py'))
    scope['VERSION']=next(ast.literal_eval(n.value) for n in w.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='VERSION' for t in n.targets))
    funcs('durability.py',{'blocked'},scope)
    funcs('publication.py',{'require','read','sha','complete','learning_evidence','learning_passed','checkpoint_in_progress','verification','certified'},scope)
    funcs('routes.py',{'state_for'},scope)
    return jobs,pkg,sub,scope
class StatusTests(unittest.TestCase):
    def setUp(self):
        self.jobs,pkg,sub,self.p=fixture()
        self.modules=patch.dict(sys.modules,{'art_server':pkg,'art_server.dot_art_trainer_v2':sub});self.modules.start();self.addCleanup(self.modules.stop)
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.d=Path(self.tmp.name)
        self.st={'state':'running','pid':123,'phase':'teaching'}
        self.p['RU']=types.SimpleNamespace(run_dir=lambda rid:str(self.d),status=lambda rid:self.st)
    def lease(self):
        d=self.d
        (d/'status.json').write_text(json.dumps(self.st))
        (d/'worker-identity.json').write_text(json.dumps({'pid':123,'start':987}))
    def test_live_marker_presentation_only(self):
        self.lease();p=self.p;d=self.d;m=d/'v2.quarantine';m.write_bytes(b'pending')
        self.assertEqual(p['verification'](d),'checkpointing')
        self.assertEqual(p['state_for']('run')['phase'],'Verifying checkpoint')
        self.assertEqual(p['state_for']('run')['state'],'running')
        self.assertFalse(p['certified'](d));self.assertTrue(m.exists())
        with patch.object(self.jobs,'pid_start',return_value=999):
            self.assertEqual(p['verification'](d),'unavailable');self.assertEqual(p['state_for']('run')['state'],'failed')
        self.assertEqual(p['verification'](d,self.st|{'state':'failed'}),'unavailable')
        self.assertEqual(p['verification'](d,self.st|{'pid':456}),'unavailable')
        m.unlink();self.assertEqual(p['verification'](d),'working_only')
    def test_stale_marker_no_lease(self):
        d=self.d;p=self.p;(d/'v2.quarantine').write_bytes(b'pending');(d/'status.json').write_text(json.dumps(self.st))
        self.assertEqual(p['verification'](d),'unavailable')
        (d/'worker-identity.json').write_text(json.dumps({'pid':123,'start':None}))
        self.assertEqual(p['verification'](d),'unavailable')
    def test_promotion_between_reads(self):
        self.lease();d=self.d;p=self.p;m=d/'v2.quarantine';m.write_bytes(b'pending')
        def promote(*args):m.unlink();return False
        with patch.dict(p,{'checkpoint_in_progress':promote}):
            self.assertEqual(p['verification'](d,self.st),'working_only')
        self.assertFalse(m.exists())
    def test_nonregular_or_malformed(self):
        self.lease();d=self.d;p=self.p;m=d/'v2.quarantine';lease=d/'worker-identity.json'
        m.mkdir();self.assertEqual(p['verification'](d,self.st),'unavailable');m.rmdir();m.write_bytes(b'pending')
        real=Path.lstat
        def lstat(path):
            if path==m:return os.stat_result((stat.S_IFLNK,0,0,0,0,0,7,0,0,0))
            return real(path)
        with patch.object(Path,'lstat',lstat):self.assertEqual(p['verification'](d,self.st),'unavailable')
        lease.write_text(json.dumps({'pid':123,'start':987,'extra':True}))
        self.assertEqual(p['verification'](d,self.st),'unavailable')
        lease.write_text(json.dumps({'pid':123,'start':987}))
        self.assertEqual(p['verification'](d,self.st),'checkpointing')
    def mastery(self):
        p=self.p;d=self.d
        e=dict(native_working=True,decision_sha='a'*64,of=10,score=10,qs=[str(i) for i in range(10)],hits=[True]*10,cids=['c']*10,old_kept=1,old_of=1)
        r=dict(number=1,status='passed',workflow_policy_version=p['VERSION'],exams=[e],state='state/1',changed_weights=1,held=11,protected=11,passed=dict(exam=1,score=10,of=10,state='state/1'),learning_pass_seconds=90,learning_pass_at=100,learning_repaired=2)
        ptr={'chapter':1,'state':'state/1'};p['current']=lambda d:ptr
        (d/'state/1').mkdir(parents=True);(d/'ch01').mkdir()
        (d/'latest.json').write_text(json.dumps(ptr))
        (d/'state/1/record.snapshot').write_text(json.dumps(r))
        (d/'state/1/protected.json').write_text(json.dumps({'out':[],'rows':[{}]*11}))
        (d/'ch01/record.json').write_text(json.dumps(r))
        return r
    def test_durable_mastery_receipt_is_required(self):
        p=self.p;d=self.d;r=self.mastery()
        ev=p['learning_evidence'](d,r);self.assertEqual(ev['exam'],'a'*64)
        self.assertFalse(p['learning_passed'](d,r)) # no receipt, no historical exception
        (d/'ch01/learning-pass.json').write_text(json.dumps(ev));self.assertTrue(p['learning_passed'](d,r))
        self.assertFalse(p['certified'](d)) # no export certificate
        r['learning_pass_seconds']=91;(d/'ch01/record.json').write_text(json.dumps(r))
        self.assertFalse(p['learning_passed'](d,r)) # frozen receipt rejects record change
    def test_guard_loss_and_legacy_do_not_qualify(self):
        p=self.p;d=self.d;r=self.mastery()
        for bad in (dict(r,workflow_policy_version='legacy'),dict(r,held=10),dict(r,changed_weights=2)):
            with self.assertRaises(ValueError):p['learning_evidence'](d,bad)
        (d/'state/1/protected.json').write_text(json.dumps({'out':[0],'rows':[{}]*11}))
        self.assertFalse(p['learning_passed'](d,r))
    def test_source_seams(self):
        js=txt('ui/app.js');routes=txt('routes.py');chapter=txt('chapter.py')
        self.assertIn('checkpointing:["Verifying checkpoint","wait"]',js)
        self.assertIn('status=status, chapters=recs',routes)
        self.assertIn('controls return after the save',js)
        self.assertIn('Learning passed',js);self.assertIn('learning_pass_seconds',js)
        self.assertIn('r.verification==="verified" && r.has_model',js)
        self.assertIn('freeze_learning(s.run,R_)',chapter)
        self.assertIn('learning_pass_seconds',chapter)
if __name__=='__main__':unittest.main(verbosity=2)
