import ast, math, re, unittest
from pathlib import Path
source=Path(__file__).resolve().parents[1]/'FFZSync/__init__.py'
tree=ast.parse(source.read_text())
names={'estimate_multitool_extrusion','estimate_gcode_prefix','capture_live_nozzle_estimate','compare_live_nozzle_estimate'}
ns={'math':math,'re':re,'_GCODE_PARAMS':re.compile(r'([XYZEFIJRP])\s*(-?(?:\d+(?:\.\d*)?|\.\d+))',re.I)}
exec(compile(ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[]),str(source),'exec'),ns)
class PrefixTests(unittest.TestCase):
    def test_prefix(self):
        raw=b'T0\nG1 X10 E1 F600\nT1\nG1 X20 E1 F600\n'
        f=ns['estimate_gcode_prefix']
        self.assertEqual(f(raw,raw.index(b'T1')), {0:(1.,1)})
        self.assertEqual(f(raw,len(raw)-3),{0:(1.,1)})
        self.assertEqual(f(raw,len(raw)),{0:(1.,1),1:(1.,1)})
        self.assertIsNone(f(raw,len(raw)+1))
        self.assertIsNone(f(raw,0))
    def test_full_matches(self):
        raw=b'T0\nG1 X10 E1 F600'
        self.assertEqual(ns['estimate_gcode_prefix'](raw,len(raw)),ns['estimate_multitool_extrusion'](raw.decode()))
if __name__=='__main__':unittest.main()
