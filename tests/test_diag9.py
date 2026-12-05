import ast, re, unittest
from pathlib import Path
from types import SimpleNamespace
p=Path(__file__).resolve().parents[1]/'FFZSync/__init__.py'
ns={'re':re}
exec(compile(ast.Module(body=[n for n in ast.parse(p.read_text()).body if isinstance(n,ast.FunctionDef) and n.name in {'_match_key','_preset_name_parts','resolve_existing_preset','vendor_material_preset','map_material_to_orca_preset'}],type_ignores=[]),str(p),'exec'),ns)
class ResolverTests(unittest.TestCase):
 def resolve(self,names,desired):
  bundle=SimpleNamespace(filaments=SimpleNamespace(preset_names=lambda:names,find_preset=lambda n: n if n in names else None))
  return ns['resolve_existing_preset'](bundle,desired)
 def test_priority(self):
  names=['Generic PLA Silk @System','Generic PLA Silk @User','Generic PLA-Silk @System','Generic PLA-Silk @User']
  for expected in reversed(names):
   self.assertEqual(self.resolve(names,'Generic PLA-Silk @Orca'),expected)
   names.remove(expected)
 def test_material_isolation(self):
  for material in ['PLA+','PLA-HS','PLA-Lite','Asbestos']:
   with self.assertRaises(RuntimeError): self.resolve(['Generic PLA @System'],'Generic '+material)
 def test_actual_name(self):
  self.assertEqual(self.resolve(['Generic PLA Silk @System'],'Generic PLA-Silk @Orca'),'Generic PLA Silk @System')
