import unittest

import numpy as np

from backend.spatial import Calibration, solve, visible_shape, map_feet, patches, stationary


class SpatialGeometry(unittest.TestCase):
    def setUp(self):
        # Known non-affine image-to-ground transform in normalized image coordinates.
        points = [(.1,.1),(.9,.1),(.9,.9),(.1,.9),(.25,.45),(.72,.61)]
        pairs = [dict(image=(x,y),pitch=(100*x/(1+.2*y),65*y/(1+.2*y))) for x,y in points]
        self.body = Calibration(frame_id="F001",length=105,width=68,fit=pairs[:4],check=pairs[4:])

    def test_independent_points_and_extrapolation(self):
        matrix,hull,errors = solve(self.body,401,301)
        self.assertLess(max(errors),1e-4)
        cal = dict(transform=matrix,polygon=hull,inputs=self.body.model_dump())
        self.assertIsNone(map_feet({"bbox":[0,0,10,10]},cal))
        xy = map_feet({"bbox":[195,0,205,150]},cal)
        np.testing.assert_allclose(xy,[50/1.1,32.5/1.1],atol=.001)

    def test_rejects_bad_holdout_and_duplicate(self):
        self.body.check[0].pitch=(10,10)
        with self.assertRaisesRegex(ValueError,"check landmark"):
            solve(self.body,401,301)
        self.body.check[0]=self.body.fit[0]
        with self.assertRaisesRegex(ValueError,"distinct"):
            solve(self.body,401,301)

    def test_visible_team_support(self):
        players=[dict(team="A",pitch=[1,1]),dict(team="A",pitch=[4,5]),
                 dict(team="B",pitch=None),dict(team="unknown",pitch=[90,20])]
        self.assertEqual(visible_shape(players),{"A":{"width_m":4,"depth_m":3,"nearest_m":5,"players":2}})

    def test_camera_shift_and_lack_of_texture(self):
        gray=np.random.default_rng(1).integers(0,255,size=(300,400),dtype=np.uint8)
        refs=patches(gray,self.body.fit+self.body.check)
        self.assertTrue(stationary(gray,refs))
        self.assertFalse(stationary(np.roll(gray,4,axis=1),refs))
        self.assertFalse(stationary(gray,[]))

