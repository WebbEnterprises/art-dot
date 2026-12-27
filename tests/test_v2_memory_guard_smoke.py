"""Model-free regression tests of exact pure host-independent V2 memory functions."""
import ast, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'art_server'/'dot_art_trainer_v2'
def load_memory():
    t=ast.parse((ROOT/'worker.py').read_text(encoding='utf8'))
    names={'cgroup_memory','child_cap','memory_safe','safe_failure'}
    constants={'GIB','SAFE_FAILURES'}
    nodes=[n for n in t.body if (isinstance(n,ast.FunctionDef) and n.name in names) or (isinstance(n,ast.Assign) and any(isinstance(a,ast.Name) and a.id in constants for a in n.targets))]
    assert len(nodes)==6, [getattr(n,'name',None) for n in nodes]
    scope={'Path':Path}
    p=ast.parse((ROOT/'publication.py').read_text(encoding='utf8'))
    require=next(n for n in p.body if isinstance(n,ast.FunctionDef) and n.name=='require')
    exec(compile(ast.Module(body=[require],type_ignores=[]),'<publication require>','exec'),scope)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),'<worker pure functions>','exec'),scope)
    return scope
class MemoryTests(unittest.TestCase):
    def setUp(self):self.w=load_memory()
    def test_safe_finite_group(self):
        w=self.w;g=(16*w['GIB'],10*w['GIB'],2*w['GIB'])
        cap=w['child_cap'](g);self.assertEqual(cap,10*1024**2)
        self.assertTrue(w['memory_safe'](8*1024**2,16*1024**2,cap,g))
        self.assertFalse(w['memory_safe'](8*1024**2,16*1024**2,w['child_cap'](None),None))
        self.assertFalse(w['memory_safe'](cap,16*1024**2,cap,g))
    def test_pressure_and_fallback(self):
        w=self.w;g=w['GIB'];cap=10*1024**2
        self.assertFalse(w['memory_safe'](7000000,16*1024**2,cap,(16*g,16*g-1,3*g)))
        self.assertFalse(w['memory_safe'](7000000,16*1024**2,cap,(16*g,15*g,0)))
        self.assertEqual(w['child_cap'](None),7400000)
        with self.assertRaises(ValueError):w['child_cap'](None,'10485760')
        self.assertFalse(w['memory_safe'](100,1300000,7400000,None))
        self.assertEqual(w['child_cap']((4*g,0,0)),1024**2)
    def test_synthetic_cgroup_files(self):
        w=self.w;g=w['GIB']
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'memory.max').write_text(str(16*g));(p/'memory.current').write_text(str(10*g));(p/'memory.stat').write_text(f'inactive_file {2*g}\nfile {3*g}\n')
            self.assertEqual(w['cgroup_memory'](p),(16*g,10*g,2*g))
            (p/'memory.max').write_text('max');self.assertIsNone(w['cgroup_memory'](p))
            (p/'memory.max').write_text('bad');self.assertIsNone(w['cgroup_memory'](p))
    def test_generic_reason(self):
        w=self.w
        self.assertEqual(w['safe_failure'](ValueError('native memory limit')),'native memory limit')
        self.assertEqual(w['safe_failure'](ValueError('arbitrary diagnostic detail')),'verification evidence requires review')
    def test_supervisor_seams(self):
        s=(ROOT/'worker.py').read_text(encoding='utf8')
        self.assertIn('service memory telemetry unavailable',s)
        self.assertIn('insufficient service memory reserve',s)
        self.assertIn('memory_safe(rss,low,cap,actual_group)',s)
        self.assertIn("reason=safe_failure(error)",s)
if __name__=='__main__':unittest.main(verbosity=2)
