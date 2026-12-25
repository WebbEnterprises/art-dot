"""Structural source checks for the two local computation changes.

No tensor runtime or model inference; these tests are not numerical parity.
"""
import ast
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/'art_server/dot_art_trainer_v1'
M=ast.parse((ROOT/'method.py').read_text())
A=ast.parse((ROOT/'allblocks.py').read_text())

def method(tree, cls, name):
    node=next(x for x in tree.body if isinstance(x,ast.ClassDef) and x.name==cls)
    return next(x for x in node.body if isinstance(x,ast.FunctionDef) and x.name==name)

def function(tree,name):
    return next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name==name)

def calls(node,name):
    return [x for x in ast.walk(node) if isinstance(x,ast.Call)
            and isinstance(x.func,ast.Attribute) and x.func.attr==name]

class ComputationReductionFixture(unittest.TestCase):
    def test_legacy_lead_api_and_one_projection(self):
        lead=method(M,'Bank','lead')
        out=lead.body[0].value
        self.assertIsInstance(out,ast.Subscript)
        self.assertEqual(out.slice.upper.value,2)
        self.assertEqual(len(calls(lead,'lead_scores')),1)
        scores=method(M,'Bank','lead_scores')
        self.assertEqual(len(calls(scores,'logits_of')),1)
        self.assertGreater(len(calls(scores,'detach')),0)
    def test_cut_subtracts_gathered_coordinates(self):
        cut=method(M,'Tiny','cut')
        delta=[x.value for x in cut.body if isinstance(x,ast.Assign)
               and isinstance(x.value,ast.BinOp) and isinstance(x.value.op,ast.Sub)]
        self.assertTrue(any(isinstance(x.left,ast.Subscript) and isinstance(x.right,ast.Subscript)
                            for x in delta))
        self.assertEqual(len(calls(cut,'lead_scores')),1)
        self.assertEqual(len(calls(cut,'logits_of')),0)
    def test_immediate_screen_paths_use_returned_scores(self):
        for node in (method(A,'All','read'),method(A,'All','check'),function(M,'places')):
            self.assertEqual(len(calls(node,'lead_scores')),1)
            self.assertEqual(len(calls(node,'logits_of')),0)

if __name__=='__main__':unittest.main()
