# Original BoneHub axial donor audit

This diagnostic checks six adjacent mesh pairs from the sacrum through
T12 in the original shared STL frame. The only geometry conversion is the
uniform change from millimetres to metres used by the registered viewer.
The report records the immutable BoneHub revision and SHA256 hashes of the
seven original files and their decoded positions.

Each pair is cast in both directions. The report retains intersection
counts, bounds of resolved intersection segments, and the closest surface
distance for disjoint pairs. The counts measure the input triangle surfaces
in one acquired pose. They describe the donor segmentation.

After obtaining the seven STL files from the recorded revision, run the
following from this directory.

```sh
npm ci --ignore-scripts
node raw-donor-audit.mjs --self-test
node raw-donor-audit.mjs inputs "$DONOR_REVISION" > report.json
```

Source geometry is BoneHub Visible Human Male CT, CC BY 4.0.
[Dataset](https://huggingface.co/datasets/BoneHub/visible-human-3d-models)
