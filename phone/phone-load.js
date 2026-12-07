(() => {
  const decoder = new TextDecoder();
  function decompress(value) {
    const raw = atob(value);
    const bytes = Uint8Array.from(raw, character => character.charCodeAt(0));
    return JSON.parse(decoder.decode(fflate.gunzipSync(bytes)));
  }
  window.CT_REPLAY = decompress(window.CT_PHONE_MOTION);
  window.CT_REPLAY.geometry = decompress(window.CT_PHONE_GEOMETRY);
  delete window.CT_PHONE_MOTION;
  delete window.CT_PHONE_GEOMETRY;
})();
