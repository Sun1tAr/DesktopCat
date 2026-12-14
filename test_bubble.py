import unittest
from bubble_layout import place_bubble, contrast_ratio, PANEL, TEXT

class SpeechTests(unittest.TestCase):
    def test_contrast(self):
        self.assertGreater(contrast_ratio(PANEL,TEXT), 7)
    def test_above(self):
        self.assertEqual(place_bubble((0,0,1920,1080),(500,500,176,144),(300,70)),(438,422))
    def test_below(self):
        self.assertEqual(place_bubble((0,0,1920,1080),(500,0,176,144),(300,70)),(438,152))
    def test_side(self):
        self.assertEqual(place_bubble((0,0,800,400),(200,140,176,144),(300,160)),(384,132))
    def test_edges(self):
        for screen in [(0,0,1920,1080),(-1280,-100,1280,720),(80,200,1920,1080),(0,0,320,240)]:
            sx,sy,sw,sh=screen;w,h=min(400,sw-16),min(220,sh-16)
            for cx in [sx-50,sx,sx+sw-176,sx+sw-20]:
                for cy in [sy-40,sy,sy+sh-144,sy+sh-10]:
                    x,y=place_bubble(screen,(cx,cy,176,144),(w,h))
                    self.assertGreaterEqual(x,sx);self.assertGreaterEqual(y,sy)
                    self.assertLessEqual(x+w,sx+sw);self.assertLessEqual(y+h,sy+sh)
if __name__=='__main__':unittest.main()
