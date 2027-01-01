import * as THREE from '../../vendor/three/three.webgpu.js';
import { GLTFLoader } from '../../vendor/three/addons/loaders/GLTFLoader.js';
import { texture, positionLocal, smoothstep, uniform, vec3 } from '../../vendor/three/three.tsl.js';
import { createJourney, clamp } from './journey.js';
import { contactShadow } from './model-kit.js';
import { fetchBytes } from '../../sdk/theworld-plugin-manifest.mjs';
import { LIMIT } from '../../sdk/theworld-plugin-model.mjs';

// Open Robotics Prius Hybrid, CC0. Attribution and hashes in ../models/README.md.
// This model is requested only by Drive or a plugin using builtin:drive.
const url = new URL('../models/prius-hybrid.glb?v=9d1542cd',import.meta.url);
const wheelRadius = 0.304692;
export async function createModel(signal,report) {
  const bytes = await fetchBytes(url.href,LIMIT,signal,report);
  report?.({stage:'decode',loaded:bytes.byteLength,total:bytes.byteLength});
  const {scene} = await new GLTFLoader().parseAsync(bytes,'');
  scene.traverse(mesh=>{
    if (!mesh.isMesh) return;
    const material=mesh.material;
    if (material.map) material.map.anisotropy=4;
    mesh.castShadow=material.name!=='Windows';
    mesh.receiveShadow=true;
    if (material.name==='Windows') {
      material.metalness=0.12;
      material.roughness=0.13;
      material.opacity=0.74;
      material.depthWrite=false;
    }
  });
  // The source mesh has a blank, sloping plate recess on its hatch.
  const plate = document.createElement('canvas');
  plate.width=432; plate.height=132;
  const label=plate.getContext('2d');
  label.fillStyle='#101921';
  label.fillRect(0,0,432,132);
  label.fillStyle='#e0e9e5';
  label.fillRect(7,7,418,118);
  label.fillStyle='#162c45';
  label.font='bold 92px sans-serif';
  label.textAlign='center';
  label.fillText('TW · 042',216,100);
  const map=new THREE.CanvasTexture(plate);
  map.colorSpace=THREE.SRGBColorSpace;
  const tag=new THREE.Mesh(new THREE.PlaneGeometry(0.432,0.132),
    new THREE.MeshStandardMaterial({map,roughness:0.38,emissiveMap:map,emissive:0x393734}));
  tag.position.set(-0.003,0.761,2.258);
  tag.rotation.x=-0.35;
  scene.add(tag);
  contactShadow(scene,1.08,2.21);
  return scene;
}

export async function create(ctx) {
  ctx.signal.throwIfAborted();
  const lease=ctx.acquireModel('builtin:drive');
  ctx.signal.addEventListener('abort',lease.release,{once:true});
  let paint;
  try {
    const car=await lease.scene;
    ctx.signal.throwIfAborted();
    const wheels=['fl','fr','rl','rr'].map(end=>car.getObjectByName('wheel_'+end));
    const chassis=car.getObjectByName('Hybrid');
    const finish=chassis.material;
    const brake=uniform(0.85);
    paint=new THREE.MeshPhysicalNodeMaterial({
      name:'Pearl white',map:finish.map,roughness:0.29,metalness:0.17,
      side:finish.side, clearcoat:0.88,clearcoatRoughness:0.13,envMapIntensity:1.15,
    });
    // Mask only the red lenses in the original rear body atlas.
    const texel=texture(finish.map);
    const lens=smoothstep(0.035,0.27,texel.r.sub(texel.g.max(texel.b).mul(1.45)))
      .mul(smoothstep(1.25,1.66,positionLocal.z));
    paint.emissiveNode=vec3(1,0.032,0.009).mul(lens).mul(brake);
    chassis.material=paint;
    const journey=drive(ctx,car,wheels,brake);
    journey.ownsModels=true;
    journey.dispose=()=>{ paint.dispose(); lease.release(); };
    return journey;
  } catch (err) {
    paint?.dispose();
    lease.release();
    throw err;
  } finally {
    ctx.signal.removeEventListener('abort',lease.release);
  }
}

