import test from 'node:test';
import assert from 'node:assert/strict';
import * as T from '../vendor/three/three.webgpu.js';
import {float, renderGroup, vec3} from '../vendor/three/three.tsl.js';
import {createNaturalLook, finishField, photographic, surfaceFamily, waterSlopes} from '../sdk/theworld-natural.mjs';
import {createDetailedTerrainMaterial, createReflectiveWaterRig} from '../sdk/theworld-tsl-shaders.mjs';
import {balanceDaylight} from '../assets/viewer-atmosphere.js';

// r181 can construct its standard node library before a device is requested.
// Exercise its real material conversion without a browser or a mock renderer.
const {library}=new T.WebGPURenderer({canvas:{width:1,height:1,style:{}}});
const box=()=>new T.BoxGeometry(8,12,6);
const wall='mat_concrete_architectural';
const surface=(name=wall,other={})=>new T.MeshStandardMaterial({name,...other});
const albedo=name=>Object.assign(new T.Texture(),{name:name+'_albedo',colorSpace:T.SRGBColorSpace});

test('finish field is small, reproducible, neutral and interpolates through the wrap',()=>{
  const {data,size}=finishField();
  assert.equal(size,128);
  assert.equal(data.byteLength,65536);
  assert.deepEqual(finishField().data,data);
  for (let k=0;k<4;k++) {
    const pixels=data.filter((_,i)=>i%4===k);
    const mean=pixels.reduce((a,b)=>a+b)/pixels.length;
    assert.ok(Math.abs(mean-127.5)<.6);
    let seam=0,interior=0;
    for (let i=0;i<pixels.length;i++) {
      const diff=Math.abs(pixels[i]-pixels[i%size ? i-1 : i+size-1]);
      if (i%size) interior+=diff;
      else seam+=diff;
    }
    assert.ok(seam < 2*interior/(size-1));
    assert.ok(interior>pixels.length);
  }
});

test('wind slopes are neutral, deterministic and shared only by water rigs',()=>{
  const {size,data}=waterSlopes();
  assert.equal(size,128);
  assert.equal(data.byteLength,32768);
  assert.deepEqual(waterSlopes().data,data);
  for (const channel of [0,1]) {
    const axis=data.filter((_,i)=>i%2===channel);
    const average=axis.reduce((a,b)=>a+b)/axis.length;
    assert.ok(Math.abs(average-127.5)<.08);
    assert.ok(axis.some(v=>v>192) && axis.some(v=>v<64));
  }
  const look=createNaturalLook(T,library,'high');
  const wind=look.waterTexture();
  assert.equal(wind,look.waterTexture());
  assert.equal(wind.format,T.RGFormat);
  assert.equal(wind.colorSpace,T.NoColorSpace);
  assert.equal(wind.wrapS,T.RepeatWrapping);
  assert.equal(wind.wrapT,T.RepeatWrapping);
  assert.equal(wind.generateMipmaps,true);
  let released=0;
  wind.addEventListener('dispose',()=>released++);
  look.dispose();
  assert.equal(released,1);
});

test('only catalogue finishes in compatible layers receive natural variation',()=>{
  const g=box();
  for (const [name,family] of [
    [wall,'mineral'],['mat_stone_granite_plaza','paving'],['mat_facade_residential_modern','wall'],
    ['mat_glass_clear_structural','glass'],['mat_metal_champagne_bronze','metal'],
  ]) assert.equal(surfaceFamily(surface(name,{map:albedo(name)}),'landmark',g),family);
  const road=surface('mat_asphalt_road_lanes');
  assert.equal(surfaceFamily(road,'roads',g),'asphalt');
  assert.equal(surfaceFamily(road,'landmark',g),undefined);
  for (const kind of ['airfield','water','terrain','plugin','vehicle']) {
    assert.equal(surfaceFamily(surface(),kind,g),undefined);
  }
  for (const name of ['', 'generic-wall', 'mat_led_accent_primary','mat_shell_ptfe_perforated','mat_glass_unknown']) {
    assert.equal(surfaceFamily(surface(name),'buildings',g),undefined);
  }
  const noUV=box().deleteAttribute('uv');
  assert.equal(surfaceFamily(surface(wall,{map:albedo(wall)}),'buildings',noUV),undefined);
  assert.equal(surfaceFamily(surface(),'buildings',noUV),'mineral');
  assert.equal(surfaceFamily(surface(),'buildings',box().deleteAttribute('normal')),undefined);
  assert.equal(surfaceFamily(surface(),'buildings',null),undefined);
});

