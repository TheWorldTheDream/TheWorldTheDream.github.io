import * as T from '../../vendor/three/three.webgpu.js';

// One instanced draw per weather layer. Wrap a cube of world-space particles
// around the camera, so moving through the field also works in a flight.
export function precipitation({camera, reducedMotion}, snow) {
  const root = new T.Group();
  const count = snow ? 2400 : 1800;
  const geometry = snow ? new T.CircleGeometry(1,7) : new T.PlaneGeometry(1,1);
  const material = new T.MeshBasicMaterial({
    color:snow ? 0xf3faff : 0xb1d4ed, transparent:true, opacity:snow ? 0.85 : 0.57,
    side:T.DoubleSide, depthWrite:false, fog:false, toneMapped:false,
  });
  material.forceSinglePass = true;
  const batch = new T.InstancedMesh(geometry,material,count);
  batch.instanceMatrix.setUsage(T.DynamicDrawUsage);
  batch.frustumCulled = false;
  root.add(batch);
  let t=0, seed=snow ? 3819 : 295;
  const random = () => ((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
  const drift = Float32Array.from({length:count*4},random);
  const dim = 45, half = dim/2;
  const wrap = value => value - Math.floor((value+half)/dim) * dim;
  const matrix = new T.Matrix4(), transform=new T.Matrix4(), size = new T.Vector3();
  return {
    root, intensity:0.65,
    step(dt) {
      t += dt * (reducedMotion() ? 0.25 : 1);
      camera.getWorldDirection(root.position).multiplyScalar(half * 0.76).add(camera.position);
      const origin = root.position;
      batch.count = Math.round(count * this.intensity);
      transform.makeRotationFromQuaternion(camera.quaternion);
      for (let i=0; i<batch.count; i++) {
        const j=i*4, scale=drift[j+3];
        const x = wrap(drift[j]*dim + (snow ? 0.8*t + Math.sin(i + t*0.7) * 0.55 : t*3) - origin.x);
        const y = wrap(drift[j+1]*dim - t*(snow ? 1.3 + 1.2*scale : 22 + 6*scale) - origin.y);
        const z = wrap(drift[j+2]*dim - t*0.4 - origin.z);
        const fade = Math.min(1,(half - Math.max(Math.abs(x),Math.abs(y),Math.abs(z))) / 3);
        const radius = (0.018 + 0.036 * scale) * fade;
        if (snow) {
          size.set(radius,radius,1);
          matrix.copy(transform).scale(size);
        } else {
          // Screen-facing narrow drops, aligned with the world-space wind.
          matrix.copy(transform).scale(size.set(radius*0.43,1,1));
          matrix.elements[4] = -0.08 * fade;
          matrix.elements[5] = (0.4 + scale * 0.32) * fade;
          matrix.elements[6] = 0;
        }
        matrix.setPosition(x,y,z);
        batch.setMatrixAt(i,matrix);
      }
      batch.instanceMatrix.needsUpdate=true;
    },
  };
}
export const snow = { create: ctx => precipitation(ctx,true) };
export const rain = { create: ctx => precipitation(ctx,false) };
