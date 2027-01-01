import * as THREE from '../../vendor/three/three.webgpu.js';
import { createJourney, clamp } from './journey.js';

import {paint,light,part,pivot,oval,rod,shell,box,bake} from './model-kit.js';

export function createModel() {
  const g = new THREE.Group();
  const hull = pivot(g);
  const ice = paint(0xdedfd9,0.25,0.26), carbon=paint(0x172731,0.38,0.38);
  const copper = paint(0xff742d,0.35,0.35), lens=paint(0x133a54,0.7,0.12);
  const port=light(0xff4c39,2.2), starboard=light(0x58fbd0,2.2), iceBlue=light(0x8ceaff,1.9);
  const discMaterial = new THREE.MeshBasicMaterial({color:0xc9dfec,transparent:true,opacity:0.11,
    side:THREE.DoubleSide,depthWrite:false});
  shell(hull,carbon,[[-1.28,0.32,-0.24,0.13],[-0.79,0.605,-0.38,0.21],[0.49,0.511,-0.34,0.22],[1.27,0.35,-0.21,0.1]],0.54);
  shell(hull,ice,[[-1.32,0.25,-0.08,0.17],[-0.66,0.57,0.05,0.378],[0.41,0.541,0.07,0.448],[1.23,0.36,0.05,0.263]],0.61);
  oval(hull,carbon,0,0.365,0.16,0.347,0.152,0.737);
  box(hull,copper,0,0.512,0.14,0.096,0.026,0.85);
  oval(hull,carbon,0,-0.32,-1.19,0.31,0.265,0.28);
  rod(hull,lens,[0,-0.33,-1.27],[0,-0.33,-1.51],0.181,0.19,24);
  rod(hull,iceBlue,[0,-0.33,-1.51],[0,-0.33,-1.526],0.075,0.07,16);
  for (let i=-2;i<=2;i++) box(hull,iceBlue,i*0.081,0.018,1.274,0.048,0.049,0.025);
  for (const sx of [-1,1]) for (const sz of [-1,1]) {
    const x=sx*1.57, z=sz*1.38;
    rod(hull,carbon,[sx*0.32,0,sz*0.37],[x,0.13,z],0.179,0.087,8);
    rod(hull,ice,[sx*0.29,0.151,sz*0.38],[x,0.161,z],0.113,0.063,8);
    rod(hull,carbon,[x,-0.005,z],[x,0.34,z],0.141,0.151,16);
    rod(hull,copper,[x,0.19,z],[x,0.25,z],0.154,0.155,16);
    rod(hull,carbon,[sx*1.33,0.12,sz*1.22],[sx*1.12,-0.66,sz*1.25],0.059,0.032);
    rod(hull,carbon,[sx*1.12,-0.67,sz*1.11],[sx*1.12,-0.67,sz*1.43],0.048);
    const ring = part(hull,new THREE.TorusGeometry(1,0.048,6,36),carbon,x,0.29,z);
    ring.rotation.x=Math.PI/2;
    const guard = part(hull,new THREE.TorusGeometry(1,0.062,8,14,1.56),sz>0?copper:ice,x,0.29,z);
    guard.rotation.set(Math.PI/2,0,Math.atan2(sz,sx)-0.78);
    for (const angle of [0.8,2.9,5]) rod(hull,carbon,[x,0.091,z],[x+Math.sin(angle),0.27,z+Math.cos(angle)],0.032,0.02,6);
    oval(hull,sx>0 ? starboard : port,x+sx*0.698,0.304,z+sz*0.71,0.124,0.068,0.083);
    const wash=part(hull,new THREE.CircleGeometry(0.935,28),discMaterial,x,0.33,z);
    wash.rotation.x=-Math.PI/2;
    wash.castShadow=false;
    const rotor = pivot(g,x,0.36,z);
    rotor.name = 'rotor';
    rotor.userData.spin = sx*sz;
    rotor.rotation.y = sz;
    oval(rotor,copper,0,0.045,0,0.135,0.095,0.135);
    for (let i=0;i<3;i++) {
      const a=i*Math.PI*2/3;
      const blade=oval(rotor,carbon,Math.sin(a)*0.498,0,Math.cos(a)*0.498,0.077,0.024,0.437);
      blade.rotation.set(0,a,0.21,'YXZ');
      const tip=box(rotor,ice,Math.sin(a)*0.855,0,Math.cos(a)*0.855,0.087,0.026,0.056);
      tip.rotation.y=a;
    }
    bake(rotor);
  }
  bake(hull);
  g.scale.setScalar(0.55);
  return g;
}

