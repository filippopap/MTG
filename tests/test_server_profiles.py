import json, tempfile, unittest, os
from pathlib import Path
from unittest.mock import patch, Mock
from core.runtime import PROFILE_CHOICES, WEB_PROFILES, SERVER_LITE, SERVER_PERFORMANCE, STANDARD
from core.catalog import DB
from server_host import ServerSettings, load_settings, save_settings, main as host_main
from webapp.server import create_app, main, credential

class ServerProfiles(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        (self.root/'web_auth.json').write_text(json.dumps(credential("secure test password")))
    def tearDown(self):self.temp.cleanup()
    def test_four_profiles_and_alias(self):
        self.assertEqual(PROFILE_CHOICES,("desktop","web-standard","server-lite","server-performance"))
        self.assertIs(WEB_PROFILES["raspberry-pi"],SERVER_LITE)
        self.assertLess(SERVER_LITE.threads,STANDARD.threads)
        self.assertGreater(SERVER_PERFORMANCE.threads,STANDARD.threads)
        self.assertTrue(SERVER_PERFORMANCE.private)
    def test_settings_roundtrip(self):
        p=self.root/'server-config.json'
        self.assertEqual(load_settings(p),ServerSettings())
        s=ServerSettings("server-performance",8081,"pc.name.ts.net")
        save_settings(p,s)
        self.assertEqual(load_settings(p),s)
        self.assertEqual(s.url,"https://pc.name.ts.net")
        self.assertIn("--https-proxy",s.args(self.root))
        self.assertIn("--local-http",ServerSettings().args(self.root))
        for bad in ("http://pc.ts.net","evil.example","a.ts.net/path"):
            with self.assertRaises(ValueError):ServerSettings(remote_host=bad)
        with self.assertRaises(ValueError):ServerSettings(port=0)
    def test_managed_config_preserves_and_validates(self):
        path=self.root/'server-config.json'
        save_settings(path,ServerSettings("server-lite",8123,"pc.name.ts.net"))
        host_main(["--data-dir",str(self.root),"configure","--profile","server-performance"])
        self.assertEqual(load_settings(path),ServerSettings("server-performance",8123,"pc.name.ts.net"))
    def test_cli_profiles_bind_loopback(self):
        for name,profile in [("web-standard",STANDARD),("server-lite",SERVER_LITE),("server-performance",SERVER_PERFORMANCE)]:
            with self.subTest(name=name),patch("waitress.serve") as serve,patch("webapp.server.create_app") as app:
                main(["--profile",name,"--data-dir",str(self.root),"--local-http"])
                self.assertEqual(serve.call_args.kwargs["host"],"127.0.0.1")
                self.assertEqual(serve.call_args.kwargs["threads"],profile.threads)
                self.assertEqual(app.call_args.kwargs["allow_guests"],not profile.private)
                self.assertFalse(app.call_args.kwargs["secure"])
    def test_remote_profile_secure(self):
        with patch("waitress.serve") as serve,patch("webapp.server.create_app") as app:
            main(["--profile","server-performance","--data-dir",str(self.root),"--https-proxy","--allowed-host","pc.name.ts.net"])
            self.assertTrue(app.call_args.kwargs["secure"])
            self.assertIn("pc.name.ts.net",app.call_args.kwargs["allowed_hosts"])
            self.assertFalse(app.call_args.kwargs["allow_registration"])
        with self.assertRaises(SystemExit):
            main(["--profile","server-lite","--local-http","--listen-host","0.0.0.0"])
    def test_private_performance_auth(self):
        app=create_app(DB(self.root/"studio.sqlite3"),credential("secure test password"),auto_bracket=False,api=Mock(),profile=SERVER_PERFORMANCE,allow_guests=False,allow_registration=False)
        try:
            with app.test_client() as c:
                self.assertEqual(c.get("/api/session").json["profile"],"server-performance")
                self.assertEqual(c.get("/api/decks").status_code,401)
                self.assertEqual(c.post("/api/login",json={"password":"secure test password"},headers={"X-MTG-Request":"1"}).status_code,200)
                status=c.get("/api/server/status").json
                self.assertEqual(status["threads"],12)
                self.assertEqual(status["android"]["state"],"disabled")
                self.assertIsNotNone(status["android"]["targetVersion"])
        finally:app.extensions["studio_preview"].shutdown()
    def test_managed_launch_forces_private(self):
        with patch.dict(os.environ,{"MTG_ALLOW_GUESTS":"1","MTG_ALLOW_REGISTRATION":"1","MTG_ALLOWED_HOSTS":"unwanted"}),patch("webapp.server.main") as launch:
            host_main(["--data-dir",str(self.root),"run"])
            self.assertEqual(os.environ["MTG_ALLOW_GUESTS"],"0")
            self.assertNotIn("MTG_ALLOWED_HOSTS",os.environ)
            self.assertIn("--local-http",launch.call_args.args[0])
