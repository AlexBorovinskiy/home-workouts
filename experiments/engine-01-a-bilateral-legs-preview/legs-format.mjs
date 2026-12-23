import {size as previousSize,profileSha as previousSha,proof as p} from '../engine-01-a-26-preview/chain-format.mjs';
import {proof as mount} from '../engine-01-a-six-preview/format.mjs';

// Private projection: unchanged previous input, right donor mount and four
// complete right locals per event. No meshes or output/recorded series.
export const proof=Object.freeze({
  format:'engine-01/bilateral/1',base:'82856fbd8687688e5dfb2aa9e5c2ce59ed5323a2',
  previousSize,previousSha,producer:p.producer,lowerBlob:p.lowerBlob,lowerSha256:p.lowerSha256,
  core:p.core,clock:p.clock,axes:p.axes,units:p.units,layout:p.layout,
  atlas:'89238d8e1c87b0c94fe23db3c7b277b44e0b4265',atlasBlob:mount.atlasBlob,atlasSha256:mount.atlasSha256,
  placement:mount.placementSha256,mount:mount.mountSha256,
  table:'a64f38ac0c0863888391037257237e355bd2726a28fb8679663d750937558d20',
  builder:'368d3b457df0e29b4f6a1fcdadd59a3671d813f2',seek2:'6cce7c4bc7c740054083758b78b2b685918fd142',
  oldKeys:'f6eeaa2ef9bcf4012e0a22af35931af9ad1f78d4ee63743334d7aad2a1da9e5e',
  oldSamples:'8dce9a5517d19f5cb1dbbea6ce5a4285ef2acd56d8adb33c8601d7d168234f54',
  factors:Object.freeze([
    '5fa7a09b1259135808a775677295fe8742d736efb951f733bf190b541320764d',
    'e0ecfa0bf993c6ebb153a8396084b29e89a19af4c716b5576c96c2933002c66b',
    '7a2a3b157e6a53cb9fe6b25570d58c76a4c2acd745cb9d0259cc5a59aaf20002',
    '4d3178eab896c8c186ece5e57d2af0246a04308ffb9c36bcce4da5bb010908db'
  ]),
  series:'458ea06707e493fbfa975faa8ec288dc4144817ff05a76cfc2a84ff685a6e05c',
  fields:'Float64LE 0>1 (fixed), 571 x (0>2,2>3,3>4,19>20), unreflected, 4 shared by 5..18'
});
export const header=JSON.stringify(proof)+'\n', offset=header.length+previousSize;
export const start=offset+128, size=start+571*4*128;
export const profileSha='b42471e606dcbcd92d4ad8ba3df2599700cdd6b7d96a7eb0760ed7c9fecda4de';
