import tempfile
import unittest
from pathlib import Path
from shared.image_render import fit_size, resized_bitmap, HD_AVAILABLE, Image
from desktop.visual_table import DEFAULT_FIELD, DEFAULT_HAND, MAX_ZOOM

class RenderTests(unittest.TestCase):
    def test_fit(self):
        self.assertEqual(fit_size(745,1040,147,205),(147,205))
        self.assertEqual(fit_size(745,1040,175,245),(175,244))
        self.assertEqual(fit_size(20,30,100,100),(20,30))
        self.assertGreater(DEFAULT_FIELD,133);self.assertGreater(DEFAULT_HAND,170)
        self.assertGreaterEqual(MAX_ZOOM,300)
    @unittest.skipUnless(HD_AVAILABLE,"Pillow optional")
    def test_resized_bitmap(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"synthetic.png"
            image=Image.new("RGBA",(745,1040),(100,70,30,255));image.save(p)
            a=resized_bitmap(p,147,205)
            self.assertEqual(a.size,(147,205))
            self.assertEqual(a.getpixel((20,30)),(100,70,30,255))
            b=resized_bitmap(p,147,205,True)
            self.assertEqual(b.size,(205,147))
            with Image.open(p) as original:self.assertEqual(original.size,(745,1040))
    @unittest.skipUnless(HD_AVAILABLE,"Pillow optional")
    def test_reduces_aliasing(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"pattern.png"
            image=Image.new("RGB",(200,280))
            image.putdata([(255,255,255) if (x+y)%2 else (0,0,0) for y in range(280) for x in range(200)])
            image.save(p)
            output=resized_bitmap(p,100,140)
            center=output.getpixel((50,70))[0]
            self.assertTrue(90<=center<=165,center)

if __name__=="__main__":unittest.main()
