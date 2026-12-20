"""Generic control segments. No donor claims."""
import unittest
import numpy as np

from ligament import intersections_m


class ChordControl(unittest.TestCase):
    def setUp(self):
        self.tri = np.array([[-1,-1,0],[1,-1,0],[0,1,0]],dtype=float)
        self.mesh = np.array([self.tri+[0,0,t] for t in (0,.012,.05,.08)])
        self.a, self.b = np.array([0.,0.,0.]), np.array([0.,0.,.08])

    def test_interior_hits_in_each_direction(self):
        self.assertTrue(np.allclose(intersections_m(self.a,self.b,self.mesh),[.012,.05]))
        self.assertTrue(np.allclose(intersections_m(self.b,self.a,self.mesh),[.03,.068]))
        self.assertTrue(np.allclose(intersections_m(self.a,self.b,self.mesh[:,::-1]),[.012,.05]))

    def test_barycentric_miss_and_endpoints(self):
        q = [.99,.99,0.]
        self.assertFalse(intersections_m(self.a+q,self.b+q,self.mesh).size)
        self.assertFalse(intersections_m(self.a,self.b,self.mesh[[0,-1]]).size)

    def test_invalid_queries(self):
        for end in (self.a,[0,0,.0001],[np.inf,0,0]):
            with self.assertRaises(ValueError):
                intersections_m(self.a,end,self.mesh)


if __name__ == "__main__":
    unittest.main()
