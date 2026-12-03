import assert from "node:assert/strict";
import {test} from "node:test";
import {contactModes} from "./ct-soft-contact-stance.mjs";
import {verifyOriginalMatrices, verifyPairedContacts} from "./verify-ct-soft-contact.mjs";

function fixture() {
  const pads = [
    {role: "heel", name: "CALCANEUS", thickness: .014, maxCompression: .50},
    {role: "mt1", name: "METATARSAL_1", thickness: .015, maxCompression: .45},
    {role: "mt5", name: "METATARSAL_5", thickness: .0104, maxCompression: .45}
  ];
  const regions = ["r", "l"].flatMap(side => pads.map(({role, name, thickness, maxCompression}) => ({
    id: `${side}-${role}`, side, region: role,
    bone: JSON.stringify(["CTLower", "legs", `calcn_${side}`, side.toUpperCase(),
      `${name}_${side === "r" ? "RIGHT" : "LEFT"}.stl`, "mesh"]),
    normal: [0, -1, 0],
    meshScale: [1, 1, 1],
    vertices: [[-.008, 0, -.005], [.008, 0, .005], [0, 0, -.012]],
    thickness, maxCompression
  })));
  const sin = .5, cos = Math.sqrt(3)/2;
  const meshKeys = regions.map(region => region.bone);
  const matrices = regions.map(region => region.region === "heel"
    ? [cos, sin, 0, 0, -sin, cos, 0, 0, 0, 0, 1, 0, .1, .004 + cos*.014*.75, .2, 1]
    : [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, .2, region.thickness*.75, .2, 1]);
  function evaluate(poseMatrices, standing) {
    const byKey = Object.fromEntries(meshKeys.map((key, index) => [key, poseMatrices[index]]));
    const compression = Object.fromEntries(regions.map(({id}) => [id, .25]));
    return {
      id: "synthetic-tilt",
      meshKeys,
      matrices: poseMatrices,
      floorY: 0,
      regionContactMatrices: byKey,
      modes: contactModes(regions, byKey, 0, compression, standing)
    };
  }
  return {regions, matrices, evaluate};
}

test("independent replay recovers tilted soft contact and detects lateral slip", () => {
  const {regions, matrices, evaluate} = fixture();
  const original = evaluate(matrices);
  const before = verifyPairedContacts(regions, original);
  assert(Math.abs(before.gapsMm.bone["r-heel"] - 14*.75*Math.sqrt(3)/2) < 1e-10);
  assert(Math.abs(before.gapsMm.unloaded["r-heel"] + 14*.25*Math.sqrt(3)/2) < 1e-10);
  assert(Math.abs(before.gapsMm.compressed["r-heel"]) < 1e-10);
  assert.equal(before.minimumRemainingGapMm, 0);

  const shifted = structuredClone(matrices);
  shifted[0][12] += .004;
  shifted[2][13] += .030;
  const altered = evaluate(shifted, original.modes);
  const after = verifyPairedContacts(regions, altered, before);
  assert(Math.abs(altered.modes.compressed[0].driftMm - 4) < 1e-10);
  assert(Math.abs(after.gapsMm.compressed["r-mt5"] - 30) < 1e-10);
  assert(after.minimumRemainingGapMm > 25);
  assert.throws(() => verifyOriginalMatrices(altered, original), /source matrix changed/);
});

test("independent replay rejects a fabricated penetration diagnostic", () => {
  const {regions, matrices, evaluate} = fixture();
  const original = evaluate(matrices);
  original.modes.unloaded[0].soft.penetrationMm = 0;
  assert.throws(() => verifyPairedContacts(regions, original), /penetration depth/);
});

test("a thickness outside the population interval requires its exact donor-profile value", () => {
  const {regions, matrices, evaluate} = fixture();
  const mt1 = regions.find(region => region.id === "r-mt1");
  mt1.thickness = .02046;
  const pose = evaluate(matrices);
  const donor = Object.fromEntries(regions.map(({id, thickness}) => [id, thickness*1000]));
  assert.throws(() => verifyPairedContacts(regions, pose), /thickness outside sensitivity interval/);
  assert.throws(() => verifyPairedContacts(regions, pose, null, {...donor, "r-mt1": 20}),
    /r-mt1 fixed donor thickness/);
  assert.doesNotThrow(() => verifyPairedContacts(regions, pose, null, donor));
});
