// Local street furniture is inferred from the existing road strips. It is
// only a lighting aid for close views, never written to the geographic data.
import * as T from '../vendor/three/three.webgpu.js';
import { mergeGeometries } from '../vendor/three/addons/utils/BufferGeometryUtils.js';

const limit=112;
const reach=265;
const up=new T.Vector3(0,1,0);
const lampHeight=7.2;
const outreach=2.3;

export function roadLightsNear(region,center) {
  const candidates=[];
  const a=new T.Vector3(), b=new T.Vector3(), c=new T.Vector3(), d=new T.Vector3();
  const edge=new T.Vector3(), inner=new T.Vector3(), bounds=new T.Box3();
  const visit=mesh=>{
    if (!mesh.isMesh || mesh.material.name!=='mat_asphalt_road_lanes') return;
    const g=mesh.geometry;
    if (!g.boundingBox) g.computeBoundingBox();
    if (bounds.copy(g.boundingBox).applyMatrix4(mesh.matrixWorld).distanceToPoint(center)>reach) return;
    const {position:p,uv}=g.attributes;
    const index=g.index?.array;
    if (!uv || !index) return;
    // _add_ribbon: vertex pairs from right to left, longitudinal UV
    // advances by one every twenty metres. Ignore junctions and airfields.
    for (let k=0;k+5<index.length;k+=6) {
      const i=index[k];
      if (index[k+3]!==i || index[k+5]!==i+1 || index[k+1]!==i+2 ||
          index[k+2]!==i+3 || uv.getX(i)!==1 || uv.getX(i+1)!==0) continue;
      const v0=uv.getY(i), v1=uv.getY(i+2);
      const first=Math.ceil(v0-0.6);
      if (first+0.6>=v1 || v1-v0>6) continue;
      a.fromBufferAttribute(p,i).applyMatrix4(mesh.matrixWorld);
      if (Math.abs(a.x-center.x)>reach+140 || Math.abs(a.z-center.z)>reach+140) continue;
      b.fromBufferAttribute(p,i+1).applyMatrix4(mesh.matrixWorld);
      const width=a.distanceTo(b);
      if (width<7 || width>21.5) continue;
      c.fromBufferAttribute(p,i+2).applyMatrix4(mesh.matrixWorld);
      d.fromBufferAttribute(p,i+3).applyMatrix4(mesh.matrixWorld);
      for (let n=first;n+0.6<v1;n++) {
        const t=(n+0.6-v0)/(v1-v0);
        edge.lerpVectors(n%2?b:a,n%2?d:c,t);
        const dist=edge.distanceToSquared(center);
        if (dist>reach*reach || Math.abs(edge.y-center.y)>55) continue;
        inner.lerpVectors(n%2?a:b,n%2?c:d,t).sub(edge).normalize();
        const foot=edge.clone().addScaledVector(inner,-0.25);
        const bulb=foot.clone().addScaledVector(inner,outreach);
        bulb.y+=lampHeight;
        candidates.push({foot,bulb,yaw:Math.atan2(-inner.z,inner.x),dist});
      }
    }
  };
  const tiles = region.contextTiles?.length ? region.contextTiles : region.subRegions || [region];
  for (const tile of tiles) if (tile.group.visible) tile.layers.roads?.traverseVisible(visit);
  const lamps=[];
  for (const next of candidates.sort((x,y)=>x.dist-y.dist)) {
    if (!lamps.some(l=>l.foot.distanceToSquared(next.foot)<10**2)) lamps.push(next);
    if (lamps.length===limit) break;
  }
  return lamps;
}

export function createStreetLights(scene,region) {
  const root=new T.Group();
  root.name='Local street lighting';
  const pieces=[
    new T.CylinderGeometry(0.05,0.093,lampHeight+0.7,8).translate(0,(lampHeight-1.3)/2,0),
    new T.CylinderGeometry(0.108,0.142,1.52,8).translate(0,0,0),
    new T.CylinderGeometry(0.038,0.057,outreach+0.05,8).rotateZ(-1.395).translate(outreach/2,lampHeight-0.085,0),
    new T.BoxGeometry(0.91,0.115,0.34).translate(outreach,lampHeight+0.084,0),
  ];
  const steel=new T.MeshStandardMaterial({color:0x58626b,metalness:0.68,roughness:0.42});
  const source=new T.MeshBasicMaterial();
  const poles=new T.InstancedMesh(mergeGeometries(pieces),steel,limit);
  for (const p of pieces) p.dispose();
  const bulbs=new T.InstancedMesh(new T.BoxGeometry(0.806,0.085,0.281).translate(outreach,lampHeight,0),source,limit);
  poles.castShadow=poles.receiveShadow=true;
  const lights=Array.from({length:3},()=>new T.PointLight(0xffd497,0,24,2));
  const beam=new T.SpotLight(0xfff3df,0,54,0.51,0.68,2);
  root.add(poles,bulbs,...lights,beam,beam.target);
  root.traverse(obj=>obj.layers.set(1));
  root.visible=false;
  scene.add(root);
  const pivot=new T.Object3D(), last=new T.Vector3(Infinity,0,Infinity);
  let lamps=[], revision=-1, gain=0;
  function positions(center) {
    lamps=roadLightsNear(region,center);
    last.copy(center);
    poles.count=bulbs.count=lamps.length;
    for (const [i,lamp] of lamps.entries()) {
      pivot.position.copy(lamp.foot);
      pivot.rotation.y=lamp.yaw;
      pivot.updateMatrix();
      poles.setMatrixAt(i,pivot.matrix);
      bulbs.setMatrixAt(i,pivot.matrix);
    }
    for (const mesh of [poles,bulbs]) {
      mesh.instanceMatrix.needsUpdate=true;
      mesh.computeBoundingSphere();
    }
  }
  return {
    theme(theme,active) {
      if (!active) root.visible=false;
      gain=theme==='night' ? 1 : theme==='dusk' ? 0.55 : 0;
      source.color.setHex(gain ? 0xffdb9e : 0xe5edf6).multiplyScalar(gain ? 14*gain : 0.62);
    },
    update(controller,version) {
      const driving=controller.id==='drive';
      root.visible=driving || controller.id==='walk';
      if (!root.visible) return;
      const center=controller.focus;
      if (version!==revision || last.distanceToSquared(center)>44**2) {
        revision=version;
        positions(center);
      }
      // Keep a fixed shader light count. Fade the third-nearest lamp out
      // at the fourth one's distance so a change of order cannot flash.
      for (const l of lamps) l.dist=l.bulb.distanceToSquared(center);
      lamps.sort((a,b)=>a.dist-b.dist);
      const edge=Math.min(lamps[3]?.dist ?? Infinity,34**2);
      lights.forEach((light,i)=>{
        const l=lamps[i];
        if (l) light.position.copy(l.bulb);
        const fade=l ? 1-T.MathUtils.smoothstep(l.dist,edge*0.58,edge) : 0;
        light.intensity=gain*158*fade;
      });
      beam.intensity=driving ? 960*gain : 0;
      if (driving) {
        const yaw=controller.root.rotation.y;
        const pitch=controller.root.children[0].rotation.x;
        beam.position.set(0,0.69,-2.22).applyAxisAngle(up,yaw).add(center);
        beam.target.position.set(0,Math.tan(pitch)*12-1.06,-12).applyAxisAngle(up,yaw).add(beam.position);
      }
    },
    dispose() {
      root.removeFromParent();
      for (const mesh of [poles,bulbs]) {
        mesh.dispose(); mesh.geometry.dispose(); mesh.material.dispose();
      }
      for (const light of [...lights,beam]) light.dispose();
    },
  };
}
