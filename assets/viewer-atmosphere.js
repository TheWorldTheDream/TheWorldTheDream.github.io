// The enhanced sky is evaluated in the same linear HDR space as the city.
// A tileable noise field is generated once, then sampled in two cloud layers.
import * as T from '../vendor/three/three.webgpu.js';
import {Fn,vec3,vec4,float,uniform,texture,positionWorld,cameraPosition,normalize,clamp,
  pow,mix,max,smoothstep,dot} from '../vendor/three/three.tsl.js';

function cloudField() {
  const size=256, values=new Float32Array(size*size);
  let seed=3518;
  const random=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296);
  const smooth=t=>t*t*(3-2*t);
  for (let cells=4,gain=0.49;cells<=size;cells*=2,gain*=0.52) {
    const field=Float32Array.from({length:cells*cells},random);
    const v=(x,y)=>field[(x%cells)+(y%cells)*cells];
    for (let y=0;y<size;y++) for (let x=0;x<size;x++) {
      const u=x*cells/size, w=y*cells/size, a=Math.floor(u), b=Math.floor(w);
      const t=smooth(u-a), s=smooth(w-b);
      values[y*size+x]+=gain*((v(a,b)*(1-t)+v(a+1,b)*t)*(1-s)+(v(a,b+1)*(1-t)+v(a+1,b+1)*t)*s);
    }
  }
  const map=new T.DataTexture(Uint8Array.from(values,x=>Math.min(255,255*x)),size,size,T.RedFormat);
  map.wrapS=map.wrapT=T.RepeatWrapping;
  map.generateMipmaps=true;
  map.magFilter=T.LinearFilter;
  map.minFilter=T.LinearMipMapLinearFilter;
  map.needsUpdate=true;
  return map;
}

export function createAtmosphere(scene,sunDirection) {
  const field=cloudField(), sun=uniform(sunDirection);
  const upper=uniform(new T.Color()), horizon=uniform(new T.Color());
  const cloud=uniform(new T.Color()), warm=uniform(new T.Color());
  const mat=new T.NodeMaterial();
  mat.side=T.BackSide;
  mat.fog=mat.depthWrite=false;
  const project=(ray,y)=>ray.xz.mul(0.096).div(y.add(0.065));
  mat.colorNode=Fn(()=>{
    const ray=normalize(positionWorld.sub(cameraPosition));
    const y=clamp(ray.y,0,1);
    const alignment=clamp(dot(ray,sun),0,1);
    const zenith=float(1).sub(pow(float(1).sub(y),4.2));
    const air=mix(horizon,upper,pow(zenith,0.65));
    const haze=warm.mul(pow(alignment,8).mul(0.32).add(pow(alignment,110).mul(0.86)));
    const plane=project(ray,y);
    const cover=texture(field,plane).r.mul(0.77).add(texture(field,plane.mul(3.7)).r.mul(0.23));
    const edge=texture(field,plane.add(sun.xz.mul(0.022))).r;
    const shade=clamp(cover.sub(edge).mul(4).add(0.49),0.14,1.0);
    const depth=smoothstep(0.47,0.689,cover).mul(smoothstep(0.005,0.14,y));
    const scatter=cloud.mul(shade.mul(0.59).add(0.41)).add(haze.mul(0.7));
    const disc=warm.mul(pow(max(alignment,0.0),1400).mul(2.2).add(smoothstep(0.999967,0.99999,alignment).mul(17)));
    return vec4(mix(air.add(haze).add(disc),scatter,depth.mul(0.85)),1);
  })();
  const sky=new T.Mesh(new T.SphereGeometry(21000,32,18),mat);
  sky.frustumCulled=false;
  sky.visible=false;
  scene.add(sky);
  return {
    // A broad mip of the visible sky keeps calm water and sloping reaches
    // consistent with the sky without rendering the city a second time.
    reflectedClouds(ray,y,clear) {
      const cover=texture(field,project(ray,y)).level(2.6).r;
      const amount=smoothstep(.44,.68,cover).mul(smoothstep(.015,.18,y));
      return mix(clear,cloud.mul(.73),amount.mul(.55));
    },
    set(theme,active,natural) {
      sky.visible=active && theme!=='night';
      if (theme==='dusk') {
        upper.value.setRGB(0.045,0.135,0.34);
        horizon.value.setRGB(1.65,0.71,0.36);
        cloud.value.setRGB(1.8,1.0,0.72);
        warm.value.setRGB(2.45,1.28,0.43);
      } else {
        upper.value.setRGB(0.083,0.37,0.87);
        horizon.value.setRGB(1.36,1.72,2.19);
        cloud.value.setRGB(2.55,2.67,2.92);
        warm.value.setRGB(2.1,2.01,1.78);
      }
      if (natural) {
        upper.value.copy(natural.zenith.value);
        horizon.value.copy(natural.horizon.value);
        cloud.value.multiplyScalar(theme==='dusk' ? 0.91 : 0.86);
        warm.value.multiplyScalar(0.84);
      }
    },
    update(camera){sky.position.copy(camera.position);},
    dispose(){sky.removeFromParent();field.dispose();sky.geometry.dispose();mat.dispose();},
  };
}

// Called after rebuilding the ordinary theme preset, never cumulatively.
// Keep the renderer's linear HDR -> AgX -> sRGB output transform intact.
export function balanceDaylight({theme, enhanced, scene, renderer, hemiLight, fillLight, sunLight, natural}) {
  const night=theme==='night', dusk=theme==='dusk';
  const fog=scene.fog;
  if (night) {
    // Preserve the authored light circuits and black level of the night sky.
    fog.density*=enhanced ? 0.81 : 1;
    fillLight.intensity*=0.94;
    return;
  }
  // Keep the first few blocks clear. Fade the far skyline into the same
  // horizon that the water sees. The existing far visibility is a soft input.
  fog.density=enhanced ? fog.density*0.49 : fog.density*0.64+0.000016;
  fog.color.lerp(natural.horizon.value,enhanced ? 0.77 : 0.43);
  hemiLight.intensity*=enhanced ? 1.02 : 0.79;
  hemiLight.groundColor.lerp(hemiLight.color,dusk ? 0.037 : 0.055);
  fillLight.intensity*=enhanced ? 0.92 : 0.62;
  sunLight.intensity*=enhanced ? 1.05 : dusk ? 1.14 : 1.35;
  // Keep the preset's IBL gain. r181 stores it with each static material,
  // so changing it here would leave cached meshes at their initial level.
  renderer.toneMappingExposure*=dusk ? 1.015 : 1.04;
}
