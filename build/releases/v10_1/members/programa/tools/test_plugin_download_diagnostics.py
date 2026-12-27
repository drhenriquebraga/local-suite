"""Safe failure evidence: synthetic resources only, no external network or installer process."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'app'))
import radai_plugin_setup as WORKER


class DownloadEvidence(unittest.TestCase):
    def worker(self,runner):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name);transaction='a'*32
        plan=root/'Plugins/NEURO RT/staging/external'/transaction/'plan.json';plan.parent.mkdir(parents=True)
        raw=json.dumps({'schema':WORKER.SCHEMA,'plugin_id':'neuro-rt','transaction_id':transaction,'nonce':'b'*64,'old_pid':12345,'port':8777,'suite_root':str(root),'python':sys.executable,'payload':{}}).encode()
        plan.write_bytes(raw)
        result=WORKER.run_worker(plan,hashlib.sha256(raw).hexdigest(),43210,runner=runner,wait_old=lambda *args:True,reopen=lambda *args:True)
        self.assertEqual(result,1)
        return json.loads((plan.parent/'result.json').read_bytes()),(plan.parent/'progress.log').read_text(encoding='utf8')

    def test_worker_persists_safe_fields_and_never_raw_exception_or_url(self):
        def runner(plan,progress):
            error=ValueError('secret path https://private.invalid/token')
            error.error_code='DOWNLOAD_FAILED';error.error_component='MRI_GBM';error.error_phase='DOWNLOAD';error.error_reason='HTTP_403'
            raise error
        result,log=self.worker(runner)
        self.assertEqual(result['error_code'],'DOWNLOAD_FAILED')
        self.assertEqual(result['error_component'],'MRI_GBM')
        self.assertEqual(result['error_phase'],'DOWNLOAD')
        self.assertEqual(result['error_reason'],'HTTP_403')
        self.assertTrue(result['reopened'])
        self.assertNotIn('secret',json.dumps(result)+log)
        self.assertNotIn('https:',json.dumps(result)+log)

    def test_worker_keeps_last_component_when_sdk_has_no_typed_diagnostics(self):
        def runner(plan,progress):
            progress({'stage':'resources','resource_stage':'downloading','component':'MRI_Meningioma'})
            raise OSError('secret path')
        result,log=self.worker(runner)
        self.assertEqual(result['error_component'],'MRI_Meningioma')
        self.assertEqual(result['error_phase'],'DOWNLOADING')
        self.assertEqual(result['error_reason'],'IO_ERROR')
        self.assertNotIn('secret',json.dumps(result)+log)

    def test_worker_rejects_urls_or_arbitrary_text_in_diagnostic_fields(self):
        def runner(plan,progress):
            error=ValueError('private token')
            error.error_component='https://private.invalid/secret';error.error_phase='private/path';error.error_reason='PRIVATE_SECRET'
            raise error
        result,log=self.worker(runner)
        self.assertNotIn('error_component',result)
        self.assertNotIn('error_phase',result)
        self.assertEqual(result['error_reason'],'VALIDATION_FAILED')
        self.assertNotIn('private',json.dumps(result)+log)

    def test_upload_cleanup_never_removes_the_original_bundle(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'suite';original=Path(temp)/'original.zip'
            copy=root/'Plugins/NEURO RT/staging/local-setup/setup-synthetic/setup.zip'
            copy.parent.mkdir(parents=True)
            for path in (original,copy):
                path.write_bytes(b'SYNTHETIC')
                WORKER._cleanup_uploaded_source(root,'neuro-rt',{'path':str(path)})
            self.assertTrue(original.exists())
            self.assertFalse(copy.parent.exists())


if __name__=='__main__':unittest.main(verbosity=2)
