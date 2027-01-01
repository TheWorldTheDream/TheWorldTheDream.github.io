import * as T from '../../vendor/three/three.webgpu.js';

const up = new T.Vector3(0,1,0);
const segments = 12;

// Slack hangs under gravity. A taut line needs only a single instance.
export function createCable(root, material, radius=0.015) {
  const mesh = new T.InstancedMesh(new T.CylinderGeometry(radius,radius,1,6),material,segments);
  mesh.frustumCulled=false;
  root.add(mesh);
  const hand=new T.Vector3(), a=new T.Vector3(), b=new T.Vector3(), d=new T.Vector3();
  const joint=new T.Object3D();
  return (wrist,hook,slack=0) => {
    mesh.visible=!!hook;
    if (!hook) return;
    wrist.localToWorld(hand.set(0,-0.31,0));
    const distance=hand.distanceTo(hook);
    const sag=Math.sqrt(Math.max(0,slack*(slack+2*distance)*0.375));
    mesh.count=sag>0.08 ? segments : 1;
    a.copy(hand);
    for (let i=0;i<mesh.count;i++) {
      const t=(i+1)/mesh.count;
      b.lerpVectors(hand,hook,t);
      b.y-=4*t*(1-t)*sag;
      d.subVectors(b,a);
      joint.position.lerpVectors(a,b,0.5);
      joint.scale.y=d.length();
      joint.quaternion.setFromUnitVectors(up,d.normalize());
      joint.updateMatrix();
      mesh.setMatrixAt(i,joint.matrix);
      a.copy(b);
    }
    mesh.instanceMatrix.needsUpdate=true;
  };
}
