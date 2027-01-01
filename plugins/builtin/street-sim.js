import { Vector3 } from '../../vendor/three/three.webgpu.js';
import { createClimbRoutes } from './street-climb.js';

// The two game overlays share metres, seconds and a single fixed clock.
// Buildings never enter the damageable entity list.
export const limits={towers:36,level:3,wave:100,zombies:200};
export const towers={
  gun:   {color:0xffcf64,hp:260,range:32,power:10,delay:0.125},
  arrow: {color:0x94ed99,hp:190,range:51,power:67,delay:0.87},
  cannon:{color:0xff9361,hp:380,range:42,power:82,delay:1.62},
  arc:   {color:0xcf9cff,hp:205,range:25,power:36,delay:0.68},
  ice:   {color:0x70dfff,hp:230,range:26,power:17,delay:0.78},
  fire:  {color:0xff675a,hp:290,range:15,power:12,delay:0.2},
};
export const infected={
  runner: {hp:63,speed:5.6,reach:1.2,power:10,delay:0.68,size:0.97,color:0xff714e},
  brute:  {hp:238,speed:2.2,reach:1.8,power:36,delay:1.4,size:1.33,color:0xf7ab51},
  spitter:{hp:84,speed:3.1,reach:15,power:16,delay:1.75,size:1.02,color:0xd0ec60},
  climber:{hp:94,speed:4.2,reach:1.4,power:15,delay:0.94,size:0.92,color:0xec76c2},
};
const life={
  people:{hp:70,count:10,radius:0.33,height:0.96},
  cars:{hp:195,count:3,radius:1.58,height:0.8},
  plants:{hp:90,count:7,radius:0.65,height:1.1},
};
const dt=1/30;
const up=new Vector3(0,1,0);
const tau=2*Math.PI;
const flatDistance=(a,b)=>Math.hypot(a.x-b.x,a.z-b.z);
export function climbPhase(z) {
  const plan=z.ascent;
  if (!plan) return;
  if (!z.climbing) return 'approach';
  if (z.onRoof) return 'roof';
  if (plan.next===0) return 'exit';
  if (plan.next===1 && !plan.down && z.p.distanceToSquared(plan.path.points[1])>0.08) return 'approach';
  return plan.down?'descend':'ascend';
}
export function towerStats(type,level) {
  const def=towers[type], tier=level-1;
  return {maxHp:Math.round(def.hp*(1+tier*0.55)),range:Math.round(def.range*(1+tier*0.13)),
    power:Math.round(def.power*(1+tier*0.38)),delay:def.delay/(1+tier*0.12)};
}