test('photos, special shaders, signs, transmission and invalid colour channels pass through',()=>{
  const g=box();
  const mislabelled=albedo(wall);
  mislabelled.colorSpace=T.NoColorSpace;
  const arbitrary=new T.Texture();
  arbitrary.colorSpace=T.SRGBColorSpace;
  const photo=albedo(wall);
  photo.userData.textureSource='photogrammetry';
  for (const m of [
    surface(wall,{map:mislabelled}),surface(wall,{normalMap:albedo(wall)}),
    surface(wall,{map:arbitrary}),surface(wall,{map:photo}),
    surface(wall,{userData:{finish:'led-strip'}}),surface(wall,{lightMap:new T.Texture()}),
    surface('mat_glass_clear_structural',{emissiveMap:albedo('custom-sign')}),
    surface(wall,{transparent:true}),surface(wall,{opacity:.8}),surface(wall,{alphaTest:.01}),
    surface(wall,{emissive:0xffd28d}),surface(wall,{userData:{nightGain:.14}}),
    new T.MeshPhysicalMaterial({name:'mat_glass_clear_structural',transmission:.35}),
    new T.ShaderMaterial({name:wall}),new T.MeshStandardNodeMaterial({name:wall}),
  ]) assert.equal(surfaceFamily(m,'landmark',g),undefined);
  for (const data of [{photoTexture:true},{sourceType:'photogrammetry'},{materialSource:'satellite'},
    {bakedLighting:true},{captureMethod:'orthoimage'}]) assert.ok(photographic(data));
  const look=createNaturalLook(T,library,'high');
  const mesh=new T.Mesh(g,surface());
  mesh.userData.phototextured=true;
  assert.equal(look.classify(mesh,'landmark'),undefined);
  mesh.userData={};
  const parent=new T.Group();
  parent.add(mesh);
  parent.userData.materialSource='photogrammetry';
  assert.equal(look.classify(mesh,'landmark'),undefined);
  mesh.removeFromParent();
  g.userData.bakedLighting=true;
  assert.equal(look.classify(mesh,'landmark'),undefined);
  look.dispose();
});

test('one shared graph preserves the GLTF channels, geometry and window light controls',()=>{
  const look=createNaturalLook(T,library,'high');
  const name='mat_glass_curtain_sky', orm=new T.Texture();
  const glass=new T.MeshPhysicalMaterial({name,map:albedo(name),normalMap:new T.Texture(),
    roughnessMap:orm,aoMap:orm,metalnessMap:orm,
    emissiveMap:Object.assign(albedo(name),{name:name+'_emissive'}),clearcoat:.3});
  const g=box(), mesh=new T.Mesh(g,glass);
  const mat=look.bind(glass,look.classify(mesh,'landmark'));
  assert.ok(mat.isMeshPhysicalNodeMaterial);
  assert.ok(mat.clearcoatNode && mat.clearcoatRoughnessNode);
  assert.equal(look.bind(glass,'glass'),mat);
  assert.equal(look.bind(mat,'glass'),mat);
  const paving=look.bind(surface('mat_stone_granite_plaza'),'paving');
  const road=look.bind(surface('mat_asphalt_road_lanes'),'asphalt');
  assert.equal(paving.roughnessNode,mat.roughnessNode);
  assert.equal(road.roughnessNode,mat.roughnessNode);
  assert.equal(road.naturalFinish.protectPaint,1);
  assert.ok(road.naturalFinish.paving>0 && paving.naturalFinish.paving>0);
  assert.equal(mat.naturalFinish.paving,0);
  assert.equal(mat.naturalFinish.protectPaint,0);
  assert.ok(paving.naturalFinish.factors.x > mat.naturalFinish.factors.x);
  const before=mat.customProgramCacheKey(), version=mat.version;
  const positions=g.attributes.position.array.slice();
  mat.emissiveIntensity=.89;
  for (const enabled of [false,true,false,true,false]) {
    look.configure(enabled,'day');
    assert.equal(look.active.value,Number(enabled));
    assert.equal(look.strength.value,Number(enabled));
    assert.equal(mat.customProgramCacheKey(),before);
    assert.equal(mat.version,version);
    assert.equal(mat.emissiveIntensity,.89);
    assert.equal(mat.clearcoat,.3);
    assert.equal(mat.opacity,1);
    for (const key of ['map','normalMap','roughnessMap','aoMap','metalnessMap','emissiveMap']) {
      assert.equal(mat[key],glass[key]);
    }
  }
  assert.deepEqual(g.attributes.position.array,positions);
  assert.equal(mesh.material,glass);
  assert.equal(glass.roughnessNode,undefined);
  look.dispose();
});

test('static finishes share view inputs and keep the stock PBR update checks',()=>{
  const look=createNaturalLook(T,library,'high');
  const m=look.bind(surface(),'mineral');
  const builder={
    object:new T.Mesh(box(),m),material:m,
    renderer:{overrideNodes:{modelViewMatrix:null,modelNormalViewMatrix:null}},
  };
  for (const input of [look.active,look.detail,look.strength,look.origin]) {
    assert.equal(input.groupNode,renderGroup);
  }
  const observer=m.setupObserver(builder);
  assert.equal(observer.hasNode,false);
  assert.ok(observer.refreshUniforms.includes('roughness'));
  assert.ok(observer.refreshUniforms.includes('emissiveIntensity'));
  builder.renderer.overrideNodes.modelViewMatrix=float(1);
  assert.equal(m.setupObserver(builder).hasNode,true);
  look.dispose();
});

