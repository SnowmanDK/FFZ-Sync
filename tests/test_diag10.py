import ast, math, re, threading, time, unittest
from pathlib import Path
from copy import deepcopy
from types import SimpleNamespace
p=Path(__file__).resolve().parents[1]/'FFZSync/__init__.py'
class MaintenanceTests(unittest.TestCase):
 def setUp(self):
  self.data={'nozzles':[{'id':'a','hours':12.5,'name':'A','diameter':.25}], 'assignments':{'S1':'a'}, 'history_checkpoints':{'printer':{'last_processed_end_time':123}}}
  self.ns=dict(_component_registry=SimpleNamespace(read=lambda: {}),active_printer_connection=lambda: ('Printer', 'host'),_require_legacy_maintenance_writable=lambda:None,math=math,re=re,time=time,_nozzle_lock=threading.RLock(),read_nozzle_registry=lambda:deepcopy(self.data),write_nozzle_registry=lambda d:setattr(self,'data',d),debug_event=lambda *a,**k:None)
  exec(compile(ast.Module(body=[n for n in ast.parse(p.read_text()).body if isinstance(n,ast.FunctionDef) and n.name in {'update_nozzle_registry','_parse_decimal_input','_apply_nozzle_edit'}],type_ignores=[]),str(p),'exec'),self.ns)
 def action(self,action,**kw): return self.ns['update_nozzle_registry'](dict(action=action,id='a',**kw))
 def test_service_preserves_usage(self):
  self.action('service_interval',interval=400)
  self.action('record_service')
  n=self.data['nozzles'][0]
  self.assertEqual(n['hours'],12.5); self.assertEqual(n['service_baseline_hours'],12.5); self.assertEqual(n['service_history'][0]['hours'],12.5)
  self.assertEqual(self.data['assignments'],{'S1':'a'}); self.assertEqual(self.data['history_checkpoints']['printer']['last_processed_end_time'],123)
 def test_independent_tasks(self):
  self.action('service_interval',interval=400)
  self.action('service_interval',task='tip_cleaning',interval=50)
  self.action('record_service',task='tip_cleaning')
  n=self.data['nozzles'][0]
  self.assertEqual(n['tip_service_baseline_hours'],12.5)
  self.assertEqual(n['tip_service_interval_hours'],50)
  self.assertNotIn('service_baseline_hours',n)
  self.action('record_service')
  self.assertEqual(len(self.data['nozzles'][0]['tip_service_history']),1)
  self.assertEqual(len(self.data['nozzles'][0]['service_history']),1)
 def test_invalid_interval(self):
  for v in [-1,float('nan'),True,'4,0.0']:
   with self.assertRaises(ValueError): self.action('service_interval',interval=v)
  self.assertNotIn('service_interval_hours',self.data['nozzles'][0])
