import json
import unittest
from unittest.mock import patch
from core.android_inputs import fingerprint
from gestione.check_android_version import check

class AndroidInputTests(unittest.TestCase):
    def test_web_versions_not_identity_but_native_and_offline_sources_are(self):
        files={"frontend/package.json":b'{"version":"4.64.0","dependencies":{"x":"1"}}',
               "frontend/package-lock.json":b'{"version":"4.64.0","packages":{"":{"version":"4.64.0"}}}',
               "frontend/src/app/core/config/version.ts":b'export const VERSION = "4.64.0";\nexport const ANDROID_VERSION = "4.62.0";',
               "frontend/src/app/features/life-counter/life-counter.component.html":b"original",
               "mobile/android/native/MainActivity.java":b"original"}
        def digest():return fingerprint(files,files.__getitem__)
        files["frontend/src/styles/02-layout-and-editor.css"]=b".studio-main.expanded{height:100dvh}\n.editor{color:red}"
        old=digest()
        for p in list(files):
            files[p]=files[p].replace(b"4.64.0",b"4.65.0")
        files["frontend/src/app/features/decks/editor/editor.component.html"]=b"web only"
        files["frontend/src/styles/02-layout-and-editor.css"]=b".studio-main.expanded{height:100dvh}\n.editor{color:blue}"
        self.assertEqual(old,digest())
        files["frontend/src/app/features/life-counter/life-counter.component.html"]=b"new"
        self.assertNotEqual(old,digest())
        files["frontend/src/app/features/life-counter/life-counter.component.html"]=b"original"
        files["mobile/android/native/MainActivity.java"]=b"new"
        self.assertNotEqual(old,digest())

    def test_ci_guard_requires_increment_on_change_and_rejects_downgrade(self):
        with patch("gestione.check_android_version.identity",side_effect=["a","b"]),patch("gestione.check_android_version.native_version",side_effect=["4.62.0","4.62.0"]):
            with self.assertRaisesRegex(ValueError,"senza incremento"):check("base","head")
        with patch("gestione.check_android_version.identity",side_effect=["a","b"]),patch("gestione.check_android_version.native_version",side_effect=["4.62.0","4.63.0"]):
            check("base","head")
        with patch("gestione.check_android_version.identity",side_effect=["a","a"]),patch("gestione.check_android_version.native_version",side_effect=["4.62.0","4.62.0"]):
            check("base","head")
        with patch("gestione.check_android_version.native_version",side_effect=["4.62.0","4.61.0"]):
            with self.assertRaisesRegex(ValueError,"diminuita"):check("base","head")
