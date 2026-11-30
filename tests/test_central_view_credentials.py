"""Local mocks only: user-chosen management keys and original generated keys."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch,MagicMock
from central_view import central_request,merge_central

class CentralViewCredentialTest(unittest.TestCase):
 def call(self,key,port=8318):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'view.json';p.write_text(json.dumps({'port':port,'key':key}))
   with patch('central_view.http.client.HTTPConnection') as http:
    response=MagicMock(status=200);response.read.return_value=b'{"started":true,"accounts":[]}'
    http.return_value.getresponse.return_value=response
    result=central_request(p,'pool',{})
    self.assertEqual(http.call_args.args,('127.0.0.1',port))
    self.assertEqual(http.return_value.request.call_args.args[3]['Authorization'],'Bearer '+key)
    return result
 def test_user_password_and_generated_key(self):
  for key in ['fictional-password','x'*48]:
   with self.subTest(length=len(key)):self.assertEqual(self.call(key)[0],200)
 def test_invalid_keys_rejected_before_network(self):
  for key in ['',None,123,'bad\r\nInjected: 1','bad\x00key','x'*4097]:
   with self.subTest(key_type=type(key).__name__):
    with self.assertRaises(ValueError):self.call(key)
 def test_invalid_ports(self):
  for port in [True,0,65536,'8318']:
   with self.assertRaises(ValueError):self.call('fictional-password',port)
 def test_ready_projection(self):
  result=merge_central({'projects':[{'slug':'fictional-a','ready':True}]},{'started':True,'accounts':[{'slug':'fictional-a','dispatch':{'eligible':True,'reason':'eligible'}}]})
  self.assertTrue(result['projects'][0]['overall_ready'])
if __name__=='__main__':unittest.main()
