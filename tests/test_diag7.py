import ast, unittest
from pathlib import Path
p=Path(__file__).resolve().parents[1]/'FFZSync/__init__.py'
ns={}; exec(compile(ast.Module(body=[n for n in ast.parse(p.read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='physical_slot_count'],type_ignores=[]),str(p),'exec'),ns)
class MixedTests(unittest.TestCase):
    def test_flags(self):
        for raw,total,expected in [('0,0,0,0,1,1,1,1',8,4),('0,0,0,0',4,4),('0,1,0,1',4,None),('0,0',4,None),('1,1',2,None),('0,x',2,None)]:
            with self.subTest(raw=raw):
                bundle=type('Bundle',(),{'full_config_value':lambda self,key:raw})()
                self.assertEqual(ns['physical_slot_count'](bundle,total),expected)
