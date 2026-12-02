import ast, unittest, time
from pathlib import Path
source=Path(__file__).resolve().parents[1]/'FFZSync/__init__.py'
class HistoryTests(unittest.TestCase):
    def test_first_empty_scan_per_printer(self):
        events=[]
        ns={'time':time,'debug_event':lambda *a,**k:events.append((a,k))}
        tree=ast.parse(source.read_text())
        exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_nozzle_history_diagnostic'],type_ignores=[]),str(source),'exec'),ns)
        f=ns['_nozzle_history_diagnostic']
        for host in ('a','a','b','b'):
            f(host,'scan',candidates=0,newly_recorded=0)
        self.assertEqual(len(events),2)
        f('a','scan',candidates=1,newly_recorded=1)
        self.assertEqual(len(events),3)
if __name__=='__main__':unittest.main()
