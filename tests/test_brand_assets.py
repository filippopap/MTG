"""Source image and launcher resource contracts (no application build)."""
import json
import unittest
from pathlib import Path
from PIL import Image,ImageChops

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/"frontend/public"
RES=ROOT/"mobile/android/native/res"

class BrandAssetTests(unittest.TestCase):
    def assert_size(self,path,size,mode=None):
        with Image.open(path) as im:
            self.assertEqual(im.size,(size,size),str(path))
            if mode:self.assertEqual(im.mode,mode,str(path))
            im.verify()

    def test_browser_and_pwa_icon_dimensions(self):
        manifest=json.loads((WEB/"manifest.webmanifest").read_text())
        self.assertEqual(len(manifest["icons"]),4)
        for icon in manifest["icons"]:
            size=int(icon["sizes"].split("x")[0])
            self.assert_size(WEB/icon["src"].lstrip("/"),size,"RGB")
            self.assertIn(icon["purpose"],("any","maskable"))
        self.assert_size(WEB/"icons/apple-touch-icon.png",180,"RGB")
        self.assert_size(WEB/"icons/brand-96.png",96,"RGBA")
        with Image.open(WEB/"icons/studio.ico") as im:
            self.assertTrue({(16,16),(32,32),(48,48),(256,256)}.issubset(im.ico.sizes()))
        self.assertIn('/icons/studio.ico',(ROOT/"frontend/src/index.html").read_text())

    def test_android_density_and_safe_areas(self):
        for density,size in (("mdpi",48),("hdpi",72),("xhdpi",96),("xxhdpi",144),("xxxhdpi",192)):
            self.assert_size(RES/f"mipmap-{density}/studio_launcher.png",size,"RGB")
        foreground=RES/"drawable-nodpi/studio_launcher_foreground.png"
        self.assert_size(foreground,432,"RGBA")
        with Image.open(foreground) as im:
            a=im.getchannel("A")
            # Visible adaptive foreground is inside the 66dp/108dp safe circle.
            center=im.width/2
            self.assertTrue(all((x-center)**2+(y-center)**2 <= (center*66/108+2)**2
                for y in range(im.height) for x in range(im.width) if a.getpixel((x,y))>=32))
        for size in (192,512):
            with Image.open(WEB/f"icons/maskable-{size}.png") as im:
                bg=Image.new("RGB",im.size,im.getpixel((0,0)))
                delta=ImageChops.difference(im,bg).convert("L")
                c=size/2
                self.assertTrue(all((x-c)**2+(y-c)**2<=(size*.4+2)**2
                    for y in range(size) for x in range(size) if delta.getpixel((x,y))>30))
