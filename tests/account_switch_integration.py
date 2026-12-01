"""Real panel/action handlers, fictional A/B, no Docker or provider calls."""
import json,os,subprocess,sys,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from account_switch_test import fixture
from panel import start_panel
ROOT=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as root:
 b=fixture(root)
 def snapshot(broker):
  projects=[]
  for slug in ('a','b'):
   route=b.metadata.route(slug);disabled=route.get('disabled',False)
   projects.append({'slug':slug,'label':'Fictional '+slug.upper(),'container':'fake-'+slug,'routing':route,'overall_ready':not disabled,'reason':'account_disabled' if disabled else 'account_ready','state':{'authorized':True,'active_calls':1},'protection':{'phase':'ready'},'attempts':[]})
  return {'projects':projects,'requests':[],'providers':{},'release':{},'runtime_mode':'closed_test'}
 with patch('dashboard.snapshot',side_effect=snapshot):
  server,record=start_panel(b,0)
  try:
   env=dict(os.environ,CPA_SWITCH_FIXTURE_URL=json.loads(record.read_text())['url'])
   subprocess.run(['node',str(ROOT/'tests/account_switch_ui.cjs')],env=env,check=True)
   b.invoke.assert_not_called()
   assert not b.metadata.route('a')['disabled'] and not b.metadata.route('b').get('disabled',False)
   print('PASS: actual management handlers; persisted A/B isolation; no worker/provider calls')
  finally:server.shutdown();server.server_close()
