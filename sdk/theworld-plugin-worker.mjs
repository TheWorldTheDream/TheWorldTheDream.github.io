// One dedicated worker per WASM instance. No JS modules, network, WASI,
// DOM, string evaluation, shared memory, or callbacks into the render loop.
let tick, output, controller, slots;
const valid = (...values) => values.every(v => Number.isFinite(v) && Math.abs(v) <= 1e6);

function checkMemory(buffer) {
  // Reject modules with unbounded or multi-memory sections before instantiation.
  // Full binary validation remains the job of WebAssembly.compile.
  const data = new Uint8Array(buffer);
  let pos = 8;
  const u32 = () => {
    let n = 0;
    for (let shift = 0; shift <= 28 && pos < data.length; shift += 7) {
      const byte = data[pos++];
      n += (byte & 127) * 2 ** shift;
      if (byte < 128) return n;
    }
    throw Error('Invalid WASM integer');
  };
  while (pos < data.length) {
    const section = data[pos++], size = u32(), end = pos + size;
    if (end > data.length) throw Error('Invalid WASM section');
    if (section === 5) {
      const count = u32();
      if (count && (count !== 1 || u32() !== 1 || u32() > 1024 || u32() > 1024)) {
        throw Error('Declare at most 64 MiB with --max-memory');
      }
    }
    pos = end;
  }
}

const tw = {
  pose(slot, x, y, z, yaw, pitch, roll, scale) {
    if (!Number.isInteger(slot) || slot < 0 || slot >= slots || !valid(x,y,z,yaw,pitch,roll,scale) ||
        scale < 0 || scale > 1000) throw Error('Invalid model pose');
    output.poses[slot] = [x,y,z,yaw,pitch,roll,scale];
  },
  camera(x,y,z,yaw,pitch,roll,fov) {
    if (!controller || !valid(x,y,z,yaw,pitch,roll,fov) || fov < 15 || fov > 110) throw Error('Invalid camera');
    output.camera = [x,y,z,yaw,pitch,roll,fov];
  },
  focus(x,y,z,speed) {
    if (!controller || !valid(x,y,z,speed)) throw Error('Invalid focus');
    output.focus = [x,y,z,speed];
  },
};
self.onmessage = async ({data}) => {
  try {
    if (data.bytes) {
      checkMemory(data.bytes);
      controller = data.controller;
      slots = data.slots;
      const mod = await WebAssembly.compile(data.bytes);
      self.postMessage({compiled:true});
      for (const item of WebAssembly.Module.imports(mod)) {
        if (item.module !== 'tw' || item.kind !== 'function' ||
            !(controller ? ['pose','camera','focus'] : ['pose']).includes(item.name)) {
          throw Error('Unsupported WASM import ' + item.name.slice(0, 48));
        }
      }
      const instance = await WebAssembly.instantiate(mod, {tw});
      if (instance.exports.tw_version?.() !== 1 || typeof instance.exports.tw_tick !== 'function') {
        throw Error('Expected tw_version() = 1 and tw_tick()');
      }
      tick = instance.exports.tw_tick;
      self.postMessage({ready:true});
      return;
    }
    output = { poses: [] };
    tick(...data, slots);
    if (controller && !output.camera) throw Error('Controller must set tw.camera');
    self.postMessage(output);
  } catch (error) {
    self.postMessage({error: String(error.message).slice(0, 200)});
  }
};
self.postMessage({loaded:true});
