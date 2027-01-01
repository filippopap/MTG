"""Integration: exercise actual Waitress worker through the real venv launcher."""
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
import venv
from unittest.mock import patch

from auto_restart import ROOT, launch_child, stop_child
from gestione.release_manager import health, python_path
from core.version import VERSION
from server_host import ServerSettings, save_settings
from webapp.server import credential


class SupervisedStartTests(unittest.TestCase):
    def test_real_worker_health_using_venv(self):
        with tempfile.TemporaryDirectory(prefix="mtg-start-") as tmp:
            root=Path(tmp)
            data=root/"data"
            data.mkdir()
            (data/"web_auth.json").write_text(json.dumps(credential("integration test password")),encoding="utf-8")
            # Binding a port dynamically avoids disturbing an existing real server.
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                port=sock.getsockname()[1]
            save_settings(data/"server-config.json",ServerSettings(port=port))
            python=sys.executable
            # CI installs the Python dependencies globally. Create a real venv
            # redirector there; staged releases already run in their own venv.
            if sys.prefix==sys.base_prefix:
                venv.EnvBuilder(system_site_packages=True,with_pip=False).create(root/"venv")
                python=str(python_path(root))
            with patch.dict(os.environ,{"MTG_AUTO_BRACKET":"0"}):
                child=launch_child(ROOT,data,"managed",ROOT/"web_dist",python)
                try:
                    if not health(child,port,VERSION,timeout=35):
                        log=data/"server-logs"/"server.log"
                        self.fail(log.read_text(encoding="utf-8") if log.exists() else f"Worker exit={child.poll()}")
                    self.assertIsNone(child.poll())
                finally:
                    stop_child(child)
            self.assertIsNotNone(child.poll())


if __name__=="__main__":
    unittest.main()
