import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch,Mock
from core.android_distribution import latest, apk_path, version_code
from gestione.android_release import publish, atomic_json, AndroidBuildSupervisor, MARKER

class AndroidReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.data=Path(self.temp.name)
        self.state=self.data/"active.json"
        self.sha="a"*40
        self.cert="c"*64
        self.apk=self.data/"fixture.apk"
        self.apk.write_bytes(b"synthetic test content (not a real APK)")
        atomic_json(self.state,{"commit":self.sha})
    def tearDown(self):self.temp.cleanup()
    def test_publication_requires_enabled_active_release_and_monotonic_version(self):
        self.assertFalse(publish(self.data,self.apk,self.sha,"4.58.0",self.state,self.cert))
        (self.data/MARKER).touch()
        self.assertFalse(publish(self.data,self.apk,"b"*40,"4.58.0",self.state,self.cert))
        self.assertTrue(publish(self.data,self.apk,self.sha,"4.58.0",self.state,self.cert))
        old=latest(self.data)
        self.assertEqual(old["versionCode"],4058000)
        self.assertEqual(apk_path(self.data,old["sha256"]).read_bytes(),self.apk.read_bytes())
        self.assertFalse(publish(self.data,self.apk,self.sha,"4.57.0",self.state,self.cert))
        with self.assertRaises(RuntimeError):publish(self.data,self.apk,self.sha,"4.59.0",self.state,"d"*64)
        self.assertEqual(latest(self.data),old)
        self.assertIsNone(latest(self.data/"elsewhere"))
    def test_invalid_metadata_and_path(self):
        with self.assertRaises(ValueError):apk_path(self.data,"../signing/password.txt")
        (self.data/MARKER).touch()
        self.assertTrue(publish(self.data,self.apk,self.sha,"4.58.0",self.state,self.cert))
        old=latest(self.data)
        apk_path(self.data,old["sha256"]).unlink()
        self.assertIsNone(latest(self.data))
    def test_background_optional_and_single_job(self):
        active=self.data/self.sha
        active.mkdir();atomic_json(active/"verified.json",{"version":"4.58.0","commit":self.sha})
        builder=AndroidBuildSupervisor(self.data,self.state)
        with patch("gestione.android_release.subprocess.Popen") as popen:
            builder.tick(active);popen.assert_not_called()
            (self.data/MARKER).touch();child=Mock();child.poll.return_value=None;popen.return_value=child
            builder.tick(active);builder.tick(active);self.assertEqual(popen.call_count,1)
            self.assertEqual(builder.retained_commit(),self.sha)
            child.poll.return_value=1;builder.tick(active);self.assertEqual(popen.call_count,1)
            self.assertEqual(builder.retained_commit(),"")
