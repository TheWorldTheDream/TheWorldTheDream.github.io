import * as T from '../../vendor/three/three.webgpu.js';
import { mergeGeometries } from '../../vendor/three/addons/utils/BufferGeometryUtils.js';
import { streetBatch } from '../../sdk/theworld-street-instances.mjs';
import { climbPhase, infected, towers, limits } from './street-sim.js';

const up=new T.Vector3(0,1,0), front=new T.Vector3(0,0,1),zero=new T.Vector3();
const iron=0x293447, ink=0x161e30, steel=0x74879c, ivory=0xebf1e9;
const partColors=new Map();
function colorOf(value) {
  if (!partColors.has(value)) partColors.set(value,new T.Color(value));
  return partColors.get(value);
}

// Bake fixed parts into one coloured mesh per moving joint. Construct these
// on first use so the map does not have to build six unused weapons.
function model(draw) {
  const parts=[],v=new T.Vector3(),q=new T.Quaternion(),m=new T.Matrix4();
  const unit=new T.Vector3(1,1,1);
  function add(geometry,color,x,y,z,rotation) {
    const g=geometry.index?geometry.toNonIndexed():geometry;
    if (g!==geometry) geometry.dispose();
    g.deleteAttribute('uv');
    g.applyMatrix4(m.compose(v.set(x,y,z),rotation||q.identity(),unit));
    const colors=new Float32Array(g.attributes.position.count*3);
    const c=colorOf(color);
    for(let i=0;i<colors.length;i+=3) c.toArray(colors,i);
    g.setAttribute('color',new T.BufferAttribute(colors,3));
    parts.push(g);
  }
  function box(color,x,y,z,w,h,d,tilt=0) {
    add(new T.BoxGeometry(w,h,d),color,x,y,z,q.setFromAxisAngle(front,tilt));
  }
  function orb(color,x,y,z,rx,ry=rx,rz=rx) {
    add(new T.DodecahedronGeometry(1).scale(rx,ry,rz),color,x,y,z);
  }
  function rod(color,a,b,r,end=r,n=9) {
    const axis=new T.Vector3(...b).sub(new T.Vector3(...a));
    add(new T.CylinderGeometry(end,r,axis.length(),n),color,
      (a[0]+b[0])/2,(a[1]+b[1])/2,(a[2]+b[2])/2,q.setFromUnitVectors(up,axis.normalize()));
  }
  function disc(color,bottom,top,r,end=r,n=12) {rod(color,[0,bottom,0],[0,top,0],r,end,n);}
  draw({box,orb,rod,disc});
  const geometry=mergeGeometries(parts);
  parts.forEach(g=>g.dispose());
  return geometry;
}
function mount(type) {
  const c=towers[type].color;
  return model(({disc,box,rod})=>{
    disc(ink,-0.08,0.15,1.12,1.14);
    disc(c,0.15,0.24,1.13);
    disc(steel,0.24,0.53,1.13,0.81);
    disc(iron,0.53,0.69,0.81);
    disc(ink,0.65,1.3,0.43,0.32);
    disc(c,1.05,1.13,0.49);
    disc(steel,1.13,1.24,0.51);
    for (const s of [-1,1]) for (const z of [-1,1]) {
      rod(iron,[0.61*s,0.25,z*0.61],[0.89*s,0.11,0.89*z],0.23,0.17,6);
      box(ivory,s*0.59,0.54,z*0.29,0.16,0.05,0.14);
      rod(c,[s*0.48,0.54,z*0.32],[s*0.31,1.05,z*0.26],0.061);
    }
  });
}
function head(type) {
  const c=towers[type].color;
  return model(({box,disc,orb,rod})=>{
    orb(iron,0,0,0,0.62,0.51,0.61);
    if (type==='gun' || type==='cannon') {
      const heavy=type==='cannon';
      for (const s of [-1,1]) {
        box(steel,0.48*s,0.12,-0.12,0.28,0.69,0.97);
        box(c,0.49*s,0.48,-0.06,0.28,0.08,0.75);
        for (let i=0;i<3;i++) box(ink,s*0.63,0.17,0.12-i*0.21,0.04,0.3,0.088);
      }
      const r=heavy?0.32:0.105, length=heavy?2.0:1.59;
      for (const dx of heavy?[0]:[-0.18,0.18]) {
        rod(ink,[dx,0,0.04],[dx,0,length],r,r*0.92,12);
        rod(steel,[dx,0,0.34],[dx,0,0.85],r*1.25);
        rod(c,[dx,0,length-0.36],[dx,0,length-0.24],r*1.17);
        rod(steel,[dx,0,length-0.24],[dx,0,length-0.04],r*1.19);
      }
      box(ink,0,0.54,-0.18,0.38,0.23,0.5);
      box(0x9afcef,0,0.55,0.08,0.22,0.1,0.04);
    } else if (type==='arrow') {
      box(0x90603a,0,0.14,0.32,0.3,0.34,2.5);
      box(ivory,0,0.34,0.32,0.15,0.09,2.45);
      for (const s of [-1,1]) {
        rod(0x74543f,[0,0.16,0.8],[s*0.97,0.16,0.6],0.16,0.115);
        rod(c,[s*0.97,0.16,0.6],[s*1.4,0.16,0.1],0.12,0.047);
        rod(ivory,[s*1.4,0.16,0.1],[0,0.16,-0.77],0.025);
      }
      rod(c,[0,0.36,1.36],[0,0.36,1.93],0.21,0.01,4);
    } else if (type==='arc') {
      disc(steel,0.38,1.36,0.25,0.2);
      for (let i=0;i<4;i++) {
        disc(i%2?ivory:c,0.35+i*0.25,0.48+i*0.25,0.71-i*0.08);
      }
      orb(c,0,1.47,0,0.41);
      for (const s of [-1,1]) {
        rod(steel,[s*0.24,0,0],[s*0.79,0.54,0],0.14,0.067);
        orb(c,s*0.79,0.58,0,0.16);
      }
    } else if (type==='ice') {
      disc(ivory,0.14,0.39,0.73,0.87,6);
      for (let i=0;i<7;i++) {
        const dx=i?Math.cos(i*Math.PI/3):0, dz=i?Math.sin(i*Math.PI/3):0;
        const y=i?0.96:1.52;
        rod(i%2?0x249fc9:c,[dx*0.39,0.38,dz*0.39],[dx*0.66,y,dz*0.66],0.21,0.26,5);
        rod(i%2?c:ivory,[dx*0.66,y,dz*0.66],[dx*0.84,y+0.52,dz*0.84],0.26,0,5);
      }
    } else {
      for (const s of [-1,1]) {
        const x=s*0.54;
        rod(c,[x,-0.29,-0.49],[x,0.53,-0.49],0.25);
        orb(steel,x,0.53,-0.49,0.25,0.17,0.25);
        rod(ink,[x,0.07,-0.49],[x,0.24,-0.49],0.26);
        rod(steel,[x,-0.1,-0.45],[s*0.22,0.1,0.74],0.1);
      }
      rod(steel,[0,0,0],[0,0,1],0.33,0.22);
      rod(ink,[0,0,0.96],[0,0,1.48],0.25,0.52);
      rod(c,[0,0,1.48],[0,0,1.59],0.54);
      rod(0xffdd64,[0,0,1.6],[0,0,1.93],0.28,0);
    }
  });
}
function torso(type) {
  const civilian=type==='people', heavy=type==='brute';
  const jacket=civilian?0xefefed:heavy?0x5b4546:0x553443;
  const skin=civilian?0xf7bf99:0x9a8874;
  const accent=civilian?0x33baaf:infected[type].color;
  return model(({orb,box,rod})=>{
    orb(ink,0,0,0,0.22,0.15,0.18);
    rod(jacket,[0,0.02,0],[0,0.48,0.04],0.19,heavy?0.39:0.27,7);
    orb(skin,0,0.7,0.095,0.16,0.205,0.17);
    if (civilian) {
      orb(0x473541,0,0.805,0.07,0.18,0.126,0.18);
      box(accent,0,0.28,-0.18,0.34,0.37,0.2);
    } else {
      box(ink,0,0.72,0.21,0.31,0.08,0.07);
      for (const s of [-1,1]) {
        box(0xffdd70,s*0.09,0.718,0.25,0.059,0.053,0.03);
        orb(accent,s*0.23,0.49,0.03,heavy?0.27:0.12,heavy?0.22:0.125,heavy?0.265:0.13);
        if (heavy) box(0x332939,s*0.27,0.53,-0.09,0.37,0.17,0.53,-s*0.42);
        if (type==='climber') rod(accent,[s*0.1,0.33,-0.15],[s*0.42,0.95,-0.17],0.1,0.01,4);
        if (type==='spitter') orb(accent,s*0.16,0.48,-0.23,0.205,0.29,0.21);
      }
      if (type==='runner') box(accent,0,0.85,0.03,0.1,0.16,0.24);
      if (type==='brute') box(accent,0,0.36,0.32,0.26,0.15,0.08);
      rod(accent,[-0.19,0.38,0.23],[0.14,0.18,0.17],0.048);
    }
  });
}
function car() {
  return model(({box,rod})=>{
    box(0xe7edff,0,0.65,0,1.86,0.67,4.18);
    box(0x344861,0,1.06,-0.18,1.64,0.64,2.53);
    box(0xe7edff,0,1.4,-0.22,1.59,0.13,2.38);
    box(ink,0,0.52,2.09,1.51,0.21,0.06);
    for (const s of [-1,1]) {
      box(ivory,s*0.64,0.8,2.1,0.55,0.15,0.04);
      box(0xf65e59,s*0.67,0.79,-2.1,0.46,0.16,0.04);
      box(iron,s*0.83,1.21,-0.3,0.035,0.5,0.1);
      for(const d of [-1,1]) {
        rod(ink,[0.78*s,0.34,d*1.38],[1.01*s,0.34,d*1.38],0.36,0.36,10);
        rod(steel,[s,0.34,d*1.38],[1.025*s,0.34,d*1.38],0.2);
      }
    }
  });
}
function planter() {
  return model(({orb,disc})=>{
    disc(0xb4a699,0,0.48,0.54,0.67,8);
    disc(0x644838,0.45,0.53,0.63);
    disc(0x644838,0.45,2.1,0.125,0.089);
    orb(0x3c845b,0,2.23,0,1.06,1.18,0.96);
    orb(0x76b65e,0.29,2.8,-0.05,0.77,0.73,0.81);
    orb(0x5b9d50,-0.5,2.47,0.26,0.75,0.69,0.71);
  });
}

