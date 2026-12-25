"""Offline source-level fixture; no host service, provider, model, or question data."""
import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def load_publication():
    package=types.ModuleType("art_server")
    package.__path__=[]
    package.runs=types.ModuleType("art_server.runs")
    module=types.ModuleType("art_server.dot_art_trainer_v1")
    module.__path__=[]
    for name,value in {"art_server":package,"art_server.runs":package.runs,"art_server.dot_art_trainer_v1":module}.items():
        sys.modules[name]=value
    spec=importlib.util.spec_from_file_location("art_server.dot_art_trainer_v1.publication",ROOT/"art_server/dot_art_trainer_v1/publication.py")
    result=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result

P=load_publication()
class PublicationFixture(unittest.TestCase):
    def test_accepts_only_complete_metadata(self):
        row={"status":"passed","exams":[{"native_working":True,"decision_sha":P.digest([]),"of":10,"score":10,"qs":list(range(10)),"hits":[True]*10,"cids":[1]*10,"old_of":2,"old_kept":2}]}
        self.assertTrue(P.complete(row))
        row["exams"][0]["hits"][0]=False
        self.assertFalse(P.complete(row))
        row["exams"][0]["hits"][0]=True
        row["more_to_do"]=True
        self.assertFalse(P.complete(row))
    def test_atomic_no_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/"fixture.json"
            P.atomic(p,{"fixture":1})
            self.assertEqual(P.read(p),{"fixture":1})
            with self.assertRaises(FileExistsError):P.atomic(p,{"fixture":2})
            self.assertEqual(P.read(p),{"fixture":1})
    def test_digest_canonical_and_changed(self):
        self.assertEqual(P.digest({"a":1,"b":2}),P.digest({"b":2,"a":1}))
        self.assertNotEqual(P.digest({"a":1}),P.digest({"a":2}))
if __name__=="__main__":unittest.main()
