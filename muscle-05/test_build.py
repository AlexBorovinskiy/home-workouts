"""No archive fixture. These tests exercise isolated math, text and destination guards."""
from pathlib import Path
import os
import re
import stat
import struct
import tempfile
import unittest

import numpy as np

import build
import fit
from seek2 import InputError, sha


class DisplayTests(unittest.TestCase):
    def test_roundtrip_input_guard_and_script_parser(self):
        import private_roundtrip as integration
        self.assertEqual(integration.CODE,set(build.CODE))
        self.assertEqual(integration.ALIASES,build.ARCHIVE_ALIASES)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"inert.txt"
            p.write_text("invalid source")
            output=Path(d)/"not-created.zip"
            with self.assertRaisesRegex(InputError,"exact seek2"):
                integration.run(p,p,output)
            self.assertFalse(output.exists())
            self.assertEqual(integration.file_hash(p),sha(p.read_bytes()))
        scripts=integration.Scripts()
        scripts.feed('<script defer src="local.js"></script><script>1</script>')
        scripts.close()
        self.assertEqual(scripts.names,["local.js",None])

    def test_exclusive_private_writer_and_racing_destination(self):
        # Inert text only. Exercise the exact final write, readback and link,
        # including a destination created between validation and installation.
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/"marker.txt"
            sample=b"private writer test"
            previous=os.umask(0)
            try:
                build._install_verified_bytes(target,sample)
            finally:
                os.umask(previous)
            self.assertEqual(target.read_bytes(),sample)
            self.assertEqual(stat.S_IMODE(target.stat().st_mode),0o600)
            with self.assertRaises(FileExistsError):
                build._install_verified_bytes(target,b"do not replace")
            self.assertEqual(target.read_bytes(),sample)
            self.assertEqual(list(target.parent.iterdir()),[target])

    def test_play_summary_keeps_missing_phase_visible(self):
        from browser_check import play_summary
        typical=[[0,0],[1,130],[2,285],[2.25,285],[2.5,285],[3.5,440],[4.5,570]]
        observed=play_summary(typical)
        self.assertEqual((observed["descent"],observed["hold"],observed["ascent"]),(1,3,1))
        lagged=play_summary([[0,0],[1,130],[3.5,440],[4.5,570]])
        self.assertEqual(lagged["hold"],0)
        self.assertEqual(lagged["maxObservedStepMs"],2500.)
        for bad in (typical[1:],typical[:-1],[[0,0],[2.25,284],[4.5,570]],
                    [[0,0],[1,130],[.8,130],[4.5,570]]):
            with self.assertRaises(InputError):
                play_summary(bad)

    def test_browser_key_digest(self):
        from browser_check import key_digest, clock_hook
        # Two arbitrary numeric rows, with a signed zero and a skipped time.
        original=np.arange(48,dtype=np.float64).reshape(3,1,16)
        poses=original.reshape(3,1,4,4).swapaxes(-1,-2)
        original[0,0,0]=-0.
        times=[[0,True,0,0],[.5,False,0,1],[2,True,2,2]]
        expected=sha(struct.pack("<32d",*range(16),*range(32,48)))
        self.assertEqual(key_digest(poses,times),expected)
        self.assertTrue(np.signbit(original[0,0,0]))
        self.assertIn("ms===4500",clock_hook())

    def test_exact_input_gate_and_new_private_output(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=root/"wrong.bin"
            source.write_bytes(b"no source here")
            dest=root/"not-created.zip"
            build.private_output(dest)
            with self.assertRaisesRegex(InputError,"exact seek2 size"):
                build.create(source,root/"unused",out=dest)
            self.assertFalse(dest.exists())
            dest.write_bytes(b"preserve")
            with self.assertRaisesRegex(InputError,"new absolute"):
                build.private_output(dest)
            self.assertEqual(dest.read_bytes(),b"preserve")
            git=root/".git"
            git.mkdir()
            (git/"HEAD").write_text("ref: refs/heads/dummy")
            with self.assertRaisesRegex(InputError,"outside Git"):
                build.private_output(root/"never.zip")

    def test_exact_render_edit_boundaries(self):
        # Literal hook locations only. These fragments cannot play a scene.
        before="""    let deferPresetSeek = false;
if (!deferPresetSeek) renderer.render(scene, camera);
KEEP CLOCK / SHOW / CAMERA
    window.installShoulder(data, (track, flags) => {
KEEP SEEK
      render();
    });
KEEP END"""
        after=build.viewer(before)
        self.assertIn("KEEP CLOCK / SHOW / CAMERA",after)
        self.assertIn("KEEP SEEK",after)
        self.assertLess(after.index("KEEP SEEK"),after.index("window.mountM05"))
        self.assertTrue(after.endswith("KEEP END"))
        self.assertEqual(after.count("drawM05(camera)"),1)
        for bad in (before.replace("renderer.render","changed"),before+before,after):
            with self.assertRaises(InputError):
                build.viewer(bad)

    def test_declared_coverage(self):
        rows=[dict(id=k, name=k, display=k.upper(), coverage="provisional_volume")
              for k in ("vl","vm","vi")]
        rows.extend(dict(id="x"+str(i), name="later", coverage="deferred") for i in range(11))
        shown, deferred=build.names(dict(coverage=rows))
        self.assertIn("VL",shown)
        self.assertEqual(deferred.count("later"),11)
        rows.pop()
        with self.assertRaises(InputError):
            build.names(dict(coverage=rows))

    def test_entry_markers_and_offline_order(self):
        codes=build.code_hashes()
        self.assertEqual(len(codes),9)
        self.assertTrue(all(Path(n).name==n and len(h)==64 for n,h in codes.items()))
        raw="""<title>Приседание · плечевой пояс</title><style></style>
        <script defer src="par-viewer.js"></script>
        <h1>Приседание · плечевой пояс</h1>
        <p>B-s3soft-par + LP2 · Диагностика. Вариант B использует экспериментальные ориентиры.</p>
        <div id="shoulder-pair"></div><div id="viewport" class="viewport"></div>
        <p>Смена A/B останавливает движение и сохраняет время, ракурс и масштаб. В обеих версиях одинаковая пауза.</p>"""
        rows=[dict(id=k,name=k,display=k.upper(),coverage="provisional_volume")
              for k in ("vl","vm","vi")]
        rows.extend(dict(id="x"+str(i),name="later <label>",coverage="deferred") for i in range(11))
        projection=dict(coverage=rows)
        html=build.entry(raw,projection)
        scripts=re.findall(r'<script defer src="([^"]+)"></script>',html)
        self.assertEqual(scripts,["m05-recipe.js","m05-layer.js","m05-viewer.js"])
        self.assertEqual(html.count('id="m05-panel"'),1)
        self.assertEqual(html.count('id="m05-phase"'),1)
        self.assertIn("UNKNOWN",html)
        self.assertEqual(html.count("&lt;label&gt;"),11)
        self.assertNotIn("<label>",html)
        self.assertNotRegex(html,r'https?://')
        notes=build.instructions(projection)
        self.assertIn("4,5 с",notes)
        self.assertIn("UNKNOWN",notes)
        self.assertEqual(notes.count("later"),11)
        self.assertIn("seek2.html",notes)
        for bad in (html,raw+raw,raw.replace("par-viewer.js","viewer.js")):
            with self.assertRaises(InputError):
                build.entry(bad,projection)

    def test_section_frame_and_bounds(self):
        # Only a cylindrical mathematical surface. No player, replay or mock ZIP.
        angle=np.linspace(0,2*np.pi,80,endpoint=False)
        y=np.linspace(0,.44,301)
        radius=.02
        points=np.array([[radius*np.cos(a),b,radius*np.sin(a)] for a in angle for b in y])
        offset=np.array([.04,.5,.1])
        cap=np.array([[.03,.05,z] for z in (-.01,0,.01)])
        frame,p=fit.shaft_frame(points+offset,cap+offset)
        self.assertTrue(np.allclose(p,points))
        self.assertTrue(np.allclose(frame[:3,3],offset))
        with self.assertRaises(InputError):
            fit.shaft_frame(points+offset,cap[::-1]+offset)
        height=float(np.ptp(p[:,1]))
        envelope=fit.anterior_envelope(p,height)
        self.assertTrue(np.all(np.isfinite(envelope["radii"])))
        self.assertTrue(np.all(np.array(envelope["radii"])>0))
        for key in fit.PROFILES:
            rings=fit.body(p,height,key)
            self.assertTrue(all(b[0][1]<a[0][1] for a,b in zip(rings,rings[1:])))
            for center,width,depth,arch,_ in rings:
                self.assertLessEqual(arch,.5)
                self.assertTrue(np.isclose(np.dot(width,depth),0))
                self.assertGreater(np.linalg.norm(np.array(center)[[0,2]])-np.linalg.norm(depth),radius)
                self.assertLess(np.cross(width,depth)[1],0)

    def test_frame_refuses_degenerate_inputs(self):
        with self.assertRaises(InputError):
            fit.unit(np.zeros(3))
        with self.assertRaises(InputError):
            fit.fit(None)

    def test_smoothing_matches_filter(self):
        from scipy.ndimage import maximum_filter1d, gaussian_filter1d
        x=np.linspace(0,2*np.pi,341)
        r=.043+.009*np.sin(12*x)+.004*np.cos(5*x)
        r[[0,-2]]=0.082
        expected=gaussian_filter1d(maximum_filter1d(r,size=5),sigma=2)
        np.testing.assert_allclose(fit.smooth_support(r),expected,rtol=0,atol=1e-14)


if __name__=="__main__":
    unittest.main()