export function createStreetSim(sites, random=Math.random) {
  const defenses=[], zombies=[], residents=[], borrowed=new Map(), damaged=new Set(), effects=[];
  const scratch=new Vector3(), direction=new Vector3();
  const pendingTurns=[];
  const climbs=createClimbRoutes(sites), occupied=new Set();
  const stats={kills:0,lost:0,waves:0,turned:0};
  let serial=0,accumulator=0,time=0,searches=0;
  const state={defenses,zombies,residents,effects,stats,pendingTurns,paused:false};
  function entity(kind,type,base,hp,height,radius,id=++serial) {
    return {id,kind,type,p:base.clone(),center:base.clone().setY(base.y+height),
      hp,maxHp:hp,height,radius,yaw:random()*tau,walk:random()*tau,step:0,cooldown:0,
      hit:0,burn:0,slow:0,target:null,check:0,route:[],stuck:0};
  }
  function canPlace({base}) {
    if (defenses.length>=limits.towers) return 'towerLimit';
    if (defenses.some(t=>t.base.distanceToSquared(base)<2.5**2)) return 'tooClose';
    return null;
  }
  function place(type,site) {
    if (!Object.hasOwn(towers,type) || !site || canPlace(site)) return;
    const {base,normal,surface}=site;
    const joint=base.clone().addScaledVector(normal,1.35);
    const t=entity('tower',type,joint,towers[type].hp,0,0.96);
    Object.assign(t,towerStats(type,1),{level:1,surface,base:base.clone(),normal:normal.clone(),
      aim:surface==='wall'?normal.clone():new Vector3(0,0,1),kills:0});
    alignMount(t);
    defenses.push(t);
    // Only move locally generated props. A facade mount never displaces
    // anything on the street below, and city instances keep their positions.
    if (surface==='ground') for (let i=residents.length-1;i>=0;i--) {
      const e=residents[i];
      const radius=e.type==='cars'?2.25:e.radius;
      if (e.type==='people' || e.p.distanceToSquared(base)>(radius+1.16)**2) continue;
      const nearby=freeSpot(base,radius+1.3,9,radius,true);
      if (!nearby) {e.hp=0;residents.splice(i,1);continue;}
      e.p.copy(nearby);
      e.center.copy(nearby).y+=e.height;
      if (e.type==='cars') e.yaw=sites.parkingYaw?.(nearby)??e.yaw;
    }
    return t;
  }
  // The stable massing shell can protrude past a recessed detailed bay.
  // Keep the visible mount flush and test combat from outside that shell.
  function alignMount(t) {
    t.center.copy(t.p);
    if (t.surface!=='wall' || !sites.wallLane) return;
    const outer=sites.wallLane(t,t.p.y,0,scratch);
    const offset=outer.sub(t.p).dot(t.normal);
    if (offset>0 && offset<2.5) t.center.addScaledVector(t.normal,offset+0.22);
  }
  function upgrade(t) {
    if (!defenses.includes(t) || t.level>=limits.level || t.hp<=0) return false;
    const missing=t.maxHp-t.hp;
    Object.assign(t,towerStats(t.type,++t.level));
    t.hp=t.maxHp-missing;
    effect('upgrade',t.p,t.p,0x78ffd4,0.55);
    return true;
  }
  function remove(t) {
    const i=defenses.indexOf(t);
    if (i<0) return;
    defenses.splice(i,1);
    t.hp=0;
  }
  function effect(kind,a,b,color,duration) {
    if (effects.length>=320) effects.shift();
    effects.push({kind,from:a.clone(),to:b.clone(),color,duration,age:0});
  }
  function damage(target,value,owner) {
    if (target.hp<=0) return;
    target.hp=Math.max(0,target.hp-value);
    target.hit=0.13;
    if (target.hp>0) return;
    if (target.kind==='zombie') {
      stats.kills++;
      if (owner) owner.kills++;
    } else {
      stats.lost++;
      if (target.kind==='resident' && target.type==='people' && owner?.kind==='zombie') {
        pendingTurns.push(target);
        return;
      }
      if (target.group) {
        target.group.remove(target.index);
        damaged.add(target.group);
      }
    }
    effect('burst',target.center,target.center,target.kind==='zombie'?0xf89a70:0xb1ecf2,0.36);
  }
  function addZombie(type,base,id) {
    const def=infected[type];
    const z=entity('zombie',type,base,def.hp,def.size,def.size*0.33,id);
    zombies.push(z);
    return z;
  }
  // Commit deaths once, after all attacks. Keep the old target dead even
  // though the new actor inherits its identity, position and facing.
  function turnPeople() {
    while (pendingTurns.length && zombies.length<limits.zombies) {
      const person=pendingTurns.shift();
      const z=addZombie('runner',person.p,person.id);
      z.yaw=person.yaw;
      z.converted=true;
      z.rising=1;
      stats.turned++;
      effect('turn',z.p,z.p,infected.runner.color,1);
    }
  }
  function freeSpot(center,near,far,radius,parked=false) {
    for (let i=0;i<32;i++) {
      const a=random()*tau, r=near+random()*(far-near);
      const x=center.x+r*Math.sin(a), z=center.z+r*Math.cos(a), y=sites.floor(x,z);
      if (y==null || parked && sites.onRoad?.(x,z,y)) continue;
      scratch.set(x,y,z);
      const blocks=e=>e.hp>0 && (e.base||e.p).distanceToSquared(scratch)<
        ((e.kind==='tower'?1.16:e.type==='cars'?2.25:e.radius)+radius)**2;
      if (residents.some(blocks) || zombies.some(blocks) || defenses.some(blocks)) continue;
      const exact=sites.exact(x,z);
      if (exact!=null && Math.abs(y-exact)<1.2) return new Vector3(x,exact,z);
    }
  }
  function spawn(center,count,type='mixed') {
    if (!Number.isInteger(count) || count<1 || count>limits.wave ||
        (type!=='mixed' && !Object.hasOwn(infected,type))) return 0;
    const amount=Math.min(count,limits.zombies-zombies.length);
    const mixed=['runner','spitter','brute','climber','runner','climber','runner'];
    const offset=Math.floor(random()*4);
    let created=0;
    for (let i=0;i<amount;i++) {
      const variant=type==='mixed' ? mixed[(i+offset)%mixed.length] : type;
      const def=infected[variant];
      const base=freeSpot(center,9,22,def.size*0.37) || freeSpot(center,5,38,def.size*0.37);
      if (!base) break;
      const z=addZombie(variant,base);
      if (variant==='climber') z.origin=center.clone();
      created++;
    }
    if (created) stats.waves++;
    return created;
  }
  function populate(center,preferences,refill=true) {
    for (let i=residents.length-1;i>=0;i--) {
      const e=residents[i];
      if (!e.hp || !preferences.enabled || !preferences[e.type] || !center || flatDistance(e.p,center)>60) {
        e.hp=0;
        residents.splice(i,1);
      }
    }
    if (!center || !preferences.enabled || !refill) return;
    for (const [type,def] of Object.entries(life)) {
      if (!preferences[type]) continue;
      const count=residents.filter(e=>e.type===type).length+(type==='people'?pendingTurns.length:0);
      for (let i=count;i<def.count;i++) {
        // Start people on pavements where possible. They can still cross a
        // road when walking or escaping, unlike planters and parked cars.
        const p=freeSpot(center,type==='people'?5:10,24,type==='cars'?2.25:def.radius,true) ||
          (type==='people' && freeSpot(center,5,24,def.radius));
        if (!p) break;
        const e=entity('resident',type,p,def.hp,def.height,def.radius);
        if (type==='cars') e.yaw=(sites.parkingYaw?.(p)??0)+(e.yaw>Math.PI?Math.PI:0);
        residents.push(e);
      }
    }
  }
  // Re-use nearby instanced trees and traffic as targets. Borrow identities,
  // never duplicate geometry. A reset restores even a streamed-out instance.
  function syncInstances(visit) {
    for (const obj of borrowed.values()) obj.seen=false;
    visit((group,index,p)=>{
      const id=group.parts[0].uuid+'/'+index;
      const def=life[group.kind];
      let e=borrowed.get(id);
      if (!e) {
        e=entity('ambient',group.kind,p,def.hp,def.height,def.radius);
        e.group=group;
        e.index=index;
        borrowed.set(id,e);
      }
      e.seen=true;
      e.p.copy(p);
      e.center.copy(p).y+=e.height;
    });
    for (const [id,obj] of borrowed) if (!obj.seen || obj.hp<=0) {
      obj.hp=0;
      borrowed.delete(id);
    }
  }
  function clearHorde() {
    zombies.length=effects.length=pendingTurns.length=0;
    occupied.clear();
    for (const group of damaged) group.restore();
    damaged.clear();
    borrowed.clear();
    for (const t of defenses) { t.target=null; t.kills=0; }
    Object.assign(stats,{kills:0,lost:0,waves:0,turned:0});
  }
  function clearTowers() {
    for (const t of defenses) t.hp=0;
    defenses.length=0;
    for (const z of zombies) z.burn=0;
    effects.length=0;
  }
  function shoot(t) {
    if (t.cooldown>0 || !zombies.length) return;
    let closest=t.range, victim;
    for (const z of zombies) {
      if (z.hp<=0) continue;
      const d=t.p.distanceTo(z.center);
      if (d>closest || !sites.clear(t.center,z.center)) continue;
      closest=d;
      victim=z;
    }
    if (!victim) {t.cooldown=0.15;return;}
    t.cooldown=t.delay;
    t.aim.subVectors(victim.center,t.p).normalize();
    const color=towers[t.type].color;
    const hit=(z,scale)=>damage(z,t.power*scale,t);
    effect(t.type,t.p,victim.center,color,t.type==='gun'?0.075:0.19);
    if (t.type==='arc') {
      const chain=new Set([victim]);
      hit(victim,1);
      for (let i=1;i<2+t.level;i++) {
        let next,limit=8;
        for (const z of zombies) {
          if (z.hp<=0 || chain.has(z)) continue;
          const d=victim.center.distanceTo(z.center);
          if (d<limit && sites.clear(victim.center,z.center)) {next=z;limit=d;}
        }
        if (!next) break;
        effect('arc',victim.center,next.center,color,0.2);
        chain.add(next);
        hit(next,0.82**i);
        victim=next;
      }
    } else if (t.type==='cannon' || t.type==='ice') {
      const frost=t.type==='ice';
      const radius=(frost?4.5:3)+t.level*0.6;
      effect(frost?'freeze':'blast',victim.center,victim.center,color,0.4);
      for (const z of zombies) {
        const d=z.p.distanceTo(victim.p);
        if (d>radius || !sites.clear(victim.center,z.center)) continue;
        if (frost) z.slow=2.6;
        hit(z,1-0.55*d/radius);
      }
    } else if (t.type==='fire') {
      for (const z of zombies) {
        direction.subVectors(z.center,t.p);
        if (direction.lengthSq()>t.range*t.range || direction.normalize().dot(t.aim)<0.9 ||
            !sites.clear(t.center,z.center)) continue;
        z.burn=2.5;
        z.burner=t;
        hit(z,1);
      }
    } else {
      hit(victim,1);
      // Bolts can pierce a second enemy in line.
      if (t.type==='arrow') for (const z of zombies) {
        if (z===victim || z.hp<=0) continue;
        direction.subVectors(z.center,t.p);
        const along=direction.dot(t.aim);
        if (along<closest || along>t.range || direction.lengthSq()-along**2>1 ||
            !sites.clear(victim.center,z.center)) continue;
        effect('arrow',victim.center,z.center,color,0.14);
        hit(z,0.82);
        break;
      }
    }
  }
  function move(e,dx,dz,speed) {
    const length=Math.hypot(dx,dz);
    if (length<0.01) return false;
    e.yaw=Math.atan2(dx,dz);
    const d=Math.min(speed*dt,length);
    const x=e.p.x+dx*d/length, z=e.p.z+dz*d/length;
    const y=sites.floor(x,z);
    if (y==null || Math.abs(y-e.p.y)>1.25) return false;
    // Walkers turn at a parked car or planter. An attacker in contact
    // with an obstacle can strike that object instead of walking through it.
    for (const obj of residents) {
      if (obj.type==='people' || obj.hp<=0 || obj===e.target || Math.abs(obj.p.y-y)>1.35) continue;
      const radius=e.radius+obj.radius;
      const dx=x-obj.p.x,dz=z-obj.p.z;
      if (dx*dx+dz*dz>=radius*radius) continue;
      if (e.kind==='zombie' && sites.clear(e.center,obj.center)) {
        e.target=obj;
        e.route.length=0;
        e.check=1;
      }
      return false;
    }
    e.p.set(x,e.p.y+(y-e.p.y)*0.42,z);
    e.center.copy(e.p).y+=e.height;
    e.walk+=d*3.2;
    e.step=speed;
    return true;
  }
  function wander(e,speed) {
    if (e.turnAt==null || time>=e.turnAt) {
      e.yaw+=random()*2.6-1.3;
      e.turnAt=time+1+random()*2;
    }
    if (!move(e,Math.sin(e.yaw),Math.cos(e.yaw),speed)) e.yaw+=2.2;
  }
  function flee(e) {
    let danger,nearest=9;
    for (const z of zombies) {
      const d=e.p.distanceTo(z.p);
      if (d<nearest) {nearest=d;danger=z;}
    }
    if (danger && move(e,e.p.x-danger.p.x,e.p.z-danger.p.z,3.4)) return;
    wander(e,1.12);
  }
  function planClimb(z) {
    let path,tower,best=Infinity;
    function consider(candidate,t) {
      if (occupied.has(candidate)) return;
      const foot=candidate.points[0], d=flatDistance(foot,z.p);
      if (d>=best || d>(t?70:42) || Math.abs(foot.y-z.p.y)>8) return;
      if (!t && !sites.clear(z.center,scratch.copy(foot).addScaledVector(up,z.height))) return;
      best=d;path=candidate;tower=t;
    }
    for (const t of defenses) {
      if (t.hp<=0 || t.surface==='ground' || t===z.avoid && time<z.avoidUntil ||
          t.center.y-z.center.y<1.8 || flatDistance(t.p,z.p)>80) continue;
      for (const lane of climbs.attack(t,z.p.y,z.height)) consider(lane,t);
    }
    if (!path && time>=(z.patrolAt||0)) {
      for (const lane of climbs.patrol(z.origin)) consider(lane);
      z.patrolAt=time+1.8+random();
    }
    if (!path) return false;
    occupied.add(path);
    z.ascent={path,next:1,down:false,revision:sites.revision};
    z.target=tower;
    z.route.length=0;
    z.stuck=0;
    return true;
  }
  function choose(z,targets) {
    if (z.type==='climber' && planClimb(z)) return;
    let score=Infinity,chosen;
    for (const e of targets) {
      if (e.hp<=0 || z.avoid===e && time<z.avoidUntil) continue;
      const rise=e.center.y-z.center.y;
      if (rise>infected[z.type].reach+1) continue;
      const d=flatDistance(e.center,z.center);
      if (d>66) continue;
      // Randomise nearby choices, with a bias towards active defenses.
      const cost=(d+4)*(0.55+random())*(e.kind==='tower'?0.62:1);
      if (cost<score) {chosen=e;score=cost;}
    }
    if (chosen!==z.target) {
      z.route.length=0;
      z.stuck=0;
      z.target=chosen;
    }
    z.check=0.8+random()*1.4;
  }
  function strike(z,e) {
    if (!e || e.hp<=0) return false;
    const def=infected[z.type];
    const dx=e.center.x-z.p.x, dz=e.center.z-z.p.z, d=Math.hypot(dx,dz);
    const range=def.reach+e.radius;
    const rise=e.center.y-z.center.y;
    if (z.climbing && (e.surface==='roof'?!z.onRoof:rise>def.reach)) return false;
    const touching=d<=range && Math.abs(rise)<=range &&
      (z.type!=='spitter' || d*d+rise*rise<=range*range);
    if (touching && sites.clear(z.center,e.center)) {
      if (!z.climbing || z.onRoof) z.yaw=Math.atan2(dx,dz);
      if (z.cooldown<=0) {
        damage(e,def.power,z);
        z.cooldown=def.delay;
        effect(z.type==='spitter'?'spit':'strike',z.center,e.center,def.color,z.type==='spitter'?0.34:0.12);
      }
      return true;
    }
    return false;
  }
  function releaseLane(z) {
    occupied.delete(z.ascent.path);
    z.ascent=null;
    z.climbing=z.onRoof=false;
    z.check=0;
    z.route.length=0;
  }
  function scaleWall(z,speed) {
    const plan=z.ascent;
    const {points,normal,lip,kind}=plan.path;
    if (!plan.down) {
      if (strike(z,z.target)) return;
      if (z.target?.hp<=0 || plan.next===points.length) {
        if (kind==='patrol') {
          plan.until??=time+0.45;
          if (time<plan.until) return;
        }
        plan.down=true;
        plan.next--;
      }
    }
    const next=points[plan.next];
    z.onRoof=kind==='roof' && (plan.next>=lip || plan.down && plan.next===lip-1);
    const step=direction.subVectors(next,z.p);
    const rate=z.onRoof?speed:plan.down?speed*1.65:speed*0.8;
    const reached=step.lengthSq()<=(rate*dt)**2;
    if (!reached) step.setLength(rate*dt);
    z.yaw=z.onRoof?Math.atan2(step.x,step.z):Math.atan2(-normal.x,-normal.z);
    z.p.add(step);
    z.center.copy(z.p).y+=z.height;
    z.walk+=step.length()*(plan.down && !z.onRoof?-3:3);
    z.step=rate;
    if (!reached) return;
    plan.next+=plan.down?-1:1;
    if (plan.next<0) {
      releaseLane(z);
      z.target=null;
      z.patrolAt=time+12+random()*7;
    }
  }
  function chase(z,targets) {
    const speed=infected[z.type].speed*(z.slow>0?0.33:1);
    if (z.climbing) return scaleWall(z,speed);
    if (z.ascent && (z.ascent.revision!==sites.revision || z.target?.hp<=0)) releaseLane(z);
    if (!z.ascent && (z.target?.hp<=0 || z.check<=0)) choose(z,targets);
    const e=z.target,plan=z.ascent;
    if (!plan && !e) {wander(z,1.7);return;}
    if (strike(z,e)) return;
    const goal=plan?plan.path.points[0]:e.p;
    const d=flatDistance(goal,z.p);
    if (plan && d<1.25 && Math.abs(z.p.y-goal.y)<1.25 &&
        sites.clear(z.center,scratch.copy(plan.path.points[1]).addScaledVector(up,z.height))) {
      z.climbing=true;
      return scaleWall(z,speed);
    }
    if (z.route.length && flatDistance(z.p,z.route.at(-1))<0.48) z.route.pop();
    const node=z.route.at(-1) || goal;
    let x=node.x-z.p.x,y=node.z-z.p.z;
    // A small personal space keeps a wave from collapsing into one mesh.
    for (const other of zombies) {
      if (other===z || Math.abs(other.p.y-z.p.y)>1.7) continue;
      const ox=z.p.x-other.p.x,oz=z.p.z-other.p.z,r2=ox*ox+oz*oz;
      if (r2>0.64 || r2<1e-6) continue;
      const push=(0.8/Math.sqrt(r2)-1)*Math.max(1,d)*1.6;
      x+=ox*push; y+=oz*push;
    }
    if (move(z,x,y,speed) || z.target!==e) {
      if (plan && z.target!==e) {
        releaseLane(z);
        z.check=1;
      }
      z.stuck=0;
      return;
    }
    z.stuck+=dt;
    if (searches>0 && time>=(z.searchAt||0)) {
      searches--;
      z.searchAt=time+0.64;
      z.route=sites.detour(z.p,goal);
    }
    if (z.stuck>0.8) {
      if (plan) releaseLane(z);
      z.avoid=e; z.avoidUntil=time+3;
      z.check=0;
    }
  }
  function tick() {
    time+=dt;
    searches=2;
    const targets=[...defenses,...residents,...borrowed.values()];
    for (const e of [...targets,...zombies]) {
      e.hit=Math.max(0,e.hit-dt);
      e.cooldown-=dt;
      e.check-=dt;
      e.step=0;
    }
    for (let i=effects.length-1;i>=0;i--) {
      const fx=effects[i];
      fx.age+=dt;
      if (fx.age>=fx.duration) effects.splice(i,1);
    }
    for (const t of defenses) shoot(t);
    for (const z of zombies) {
      if (z.hp<=0) continue;
      if (z.burn>0) damage(z,dt*9,z.burner);
      z.burn=Math.max(0,z.burn-dt);
      z.slow=Math.max(0,z.slow-dt);
      if (z.rising>0) z.rising=Math.max(0,z.rising-dt);
      else if (z.hp>0) chase(z,targets);
    }
    for (const e of residents) if (e.type==='people' && e.hp>0) flee(e);
    for (const z of zombies) if (z.hp<=0 && z.ascent) releaseLane(z);
    for (const list of [defenses,zombies,residents]) {
      for (let i=list.length-1;i>=0;i--) if (list[i].hp<=0) list.splice(i,1);
    }
    turnPeople();
  }
  function advance(seconds) {
    if (state.paused) return;
    accumulator+=seconds;
    while (accumulator+1e-9>=dt) {accumulator-=dt;tick();}
  }
  return Object.assign(state,{place,alignMount,upgrade,remove,canPlace,spawn,populate,advance,
    clearHorde,clearTowers,syncInstances,borrowed});
}