test('built-in context material keeps its colour and emission graphs and binds only once',()=>{
  const look=createNaturalLook(T,library);
  const m=new T.MeshStandardNodeMaterial({name:'metro-context-facades'});
  const color=m.colorNode=vec3(.4), emission=m.emissiveNode=vec3(.2);
  m.roughnessNode=float(.42);
  const old=m.roughnessNode;
  const observer=m.setupObserver;
  look.context(m);
  assert.equal(m.setupObserver,observer);
  assert.notEqual(m.roughnessNode,old);
  const node=m.roughnessNode;
  look.context(m);
  assert.equal(m.roughnessNode,node);
  assert.equal(m.colorNode,color);
  assert.equal(m.emissiveNode,emission);
  look.dispose();
});

test('light balancing preserves the colour pipeline, sun direction, shadows and night exposure',()=>{
  const natural=createNaturalLook(T,library,'high');
  for(const enhanced of [false,true]) for(const theme of ['day','dusk','night']) {
    natural.configure(true,theme);
    const renderer={toneMapping:T.AgXToneMapping,outputColorSpace:T.SRGBColorSpace,toneMappingExposure:1};
    const hemiLight=new T.HemisphereLight(), fillLight=new T.DirectionalLight(), sunLight=new T.DirectionalLight();
    const scene=new T.Scene();
    scene.environmentIntensity=enhanced ? .78 : 1;
    const fog=scene.fog=new T.FogExp2(0x92abcc,enhanced ? .000149 : .000038);
    const sun=sunLight.position.clone(),shadow=sunLight.shadow;
    const horizon=natural.horizon.value.clone();
    balanceDaylight({theme,enhanced,scene,renderer,hemiLight,fillLight,sunLight,natural});
    assert.equal(scene.fog,fog);
    assert.equal(scene.environmentIntensity,enhanced ? .78 : 1);
    assert.deepEqual(natural.horizon.value,horizon);
    assert.ok(fog.density>0 && fog.density<.000149);
    assert.deepEqual(sunLight.position,sun);
    assert.equal(sunLight.shadow,shadow);
    assert.equal(renderer.toneMapping,T.AgXToneMapping);
    assert.equal(renderer.outputColorSpace,T.SRGBColorSpace);
    assert.equal(theme==='night' ? renderer.toneMappingExposure===1 : renderer.toneMappingExposure>1,true);
    assert.ok(fillLight.intensity<1);
    assert.ok(renderer.toneMappingExposure<1.05);
  }
  natural.dispose();
});

test('detail tiers, common ENU shifts and theme changes preserve the shared water stage',()=>{
  const look=createNaturalLook(T,library,'low');
  const root=new T.Group(), city=new T.Group(), tile=new T.Group();
  root.add(city);city.add(tile);
  tile.position.set(-25104,38,20104);
  const sample=new T.Vector3(28,8,-60);
  const anchored=()=>{
    look.syncOrigin(city);
    return tile.localToWorld(sample.clone()).sub(look.origin.value);
  };
  const p=anchored();
  root.position.set(126000,-920,42530);
  assert.deepEqual(anchored(),p);
  tile.position.x+=100;sample.x-=100;
  assert.deepEqual(anchored(),p);
  assert.equal(look.detail.value,0);
  look.setLod('mid');
  assert.ok(look.detail.value>0 && look.detail.value<1);
  look.setLod('high');
  assert.equal(look.detail.value,1);
  const water=createReflectiveWaterRig(T,new T.Texture(),{natural:look,waterLevelM:34});
  const terrain=createDetailedTerrainMaterial(T,34,look);
  assert.ok(water.material.isMeshLambertNodeMaterial && terrain.material.isMeshStandardNodeMaterial);
  assert.equal(water.material.roughnessNode,undefined);
  assert.equal(water.material.positionNode,null);
  assert.equal(terrain.material.positionNode,null);
  const old=water.mirror;
  water.setReferenceLevel(40,24);
  look.configure(true,'night');
  assert.equal(water.material.isTheWorldWater,true);
  assert.ok(look.strength.value>0 && look.strength.value<1);
  look.configure(false,'dusk');
  assert.equal(water.material.isTheWorldWater,true);
  assert.equal(look.strength.value,0);
  assert.equal(water.target.position.y,24);
  assert.equal(water.mirror,old);
  assert.equal(water.material.transparent,false);
  water.mirror.dispose();
  const standalone=createReflectiveWaterRig(T,new T.Texture());
  assert.equal(standalone.material.isTheWorldWater,true);
  standalone.mirror.dispose();
  look.dispose();
});
