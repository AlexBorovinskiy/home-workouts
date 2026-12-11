# ANATOMY-ANKLE-01D · four fixed right-leg poses

Base 7432e475d4dba53a7f2bb3c6023918ee7d1251c6. Run the three commands in the docstring of analysis/fixed_pose_roi.py from this experiment directory. The script validates the four full NPY file digests in each manifest and the stored tibia-relative transforms against the full-precision world matrices. Source mesh units are metres. Output coordinates, clearances and motion are millimetres in the right tibia frame. Face indices start at zero in the original triangle soup.

| k (deg) | stage | talus–fibula, full mesh | talus–tibia, full mesh |
|---:|---|---:|---:|
| 25.75 | accepted | 0.008250 mm | 1.162895 mm |
| 26.00 | rejected | 8 crossing triangle pairs | 1.144728 mm |
| 34.25 | accepted, fib1 | 0.390502 mm | 0.051816 mm |
| 34.50 | rejected, fib1 | 0.376638 mm | 0.003837 mm |

FCL tested whole-mesh triangle pairs. VTK independently recovered segments for all eight reported pairs at 26°. All eight involved faces inside the bilateral posterolateral proxy masks. The JSON records the intersection bounding box and one segment. At 34.50° the closest tibial gap was about 3.84 μm on the stored surfaces. No segmentation or registration uncertainty is included.

ROI anatomy remains unresolved. Face centroid masks freeze in the world frame of the first accepted sup pose. Positive X is anterior, Y superior and Z lateral on the right. All masks cap Y at the highest talus centroid plus 5 mm. Posterolateral uses the posterior and lateral halves relative to talus centroid medians. Anterior uses the front quartile and superior half. Roof uses the middle two anterior–posterior quartiles and superior half. Quantiles use face centroids without area weighting for mask definition. Sampling and statistics use triangle area. These are spatial proxies for the lateral facet/malleolus, anterior neck/rim and trochlea/plafond. The target for each directed distance is the entire opposite bone.

Levels 1 and 2 sample the centroid of each face and of its four equal-area subtriangles. The closest target triangle and the signed distance use libigl pseudonormals on the closed consistently oriented surface. Negative is inside. The JSON includes sampled minimum, area-weighted p05 and the deepest sample's point pair and oriented face normals. For the continuous minimum, min_lower and the sampled minimum bracket the value by the signed distance's unit Lipschitz bound. The maximum sample radius also bounds the area-quantile discretization error. Subdivision changes the empirical estimate. At 26° both refined sampled minima remain positive despite the eight narrow intersections.

Across each 0.25° step the maximum displacement of identical talus vertices in tibial coordinates was 0.155 and 0.161 mm, respectively. The fibula moved less than 1e-12 mm within each pair. The corresponding legacy limiter proxies changed by −0.570 and −0.376 mm. These changes exceed the motion bound for a fixed point's signed distance to the same closed target and therefore cannot be interpreted as that point's change in penetration depth.

**c05 — NO MATCH.** No corresponding c05 poses were identified at 51058b09b74029019f05086203aef31a57179c9b (#7614509736). These measurements establish no c05 defect.
