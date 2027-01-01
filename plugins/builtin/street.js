import {Vector3} from '../../vendor/three/three.webgpu.js';
import {createStreetSites} from './street-sites.js';
import {createStreetView} from './street-models.js';
import {climbPhase,createStreetSim,towers,limits} from './street-sim.js';

// Two separately removable overlay leases. Neither owns the camera or ticks
// the simulation. The same service supplies street life without either game.
function overlay(key) {
  return {create(ctx) {
    const street=ctx.useSystem(createStreet);
    street.toggle(key,true);
    return {step(){},dispose(){street.toggle(key,false);}};
  }};
}
export const turrets=overlay('turrets');
export const horde=overlay('horde');
const flat=(a,b)=>Math.hypot(a.x-b.x,a.z-b.z);
function list(e) {
  const {p,hp,maxHp,type,id,target,level,surface,normal,base,slow,burn,converted,rising}=e;
  const phase=climbPhase(e);
  return {
    id,type,position:p.toArray(),hp:Math.ceil(hp),maxHp,level,surface,base:base?.toArray(),normal:normal?.toArray(),
    target:target?.hp>0?target.id:undefined,slow:slow>0||undefined,burn:burn>0||undefined,
    climbing:phase==='ascend'||phase==='descend'||undefined,climbPhase:phase,converted,rising:rising>0||undefined,
  };
}
export function createStreet(ctx) {
  const {region,camera,canvas,orbit,hooks,population}=ctx;
  const sites=createStreetSites(ctx), sim=createStreetSim(sites);
  const {root,draw}=createStreetView(camera,ctx.loadTrafficGeometry,ctx.maxUniformBytes);
  const enabled={turrets:false,horde:false};
  const projection=new Vector3(), cursor={x:0,y:0};
  const abort=new AbortController();
  let center=null, lastPopulation='', lastFill=-Infinity, lastVisit=-Infinity, lastUpdate=-Infinity;
  let tool=null,selected=null,ghost=null,press=null,previewAt=0,preview=false,manual=false;
  let notice='',noticeUntil=0;
  let refit=false,findWall=false,waitForView=false,seekAt=0;
  const playing=()=>enabled.turrets||enabled.horde;
  const map=()=>ctx.currentController()?.id==='map';
  function notify() {
    if (selected?.hp<=0) selected=null;
    hooks.onStreetChange?.(playing()?api:null);
  }
  function message(text) {
    notice=text;
    noticeUntil=performance.now()+2400;
    notify();
  }
  function updateCursor() {
    if (canvas) canvas.style.cursor=tool && map()?'crosshair':'';
    ghost=null;
    preview=false;
  }
  function locate() {
    waitForView=false;
    if (!center) center=sites.findCenter(ctx.currentFocus());
    if (!center) return message('noStreet');
    ctx.focusMap(sites.cameraGoal(center));
  }
  function frameStreet() {
    if (!map() || ctx.controllerPending()) return;
    const front=sites.streetByWall(center);
    findWall=!front;
    if (front) center=front;
    if (center) locate();
    lastFill=-Infinity;
  }
  function startView() {
    waitForView=false;
    center=sites.findCenter(ctx.currentFocus());
    if (map() && orbit.distance>115) frameStreet();
    lastFill=-Infinity;
    seekAt=0;
  }
  function toggle(id,value) {
    const first=!playing();
    enabled[id]=value;
    orbit.tactical=playing();
    if (first && value) {
      sim.paused=manual=false;
      // A controller such as Drive is still decoding on first navigation.
      // Do not let an automatic close-up cancel the user's pending mode.
      waitForView=ctx.controllerPending();
      if (!waitForView) startView();
    }
    if (!value && id==='turrets') {
      sim.clearTowers();
      selected=tool=null;
      updateCursor();
    }
    if (!value && id==='horde') {
      sim.clearHorde();
      lastFill=-Infinity;
    }
    if (!playing()) {
      sim.paused=manual=orbit.pan=findWall=waitForView=false;
      center=null;
    }
    notice='';
    notify();
  }
  function choose(type) {
    if (!enabled.turrets || type && !Object.hasOwn(towers,type)) return;
    findWall=false;
    tool=tool===type?null:type;
    if (tool && (!map() || waitForView)) locate();
    selected=null;
    notice='';
    updateCursor();
    notify();
  }
  function pointer(e) {
    const rect=canvas.getBoundingClientRect();
    cursor.x=(e.clientX-rect.left)*2/rect.width-1;
    cursor.y=1-(e.clientY-rect.top)*2/rect.height;
  }
  function selectTower(site) {
    const {clientWidth:w,clientHeight:h}=canvas;
    let best;
    let near=Infinity;
    for (const t of sim.defenses) {
      projection.copy(t.p).project(camera);
      if (Math.abs(projection.z)>1) continue;
      const d=camera.position.distanceTo(t.p);
      if (site && d>camera.position.distanceTo(site.base)+2.6) continue;
      const size=Math.max(17,1.24*h/(2*d*Math.tan(camera.fov*Math.PI/360)));
      const dx=(projection.x-cursor.x)*0.5*w, dy=(projection.y-cursor.y)*0.5*h;
      const distance=Math.hypot(dx,dy);
      if (distance<size && distance<near) {best=t;near=distance;}
    }
    return best;
  }
  function tap(e) {
    pointer(e);
    const site=sites.pick(cursor);
    const chosen=selectTower(site);
    if (chosen || !tool) {
      selected=chosen;
      tool=null;
    } else {
      if (!site) return message('noSurface');
      const reason=sim.canPlace(site);
      if (reason) return message(reason);
      selected=sim.place(tool,site);
      tool=null;
    }
    notice='';
    updateCursor();
    notify();
  }
  const listen=(type,handler)=>canvas?.addEventListener(type,handler,{signal:abort.signal});
  listen('pointerdown',e=>{
    findWall=false;
    if (!enabled.turrets || !map() || !e.isPrimary || e.button!==0 || e.shiftKey) return;
    press={x:e.clientX,y:e.clientY,id:e.pointerId};
    ghost=null;
    preview=false;
  });
  listen('pointermove',e=>{
    if (!enabled.turrets || !map()) return;
    if (press && Math.hypot(e.clientX-press.x,e.clientY-press.y)>5) press=null;
    if (!tool || e.buttons || e.pointerType==='touch') return;
    pointer(e);
    preview=true;
    previewAt=performance.now()+65;
  });
  listen('pointerup',e=>{
    if (enabled.turrets && map() && press?.id===e.pointerId &&
        Math.hypot(e.clientX-press.x,e.clientY-press.y)<=5) tap(e);
    press=null;
  });
  listen('pointercancel',()=>{press=null;});
  listen('wheel',()=>{findWall=false;});
  listen('pointerleave',()=>{preview=false;ghost=null;});
  listen('keydown',e=>{ if (e.code==='Escape' && (tool||selected)) choose(null); });

  function spawn(count,type) {
    if (!enabled.horde) return;
    findWall=false;
    const focus=ctx.currentFocus();
    if (!center || (!orbit.goalTarget && flat(focus,center)>25)) {
      sites.setLevel(focus.y);
      center=sites.nearest(focus,75) || center;
      lastFill=-Infinity;
    }
    if (!center) return message('noStreet');
    if (sim.zombies.length>=limits.zombies) return message('crowdLimit');
    const n=sim.spawn(center,count,type);
    if (n!==count) message(n?'partialWave':'noStreet');
    else {notice='';notify();}
  }
  function refreshLife(now,focus) {
    const signature=[population.enabled,population.people,population.cars,population.plants].join('/');
    const changed=lastPopulation!==signature;
    if (changed || now-lastFill>5500 && !sim.zombies.length || !Number.isFinite(lastFill)) {
      sim.populate(focus,population);
      lastFill=now;
      lastPopulation=signature;
    }
    if (sim.zombies.length && (changed || now-lastVisit>=260)) {
      lastVisit=now;
      sim.syncInstances(visit=>{
        if (!population.enabled) return;
        const take=(group,i,p)=>{if (population[group.kind]) visit(group,i,p);};
        for(const sr of region.subRegions||[region]) {
          if (sr.group.visible) sr.visitStreetInstances?.(focus,65,take);
        }
      });
    }
  }
  function settle() {
    // Entry terrain can be several metres below the finished street.
    // Preserve identities, health and user placement through the swap.
    if (findWall && map()) frameStreet();
    const floor=sites.exact(center.x,center.z);
    if (floor!=null) {
      if (playing() && map()) {
        const target=orbit.goalTarget || orbit.target;
        if (flat(center,target)<1) target.y+=floor-center.y;
      }
      center.y=floor;
    }
    for (const e of [...sim.residents,...sim.zombies,...sim.pendingTurns]) {
      if (e.climbing) continue;
      const y=sites.exact(e.p.x,e.p.z);
      if (e.kind==='resident' && e.type!=='people' && (y==null || sites.onRoad(e.p.x,e.p.z,y))) {
        e.hp=0;
        lastFill=-Infinity;
        continue;
      }
      if (y!=null) e.p.y=y;
      else {
        const safe=sites.nearest(e.p,22,0.6);
        if (safe) e.p.copy(safe);
      }
      e.center.copy(e.p).y+=e.height;
      if (e.type==='cars') e.yaw=sites.parkingYaw(e.p);
    }
    for (const t of sim.defenses) {
      if (t.surface==='wall') sim.alignMount(t);
      if (t.surface!=='ground') continue;
      const y=sites.exact(t.base.x,t.base.z,t.base.y);
      if (y==null) continue;
      t.base.y=y;
      t.p.copy(t.base).addScaledVector(t.normal,1.35);
      t.center.copy(t.p);
    }
  }
  function step(dt,now,elapsed) {
    const focus=ctx.currentFocus();
    const active=playing();
    if (waitForView) {
      if (ctx.controllerPending()) return;
      startView();
    }
    const near=camera.position.distanceToSquared(focus)<130**2;
    if (!active && (!population.enabled || !near)) {
      root.visible=false;
      if (center) {center=null; sim.populate(null,population);}
      return;
    }
    root.visible=true;
    if (!center || (!active && flat(center,focus)>28)) {
      if (active && !refit && now<seekAt) return;
      center=active?sites.findCenter(focus):focus.clone();
      if (!center) {
        refit=false;
        seekAt=now+1000;
        return;
      }
      lastFill=-Infinity;
    }
    sites.setLevel(center.y);
    if (refit) {refit=false;settle();}
    if (preview && now>=previewAt) {
      preview=false;
      const site=tool && map() && sites.pick(cursor);
      ghost=site && !sim.canPlace(site) ? {...site,type:tool} : null;
    }
    if ((tool||ghost) && !map()) choose(null);
    refreshLife(now,center);
    if (!manual && (active || !ctx.reducedMotion())) sim.advance(Math.min(0.15,elapsed));
    if (active && now-lastUpdate>125) {notify();lastUpdate=now;}
    draw(sim,selected,ghost);
  }
  function snapshot() {
    return {
      axes:'ENU metres: +X east, +Y up, -Z north',enabled:{...enabled},paused:sim.paused,
      center:center?.toArray(),tool,selected:selected?.id,preview:ghost?.surface,
      towers:sim.defenses.map(list),zombies:sim.zombies.map(list),residents:sim.residents.map(list),
      ambient:sim.borrowed.size,stats:{...sim.stats},pendingTurns:sim.pendingTurns.length,population:{...population},
    };
  }
  const api={
    enabled,sim,choose,spawn,locate,snapshot,
    get isMap(){return map();},
    get tool(){return tool;}, get selected(){return selected;},
    get notice(){return performance.now()<noticeUntil?notice:'';},
    get panning(){return !!orbit.pan;},
    pan(){orbit.pan=!orbit.pan;notify();},
    zoom(delta){ctx.currentController()?.wheel?.(delta);},
    pause(){sim.paused=!sim.paused;notify();},
    upgrade(){sim.upgrade(selected);notify();},
    remove(){sim.remove(selected);selected=null;notify();},
    clear(){sim.clearHorde();lastFill=-Infinity;notice='';notify();},
    advanceTime(ms){manual=true;sim.advance(Math.min(60,Math.max(ms,0)/1000));notify();},
  };
  return {
    root,step,toggle,
    onSurfacesChanged() { sites.invalidate();refit=true; },
    dispose() {
      abort.abort();
      sim.clearHorde();
      orbit.tactical=orbit.pan=false;
      if (canvas) canvas.style.cursor='';
      hooks.onStreetChange?.(null);
    },
  };
}
