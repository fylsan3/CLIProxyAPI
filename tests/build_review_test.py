"""Exercise packaging reminders without compiling, contacting accounts or deploying."""
import contextlib,io,json,runpy,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
import build,build_inputs

class ReminderReached(Exception):pass

class BuildReviewTests(unittest.TestCase):
    def test_each_invocation_has_its_own_pending_record_and_never_edits_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'src/internal/accountheaders/policy.go'
            source.parent.mkdir(parents=True);source.write_text('fictional input')
            with contextlib.redirect_stdout(io.StringIO()) as output:
                first=build_inputs.remind_linked_review(root,'fixture')
                second=build_inputs.remind_linked_review(root,'fixture')
            self.assertEqual(source.read_text(),'fictional input')
            self.assertEqual(len(list((root/'evidence/build-reviews').glob('*.json'))),2)
            for report in (first,second):
                self.assertEqual(report['verification_status'],'pending')
                self.assertEqual(set(report['groups']),{'oauth_headers','go_executor_headers','cc_version'})
                self.assertTrue(report['reminder_triggered'])
                self.assertEqual(set(report['mandatory_checks']),{'model_overrides','oauth_exchange_refresh','profile_roles','usage','final_transport','cc_version'})
                self.assertTrue(all(x['status']=='pending' for x in report['mandatory_checks'].values()))
                for item in report['mandatory_checks'].values():
                    self.assertTrue(all(p in report['input_sha256'] for p in item['files']))
            self.assertEqual(output.getvalue().count('[打包必查]'),2)
            source.write_text('changed fictional input')
            with contextlib.redirect_stdout(io.StringIO()):third=build_inputs.remind_linked_review(root,'fixture')
            self.assertNotEqual(first['input_sha256'][str(source.relative_to(root))],third['input_sha256'][str(source.relative_to(root))])

    def test_merge_upgrade_push_entrypoints_only_record_review(self):
        for entry in ['merge','upgrade','push']:
            with self.subTest(entry=entry),patch.object(sys,'argv',['build_inputs.py','--review-entry',entry]), \
                 patch.object(Path,'mkdir'),patch.object(Path,'write_text') as write, \
                 contextlib.redirect_stdout(io.StringIO()):
                runpy.run_path(str(ROOT/'build_inputs.py'),run_name='__main__')
                record=json.loads(write.call_args.args[0])
                self.assertEqual(record['entry'],entry)
                self.assertEqual(record['verification_status'],'pending')
                self.assertEqual(len(record['mandatory_checks']),6)

    def test_all_build_functions_trigger_before_build_work(self):
        for entry,operation in [('build:full',lambda:build.build()),('build:compile-only',lambda:build.build(False)),('build:control-only',build.build_control),('build:capture-only',build.build_capture)]:
            with self.subTest(entry=entry),patch.object(build_inputs,'remind_linked_review',side_effect=ReminderReached) as reminder:
                with self.assertRaises(ReminderReached):operation()
                reminder.assert_called_once_with(ROOT,entry)

    def test_compatibility_and_ui_entrypoints_are_covered(self):
        for name in ['build_central.py','build_worker_image.py','build_image.py','build_config.py','build_header_fixture.py','build_page.py']:
            with self.subTest(entry=name),patch.object(build_inputs,'remind_linked_review',side_effect=ReminderReached) as reminder:
                with self.assertRaises(ReminderReached):runpy.run_path(str(ROOT/name),run_name='__main__')
                reminder.assert_called_once_with(ROOT,'build:management-page' if name=='build_page.py' else 'build:full')

if __name__=='__main__':unittest.main(verbosity=2)
