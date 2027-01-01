// Only a city with compressed context actually loads a decoder. Keep a plain
// JS path for embedded viewers that prohibit WebAssembly or its compilation.
let decoder;
async function load() {
  try {
    const { MeshoptDecoder } = await import('../vendor/meshoptimizer/meshopt_decoder.mjs');
    if (MeshoptDecoder.supported) {
      await MeshoptDecoder.ready;
      return MeshoptDecoder;
    }
  } catch {
    // Retry with the same codec's pure JavaScript reference implementation.
  }
  return (await import('../vendor/meshoptimizer/meshopt_decoder_reference.mjs')).MeshoptDecoder;
}

export const cityMeshopt = {
  supported: true,
  async decodeGltfBufferAsync(...args) {
    decoder ??= load();
    return (await decoder).decodeGltfBufferAsync(...args);
  },
};
