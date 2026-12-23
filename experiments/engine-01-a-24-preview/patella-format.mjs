import {profileSha as previousSha,size as previousSize,proof as inputs} from '../engine-01-a-nine-preview/nine-format.mjs';

// Packed data is only the previous profile and the 571 reflected LOCAL
// placements. No child world matrix or geometry may enter this format.
export const proof=Object.freeze({
  format:'engine-01/patella/1',base:'0e85d520bfe932b129c36add28b1d1cdc8fde543',
  previous:'327d0b9d3154aea179619e04ed7c2ec7ce65d16c',previousSha,previousSize,
  producer:inputs.producer,lowerBlob:inputs.lowerBlob,lowerSha256:inputs.lowerSha256,
  clock:inputs.clock,core:'63a1954bfad0e5ec25b329adfa90b109fb534c81',
  right19:'eb8f73bab265c291bdc90ff49e2f969e373a1760d161242df72b3dac65421513',
  right20:'993047c3f6040edb5c84d54324d524d2eb8136f7aa86cb2e1fbaf186ae9610d5',
  local41:'33b9d4577863400731281fa3b9b7771edd1b51535cc314bfae8775f1a0202624',
  sourceSeal:'6da5550509095298bb4be9bf38240329824a42b5a8b4c5eca00e7740d067f4dc',
  parent40:'3957eff46be45b0e6cec3c653636699491dd8e6e98b0cb9268753a4e86304a0b',
  previousKeys:'e76fd987c682b0b9c76cdf3f75ce1cc2060e5023846fbd9d2e23f5c098acc5dd',
  previousSamples:'b3c1a627737867a036d38842e964ac07f485521ac20acc8ae0ba8c1909a2710b',
  patellaKeys:'fce0b40a2ba6673544f6067d2a4f1b054db9491162326f5d630fb811ea3de9c0',
  patellaSamples:'3ce523d945df6d7b4b699d12fd1c8c0fc07e42dfa4e88cba30eb5164ab667699',
  role:'40:femur-l/41:patella-l',
  layout:'S * inverse(19:femur-r) * 20:patella-r * S, 571 column-major Float64LE, metres'
});
export const header=JSON.stringify(proof)+'\n', offset=header.length+previousSize;
export const size=offset+571*16*8;
export const profileSha='d54921dffc5798c454307abbcf390ed20c9a3fc327373069b0f8bee166ee5d8b';
