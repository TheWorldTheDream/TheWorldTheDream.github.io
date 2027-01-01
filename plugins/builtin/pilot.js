import * as T from '../../vendor/three/three.webgpu.js';
import {paint, light, pivot, oval, rod, shell, box, bake, contactShadow} from './model-kit.js';

// Both variants have the same articulated skeleton. The walker has a soft
// shell and day pack, the aerial courier has a rigid visor and line reel.
export function traveler(aerial = false) {
  const root = new T.Group(), hips = pivot(root,0,0.91,0), torso = pivot(hips);
  const dark = paint(0x18232d,0.04,0.76), lapis = paint(0x284359,0.12,0.6);
  const jacket = paint(aerial ? 0xffb325 : 0x1f887c,0.1,0.55), pack = paint(0xe2612a,0.08,0.54);
  const cream = paint(0xffefd5), skin = paint(0xbf7956), hair = paint(0x2a201d);
  const metal = paint(0x93a3ac,0.63,0.3), lens = paint(0x0c2335,0.69,0.13);
  const glow = light(0x62ffe1,1.6);
  const axis = (parent,mat,sections) => {
    const o = shell(parent,mat,sections,0.83,16);
    o.rotation.x = -Math.PI/2;
    return o;
  };
  // Narrow waist, fuller thorax and rounded shoulder line.
  oval(hips,dark,0,0,0,0.187,0.136,0.136);
  axis(torso,jacket,[[-0.027,0.174,-0.118,0.12],[0.066,0.196,-0.129,0.14],
    [0.17,0.174,-0.108,0.126],[0.352,0.217,-0.135,0.153],[0.47,0.226,-0.112,0.128],
    [0.524,0.184,-0.084,0.094],[0.545,0.079,-0.088,0.087]]);
  oval(torso,dark,0,0.014,0,0.192,0.036,0.132);
  rod(torso,aerial?dark:skin,[0,0.49,0],[0,0.641,-0.006],0.075,0.062);
  oval(torso,aerial?dark:cream,0,0.518,0.058,0.183,0.081,0.132);
  const head=pivot(torso,0,0.57,-0.012);
  if (aerial) {
    oval(head,cream,0,0.115,0,0.141,0.164,0.158);
    oval(head,lens,0,0.12,-0.064,0.145,0.103,0.139);
    oval(head,jacket,0,0.193,0.041,0.085,0.096,0.121);
    box(head,glow,0,0.11,0.153,0.097,0.015,0.008);
    oval(torso,dark,0,0.3,0.11,0.135,0.209,0.078);
    rod(torso,metal,[0,0.331,0.148],[0,0.331,0.204],0.092,0.092,20);
    rod(torso,glow,[0,0.331,0.205],[0,0.331,0.21],0.059,0.059,20);
    rod(torso,dark,[0,0.331,0.213],[0,0.331,0.216],0.037);
  } else {
    oval(head,skin,0,0.109,-0.019,0.109,0.148,0.116);
    oval(head,hair,0,0.139,0.022,0.121,0.132,0.118);
    for (const s of [-1,1]) {
      oval(head,skin,s*0.106,0.107,-0.009,0.021,0.034,0.022);
      oval(head,hair,s*0.044,0.113,-0.124,0.01,0.009,0.01);
    }
    oval(head,cream,0,0.212,0.001,0.138,0.093,0.154);
    oval(head,cream,0,0.195,-0.137,0.112,0.015,0.103);
    box(head,jacket,0,0.205,0.155,0.078,0.021,0.006);
    oval(head,jacket,0,0.305,0,0.015,0.009,0.015);
    const bag=pivot(torso,0,0.273,0.156);
    axis(bag,pack,[[-0.184,0.117,-0.081,0.081],[-0.149,0.161,-0.094,0.087],
      [0.1,0.155,-0.084,0.078],[0.175,0.127,-0.062,0.061]]);
    oval(bag,pack,0,0.13,0.037,0.161,0.077,0.081);
    oval(bag,dark,0,-0.07,0.067,0.134,0.092,0.057);
    box(bag,cream,0,-0.032,0.119,0.195,0.013,0.01);
    rod(bag,jacket,[0.161,-0.126,0],[0.161,0.051,0],0.029);
    rod(bag,metal,[0.161,0.049,0],[0.161,0.075,0],0.022);
    bake(bag);
  }
  const legs=[], arms=[];
  for (const s of [-1,1]) {
    rod(torso,dark,[s*0.147,0.5,0.084],[s*0.104,0.08,0.198],0.025,0.021);
    rod(torso,dark,[s*0.141,0.516,0.114],[s*0.17,0.453,-0.108],0.024);
    if (!aerial) {
      box(torso,dark,s*0.084,0.388,0.269,0.028,0.109,0.015);
      box(torso,metal,s*0.084,0.355,0.279,0.036,0.025,0.009);
    }
    const shoulder=pivot(torso,s*0.221,0.457,0), elbow=pivot(shoulder,0,-0.293,0);
    shoulder.rotation.z=s*0.071;
    oval(shoulder,jacket,0,-0.03,0,0.095,0.104,0.098);
    rod(shoulder,jacket,[0,-0.03,0],[0,-0.293,0],0.094,0.067);
    rod(shoulder,cream,[0,-0.109,0],[0,-0.154,0],0.09,0.085);
    oval(elbow,jacket,0,0,0,0.068,0.074,0.07);
    rod(elbow,jacket,[0,0,0],[0,-0.236,0],0.072,0.047);
    rod(elbow,dark,[0,-0.209,0],[0,-0.261,0],0.052,0.044);
    oval(elbow,aerial?dark:skin,0,-0.308,-0.01,0.049,0.072,0.051);
    if (aerial) box(elbow,glow,0,-0.214,0.047,0.054,0.019,0.013);
    const thigh=pivot(hips,s*0.103,-0.002,0), knee=pivot(thigh,0,-0.421,0);
    thigh.rotation.z=s*0.021;
    rod(thigh,lapis,[0,0,0],[0,-0.421,0],0.108,0.078);
    oval(thigh,lapis,0,-0.083,0,0.113,0.155,0.118);
    if (aerial) rod(thigh,jacket,[0,-0.16,0],[0,-0.223,0],0.102,0.099);
    oval(knee,lapis,0,0,0,0.081,0.09,0.081);
    rod(knee,dark,[0,-0.016,0],[0,-0.361,0],0.083,0.057);
    rod(knee,cream,[0,-0.317,0],[0,-0.381,0],0.06);
    oval(knee,aerial?jacket:cream,0,-0.397,-0.048,0.08,0.064,0.151);
    oval(knee,dark,0,-0.449,-0.051,0.085,0.03,0.159);
    box(knee,pack,0,-0.398,0.093,0.079,0.025,0.016);
    bake(shoulder); bake(elbow); bake(thigh); bake(knee);
    legs.push({thigh,knee});
    arms.push({shoulder,elbow});
  }
  bake(hips); bake(torso); bake(head);
  if (!aerial) contactShadow(root,0.33,0.23);
  root.joints = {hips,torso,head,legs,arms};
  return root;
}

export function stridePose(model, phase, speed, airborne) {
  const { hips, torso, legs, arms } = model.joints;
  const pace=Math.min(1,speed/2.3), run=Math.min(1,speed/6.8);
  const w = Math.sin(phase);
  hips.position.y=0.91 + pace*(0.027*Math.abs(Math.cos(phase))-0.016);
  torso.rotation.set(-0.03-0.2*run,0.105*pace*w,0.037*pace*w);
  legs.forEach(({thigh,knee},i) => {
    const s=i?1:-1, f=phase+i*Math.PI;
    thigh.rotation.x=airborne ? 0.35+0.49*s : 0.06+(0.48+0.25*run)*Math.sin(f)*pace;
    knee.rotation.x=airborne ? -0.9 : -0.105-pace*(0.56+0.64*run)*Math.max(0,Math.cos(f));
    arms[i].shoulder.rotation.x=-0.16+0.49*pace*w*s;
    arms[i].shoulder.rotation.z=s*(airborne?0.68:0.081);
    arms[i].elbow.rotation.x=0.27+run*0.95;
  });
}
