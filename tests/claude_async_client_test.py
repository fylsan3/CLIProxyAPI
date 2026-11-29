import contextlib,io,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'examples'))
import claude_code_async_client as sample
from claude_code_client import APIError

class Tests(unittest.TestCase):
    def test_resume_only_retries_queries(self):
        client=sample.ClaudeTasksClient('http://127.0.0.1:1','fictional')
        with patch.object(client,'status',side_effect=[APIError(503,{}),OSError('offline'),{'finished':True,'cleanup_complete':True}]) as status,patch.object(client,'result',return_value={'result':{'result':'OK'}}),patch.object(client,'submit') as submit:
            self.assertEqual(client.wait('a'*32,seconds=1,interval=.001)['result']['result'],'OK');self.assertEqual(status.call_count,3);submit.assert_not_called()
    def test_missing_ID_is_not_cleanup_or_resubmission(self):
        client=sample.ClaudeTasksClient('http://127.0.0.1:1','fictional')
        with patch.object(client,'status',side_effect=APIError(404,{})),patch.object(client,'submit') as submit:
            with self.assertRaises(APIError):client.wait('a'*32,seconds=1,interval=.001)
            submit.assert_not_called()
    def test_save_and_resume_without_key_in_file_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,{'CPA_URL':'http://127.0.0.1:1','CPA_API_KEY':'fictional-key'}),patch.object(sample,'ClaudeTasksClient') as factory,contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            path=Path(folder)/'task.id';client=factory.return_value;client.submit.return_value={'id':'a'*32};client.wait.return_value={'finished':True,'cleanup_complete':True}
            with patch.object(sys,'argv',['client','submit','--account','a','--message','hello','--save-id',str(path)]):self.assertEqual(sample.main(),0)
            self.assertEqual(path.read_text().strip(),'a'*32);self.assertEqual(path.stat().st_mode&0o777,0o600)
            with patch.object(sys,'argv',['client','resume','--id-file',str(path)]):self.assertEqual(sample.main(),0)
            client.wait.assert_called_once_with('a'*32)
            with patch.object(sys,'argv',['client','submit','--account','a','--message','hello','--save-id',str(path)]):
                with self.assertRaises(SystemExit):sample.main()
            self.assertEqual(client.submit.call_count,1)
if __name__=='__main__':unittest.main(verbosity=2)
