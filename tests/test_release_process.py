import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from gestione.release_process import run_logged
from gestione.release_manager import dependency_env


class ReleaseProcessTests(unittest.TestCase):
    def run_script(self, script, output, timeout=5, heartbeat=.1):
        run_logged([sys.executable, "-u", "-c", script], label="test",
                   cwd=Path.cwd(), env=os.environ.copy(), timeout=timeout,
                   heartbeat=heartbeat, emit=output.append)

    def test_output_heartbeat_and_success(self):
        output = []
        self.run_script("import time; print('prima'); time.sleep(.35); print('dopo')", output)
        self.assertIn("prima", output)
        self.assertIn("dopo", output)
        self.assertTrue(any(line.startswith("IN CORSO") for line in output))
        self.assertTrue(output[-1].startswith("OK test"))
        self.assertLess(output.index("prima"), output.index("dopo"))

    def test_timeout_preserves_output_and_reports_failure(self):
        output = []
        with self.assertRaises(subprocess.TimeoutExpired):
            self.run_script("import time; print('pronto'); time.sleep(20)", output, timeout=2)
        self.assertIn("pronto", output)
        self.assertTrue(any(line.startswith("TIMEOUT test") for line in output))
        self.assertFalse(any(line.startswith("OK test") for line in output))

    def test_cooperative_cancel_terminates_process(self):
        output=[]
        def cancel():
            if "pronto" in output:raise InterruptedError("release superata")
        with self.assertRaises(InterruptedError):
            run_logged([sys.executable,"-u","-c","import time; print('pronto'); time.sleep(20)"],label="test",cwd=Path.cwd(),env=os.environ.copy(),timeout=10,emit=output.append,cancel=cancel)
        self.assertNotIn("OK test",output)

    def test_nonzero_preserves_stderr(self):
        output = []
        with self.assertRaises(subprocess.CalledProcessError) as fail:
            self.run_script("import sys; print('errore',file=sys.stderr); sys.exit(7)", output)
        self.assertEqual(fail.exception.returncode, 7)
        self.assertIn("errore", output)
        self.assertTrue(output[-1].startswith("ERRORE test"))

    def test_verifier_redirected_legacy_console_uses_utf8(self):
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        result = subprocess.run(
            [sys.executable, "-c", "from verify_release import configure_utf8_output; configure_utf8_output(); print(chr(0x276f) + ' Angular')"],
            cwd=Path.cwd(), env=env, capture_output=True, check=True, timeout=15,
        )
        self.assertIn("❯ Angular", result.stdout.decode("utf-8"))

    def test_shared_download_cache_but_no_pythonpath(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"PYTHONPATH":"unsafe"}, clear=True):
            cache = Path(tmp)
            first = dependency_env(cache)
            second = dependency_env(cache)
            self.assertEqual(first["PIP_CACHE_DIR"], second["PIP_CACHE_DIR"])
            self.assertEqual(first["npm_config_cache"], second["npm_config_cache"])
            self.assertEqual(first["PIP_CACHE_DIR"], str(cache/"downloads"/"pip"))
            self.assertNotIn("PYTHONPATH", first)
            self.assertEqual(first["PIP_NO_INPUT"], "1")
            self.assertTrue((cache/"downloads").is_dir())

    def test_existing_cache_override_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"PIP_CACHE_DIR":"pip-user","npm_config_cache":"npm-user"}, clear=True):
            env = dependency_env(Path(tmp))
            self.assertEqual(env["PIP_CACHE_DIR"], "pip-user")
            self.assertEqual(env["npm_config_cache"], "npm-user")

    def test_uppercase_npm_cache_override_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"NPM_CONFIG_CACHE":"npm-windows"}, clear=True):
            env = dependency_env(Path(tmp))
            self.assertEqual(env["npm_config_cache"], "npm-windows")
            self.assertEqual([key for key in env if key.casefold()=="npm_config_cache"], ["npm_config_cache"])


if __name__ == "__main__":
    unittest.main()
