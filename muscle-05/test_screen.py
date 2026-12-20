"""Synthetic regressions for the screening code only."""
import unittest

import numpy as np
from scipy.spatial import ConvexHull

from screen import Field, sections


class Screen(unittest.TestCase):
    def test_interior_and_nearest(self):
        points = np.array([[x,y,z] for x in (-.03,.03)
                           for y in (-.02,.02) for z in (-.04,.04)])
        faces = points[ConvexHull(points).simplices]
        field = Field(faces)
        p = np.array([[0,0,0],[.01,.01,.015],[0,-.024,0],[0,0,2]])
        depth = field.screen(p)
        self.assertTrue(np.allclose(depth, [.02,.01,0,0], atol=.0021))
        self.assertTrue(np.allclose([field.nearest(q) for q in p], [.02,.01,.004,1.96]))
        with self.assertRaises(ValueError):
            field.screen([[0,np.nan,0]])

    def test_fold(self):
        sides=16
        a=np.arange(sides)*2*np.pi/sides
        ring=np.c_[np.cos(a),np.sin(a),np.zeros(sides)]*.01
        tip=np.array([[0,0,0],[0,0,.03]])
        rings=[ring+[0,0,z] for z in (0,.01,.02,.03)]
        result=sections(np.vstack([*rings,tip]),sides)
        self.assertEqual((result["reversed"],result["degenerate"]),(0,0))
        rings[1],rings[2]=rings[2],rings[1]
        self.assertEqual(sections(np.vstack([*rings,tip]),sides)["reversed"],2*sides)
        rings[1]=rings[2]
        self.assertEqual(sections(np.vstack([*rings,tip]),sides)["degenerate"],sides)


if __name__ == "__main__":
    unittest.main()
