import random, unittest, math
from movement import fits_desktop,safe_position,safe_target,step_on_desktop
from gestures import is_grab,release_action
class GeometryTests(unittest.TestCase):
    size=(176,144)
    def test_full_sprite_not_center(self):
        r=[(0,0,1920,1080)]
        for p in [(-40,300),(1800,950),(300,-20),(1900,300)]:
            self.assertFalse(fits_desktop(r,p,self.size));self.assertTrue(fits_desktop(r,safe_position(r,p,self.size),self.size))
        self.assertEqual(safe_position(r,(1900,1060),self.size),(1744,936))
    def test_shared_seam(self):
        r=[(-1920,0,1920,1080),(0,0,1920,1080)]
        self.assertTrue(fits_desktop(r,(-88,100),self.size))
        self.assertEqual(safe_position(r,(-88,100),self.size),(-88,100))
        self.assertFalse(fits_desktop(r,(-88,1000),self.size))
    def test_offset_and_gaps(self):
        r=[(-1280,-100,1280,720),(80,200,1920,1080)]
        self.assertFalse(fits_desktop(r,(-80,250),self.size))
        self.assertTrue(fits_desktop(r,safe_position(r,(-80,250),self.size),self.size))
        self.assertIsNone(safe_position([(0,0,100,100)],(0,0),self.size))
    def test_route_varied_layouts(self):
        layouts=[[(0,0,1920,1080),(1920,0,1920,1080)], [(-1600,200,1600,900),(0,0,1920,1080)],[(0,0,1200,900),(200,900,1200,800)],[(0,0,1200,900),(1300,-400,1500,1000)]]
        rng=random.Random(44)
        for r in layouts:
            for _ in range(10):
                start=safe_target(r,(rng.randrange(-1800,3000),rng.randrange(-500,1800)),self.size)
                dest=safe_target(r,(rng.randrange(-1800,3000),rng.randrange(-500,1800)),self.size)
                pos=start
                for _ in range(2000):
                    pos,done=step_on_desktop(r,pos,dest,13,self.size)
                    self.assertTrue(fits_desktop(r,pos,self.size),(r,pos))
                    if done:break
                self.assertLess(math.dist(pos,dest),1e-5,(r,start,dest,pos))
    def test_disconnected_monitor_recovery(self):
        r=[(0,0,1920,1080)]
        p=safe_position(r,(-1500,200),self.size)
        self.assertEqual(p,(0,200))
class GestureTests(unittest.TestCase):
    def test_click(self):
        self.assertFalse(is_grab(.1,2));self.assertEqual(release_action(False,.1,2),'pet')
    def test_grab(self):
        self.assertTrue(is_grab(.25));self.assertTrue(is_grab(.05,6));self.assertEqual(release_action(True,.05,0),'land');self.assertEqual(release_action(False,.3,0),'land')
if __name__=='__main__':unittest.main()
