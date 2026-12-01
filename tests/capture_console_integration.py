"""Exercise the browser through the actual authenticated panel; no account calls."""
import http.client,json,os,subprocess,sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
from capture_console_test import CaptureTest,ROOT
from panel import start_panel
fixture=CaptureTest();fixture.setUp();fixture.broker.offline_only=True
try:
 fixture.fixture(large=True)
 projects=[{'slug':s,'label':'Fictional '+s.upper(),'container':s.upper(),'state':{'authorized':True},'protection':{'phase':'ready'},'overall_ready':True,'attempts':[]} for s in ('a','b')]
 snapshot={'projects':projects,'requests':[],'providers':{'claude':{'label':'Claude'}},'release':{'candidate':'capture-fixture'},'runtime_mode':'closed_test'}
 with patch('dashboard.snapshot',return_value=snapshot):
  server,record=start_panel(fixture.broker,0)
  try:
   port=server.server_port;c=http.client.HTTPConnection('127.0.0.1',port)
   for headers in ({},{'Origin':'http://127.0.0.1:'+str(port)},{'Origin':'http://foreign.invalid','X-Offline-View':server.token}):
    c.request('POST','/action',json.dumps({'action':'capture-list','slug':'a','offset':0}),headers);r=c.getresponse();assert r.status in (401,403);r.read()
   assert not fixture.calls;c.close()
   env=dict(os.environ,CPA_CAPTURE_TEST_STATE=str(fixture.states['A']/'capture-window.json'),CPA_CAPTURE_FIXTURE_URL=json.loads(record.read_text())['url'])
   subprocess.run(['node',str(ROOT/'tests/capture_console_ui.cjs')],env=env,check=True)
   assert all(p['op'] in ('list','set','export','export-original','export-bodies','prune') for _,p in fixture.calls)
   print('PASS: authentication/origin checks; no provider operations; actual encrypted-fixture sanitizer')
  finally:server.shutdown();server.server_close()
finally:fixture.tearDown()
