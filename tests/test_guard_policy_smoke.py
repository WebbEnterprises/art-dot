"""Source-level policy check, with no host imports, model, or provider.

Exercise only explicitly named pure functions from the shipped source. This
does not test actual Chapter/Desk integration or model output.
"""
import ast
import re
import unittest
from types import SimpleNamespace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]/'art_server/dot_art_trainer_v1'

def extract(file, names, globals_):
    tree = ast.parse((ROOT/file).read_text(), filename=file)
    nodes = []
    for node in tree.body:
        targets = ([t.id for t in node.targets if isinstance(t, ast.Name)]
                   if isinstance(node, ast.Assign) else
                   [node.name] if isinstance(node, ast.FunctionDef) else [])
        if any(t in names for t in targets):
            nodes.append(node)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),file,'exec'),globals_)
    assert names.issubset(globals_)
    return globals_

M = extract('method.py', {'WEEK_Q','_WEEK','_WEEK_ORDERS','WEEK_FORMS',
                          'week_guard','complete_week','week_result'}, {'re':re})
N = extract('native.py', {'guard_input','final_guard'}, {'M':SimpleNamespace(week_guard=M['week_guard'],week_result=M['week_result'])})

class GuardPolicyFixture(unittest.TestCase):
    def test_list_policy(self):
        days=M['_WEEK']
        def packet(parts, stop=True):return {'text':', '.join(parts),'stop':stop}
        for order in (days, days[-1:]+days[:-1]):
            self.assertEqual(M['week_result'](packet(order)),'pass')
        self.assertEqual(M['week_result'](packet(days[:1])),'fail')
        self.assertEqual(M['week_result'](packet(days[:-1]+days[:1])),'fail')
        self.assertEqual(M['week_result']({'text':days[0]+' to '+days[-1], 'stop':True}),'fail')
        self.assertEqual(M['week_result'](packet(tuple(d[:3] for d in days))),'review')
        self.assertEqual(M['week_result'](packet(days,False)),'review')
    def test_guard_identity(self):
        row={'q':M['WEEK_Q'],'cid':'fixed'}
        self.assertTrue(M['week_guard'](row))
        self.assertFalse(M['week_guard'](dict(row,cid='other')))
        self.assertFalse(M['week_guard'](dict(row,long=80)))
        self.assertFalse(M['week_guard'](dict(row,rivals=['different'])))
    def test_pending_proposal_cannot_certify(self):
        row={'q':M['WEEK_Q'],'cid':'fixed','week_target':[1,2]}
        complete={'text':', '.join(M['_WEEK']),'stop':True}
        self.assertFalse(N['final_guard'](row,complete))
        row.pop('week_target')
        self.assertTrue(N['final_guard'](row,complete))
        row['guard_invalid']=True
        self.assertFalse(N['final_guard'](row,complete))

    def test_budget_not_new_completion(self):
        row={'tokens':list(range(28))}
        new=N['guard_input'](row)
        self.assertEqual(new['guard_limit'],72)
        self.assertNotIn('guard_limit',row)
        self.assertEqual(N['guard_input'](dict(row,long=96))['guard_limit'],128)
        self.assertEqual(N['guard_input'](new),new)
        self.assertNotIn('stop',new)

if __name__=='__main__':unittest.main()
