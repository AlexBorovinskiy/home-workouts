import {profileSha as sixSha,size as sixSize} from '../engine-01-a-six-preview/format.mjs';

// Prior six profile followed only by the three complete local commands per key.
// All input identities, including the upstream clock, are part of the byte seal.
export const proof=Object.freeze({
  format:'engine-01/nine/1',source:'98dd39890cb60f956a0164b56098170e4c1cfad8',
  previous:'386ad96dde3f9a5cde181a6230133991792050b6',sixSha,
  producer:'52660aa992b9c9d488b968d9b26e6b4e219cdadf',
  lowerBlob:'643b9b0ca99fe01cfcf00577054637bb0aa9ea2f',
  lowerSha256:'faeaa581dd84ad8caebdfa7d514c1320e2cf4888076027dd8aaae10220191443',
  clock:'b77da7556469667d4b1221ef7d1b88c0cb2758b0534754010e0dd5ed893dfeb3',
  sourceReport:'30c17f00298ce6b0aa4036e50cd11bd2e9dc28c36a1d434fd2513a16728cd80a',
  footKeys:'33dd013a4bc9e2fe3462df3929b76db855f414561f17551ba444db5176fbbc2c',
  footSamples:'0e032d9466c1d15858e2a1bd702ae6c39efd195c14bf63c4e6795bc2ea4653dd',
  locals:Object.freeze([
    'ce67569753b7f32e659b39ac42f124f7f4ae18cc1e1d7256c8a73ece0a9123db',
    '64692c107014ee137462a5675691e03b5f5457370d31ebf6b3cae441ee5b60a5',
    'bd7a1bdc296977d76b189c9c4b9d46139c4389706a3be4b7349fd0f06a9f6dc4'
  ]),
  order:'21:tibia-l/23:talus-l/24:calcaneus-l/25:navicular-l',
  representation:'S*inverse(right-parent)*right-child*S, Float64LE, column-major, metres'
});
export const header=JSON.stringify(proof)+'\n', offset=header.length+sixSize;
export const size=offset+571*3*16*8;
export const profileSha='11689cdc72129e25503bd971bc517785ca763cb4454cf460bc1de0bc3fa165d6';
export const nineKeys='0b7908385d074a1fe07b6478f9c7b1168f15e511f6a77b68098df099691d3460';
export const nineSamples='61f5dcf7e571962c13f64415878fa185145b09f68edf0929445efbcb839b55f4';
