// One private file. The five-track drive is unmodified. The only appended
// numeric record is the validated fixed child bind (Float64LE, column-major).
import {pins as prior,size as priorSize} from '../engine-01-a-left-preview/profile.mjs';

export const proof=Object.freeze({
  version:'engine-01/six/1',previous:'92bf03d18a53853c925c329d0ad04cfe1ad6e8ae',
  drive:prior.drive,clock:prior.clock,
  source:'b6fe526266dc0807e2c08ba851c47b960a3fe90a',
  atlasBlob:'38a6497b7f9951a24a4b3a85f4c7b8e6dc6050dd',
  atlasSha256:'3ad867c883b9e204d2612fe5b0e8061a47fc35e32deb63e060b43b9acf30e6fa',
  placementSha256:'3bded58ad90cfa87f028f418243e1e0a749f60a89759e73ed8d9677189e2e612',
  mountSha256:'ccc7977ae7987f37c2235e57c320a5142d6b58413825b6457a4a1c9fe469ac1c',
  parent:'21:tibia-l',child:'22:fibula-l',units:'m',layout:'column-major'
});
export const header=JSON.stringify(proof)+'\n';
export const end=header.length+priorSize, size=end+16*8;
export const profileSha='cd73ee5a4ffd4d2b7182da9562262db782c85347d55a51aac92ece10c31c64c0';
