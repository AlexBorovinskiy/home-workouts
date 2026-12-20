"""Synthetic regressions for the screening code only."""
import unittest

import numpy as np
from scipy.spatial import ConvexHull

from screen import Field, sections


class Screen(unittest.TestCase):
    def test_lateral_partition_reduces_coarse_overlap(self):
        # Elliptical mathematical solids, not a reconstruction of any donor.
        import fit
        from screen import other_layer_depth
        from screen_cycle import vertices, inspect_parts
        t,y=np.meshgrid(np.linspace(0,2*np.pi,80,endpoint=False),np.linspace(0,.44,321))
        for a,ratio in ((.013,1.),(.014,.85),(.015,1.)):
            with self.subTest(a=a,ratio=ratio):
                r=np.maximum(a,np.sqrt(np.clip(.036**2-(y-.033)**2,0,None)))
                p=np.stack((r*np.cos(t),y,ratio*r*np.sin(t)),axis=-1).reshape(-1,3)
                env=fit.anterior_envelope(p,.44)
                poses=np.broadcast_to(np.eye(4),(3,21,4,4)).copy()
                for i,angle in enumerate([.81,2.4,.81]):
                    poses[i,20,:3,3]=np.array(env["center"])+.048*np.array(
                        [np.sin(angle),np.cos(angle),0])
                def evaluate(make):
                    members=[dict(id=k,body=make(p,.44,k),cap=[0,0,z])
                             for k,z in zip(fit.PROFILES,[.01,-.01,0],strict=True)]
                    recipe=dict(frame=np.eye(4).ravel().tolist(),height=.44,
                                envelope=env,members=members)
                    meta,pts=vertices(recipe,poses)
                    _,results=inspect_parts(recipe,poses,meta,pts)
                    self.assertTrue(all(not s["reversedKeys"] for s in results))
                    for j,row in enumerate(members[0]["body"]):
                        ring=pts[0,0,3*j*24:(3*j+1)*24]
                        np.testing.assert_allclose(ring[:,[0,2]],fit.outline(row),atol=1e-8)
                    peak=max(other_layer_depth(q[j],meta["faces"],q[k]).max()
                             for q in pts[:2] for j,k in ((0,2),(2,0)))
                    return members,pts,peak
                old,a0,peak0=evaluate(fit.raw_body)
                new,a1,peak1=evaluate(fit.body)
                self.assertGreater(peak0,.006)
                self.assertLess(peak1,.5*peak0)
                self.assertTrue(np.array_equal(a0[:,1:],a1[:,1:]))
                self.assertTrue(np.array_equal(a0[:,0,-2:],a1[:,0,-2:]))
                self.assertTrue(np.array_equal(a0[:,0,30*24:],a1[:,0,30*24:]))
                before,after=old[0]["body"],new[0]["body"]
                self.assertEqual((before[0],before[-1]),(after[0],after[-1]))
                for s,t1 in zip(before,after,strict=True):
                    self.assertEqual(s[1:],t1[1:])
                    delta=np.subtract(s[0],t1[0])
                    self.assertAlmostEqual(np.dot(delta,s[2]),0.)
                    self.assertLessEqual(np.linalg.norm(delta),.04*.44+1e-12)
                    self.assertEqual(delta[1],0.)

    def test_closed_layer_distances_and_reverse(self):
        from screen import closed_topology, other_layer_depth
        from screen_cycle import screen_peers
        p=np.array([[x,y,z] for x in (-.03,.03)
                    for y in (-.03,.03) for z in (-.03,.03)])
        triangles=ConvexHull(p).simplices.copy()
        for i,(a,b,c) in enumerate(p[triangles]):
            if np.dot(a,np.cross(b-a,c-a))<0:
                triangles[i]=triangles[i,[0,2,1]]
        faces=closed_topology(triangles,len(p))
        markers=np.array([[0,0,0],[.02,.01,0],[.04,0,0],[.03,.01,0]])
        self.assertTrue(np.allclose(other_layer_depth(p,faces,markers),[.03,.01,0,0]))
        for bad in (triangles.copy(),triangles[1:],triangles.astype(float)):
            bad=bad.copy()
            bad[0]=bad[0,[0,2,1]]
            with self.assertRaises(ValueError):
                closed_topology(bad,len(p))
        data=np.array([[p,p+.1],[p,p/2],[p,p/3],[p,p/2],[p,p+.1]])
        meta={"members":["outer","inner"],"faces":faces}
        a,b=screen_peers(meta,data)
        self.assertEqual(a,dict(surface="outer",probes="inner",peakInteriorMm=20.,
                                peakKey=2,keysOver6mm=3))
        self.assertEqual(b["keysOver6mm"],0)
        self.assertIsNone(b["peakKey"])
        data[-1]=data[2]
        with self.assertRaisesRegex(ValueError,"paired keys"):
            screen_peers(meta,data)

    def test_interior_and_nearest(self):
        from screen import UnusableStencil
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
        with self.assertRaises(UnusableStencil):
            Field(np.zeros((1,3,3)))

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
        local=result[0]["localMotion"]
        self.assertEqual((local["fixedThroughRing"],local["finalFixedStationRing"]),(0,3))
        self.assertGreater(local["movingDistalRings"],0)
        error=points.copy()
        error[5,0,0,0]+=.01
        with self.assertRaisesRegex(ValueError,"fixed sections"):
            inspect_parts(sample,poses,meta,error)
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
                self.assertEqual(summary["localMotion"]["fixedThroughRing"],24)
                self.assertEqual(summary["localMotion"]["finalFixedStationRing"],27)

    def test_sloping_cylinder_with_bulge(self):
        # A non-constant polar silhouette. Simply taking its radial maximum
        # used to send a whole ring backwards where the cylinder was wider.
        import fit
        from screen_cycle import vertices, inspect_parts
        t,y=np.meshgrid(np.linspace(0,2*np.pi,100,endpoint=False),np.linspace(0,.44,501))
        for a,b in ((.015,.034),(.019,.033),(.015,.041),(.02,.047)):
            radius=np.maximum(a,np.sqrt(np.clip(b*b-(y-.033)**2,0,None)))
            for shift in (-.009,0,.009):
                with self.subTest(a=a,b=b,shift=shift):
                    xc=shift*np.clip((y-.02)/.09,0,1)
                    p=np.stack((xc+radius*np.cos(t),y,radius*np.sin(t)),axis=-1).reshape(-1,3)
                    env=fit.anterior_envelope(p,.44)
                    members=[dict(id=k,body=fit.body(p,.44,k),cap=[0,0,z])
                             for k,z in zip(fit.PROFILES,[.01,-.01,0],strict=True)]
                    recipe=dict(frame=np.eye(4).ravel().tolist(),height=.44,
                                envelope=env,members=members)
                    poses=np.broadcast_to(np.eye(4),(81,21,4,4)).copy()
                    for i in range(len(poses)):
                        angle=.72+1.93*min(i,80-i)/40
                        poses[i,20,:3,3]=np.array(env["center"])+(b+.012)*np.array(
                            [np.sin(angle),np.cos(angle),0])
                    meta,pts=vertices(recipe,poses)
                    _,results=inspect_parts(recipe,poses,meta,pts)
                    for summary in results:
                        self.assertEqual(summary["reversedKeys"],0)
                        self.assertEqual(summary["degenerateKeys"],0)
                    xq,yq,zq=pts.transpose(3,0,1,2)
                    d=np.hypot(xq-shift*np.clip((yq-.02)/.09,0,1),zq)
                    # Check only a gross synthetic incursion. No donor clearance claim.
                    self.assertLess(float(np.maximum(a-d,b-np.hypot(d,yq-.033)).max()),.006)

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