function keepClear(p) {
  p.ground(true);
  p.pos.y = clamp(p.pos.y, Math.max(3, p.groundY + 2.5), Math.max(1150, p.groundY + 1150));
}

export function create(ctx) {
  let phase = 0;
  return createJourney(ctx, {
    extraKeys: ['KeyQ', 'KeyE', 'Space', 'PageUp', 'PageDown', 'ShiftLeft', 'ShiftRight', 'ControlLeft', 'ControlRight', 'KeyC'],
    id: 'drone', airborne: true, collider:[1.6,0], fov: 56, model: createModel, speed: 40, maxSpeed: 140,
    adjust(p, pos, altitude) {
      const ground = p.sampleElevation(pos.x, pos.z, false);
      if (ground != null && pos.y < ground + 45) pos.y = ground + Math.max(105, altitude > 0 && altitude < 300 ? altitude : 120);
    },
    start(p) {
      if (!p.preset) return;
      phase = 0;
      p.pos.copy(p.local([...p.preset.center, p.preset.altBase]));
      p.yaw = -0.85;
      p.pitch = -0.06;
    },
    ready(p) { p.ground(true); },
    takeOver(p, code) {
      p.speed = ['KeyW', 'ArrowUp'].includes(code) ? 45 : 0;
      p.pitch = 0;
    },
    tour(p, time, dt) {
      const { center, rx, rz, altBase, altAmp } = p.preset;
      const c = p.local([...center, altBase]);
      // Advance by distance, so a large figure-eight takes longer to fly
      // instead of multiplying the aircraft speed by the city radius.
      const vx = -rx * Math.sin(phase), vz = 2 * rz * Math.cos(phase * 2);
      const vy = 1.5 * altAmp * Math.cos(phase * 1.5);
      p.speed = 32;
      phase += dt * p.speed / Math.max(1, Math.hypot(vx,vy,vz));
      p.yaw = Math.atan2(-vx, -vz);
      p.pitch = Math.atan2(vy, Math.hypot(vx,vz));
      p.pos.set(c.x + Math.cos(phase) * rx, c.y + Math.sin(phase * 1.5) * altAmp, c.z + Math.sin(phase * 2) * rz);
    },
    move(p, dt) {
      p.pos.addScaledVector(p.back, -Math.cos(p.pitch) * p.speed * dt);
      p.pos.y += Math.sin(p.pitch) * p.speed * dt;
      if (p.down('Space', 'KeyE', 'PageUp')) p.pos.y += 84 * dt;
      if (p.down('ShiftLeft', 'ShiftRight', 'KeyQ', 'KeyC', 'ControlLeft', 'ControlRight', 'PageDown')) p.pos.y -= 84 * dt;
      keepClear(p);
    },
    camera(p, dt) {
      for (const r of p.rig.children) if (r.name === 'rotor') r.rotation.y += dt * 53 * r.userData.spin;
      p.rig.rotation.x = clamp(-p.speed * 0.0035, -0.32, 0.25);
      p.camera.position.addScaledVector(p.back, 7.8);
      p.camera.position.y += 2.55;
      p.camera.lookAt(p.pos.x - 9*p.back.x, p.pos.y + p.pitch*5 - 0.35, p.pos.z - 9*p.back.z);
    },
  });
}
