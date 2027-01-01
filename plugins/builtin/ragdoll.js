import { MathUtils, Matrix4, Quaternion, Vector3 } from '../../vendor/three/three.webgpu.js';
import { ballistic, gravity } from './swing-physics.js';

const up=new Vector3(0,1,0), down=new Vector3(0,-1,0);
const clamp=MathUtils.clamp;

// A small active ragdoll for the existing jointed courier. The tracked
// point in flight is the centre of mass, not the pelvis or the camera.
// Limb motion cannot feed net linear momentum into a released trajectory.
export function createRagdoll(collision) {
  const nodes=[], bones=[], limbs=[];
  const center=new Vector3(), speed=new Vector3();
  function particle(name,mass,radius) {
    const node={name,mass,radius,w:1/mass,p:new Vector3(),old:new Vector3(),v:new Vector3(),
      goal:new Vector3(),normal:new Vector3()};
    nodes.push(node);
    return node;
  }
  const brace=(a,b,length)=>bones.push({a,b,length});
  const pelvis=particle('pelvis',14,0.166);
  const chest=particle('chest',18,0.203);
  const head=particle('helmet',5,0.16);
  brace(pelvis,chest,0.457);
  brace(chest,head,0.229);
  for (const s of [-1,1]) {
    const side=s<0?'left':'right';
    const shoulder=particle(side+'Shoulder',3,0.095), hip=particle(side+'Hip',4,0.095);
    const elbow=particle(side+'Elbow',2,0.077), wrist=particle(side+'Hand',1,0.064);
    const knee=particle(side+'Knee',6,0.091), ankle=particle(side+'Foot',3,0.084);
    brace(chest,shoulder,0.221);
    brace(pelvis,shoulder,Math.hypot(0.457,0.221));
    brace(pelvis,hip,0.103);
    brace(chest,hip,Math.hypot(0.457,0.103));
    brace(shoulder,hip,Math.hypot(0.457,0.118));
    brace(shoulder,head,Math.hypot(0.229,0.221));
    brace(shoulder,elbow,0.293);
    brace(elbow,wrist,0.31);
    brace(hip,knee,0.421);
    brace(knee,ankle,0.397);
    limbs.push({s,shoulder,hip,elbow,wrist,knee,ankle});
  }
  brace(limbs[0].shoulder,limbs[1].shoulder,0.442);
  brace(limbs[0].hip,limbs[1].hip,0.206);
  const mass=nodes.reduce((total,node)=>total+node.mass,0);
  const d=new Vector3(), offset=new Vector3(), axes=new Matrix4();
  const right=new Vector3(), vertical=new Vector3(), front=new Vector3(), pull=new Vector3();
  const oldV=new Vector3(), oldCenter=new Vector3(), mean=new Vector3();
  const inv=new Quaternion(), q=new Quaternion(), axis=new Vector3(), pole=new Vector3();
  const point=new Vector3(), legBend=new Vector3(), armBend=new Vector3();
  let contacts=[], firstContact=null, rest=0, grounded=0, rested=false;
  const probe=new Vector3(Infinity,0,0), closest=new Vector3(), normal=new Vector3();
  const from=new Vector3(), intermediate=new Vector3();

  function average(key,out) {
    out.set(0,0,0);
    for (const node of nodes) out.addScaledVector(node[key],node.mass);
    return out.multiplyScalar(1/mass);
  }
  function align(key,target) {
    average(key,mean);
    offset.subVectors(target,mean);
    for (const n of nodes) n[key].add(offset);
  }
  function targets(position,velocity,heading,line,turn,standing=false,brace=0) {
    const anchor=line?.target;
    const tension=anchor ? clamp(line.load/(1.25*gravity),0,1) : 0;
    const dive=standing ? 0 : clamp(-velocity.y/22,0,1);
    if (anchor) pull.subVectors(anchor,position).normalize();
    vertical.copy(up).addScaledVector(heading,standing?0.09:0.29+dive*0.85-brace*0.62);
    if (anchor) vertical.lerp(pull,0.28+0.55*tension);
    right.crossVectors(heading,up).normalize();
    vertical.addScaledVector(right,turn*0.16).normalize();
    right.crossVectors(heading,vertical).normalize();
    front.crossVectors(vertical,right);
    pelvis.goal.copy(position);
    chest.goal.copy(position).addScaledVector(vertical,0.457);
    head.goal.copy(chest.goal).addScaledVector(vertical,0.225).addScaledVector(front,0.043);
    for (const {s,shoulder,elbow,wrist,hip,knee,ankle} of limbs) {
      hip.goal.copy(position).addScaledVector(right,0.103*s);
      shoulder.goal.copy(chest.goal).addScaledVector(right,0.221*s);
      const angle=standing?0.13:(s===1 ? 0.34 : 0.94)+tension*0.35-dive*0.39+brace*0.84;
      const bend=angle-(standing ? 0.21 : (s===1 ? 0.93 : 1.32)+tension*0.28+brace*0.52);
      knee.goal.copy(hip.goal).addScaledVector(vertical,-0.421*Math.cos(angle))
        .addScaledVector(front,0.421*Math.sin(angle)).addScaledVector(right,s*(standing?0.018:0.094));
      ankle.goal.copy(knee.goal).addScaledVector(vertical,-0.397*Math.cos(bend))
        .addScaledVector(front,0.397*Math.sin(bend));
      if (anchor && s===1) {
        // Reach ahead of the trunk; the elbow softens under a slack line.
        elbow.goal.copy(shoulder.goal).addScaledVector(pull,0.29).addScaledVector(right,0.09-0.065*tension);
        wrist.goal.copy(shoulder.goal).addScaledVector(pull,0.595);
      } else {
        const spread=standing?0.14:1.18+0.24*dive+s*turn*0.19-brace*0.97;
        elbow.goal.copy(shoulder.goal).addScaledVector(right,s*0.293*Math.sin(spread))
          .addScaledVector(vertical,-0.293*Math.cos(spread)).addScaledVector(front,standing?-0.025:-0.16);
        wrist.goal.copy(elbow.goal).addScaledVector(right,s*0.284*Math.sin(spread))
          .addScaledVector(vertical,-0.284*Math.cos(spread)).addScaledVector(front,standing?0.11:0.16);
      }
    }
    align('goal',position);
  }
  function reset(position,heading) {
    speed.set(0,0,0);
    center.copy(position);
    targets(position,speed,heading,null,0,true);
    for (const n of nodes) {
      n.p.copy(n.goal);
      n.v.set(0,0,0);
      n.normal.set(0,0,0);
    }
    project(8,false);
    align('p',position);
    probe.x=Infinity;
    firstContact=null;
    rested=false;
    rest=grounded=0;
  }

  // Hands and feet have fixed endpoints on a wall. Solve the intermediate
  // joint in the plane of its bend without stretching the authored limb.
  function plantLimb(a,b,c,l1,l2,bend) {
    axis.subVectors(c.p,a.p);
    const length=axis.length();
    axis.multiplyScalar(1/length);
    pole.copy(bend).addScaledVector(axis,-axis.dot(bend)).normalize();
    const x=(l1*l1-l2*l2+length*length)/(2*length);
    b.p.copy(a.p).addScaledVector(axis,x).addScaledVector(pole,Math.sqrt(Math.max(0,l1*l1-x*x)));
  }
  // Feed grounded poses through the same world-space skeleton as flight.
  // A forward shoulder roll coils the knees and arms before rotating the
  // trunk. Replant the lowest joint on each step, including the shoulders.
  function support(position,velocity,heading,phase,roll,stride,wall) {
    const clinging=phase==='wall', rolling=phase==='rolling';
    const pace=clamp(velocity.length()/2.4,0,1);
    const tuck=rolling ? MathUtils.smoothstep(Math.min(roll,1-roll),0,0.26) : 0;
    const pitch=rolling ? 2*Math.PI*MathUtils.smoothstep(roll,0,1)+0.11+0.45*tuck : 0.1;
    front.copy(clinging?wall:heading);
    if (clinging) front.negate();
    right.crossVectors(front,up);
    vertical.copy(up).multiplyScalar(Math.cos(pitch)).addScaledVector(front,Math.sin(pitch))
      .addScaledVector(right,tuck*0.32).normalize();
    front.crossVectors(vertical,right).normalize();
    right.crossVectors(front,vertical);
    pelvis.p.copy(position);
    chest.p.copy(pelvis.p).addScaledVector(vertical,0.457);
    const chin=0.12+0.72*tuck;
    head.p.copy(chest.p).addScaledVector(vertical,0.229*Math.cos(chin)).addScaledVector(front,0.229*Math.sin(chin));
    const segment=(a,b,len,angle)=>b.p.copy(a.p).addScaledVector(vertical,-len*Math.cos(angle))
      .addScaledVector(front,len*Math.sin(angle));
    for (const {s,hip,shoulder,knee,ankle,elbow,wrist} of limbs) {
      hip.p.copy(pelvis.p).addScaledVector(right,0.103*s);
      shoulder.p.copy(chest.p).addScaledVector(right,0.221*s);
      const step=s*Math.sin(stride)*pace;
      if (clinging) {
        wrist.p.copy(shoulder.p).addScaledVector(right,s*0.12).addScaledVector(wall,-0.35)
          .addScaledVector(up,0.28-0.1*s+step*0.07);
        ankle.p.copy(hip.p).addScaledVector(right,s*0.18).addScaledVector(wall,-0.28)
          .addScaledVector(up,-0.52+s*0.08-step*0.08);
        armBend.copy(front).negate().addScaledVector(right,s*0.9);
        legBend.copy(front).addScaledVector(right,s*1.9);
        plantLimb(shoulder,elbow,wrist,0.293,0.31,armBend);
        plantLimb(hip,knee,ankle,0.421,0.397,legBend);
      } else {
        const lift=rolling?0:Math.max(0,s*Math.cos(stride))*pace;
        const strideAngle=rolling?0:step*0.48;
        segment(hip,knee,0.421,0.20+strideAngle+0.48*lift+1.99*tuck);
        segment(knee,ankle,0.397,0.02+strideAngle-0.48*lift-0.30*tuck);
        segment(shoulder,elbow,0.293,-0.13-strideAngle+0.54*tuck);
        segment(elbow,wrist,0.31,0.32-strideAngle+0.73*tuck);
      }
    }
    if (!clinging) {
      let bottom=Infinity;
      for (const n of nodes) bottom=Math.min(bottom,n.p.y-n.radius);
      average('p',mean);
      offset.subVectors(position,mean).y=position.y-0.98-bottom;
      for (const n of nodes) n.p.add(offset);
    }
    for (const n of nodes) {
      n.old.copy(n.p);
      n.v.copy(velocity);
      n.normal.set(0,0,0);
    }
    average('p',center);
    speed.copy(velocity);
    firstContact=null;
    rested=false;
  }
  function link(a,b,length) {
    d.subVectors(b.p,a.p);
    const distance=d.length();
    if (distance<1e-8) return;
    const correction=(distance-length)/(distance*(a.w+b.w));
    a.p.addScaledVector(d,correction*a.w);
    b.p.addScaledVector(d,-correction*b.w);
  }
  // One-sided bend limits. A knee folds toward the front of the body;
  // elbows point back and out, including when a limb hangs upside down.
  function frame() {
    vertical.subVectors(chest.p,pelvis.p).normalize();
    right.subVectors(limbs[1].shoulder.p,limbs[0].shoulder.p);
    front.crossVectors(vertical,right).normalize();
    right.crossVectors(front,vertical).normalize();
  }
  function limit(a,b,c,minReach,pole) {
    axis.subVectors(c.p,a.p);
    const length=axis.length();
    if (length<1e-8) return;
    if (length<minReach) link(a,c,minReach);
    axis.multiplyScalar(1/length);
    d.copy(pole).addScaledVector(axis,-axis.dot(pole)).normalize();
    const dot=offset.subVectors(b.p,a.p).dot(d);
    if (dot>=0) return;
    b.p.addScaledVector(d,-0.7*dot);
    c.p.addScaledVector(d,0.55*dot);
    a.p.addScaledVector(d,0.05*dot);
  }
  function project(count,tumbling) {
    for (let i=0;i<count;i++) {
      frame();
      for (const {s,hip,knee,ankle,shoulder,elbow,wrist} of limbs) {
        legBend.copy(front).addScaledVector(right,s*0.22);
        armBend.copy(front).negate().addScaledVector(right,s*0.52);
        limit(hip,knee,ankle,0.29,legBend);
        limit(shoulder,elbow,wrist,0.194,armBend);
        if (tumbling) {
          if (wrist.p.distanceToSquared(head.p)<0.23**2) link(wrist,head,0.23);
          if (knee.p.distanceToSquared(chest.p)<0.30**2) link(knee,chest,0.30);
        }
      }
      if (head.p.distanceToSquared(pelvis.p)<0.648**2) link(head,pelvis,0.648);
      for (const bone of bones) link(bone.a,bone.b,bone.length);
      if (tumbling) surfaces();
    }
  }

  let floor=-Infinity;
  function broadphase(position,height) {
    floor=height ?? -Infinity;
    if (!collision?.enabled) {contacts.length=0; probe.x=Infinity; return;}
    if (probe.distanceToSquared(position)<0.8**2) return;
    probe.copy(position);
    contacts.length=0;
    collision.nearby(position,2.6,face=>{
      if (face.closestPointToPoint(position,closest).distanceToSquared(position)<2.6**2) {
        contacts.push(face.clone());
      }
    });
  }
  function surfaces() {
    for (const n of nodes) {
      if (n.p.y<floor+n.radius) {
        n.p.y=floor+n.radius;
        n.normal.copy(up);
      }
      for (const tri of contacts) {
        tri.closestPointToPoint(n.p,closest);
        normal.subVectors(n.p,closest);
        let distance=normal.length();
        if (distance<1e-8) {normal.subVectors(n.old,closest).normalize();}
        else normal.multiplyScalar(1/distance);
        // Use the approach side to catch a hand or foot passing through
        // a thin face in one step at high speed.
        if (offset.subVectors(n.old,closest).dot(normal)<0) {
          normal.negate();
          distance=-distance;
        }
        if (distance>=n.radius) continue;
        n.normal.copy(normal);
        n.p.addScaledVector(normal,n.radius-distance+1e-5);
      }
    }
  }
  function advance(dt,position,velocity,heading,line,height,turn,tumbling,brace) {
    if (rested) return;
    oldV.copy(speed);
    oldCenter.copy(center);
    if (!tumbling) targets(position,velocity,heading,line,turn,false,brace);
    for (const n of nodes) {
      n.old.copy(n.p);
      n.normal.set(0,0,0);
      if (tumbling) {
        // Dissipate relative joint velocities, not free-fall velocity.
        n.v.lerp(oldV,1-Math.exp(-1.8*dt));
        ballistic(n.p,n.v,dt);
      } else {
        const grip=line.target && n===limbs[1].wrist;
        const spring=grip?41:n===chest?17:n===pelvis?13:n===head?18:10;
        n.p.sub(oldCenter).add(position);
        n.p.addScaledVector(d.subVectors(n.v,oldV),dt*Math.exp(-1.55*spring*dt));
        n.p.lerp(n.goal,Math.min(1,spring*spring*dt*dt));
      }
    }
    broadphase(tumbling?oldCenter:position,height);
    project(tumbling?9:5,tumbling);
    if (!tumbling) {
      align('p',position);
      surfaces();
      if (nodes.some(n=>n.normal.lengthSq()>0)) project(16,true);
    }
    let support=false, maxSpeed=0;
    for (const n of nodes) {
      n.v.subVectors(n.p,n.old).multiplyScalar(1/dt);
      if (tumbling) n.v.y-=0.5*gravity*dt;
      if (n.normal.lengthSq()>0) {
        const vn=n.v.dot(n.normal);
        n.v.addScaledVector(n.normal,-vn);
        // Tangential sliding and a small, inelastic normal rebound.
        n.v.multiplyScalar(Math.exp(-dt*15)).addScaledVector(n.normal,vn< -2 ? -vn*0.11 : 0);
        if (n.normal.y>0.6) support=true;
        // In controlled flight the motion solver decides when to land or
        // grab a wall. A brushing fingertip should not start a passive fall.
        if (brace===undefined) firstContact ??= {joint:n.name,landed:n.normal.y>0.6};
      }
      maxSpeed=Math.max(maxSpeed,n.v.length());
    }
    average('p',center);
    average('v',speed);
    if (tumbling) {
      grounded=support ? grounded+dt : 0;
      rest=grounded && maxSpeed<0.24 ? rest+dt : 0;
      if (rest>0.3 || (grounded>2.4 && maxSpeed<1)) {
        rested=true;
        speed.set(0,0,0);
        for (const n of nodes) n.v.set(0,0,0);
      }
    }
  }

  // Recover exact bone rotations from the simulated joint positions.
  // Keep the authored bone lengths even at the instant of an impact.
  function limbRotation(parent,upper,lower,a,b,c,l1,l2,bend,minReach) {
    axis.subVectors(c.p,a.p);
    const distance=clamp(axis.length(),minReach,l1+l2-0.0003);
    axis.normalize();
    pole.copy(bend).addScaledVector(axis,-axis.dot(bend)).normalize();
    d.subVectors(b.p,a.p);
    d.addScaledVector(axis,-axis.dot(d));
    if (d.lengthSq()>1e-6 && d.dot(pole)>0) pole.lerp(d.normalize(),0.7).normalize();
    const x=(l1*l1-l2*l2+distance*distance)/(2*distance);
    point.copy(axis).multiplyScalar(x).addScaledVector(pole,Math.sqrt(Math.max(0,l1*l1-x*x)));
    inv.copy(parent).invert();
    upper.quaternion.setFromUnitVectors(down,d.copy(point).normalize().applyQuaternion(inv));
    inv.premultiply(q.copy(upper.quaternion).invert());
    lower.quaternion.setFromUnitVectors(down,d.copy(axis).multiplyScalar(distance).sub(point).normalize().applyQuaternion(inv));
  }
  const trunk=new Quaternion();
  function pose(model) {
    const joints=model.joints;
    frame();
    axes.makeBasis(right,vertical,d.copy(front).negate());
    trunk.setFromRotationMatrix(axes);
    model.position.copy(pelvis.p);
    joints.hips.position.set(0,0,0);
    right.subVectors(limbs[1].hip.p,limbs[0].hip.p);
    d.crossVectors(right,vertical).normalize();
    right.crossVectors(vertical,d).normalize();
    joints.hips.quaternion.setFromRotationMatrix(axes.makeBasis(right,vertical,d));
    joints.torso.quaternion.copy(joints.hips.quaternion).invert().multiply(trunk);
    d.subVectors(head.p,chest.p).normalize().applyQuaternion(inv.copy(trunk).invert());
    joints.head.quaternion.setFromUnitVectors(up,d);
    for (let i=0;i<2;i++) {
      const {s,hip,knee,ankle,shoulder,elbow,wrist}=limbs[i];
      const leg=joints.legs[i], arm=joints.arms[i];
      legBend.copy(front).addScaledVector(right,s*0.22);
      armBend.copy(front).negate().addScaledVector(right,s*0.52);
      limbRotation(joints.hips.quaternion,leg.thigh,leg.knee,hip,knee,ankle,0.421,0.397,legBend,0.29);
      limbRotation(trunk,arm.shoulder,arm.elbow,shoulder,elbow,wrist,0.293,0.31,armBend,0.194);
    }
  }
  return {
    center,speed,nodes,pose,reset,support,
    get contact(){return firstContact?.joint ?? null;},
    get sleeping(){return rested;},
    get maxError(){return Math.max(...bones.map(({a,b,length})=>Math.abs(a.p.distanceTo(b.p)-length)));},
    fly(dt,position,velocity,heading,line,height,turn=0,brace) {
      broadphase(position,height);
      const near=contacts.length || position.y<floor+1.8;
      const steps=near ? clamp(Math.ceil(dt*velocity.length()/0.045),1,16) : 1;
      from.copy(center);
      for (let i=1;i<=steps;i++) {
        intermediate.lerpVectors(from,position,i/steps);
        advance(dt/steps,intermediate,velocity,heading,line,height,turn,!!firstContact,brace);
      }
      return firstContact ? firstContact.landed ? 'landed' : 'impact' : null;
    },
    tumble(dt,height) {
      const steps=clamp(Math.ceil(dt*speed.length()/0.045),1,16);
      for (let i=0;i<steps;i++) advance(dt/steps,null,null,null,null,height,0,true);
      return rested;
    },
  };
}
