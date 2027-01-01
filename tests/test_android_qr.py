import unittest
from unittest.mock import patch
from core.android_distribution import INSTALL_PATH, phone_origin, qr_png
from desktop.android_download import available_release
from PIL import Image

class AndroidQRTests(unittest.TestCase):
    def test_address_validation(self):
        for value in ("https://studio.example.ts.net/","http://192.168.1.25:8000","http://[fd00::2]:8000"):
            self.assertEqual(phone_origin(value),value.rstrip("/"))
        for value in ("http://localhost:8000","http://127.0.0.1","http://[::1]","http://0.0.0.0","https://user:pass@example.com","https://example.com/a","https://example.com/?secret=x","file:///tmp/x"):
            with self.subTest(value=value),self.assertRaises(ValueError):phone_origin(value)

    def test_qr_contains_stable_network_download(self):
        import qrcode
        original=qrcode.QRCode.add_data
        with patch("qrcode.QRCode.add_data",autospec=True,side_effect=original) as add:
            stream=qr_png("https://studio.example.ts.net")
            self.assertEqual(add.call_args.args[1],"https://studio.example.ts.net"+INSTALL_PATH)
            with Image.open(stream) as image:
                self.assertEqual(image.format,"PNG")
                self.assertGreater(image.width,200)

    def test_desktop_checks_release_without_downloading(self):
        import json, io
        payload={"available":True,"appId":"it.mtgdeckstudio.app","sha256":"a"*64,"version":"4.61.0","versionCode":4061000}
        with patch("desktop.android_download.urlopen",return_value=io.BytesIO(json.dumps(payload).encode())) as opened:
            self.assertEqual(available_release("https://studio.example.ts.net"),payload)
            opened.assert_called_once_with("https://studio.example.ts.net/api/android/latest",timeout=8)
        with patch("desktop.android_download.urlopen",return_value=io.BytesIO(b'{"available":false}')):
            self.assertIsNone(available_release("https://studio.example.ts.net"))
