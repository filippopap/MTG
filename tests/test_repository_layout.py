"""Compatibility of source-only layout with already-installed supervisors."""
import importlib
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch
from gestione import auto_restart, verify_release

ROOT = Path(__file__).resolve().parents[1]


class RepositoryLayoutTests(unittest.TestCase):
    def test_existing_daemon_and_scheduled_task_import_compatibility(self):
        for name in ("auto_restart", "server_host", "server_admin", "verify_release"):
            with self.subTest(name=name):
                self.assertIs(importlib.import_module(name),
                              importlib.import_module("gestione." + name))
        self.assertEqual(auto_restart.ROOT, ROOT)
        self.assertEqual(verify_release.ROOT, ROOT)
        for name in ("requirements.txt", "requirements-web.txt", "web_server.py",
                     "server_host.py", "verify_release.py"):
            self.assertTrue((ROOT / name).is_file(), name)

    def test_canonical_management_layout(self):
        # A stale ignored __pycache__ directory may survive git pull on Windows.
        old = ROOT / "gestine"
        self.assertFalse(any(p.is_file() for p in old.iterdir() if p.suffix in (".py", ".bat")) if old.exists() else False)
        for name in ("release_manager", "release_process", "studio_launcher", "spellbook_catalog"):
            self.assertFalse((ROOT / (name + ".py")).exists())
            self.assertTrue((ROOT / "gestione" / (name + ".py")).is_file())
            importlib.import_module("gestione." + name)
        for name in ("AvviaWeb.bat", "ConfiguraAggiornamentiAutomatici.bat", "AvviaServerWindows.bat",
                     "InstallaGenerazioneAPK.bat", "ConfiguraEmailBug.bat"):
            self.assertTrue((ROOT / "gestione" / name).is_file())

    def test_older_daemon_can_call_candidate_verify_entrypoint(self):
        with patch.object(verify_release, "main") as main:
            runpy.run_path(str(ROOT / "verify_release.py"), run_name="__main__")
        main.assert_called_once_with()

    def test_existing_windows_task_can_call_host_entrypoint(self):
        from gestione import server_host
        with patch.object(server_host, "main") as main:
            runpy.run_path(str(ROOT / "server_host.py"), run_name="__main__")
        main.assert_called_once_with()

    def test_no_build_in_checkout(self):
        with tempfile.TemporaryDirectory() as temp:
            checkout = Path(temp)
            (checkout / ".git").mkdir()
            with patch.object(verify_release, "run_logged") as execute:
                with self.assertRaises(RuntimeError):
                    verify_release.verify(checkout)
                execute.assert_not_called()

    def test_candidate_gate_does_not_skip_build_python_or_chromium(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(verify_release.shutil, "which", side_effect=lambda name: name), \
                 patch.object(verify_release, "run_logged") as execute:
                verify_release.verify(root)
            commands = [tuple(call.args[0]) for call in execute.call_args_list]
            self.assertEqual(sum(cmd[1:] == ("run", "build") for cmd in commands), 1)
            self.assertTrue(any("unittest" in cmd for cmd in commands))
            self.assertTrue(any(str(cmd[-1]).endswith("test_angular_router_browser.py") for cmd in commands))
            self.assertTrue(any(str(cmd[-1]).endswith("test_editor_features_browser.py") for cmd in commands))

    def test_ignore_generated_files_and_windows_managed_install(self):
        self.assertIn("/web_dist/", (ROOT / ".gitignore").read_text())
        script = (ROOT / "gestione/windows/server.ps1").read_text()
        self.assertIn('Join-Path $Root "server_host.py"', script)
        self.assertIn('Join-Path $Root ".git"', script)
        self.assertNotIn('Test-Path (Join-Path $Root "web_dist', script)
        self.assertTrue((ROOT / "gestione/ConfiguraAggiornamentiAutomatici.bat").is_file())
