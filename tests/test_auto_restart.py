import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import auto_restart as watcher


class AutoRestartTests(unittest.TestCase):
    def test_snapshot_only_watches_application(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for name in ("core/version.py", "frontend/src/main.ts", "frontend/package-lock.json",
                         "web_dist/index.html", "core/__pycache__/x.pyc", "frontend/node_modules/x.js",
                         "studio.sqlite3", "server-logs/server.log", "requirements.txt"):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("test")
            before = watcher.snapshot(root)
            self.assertEqual(set(before), {"core/version.py", "frontend/src/main.ts", "frontend/package-lock.json",
                                           "web_dist/index.html", "requirements.txt"})
            (root / "studio.sqlite3").write_text("new data")
            (root / "core/version.py").write_text("updated version")
            self.assertEqual(watcher.changes(before, watcher.snapshot(root)), {"core/version.py"})

    def test_git_does_not_touch_dirty_tree(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            values = [str(root), "master", "https://github.com/filippopap/MTG.git", " M core/version.py"]
            with patch.object(watcher, "find_exe", return_value="git"), patch.object(watcher, "run_checked") as run:
                run.side_effect = [subprocess.CompletedProcess([], 0, stdout=x) for x in values]
                self.assertFalse(watcher.sync_git(root))
                self.assertEqual(run.call_count, 4)
                self.assertNotIn("fetch", str(run.call_args_list))

    def test_git_uses_fast_forward_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            values = [str(root), "master", "https://github.com/filippopap/MTG.git", "", "",
                      "old", "new", "", ""]
            with patch.object(watcher, "find_exe", return_value="git"), patch.object(watcher, "run_checked") as run:
                run.side_effect = [subprocess.CompletedProcess([], 0, stdout=x) for x in values]
                self.assertTrue(watcher.sync_git(root))
                self.assertEqual(run.call_args.args[0], ["git", "merge", "--ff-only", "FETCH_HEAD"])

    @unittest.skipIf(os.name == "nt", "Integration test of the POSIX signal path")
    def test_real_child_restarts_once_after_two_edits(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "app"
            data = Path(temp) / "data"
            root.mkdir()
            data.mkdir()
            (root / "web_dist").mkdir()
            (root / "web_dist/index.html").write_text("Test")
            (root / "core").mkdir()
            (root / "core/version.py").write_text("VERSION=1")
            marker = data / "starts.txt"
            (root / "web_server.py").write_text(
                "import time\n"
                f"with open({str(marker)!r},'a') as f: f.write('start\\n')\n"
                "while True: time.sleep(0.1)\n"
            )
            code = ("from auto_restart import supervise; from pathlib import Path; "
                    f"supervise(Path({str(data)!r}), 'lan', root=Path({str(root)!r}), interval=.2)")
            process = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL)
            def wait_for(count):
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline:
                    if marker.exists() and len(marker.read_text().splitlines()) >= count:
                        return
                    time.sleep(.1)
                self.fail(f"Expected {count} starts")
            try:
                wait_for(1)
                (root / "core/version.py").write_text("VERSION=2")
                (root / "core/other.py").write_text("a=1")
                wait_for(2)
                time.sleep(.6)
                self.assertEqual(marker.read_text().splitlines(), ["start", "start"])
                (data / "studio.sqlite3").write_text("data")
                time.sleep(.5)
                self.assertEqual(marker.read_text().splitlines(), ["start", "start"])
            finally:
                process.send_signal(__import__("signal").SIGINT)
                process.wait(timeout=15)


if __name__ == "__main__":
    unittest.main()
