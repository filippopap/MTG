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

    def test_dirty_checkout_does_not_select_candidate(self):
        from gestione import release_manager as release
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve()
            with patch.object(release,"git_command",side_effect=[str(root),"master"," M core/version.py"]) as git:
                self.assertIsNone(release.target_commit(root,download=True))
                self.assertEqual(git.call_count,3)

    def test_git_candidate_is_fetched_not_merged(self):
        from gestione import release_manager as release
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve()
            values=[str(root),"master","","old","https://github.com/filippopap/MTG.git","","new","","","old"]
            with patch.object(release,"git_command",side_effect=values) as git:
                self.assertEqual(release.target_commit(root,download=True),"new")
                self.assertIn("merge-base",str(git.call_args_list))
                self.assertNotIn("'merge',",str(git.call_args_list))

    def test_health_failure_rolls_back(self):
        from gestione import release_manager as release
        from unittest.mock import Mock
        previous=Path("previous");candidate=Path("candidate")
        start=Mock(side_effect=["new-child","old-child"]);stop=Mock()
        check=Mock(side_effect=[False,True])
        self.assertEqual(release.activate(previous,candidate,"running",start,stop,check),(previous,"old-child",False))
        self.assertEqual([x.args for x in stop.call_args_list],[("running",),("new-child",)])
        self.assertEqual([x.args for x in start.call_args_list],[(candidate,),(previous,)])

    def test_first_activation_failure_has_no_child_or_rollback(self):
        from gestione import release_manager as release
        from unittest.mock import Mock
        candidate=Path("candidate")
        start=Mock(return_value="stopped-child");stop=Mock()
        self.assertEqual(release.activate(None,candidate,None,start,stop,Mock(return_value=False)),(None,None,False))
        start.assert_called_once_with(candidate)
        self.assertEqual([x.args for x in stop.call_args_list],[(None,),("stopped-child",)])

    def test_successful_health_promotes(self):
        from gestione import release_manager as release
        from unittest.mock import Mock
        previous=Path("previous");candidate=Path("candidate")
        self.assertEqual(release.activate(previous,candidate,"running",Mock(return_value="new"),Mock(),Mock(return_value=True)),(candidate,"new",True))

    def test_gate_failure_never_marks_release_verified(self):
        from gestione import release_manager as release
        import zipfile
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);cache=root/"cache";commit="a"*40
            def git(*args):
                destination=next(a.split("=",1)[1] for a in args if str(a).startswith("--output="))
                with zipfile.ZipFile(destination,"w") as archive:archive.writestr("verify_release.py","raise RuntimeError('failed')")
                return ""
            with patch.object(release,"git_command",side_effect=git),patch.object(release,"run_logged",side_effect=[None,None,subprocess.CalledProcessError(1,"verify")]):
                with self.assertRaises(subprocess.CalledProcessError):release.stage(root,cache,commit)
            self.assertFalse((cache/"releases"/commit/"verified.json").exists())
            self.assertIn("VERIFICA INTERROTTA", (cache/"releases"/commit/"verify.log").read_text(encoding="utf-8"))
            self.assertFalse((cache/"releases"/commit/"app").exists())
            with patch.object(release,"git_command",side_effect=git),patch.object(release,"run_logged",side_effect=[None,None,subprocess.CalledProcessError(2,"verify")]):
                with self.assertRaises(subprocess.CalledProcessError):release.stage(root,cache,commit)
            self.assertIn("returned non-zero exit status 1", (cache/"releases"/commit/"verify.previous.log").read_text(encoding="utf-8"))
            self.assertFalse((cache/"releases"/commit/"verified.json").exists())

    def test_http_health_checks_real_endpoint_pid_and_version(self):
        from gestione import release_manager as release
        import json,threading
        from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
        from unittest.mock import Mock
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                assert self.path=="/api/health"
                self.send_response(200);self.end_headers()
                self.wfile.write(json.dumps({"status":"ok","pid":123,"version":"test"}).encode())
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        child=Mock(pid=123);child.poll.return_value=None
        try:
            self.assertTrue(release.health(child,server.server_port,"test",timeout=1))
            self.assertFalse(release.health(child,server.server_port,"wrong",timeout=.1))
            child.pid=456
            self.assertFalse(release.health(child,server.server_port,"test",timeout=.1))
        finally:
            server.shutdown();server.server_close();thread.join()

    def test_health_accepts_authenticated_worker_pid_but_not_unrelated_server(self):
        from gestione import release_manager as release
        import json,threading
        from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
        from unittest.mock import Mock
        from core.health_identity import CHALLENGE_HEADER, PROOF_HEADER, proof
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                signature=proof("a"*64,self.headers.get(CHALLENGE_HEADER))
                if signature:self.send_header(PROOF_HEADER,signature)
                self.end_headers()
                self.wfile.write(json.dumps({"status":"ok","pid":999,"version":"test"}).encode())
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        child=Mock(pid=123,health_token="a"*64);child.poll.return_value=None
        try:
            self.assertTrue(release.health(child,server.server_port,"test",timeout=1))
            self.assertFalse(release.health(child,server.server_port,"wrong",timeout=.1))
            child.health_token="b"*64
            self.assertFalse(release.health(child,server.server_port,"test",timeout=.1))
        finally:
            server.shutdown();server.server_close();thread.join()


if __name__=="__main__":
    unittest.main()
