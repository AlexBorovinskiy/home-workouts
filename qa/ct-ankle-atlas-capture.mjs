const anatomy = ["TIBIA", "FIBULA", "TALUS", "CALCANEUS"];

function encodeBytes(bytes) {
  const chunks = [];
  for (let i=0; i<bytes.length; i+=32768) {
    chunks.push(String.fromCharCode(...bytes.subarray(i,i+32768)));
  }
  return btoa(chunks.join(""));
}

export async function captureCtAnkleAtlasMeshes(contexts) {
  const meshes = {};
  for (const [side,context] of Object.entries(contexts)) {
    meshes[side] = [];
    for (const name of anatomy) {
      const mesh = context.os.get(name);
      const position = mesh.geometry.getAttribute("position");
      const source = position.array;
      if (mesh.geometry.index || !(source instanceof Float32Array) || position.itemSize!==3 || source.length%9) {
        throw Error("Unexpected native triangle buffer " + mesh.userData.file);
      }
      const bytes = new Uint8Array(source.buffer,source.byteOffset,source.byteLength);
      const digest = new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
      const positionsSha256 = Array.from(digest,byte=>byte.toString(16).padStart(2,"0")).join("");
      const file = mesh.userData.file;
      meshes[side].push({id:file,name,triangles:source.length/9,positionsSha256,positionsF32LE:encodeBytes(bytes)});
    }
  }
  return meshes;
}

export function ankleAtlasFrame(context,world,rig) {
  return anatomy.map(name=>world(context.os.get(name),rig).toArray());
}
