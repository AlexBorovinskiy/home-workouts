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

    def test_node_stream_and_moving_terminal(self):
        # A two-station test strip and a disk, using abstract units only.
        from screen_cycle import vertices, inspect_parts
        body=[[[.06,.16,.01],[0,0,-.013],[.009,0,0],.25,0],
              [[.06,.13,.01],[0,0,-.012],[.008,0,0],.25,.25]]
        sample=dict(frame=np.eye(4).ravel().tolist(),height=.45,
                    envelope=dict(center=[0,.035,0],start=0,step=.01,radii=[.034]*401),
                    members=[dict(id="sample",body=body,cap=[.005,.004,0])])
        poses=np.broadcast_to(np.eye(4),(11,21,4,4)).copy()
        for i in range(len(poses)):
            a=.8+1.6*min(i,10-i)/5
            poses[i,20,:3,3]=[.052*np.sin(a),.035+.052*np.cos(a),0]
        meta,points=vertices(sample,poses)
        self.assertEqual(points.shape,(11,1,43*24+2,3))
        frame,result=inspect_parts(sample,poses,meta,points)
        self.assertTrue(result[0]["ownParent"] and result[0]["returnExact"])
        self.assertEqual(result[0]["degenerateKeys"],0)
        error=points.copy()
        error[5,0,-1]=error[0,0,-1]
        with self.assertRaisesRegex(ValueError,"patellar guide"):
            inspect_parts(sample,poses,meta,error)

    def test_broad_section_turns(self):
        # A cylinder with a circular guide. Previously the first change of
        # section direction inverted the broad outside edge in the short case.
        import fit
        from screen_cycle import vertices, inspect_parts
        angle=np.linspace(0,2*np.pi,80,endpoint=False)
        y=np.linspace(0,.44,301)
        p=np.array([[.02*np.cos(a),b,.02*np.sin(a)] for a in angle for b in y])
        recipe=dict(frame=np.eye(4).ravel().tolist(),height=.44,
                    envelope=dict(center=[0,.035,0],start=-.25,step=.01,radii=[.034]*430),
                    members=[dict(id=k,body=fit.body(p,.44,k),cap=[0,0,z])
                             for k,z in zip(fit.PROFILES,[.01,-.01,0],strict=True)])
        for radius in (.04,.05,.06,.07):
            poses=np.broadcast_to(np.eye(4),(49,21,4,4)).copy()
            for i in range(len(poses)):
                a=.62+2.2*min(i,48-i)/24
                poses[i,20,:3,3]=[radius*np.sin(a),.035+radius*np.cos(a),0]
            meta,pts=vertices(recipe,poses)
            _,results=inspect_parts(recipe,poses,meta,pts)
            for summary in results:
                self.assertEqual(summary["reversedKeys"],0)
                self.assertEqual(summary["degenerateKeys"],0)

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
