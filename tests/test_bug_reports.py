import base64, io, unittest
from unittest.mock import patch, MagicMock

from PIL import Image
from services import bug_reports as reports

class BugReportTests(unittest.TestCase):
    def test_attachment_validated_and_recoded(self):
        image=Image.new("RGB",(2000,1000),"red")
        raw=io.BytesIO();image.save(raw,format="PNG")
        data="data:image/png;base64,"+base64.b64encode(raw.getvalue()).decode()
        with Image.open(io.BytesIO(reports.prepare_image(data))) as result:
            self.assertEqual(result.format,"JPEG")
            self.assertEqual(result.size,(1600,800))
            self.assertNotIn("exif",result.info)
        for invalid in ("data:image/svg+xml;base64,AAAA","data:image/png;base64,AAAA","x"*(4*reports.MAX_IMAGE//3+129)):
            with self.assertRaises(ValueError): reports.prepare_image(invalid)
    def test_report_and_fixed_recipient(self):
        report=reports.prepare_report({"title":"Crash","description":"App crashes on start","reply":"guest@example.test","to":"attacker@example.test"})
        with patch.object(reports,"smtp_login") as login:
            smtp=login.return_value.__enter__.return_value
            reports.deliver({"email":"owner@example.test","password":"a"*16},report)
            call=smtp.send_message.call_args
            self.assertEqual(call.kwargs["to_addrs"],["owner@example.test"])
            self.assertEqual(call.args[0]["Reply-To"],"guest@example.test")
        with self.assertRaises(ValueError):reports.prepare_report({"title":"a\nb","description":"Unexpected behaviour"})
    def test_limits(self):
        limiter=reports.ReportLimiter()
        for _ in range(3):
            self.assertTrue(limiter.acquire("client"));limiter.release()
        self.assertFalse(limiter.acquire("client"))
        self.assertTrue(limiter.acquire("other"))
        self.assertTrue(limiter.acquire("third"))
        self.assertFalse(limiter.acquire("fourth"))
        limiter.release();limiter.release()
        for i in range(10):
            self.assertTrue(limiter.acquire(str(i)));limiter.release()
        self.assertFalse(limiter.acquire("remaining"))
