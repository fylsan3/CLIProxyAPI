"""Public desktop routing never exposes arbitrary loopback ports."""
import http.client,http.server,sys,threading,unittest
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from desktop_gateway import DesktopGateway

class Tests(unittest.TestCase):
 def setUp(self):
  class Backend(http.server.BaseHTTPRequestHandler):
   def do_GET(self):
    self.server.seen=(self.path,self.headers.get('Host'),self.headers.get('Origin'))
    self.send_response(200);self.send_header('Content-Length','2');self.end_headers();self.wfile.write(b'OK')
   def do_POST(self):self.do_GET()
   def log_message(self,*args):pass
  self.backend=http.server.ThreadingHTTPServer(('127.0.0.1',0),Backend)
  threading.Thread(target=self.backend.serve_forever,daemon=True).start()
  self.token='a'*40;self.relay=SimpleNamespace(token=self.token,closed=threading.Event(),authority='127.0.0.1:'+str(self.backend.server_port),server_address=self.backend.server_address)
  self.gateway=DesktopGateway('https://192.0.2.10:8979',0,{'A':self.relay},threading.RLock())
 def tearDown(self):
  self.gateway.close();self.backend.shutdown();self.backend.server_close()
 def request(self,path=None,origin=None,method='GET',host='192.0.2.10:8979'):
  c=http.client.HTTPConnection(*self.gateway.server_address,timeout=3)
  headers={'Host':host}
  if origin:headers['Origin']=origin
  c.request(method,path or '/desktop/'+self.token+'/desktop.html',headers=headers)
  r=c.getresponse();data=r.read();c.close();return r.status,data
 def test_routes_only_active_session_and_translates_origin(self):
  self.assertEqual(self.request(origin=self.gateway.origin),(200,b'OK'))
  self.assertEqual(self.backend.seen,('/'+self.token+'/desktop.html',self.relay.authority,'http://'+self.relay.authority))
 def test_unknown_closed_and_wrong_host_are_rejected(self):
  self.assertEqual(self.request('/desktop/'+'b'*40+'/desktop.html')[0],404)
  self.assertEqual(self.request(host='other.invalid')[0],404)
  self.relay.closed.set();self.assertEqual(self.request()[0],404)
 def test_cross_origin_and_restore_without_origin_are_rejected(self):
  self.assertEqual(self.request(origin='https://other.invalid')[0],404)
  p='/desktop/'+self.token+'/restore-browser'
  self.assertEqual(self.request(p,method='POST')[0],404)
  self.assertEqual(self.request(p,method='POST',origin=self.gateway.origin),(200,b'OK'))
 def test_no_arbitrary_port_or_traversal(self):
  for p in ['/desktop/3000/admin','/desktop/'+self.token+'/../api','/desktop/'+self.token+'/%2e%2e/admin']:
   self.assertEqual(self.request(p)[0],404)

if __name__=='__main__':unittest.main(verbosity=2)