const pedestrianColors=[0xff9756,0x86b0f5,0x62dcc8,0xefa4bc,0xece5ac];
const defaultScale=new T.Vector3(1,1,1);
const colorWhite=0xffffff;
export function createStreetView(camera,loadTrafficGeometry,maxUniformBytes) {
  const root=new T.Group();
  root.name='street-life';
  const meshes=new Map(), maxActors=limits.zombies+12;
  const metal=new T.MeshStandardMaterial({vertexColors:true,metalness:0.12,roughness:0.63});
  const bright=new T.MeshBasicMaterial({toneMapped:false});
  const shade=new T.MeshBasicMaterial({transparent:true,opacity:0.28,depthWrite:false,color:0x101826});
  const previewMat=new T.MeshBasicMaterial({vertexColors:true,transparent:true,opacity:0.6,depthWrite:false});
  const flat=new T.Quaternion().setFromAxisAngle(new T.Vector3(1,0,0),-Math.PI/2);
  const matrix=new T.Matrix4(), basis=new T.Matrix4();
  const pos=new T.Vector3(),scale=new T.Vector3(),axis=new T.Vector3();
  const rotation=new T.Quaternion(), spin=new T.Quaternion();
  const transform=new T.Object3D(),joint=new T.Object3D();
  let traffic,requested=false;
  function batch(name,create,count,material=metal) {
    let mesh=meshes.get(name);
    if (!mesh) {
      mesh=streetBatch(T,create(),material,count,maxUniformBytes);
      mesh.name=name;
      mesh.instanceMatrix.setUsage(T.DynamicDrawUsage);
      mesh.frustumCulled=false;
      mesh.layers.set(1);
      mesh.receiveShadow=material===metal;
      mesh.count=0;
      meshes.set(name,mesh);
      root.add(mesh);
    }
    return mesh;
  }
  function add(mesh,at,q,s=defaultScale,color=colorWhite) {
    const i=mesh.count;
    if (i>=mesh.instanceMatrix.count) return;
    mesh.setMatrixAt(i,matrix.compose(at,q,s));
    mesh.setColorAt(i,colorOf(color));
    mesh.count++;
  }
  const plane=()=>new T.PlaneGeometry(1,1);
  const circle=()=>new T.CircleGeometry(1,12);
  const ring=()=>new T.RingGeometry(0.94,1,44);
  const beam=()=>new T.BoxGeometry(1,1,1);
  const beamPiece=(a,b,r,c)=>{
    axis.subVectors(b,a);
    const len=axis.length();
    if (len<1e-5) return;
    add(batch('tracers',beam,1300,bright),pos.lerpVectors(a,b,0.5),
      rotation.setFromUnitVectors(front,axis.normalize()),scale.set(r,r,len),c);
  };
  function shadow(p,r,w=r,q=flat) {
    add(batch('contact',circle,280,shade),pos.copy(p).setY(p.y+0.052),q,scale.set(r,w,1));
  }
  function bar(e,offset) {
    const tower=e.kind==='tower';
    const distance=camera.position.distanceTo(e.p);
    if (distance>200 || !tower && e.hp>=e.maxHp && e.kind!=='zombie') return;
    const w= T.MathUtils.clamp(distance*(tower?0.052:0.027),tower?1.2:0.58,tower?5.7:2.3);
    const h=w*(tower?0.137:0.145), ratio=e.hp/e.maxHp;
    const mesh=batch('health',plane,1100,bright);
    pos.copy(e.center).y+=offset;
    if (tower && e.surface==='wall') pos.addScaledVector(e.normal,0.2);
    const q=camera.quaternion;
    add(mesh,pos,q,scale.set(w*1.06,h*1.5,1),0x152436);
    pos.add(axis.set(-w*(1-ratio)/2,0,w*0.009).applyQuaternion(q));
    const color=tower ? (ratio<0.33?0xff7556:0x5bffd1) :
      e.kind!=='zombie'?0xffe58a:e.slow?0x63eaff:e.burn?0xffb34d:0xff675c;
    add(mesh,pos,q,scale.set(w*ratio,h,1),color);
    if (tower) for (let i=0;i<e.level;i++) {
      pos.copy(e.center).y+=offset;
      pos.add(axis.set((i-(e.level-1)/2)*w*0.21,h*1.32,0).applyQuaternion(q));
      add(mesh,pos,q,scale.set(w*0.16,h*0.6,1),0xffdc85);
    }
  }
  function drawTower(t,selected,preview=false) {
    const {type,normal,base,surface}=t;
    const tint=t.hit?0xff9891:colorWhite;
    const q=rotation.setFromUnitVectors(up,normal);
    const joint=t.p||pos.copy(base).addScaledVector(normal,1.35);
    const key=preview?'ghost:':'mounted:';
    const material=preview?previewMat:metal;
    add(batch(key+'base:'+type,()=>mount(type),limits.towers,material),base,q,defaultScale,tint);
    for (let i=1;i<t.level;i++) {
      add(batch('upgrades',()=>new T.CylinderGeometry(0.63,0.63,0.077,12),limits.towers*2,bright),
        pos.copy(base).addScaledVector(normal,0.68+i*0.125),q,defaultScale,0xffdf85);
    }
    const recoil=!preview && t.delay-t.cooldown<0.075;
    if (!['arc','ice'].includes(type)) {
      const aim=t.aim||(surface==='wall'?normal:front);
      const vertical=Math.abs(aim.dot(normal))>0.998 ? (Math.abs(aim.y)<0.8?up:front) : normal;
      q.setFromRotationMatrix(basis.lookAt(aim,zero,vertical));
    }
    add(batch(key+'head:'+type,()=>head(type),limits.towers,material),joint,q,
      scale.setScalar(1+((t.level||1)-1)*0.12-(recoil?0.08:0)),tint);
    if (selected || preview) {
      spin.setFromUnitVectors(front,normal);
      add(batch('selection',ring,2,bright),pos.copy(base).addScaledVector(normal,0.085),
        spin,scale.setScalar(1.71),preview?0xffe596:0x72ffcc);
    }
    if (!preview) bar(t,type==='arc'||type==='ice'?2.55:1.59);
  }

  function limb(mesh,x,y,z,pitch,roll,length,tint) {
    joint.position.set(x,y,z);
    joint.rotation.set(pitch,0,roll);
    joint.scale.setScalar(length);
    joint.updateMatrix();
    matrix.multiplyMatrices(transform.matrix,joint.matrix);
    const i=mesh.count++;
    mesh.setMatrixAt(i,matrix);
    mesh.setColorAt(i,colorOf(tint));
  }
  // Solve elbows and knees from the grips. The wall is half a metre
  // ahead of the hips. One hand and the opposite foot move together.
  const rootJoint=new T.Vector3(),bend=new T.Vector3(),grip=new T.Vector3(),line=new T.Vector3();
  function gripLimb(s,arm,phase,tint) {
    const mesh=batch('climbing-limbs',()=>model(({rod,orb})=>{
      rod(colorWhite,[0,0,0],[0,1,0],1,0.83,6);
      orb(colorWhite,0,1,0,0.96,0.18,0.96);
    }),8*limits.zombies);
    const reach=arm?s*phase:-s*phase;
    rootJoint.set(s*(arm?0.235:0.11),arm?0.43:0,arm?0.09:0);
    grip.set(s*(arm?0.36:0.24),(arm?0.72:-0.45)+reach*0.24,0.46);
    line.subVectors(grip,rootJoint);
    const length=line.length();
    line.normalize();
    bend.set(s*0.8,arm?-0.6:0.7,arm?-0.3:0.45);
    bend.addScaledVector(line,-bend.dot(line)).normalize();
    bend.multiplyScalar(Math.sqrt(Math.max(0,(arm?0.34:0.43)**2-length**2/4)));
    bend.add(rootJoint).addScaledVector(line,length/2);
    const r=arm?0.077:0.094;
    for (let i=0;i<2;i++) {
      const from=i?bend:rootJoint,to=i?grip:bend;
      joint.position.copy(from);
      joint.scale.set(r,from.distanceTo(to),r);
      joint.quaternion.setFromUnitVectors(up,line.subVectors(to,from).normalize());
      joint.updateMatrix();
      matrix.multiplyMatrices(transform.matrix,joint.matrix);
      const index=mesh.count++;
      mesh.setMatrixAt(index,matrix);
      mesh.setColorAt(index,colorOf(tint!==colorWhite?tint:arm?(i?0xc0a187:0x5a5160):(i?iron:0x384156)));
    }
    const pad=batch('grips',()=>model(({orb})=>orb(colorWhite,0,0,0,1,1.4,0.92)),4*limits.zombies);
    add(pad,pos.copy(grip).applyMatrix4(transform.matrix),transform.quaternion,
      scale.setScalar(arm?0.082:0.097),arm?0xd19e88:ink);
  }
  function drawPerson(e) {
    const z=e.kind==='zombie', def=infected[e.type];
    const w=def?.size||1,heavy=e.type==='brute';
    const phase=climbPhase(e);
    const clinging=phase==='ascend'||phase==='descend';
    const falling=e.rising>0.7;
    const fold=e.rising?T.MathUtils.smoothstep(falling?(1-e.rising)/0.3:e.rising/0.7,0,1):0;
    const body=falling?'people':e.type;
    const stride=e.step>0.1?Math.sin(e.walk):0;
    const tint=e.hit?0xff8c76:e.slow?0x68dfff:e.burn?0xff8340:colorWhite;
    const tintBody=body==='people'?pedestrianColors[e.id%pedestrianColors.length]:tint;
    const strike=z && e.cooldown>def.delay-0.28;
    transform.position.copy(e.p);
    transform.position.y+=w*(0.91+0.046*Math.abs(stride)-0.55*fold);
    transform.rotation.set(1.31*fold,e.yaw,0,'YXZ');
    transform.scale.setScalar(w);
    transform.updateMatrix();
    spin.copy(transform.quaternion).multiply(rotation.setFromAxisAngle(axis.set(1,0,0),
      z?(clinging?(strike?0.2:0.08):strike?0.64:0.28-0.18*fold):0.06));
    add(batch(body,()=>torso(body),maxActors),transform.position,spin,transform.scale,tintBody);
    if(z || e.hit || e.hp<e.maxHp) bar(e,w*(1.19-fold));
    if (clinging) {
      const gripPhase=strike?0.95:Math.sin(e.walk);
      for (const s of [-1,1]) {
        gripLimb(s,true,gripPhase,tint);
        gripLimb(s,false,gripPhase,tint);
      }
      return;
    }
    const legs=batch('legs',()=>model(({rod,box})=>{
      rod(0x384156,[0,0,0],[0,-0.44,0.055],0.107,0.087,6);
      rod(iron,[0,-0.42,0.055],[0,-0.81,-0.043],0.09,0.068,6);
      box(ink,0,-0.841,0.02,0.16,0.145,0.285);
    }),2*maxActors);
    const arms=batch('arms',()=>model(({rod,orb})=>{
      rod(0x5a5160,[0,0,0],[0,-0.33,-0.01],0.095,0.075,6);
      rod(0xc0a187,[0,-0.33,-0.01],[0,-0.62,0.11],0.079,0.055,6);
      orb(0xb7916e,0,-0.65,0.13,0.081);
    }),2*maxActors);
    for(const s of [-1,1]) {
      limb(legs,s*0.112,0,0,stride*s*(z?0.67:0.46),s*0.045,1,tint);
      const reach=z?(strike?-1.56:-0.8-1.6*fold):-0.08;
      limb(arms,s*(heavy?0.36:0.237),0.43,z?0.15:0.025,reach-stride*s*0.52,s*(z?0.25:0.1),heavy?1.26:1,tint);
    }
    shadow(e.p,w*0.46);
  }
  function drawResident(e) {
    if (e.type==='people') return drawPerson(e);
    const vehicle=e.type==='cars';
    const q=rotation.setFromAxisAngle(up,e.yaw);
    if (vehicle && !requested && loadTrafficGeometry) {
      requested=true;
      loadTrafficGeometry().then(g=>{traffic=g;});
    }
    const mesh=vehicle && traffic ? batch('parked',()=>{
      // The traffic GLB packs RGBA into normalized bytes. Keep this batch's
      // vertex layout identical to all other coloured street meshes.
      const g=traffic.clone(),c=g.attributes.color, rgb=[];
      for(let i=0;i<c.count;i++) rgb.push(c.getX(i),c.getY(i),c.getZ(i));
      return g.setAttribute('color',new T.Float32BufferAttribute(rgb,3));
    },12) : batch(e.type,vehicle?car:planter,12);
    add(mesh,e.p,q,defaultScale,
      e.hit?0xff9688:vehicle?[0xe0eeff,0x78b4ef,0xdc9373][e.id%3]:colorWhite);
    shadow(e.p,vehicle?1.23:0.84,vehicle?2.26:0.84,spin.copy(q).multiply(flat));
    bar(e,vehicle?1.27:2.84);
  }
  const start=new T.Vector3(),end=new T.Vector3();
  function drawEffect(f) {
    const k=f.age/f.duration;
    if (f.kind==='turn') {
      pos.copy(f.to).y+=0.09+1.42*k*k;
      add(batch('pulse',ring,320,bright),pos,flat,scale.setScalar(0.4+0.74*Math.sin(k*Math.PI)),f.color);
    } else if (['blast','freeze','burst','upgrade'].includes(f.kind)) {
      const span=f.kind==='blast'?4:f.kind==='freeze'?5:1.45;
      const radius=(0.2+k*0.8)*span;
      pos.copy(f.to);
      pos.y+=f.kind==='upgrade'?k:0;
      add(batch('pulse',ring,320,bright),pos,flat,scale.setScalar(radius),f.color);
      for(let n=0;n<7;n++) {
        const a=n*2*Math.PI/7;
        pos.copy(f.to).addScaledVector(axis.set(Math.cos(a),0.95-k,Math.sin(a)),radius*0.58);
        add(batch('sparks',beam,2300,bright),pos,spin.setFromAxisAngle(up,a),scale.setScalar(0.18*(1-k)),f.color);
      }
    } else if (f.kind==='arc') {
      start.copy(f.from);
      for(let i=1;i<=6;i++) {
        end.lerpVectors(f.from,f.to,i/6);
        if (i<6) {end.y+=0.52*Math.sin(i*12.8+k*25);end.x+=0.42*Math.cos(i*13.3+k*27);}
        beamPiece(start,end,0.096,f.color);
        start.copy(end);
      }
    } else if (f.kind==='fire') {
      for(let i=0;i<6;i++) {
        const u=(k+i/6)%1;
        pos.lerpVectors(f.from,f.to,u);
        pos.y+=Math.sin(k*8+i)*0.54*u;
        pos.x+=Math.cos(k*9+i)*0.56*u;
        add(batch('flame',()=>new T.IcosahedronGeometry(1),320,bright),pos,flat,scale.setScalar(0.18+0.51*u),u>0.6?f.color:0xffbb42);
      }
    } else {
      const thick=f.kind==='gun'?0.058:f.kind==='cannon'?0.27:0.114;
      const span=f.kind==='gun'||f.kind==='strike'?1:0.19;
      start.lerpVectors(f.from,f.to,Math.max(0,k-span));
      end.lerpVectors(f.from,f.to,Math.min(1,k+span));
      beamPiece(start,end,thick,f.color);
    }
  }
  function draw(game,selected,ghost) {
    for (const mesh of meshes.values()) mesh.count=0;
    for (const t of game.defenses) drawTower(t,t===selected);
    if (ghost) drawTower(ghost,false,true);
    for (const e of game.residents) drawResident(e);
    for (const z of game.zombies) drawPerson(z);
    for (const e of game.borrowed.values()) if (e.hp>0 && e.hp<e.maxHp) bar(e,e.type==='cars'?1.4:5);
    for (const fx of game.effects) drawEffect(fx);
    for (const mesh of meshes.values()) {
      mesh.visible=mesh.count>0;
      if (!mesh.visible) continue;
      for (const attribute of [mesh.instanceMatrix,mesh.instanceColor]) {
        attribute.clearUpdateRanges();
        attribute.addUpdateRange(0,mesh.count*attribute.itemSize);
        attribute.needsUpdate=true;
      }
    }
  }
  return {root,draw};
}