function drive(ctx,car,wheels,brake) {
  let lastYaw, lastSpeed=0, steer=0, grade=0, bank=0, lateral=0;
  const contact=new THREE.Vector3();
  const heights = new Float64Array(4);
  const wheelbase=wheels[2].position.z-wheels[0].position.z;
  const track=wheels[1].position.x-wheels[0].position.x;
  return createJourney(ctx, {
    extraKeys: ['KeyQ', 'KeyE', 'Space'],
    id: 'drive', cameraPivot: 0.78, followStreet:true, collider:[1.02,0.9], fov: 48, model: () => car, shadowSpan: 380, speed: 8, lineSpeed: 15, maxSpeed: 46,
    start(p) {
      if (!p.preset) return;
      p.pos.copy(p.local(p.preset.bridge || p.preset.a));
      p.pitch = 0.04;
    },
    tour(p, time) {
      const {bridge, yawDeg, span = 1400, a, b} = p.preset;
      if (bridge) {
        const center = p.local(bridge);
        const yaw = THREE.MathUtils.degToRad(yawDeg);
        const sy = Math.sin(yaw), cy = Math.cos(yaw);
        const z = -span * 0.5 + ((time * 32) % span);
        p.pos.set(center.x + z*sy + cy*4.2, center.y, center.z + z*cy - sy*4.2);
        p.yaw = Math.atan2(-sy, -cy);
        p.speed = 32;
      } else {
        const start = p.local(a), end = p.local(b);
        p.pos.lerpVectors(start, end, (time * 0.025) % 1);
        p.yaw = Math.atan2(start.x - end.x, start.z - end.z);
        p.speed = 26;
      }
      p.groundY = p.pos.y;
    },
    // Speed-dependent steering keeps the front tyres aligned with the
    // turning circle. S brakes before reversing, Space holds the brakes.
    controls(p,dt,turn,move) {
      const speed=Math.abs(p.speed), stop=p.down('Space');
      const braking=stop || move*p.speed<0;
      const target=braking ? 0 : move>0 ? 42 : move<0 ? -9 : 0;
      const step=dt*(braking ? 8.6 : move ? 4.6/(1+speed*0.036) : 0.87+speed*0.034);
      p.speed+=clamp(target-p.speed,-step,step);
      const lock=0.54/(1+speed*speed*0.009);
      steer+=(turn*lock-steer)*(1-Math.exp(-dt*8));
      p.yaw+=p.speed*dt*Math.tan(steer)/wheelbase;
      const slide=Number(p.down('KeyE'))-Number(p.down('KeyQ'));
      lateral+=(slide*Math.min(2.55,speed*0.38)-lateral)*(1-Math.exp(-dt*5));
    },
    move(p, dt) {
      p.pos.addScaledVector(p.back, -p.speed * dt);
      p.pos.addScaledVector(p.right,lateral*dt);
      p.ground();
    },
    camera(p, dt, now, auto) {
      // Fit the suspension plane through the four real wheel pivots.
      // Use the current deck as a reference at stacked intersections.
      if (p.pos.distanceToSquared(p.previous)>1e-7 || lastYaw!==p.yaw || car.userData.deck!==ctx.surfaceVersion()) {
        car.userData.deck=ctx.surfaceVersion();
        for (const [i,{position}] of wheels.entries()) {
          contact.copy(p.pos).addScaledVector(p.right,position.x).addScaledVector(p.back,position.z);
          heights[i]=ctx.sampleElevation(contact.x,contact.z,false,p.groundY+0.68,1.36) ?? p.groundY-0.012;
        }
        const [fl,fr,rl,rr]=heights;
        grade=clamp(Math.atan2(fl+fr-rl-rr,2*wheelbase),-0.34,0.34);
        bank=clamp(Math.atan2(fr+rr-fl-rl,2*track),-0.18,0.18);
        p.pos.y=p.groundY=(fl+fr+rl+rr)*0.25+0.009;
        p.camera.position.y=p.pos.y;
      }
      const ease=lastYaw==null ? 1 : 1-Math.exp(-dt*18);
      car.rotation.x+=(grade-car.rotation.x)*ease;
      car.rotation.z+=(bank-car.rotation.z)*ease;
      const angle=p.yaw-(lastYaw??p.yaw);
      const yawRate=Math.atan2(Math.sin(angle),Math.cos(angle))/Math.max(dt,0.001);
      const targetSteer=Math.atan2(yawRate*wheelbase,Math.max(4,Math.abs(p.speed)));
      if (auto) steer+=(clamp(targetSteer,-0.5,0.5)-steer)*(1-Math.exp(-dt*11));
      for (const [i,wheel] of wheels.entries()) {
        if (i<2) wheel.rotation.y=steer;
        wheel.children[0].rotation.x-=p.speed*dt/wheelRadius;
      }
      lastYaw=p.yaw;
      brake.value=(p.down('Space') || Math.abs(lastSpeed)-Math.abs(p.speed)>dt*4) ? 7.4 : 1.1;
      lastSpeed=p.speed;
      p.camera.position.addScaledVector(p.back, 7.75).addScaledVector(p.right, 1.50);
      p.camera.position.y += 2.52;
      p.camera.lookAt(p.pos.x - 8*p.back.x, p.pos.y + 0.50 + Math.sin(p.pitch)*9, p.pos.z - 8*p.back.z);
    },
  });
}
