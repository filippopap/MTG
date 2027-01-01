import tempfile,unittest,json,os,subprocess,sys,time
from pathlib import Path
from unittest.mock import patch,Mock
from core.android_distribution import latest, apk_path, version_code, build_status
from gestione.android_release import publish, atomic_json, AndroidBuildSupervisor, MARKER, assert_current, BuildCancelled, gradle_args, CompatibleRelease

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
    def test_android_worker_logging_under_legacy_windows_encoding(self):
        # Enter the real worker CLI before simulating a Unicode Capacitor log.
        script = """
import sys
from unittest.mock import patch
from gestione import android_release
from gestione.release_process import run_logged
def fake_build(*args):
    run_logged([sys.executable, "-c", "print(chr(0x2714) + ' Capacitor')"],
               label="Capacitor sync", cwd=None,
               env={"PYTHONIOENCODING":"utf-8", **{k:v for k,v in __import__("os").environ.items() if k != "PYTHONIOENCODING"}},
               timeout=15, emit=lambda line: print(line, flush=True))
with patch.object(android_release, "build", fake_build):
    android_release.main()
"""
        (self.data/MARKER).touch()
        result=subprocess.run([sys.executable,"-c",script,"--data-dir",str(self.data),
                               "--build",str(self.data),"--active-state",str(self.state)],
                              env=dict(os.environ,PYTHONIOENCODING="cp1252"),
                              capture_output=True,check=True,timeout=30)
        self.assertIn("✔ Capacitor", result.stdout.decode("utf-8"))
        self.assertIn("OK Capacitor sync", result.stdout.decode("utf-8"))
    def release(self, sha, web="4.63.0", android="4.62.0"):
        active=self.data/sha
        active.mkdir(exist_ok=True)
        atomic_json(active/"verified.json",{"version":web,"commit":sha})
        atomic_json(active/"app/mobile/android/package.json",{"version":android})
        return active

    def test_separate_native_version_reuses_published_apk(self):
        (self.data/MARKER).touch()
        self.assertTrue(publish(self.data,self.apk,self.sha,"4.62.0",self.state,self.cert))
        active=self.release(self.sha,web="4.63.0",android="4.62.0")
        builder=AndroidBuildSupervisor(self.data,self.state)
        with patch("gestione.android_release.subprocess.Popen") as popen:
            builder.tick(active);popen.assert_not_called()
            self.assertEqual(build_status(self.data,active/"app")["state"],"ready")
            new=self.release("b"*40,web="4.64.0",android="4.63.0")
            atomic_json(self.state,{"commit":new.name})
            child=Mock();child.poll.return_value=None;popen.return_value=child
            builder.tick(new);popen.assert_called_once()
            self.assertEqual(build_status(self.data,new/"app")["targetVersion"],"4.63.0")
            self.assertEqual(build_status(self.data,new/"app")["publishedVersion"],"4.62.0")

    def test_cancel_superceded_or_disabled_and_cache_flags(self):
        (self.data/MARKER).touch()
        assert_current(self.data,self.state,self.sha)
        atomic_json(self.state,{"commit":"c"*40})
        with self.assertRaises(BuildCancelled):assert_current(self.data,self.state,self.sha)
        atomic_json(self.state,{"commit":self.sha})
        (self.data/MARKER).unlink()
        with self.assertRaises(BuildCancelled):assert_current(self.data,self.state,self.sha)
        args=gradle_args(Path("gradlew"),Path("mobile"))
        self.assertIn("--daemon",args);self.assertIn("--build-cache",args)
        self.assertIn("--max-workers=2",args);self.assertNotIn("--no-daemon",args)

    def test_running_worker_accepts_only_equivalent_verified_releases(self):
        (self.data/MARKER).touch()
        first=self.release(self.sha)
        next_web=self.release("b"*40,web="4.65.0")
        def put(release,path,content):
            p=release/"app"/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content,encoding="utf-8")
        for release,web in ((first,"4.64.0"),(next_web,"4.65.0")):
            put(release,"frontend/src/app/core/config/version.ts",f'export const VERSION = "{web}";\nexport const ANDROID_VERSION = "4.62.0";')
            put(release,"frontend/package.json",json.dumps({"version":web,"dependencies":{"@angular/core":"20"}}))
            put(release,"frontend/src/app/features/life-counter/life-counter.component.ts","same offline code")
            put(release,"frontend/src/app/features/decks/editor/editor.component.ts",web)
        compatible=CompatibleRelease(first,self.state)
        atomic_json(self.state,{"commit":next_web.name})
        assert_current(self.data,self.state,self.sha,compatible)
        self.assertTrue(publish(self.data,self.apk,self.sha,"4.62.0",self.state,self.cert,compatible))
        self.assertEqual(latest(self.data)["commit"],self.sha)
        changed=self.release("d"*40,web="4.66.0")
        put(changed,"frontend/src/app/features/life-counter/life-counter.component.ts","changed offline code")
        atomic_json(self.state,{"commit":changed.name})
        with self.assertRaises(BuildCancelled):assert_current(self.data,self.state,self.sha,compatible)
        newer=self.release("e"*40,android="4.63.0")
        atomic_json(self.state,{"commit":newer.name})
        self.assertFalse(compatible())
        missing=self.release("f"*40)
        (missing/"verified.json").unlink()
        atomic_json(self.state,{"commit":missing.name})
        self.assertFalse(compatible())
        atomic_json(self.state,{"commit":next_web.name})
        (self.data/MARKER).unlink()
        with self.assertRaises(BuildCancelled):assert_current(self.data,self.state,self.sha,compatible)

    def test_retry_unchanged_target_does_not_restart_on_web_only_commit(self):
        (self.data/MARKER).touch()
        active=self.release(self.sha)
        builder=AndroidBuildSupervisor(self.data,self.state)
        with patch("gestione.android_release.subprocess.Popen") as popen:
            child=Mock();child.poll.return_value=None;popen.return_value=child
            builder.tick(active)
            same=self.release("b"*40,web="4.65.0")
            atomic_json(self.state,{"commit":same.name})
            builder.tick(same);self.assertEqual(popen.call_count,1)
            child.poll.return_value=1
            builder.tick(same);self.assertEqual(popen.call_count,1)
            newer=self.release("d"*40,android="4.63.0")
            atomic_json(self.state,{"commit":newer.name})
            child.poll.return_value=None
            builder.tick(newer);self.assertEqual(popen.call_count,2)

    def test_status_elapsed_and_stale(self):
        active=self.release(self.sha)
        (self.data/MARKER).touch()
        status=self.data/"android-release/status.json"
        now=time.time()
        atomic_json(status,{"state":"building","version":"4.62.0","phase":"Gradle","started":now-240,"updated":now})
        self.assertEqual(build_status(self.data,active/"app")["phase"],"Gradle")
        self.assertGreaterEqual(build_status(self.data,active/"app")["elapsedSeconds"],240)
        atomic_json(status,{"state":"building","version":"4.62.0","phase":"Gradle","started":now-500,"updated":now-240})
        self.assertEqual(build_status(self.data,active/"app")["state"],"interrupted")

    def test_background_optional_and_single_job(self):
        active=self.release(self.sha)
        builder=AndroidBuildSupervisor(self.data,self.state)
        with patch("gestione.android_release.subprocess.Popen") as popen:
            builder.tick(active);popen.assert_not_called()
            (self.data/MARKER).touch();child=Mock();child.poll.return_value=None;popen.return_value=child
            builder.tick(active);builder.tick(active);self.assertEqual(popen.call_count,1)
            self.assertEqual(builder.retained_commit(),self.sha)
            self.assertEqual(popen.call_args.kwargs["env"]["PYTHONIOENCODING"],"utf-8")
            child.poll.return_value=1;builder.tick(active);self.assertEqual(popen.call_count,1)
            self.assertEqual(builder.retained_commit(),"")
            new=self.release("b"*40,web="4.64.0",android="4.63.0")
            atomic_json(self.state,{"commit":new.name})
            child.poll.return_value=None
            builder.tick(new)
            self.assertEqual(popen.call_count,2)
