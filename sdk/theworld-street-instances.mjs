// Three r181 uses a uniform block up to 1000 matrices, then switches to
// instanced attributes. WebGL2 can expose only 16 KiB (256 matrices).
// Select the attribute path for an oversized block without extra draws.
export function streetBatch(T, geometry, material, count, maxUniformBytes=16384) {
  const capacity=count*64>maxUniformBytes ? Math.max(1001,count) : count;
  const mesh=new T.InstancedMesh(geometry,material,capacity);
  mesh.count=count;
  return mesh;
}

// One logical tree or car spans multiple instanced meshes. Keep their
// visibility together and preserve the original transform for a game reset.
export function createStreetInstances(T, population) {
  const groups=new Map();
  const point=new T.Vector3();
  const hidden=new T.Matrix4().makeTranslation(0,-100000,0);
  function register(kind,...parts) {
    const saved=new Map();
    const enabled=()=>population?.enabled!==false && population?.[kind]!==false;
    function setMatrix(index,matrix) {
      for (const mesh of parts) {
        mesh.setMatrixAt(index,matrix);
        mesh.instanceMatrix.needsUpdate=true;
      }
    }
    const group={
      kind, parts, enabled, saved,
      remove(index) {
        if (saved.has(index)) return;
        const matrix=new T.Matrix4();
        parts[0].getMatrixAt(index,matrix);
        saved.set(index,matrix);
        setMatrix(index,hidden);
      },
      restore() {
        for (const [index,matrix] of saved) setMatrix(index,matrix);
        saved.clear();
      },
    };
    groups.set(kind,group);
    sync();
    return group;
  }
  function sync() {
    for (const {parts,enabled} of groups.values()) {
      const visible=enabled();
      if (visible!==parts[0].visible) for (const mesh of parts) mesh.visible=visible;
    }
  }
  // The visitor borrows point. Only sample while targets are needed.
  function visit(center,range,visitor) {
    for (const group of groups.values()) {
      const mesh=group.parts[0];
      if (!mesh.visible || !mesh.parent?.visible) continue;
      const data=mesh.instanceMatrix.array;
      for (let i=0;i<mesh.count;i++) {
        point.fromArray(data,i*16+12).applyMatrix4(mesh.matrixWorld);
        if (point.distanceToSquared(center)<range*range) visitor(group,i,point);
      }
    }
  }
  return {register,sync,visit};
}
