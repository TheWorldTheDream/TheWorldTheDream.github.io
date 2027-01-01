// Only loaded when enhanced lighting is selected.
import { PostProcessing } from '../vendor/three/three.webgpu.js';
import { uniform, pass, vec4, mix, float, smoothstep, luminance } from '../vendor/three/three.tsl.js';
import { bloom } from '../vendor/three/addons/tsl/display/BloomNode.js';
import { ao } from '../vendor/three/addons/tsl/display/GTAONode.js';
import { denoise } from '../vendor/three/addons/tsl/display/DenoiseNode.js';
import { SimplexNoise } from '../vendor/three/addons/math/SimplexNoise.js';
import { fxaa } from '../vendor/three/addons/tsl/display/FXAANode.js';
import { captureSurfaces, reflectFacades } from './viewer-reflections.js?v=3';
import { createStreetLights } from './viewer-street-lights.js';

const presets = {
  night: [0.87, 0.43, 0.41, 0.53, 1.08],
  dusk: [0.90, 0.18, 0.31, 1.17, 1.14],
  day: [0.95, 0.09, 0.23, 1.78, 1.09],
};

// DenoiseNode initializes its sample rotation with Math.random on every
// page load. Seed the same simplex distribution in its runtime buffer so
// reopening a camera bookmark doesn't change the contact shadows.
function stableRotation(map) {
  const {data,width,height}=map.image;
  let seed=0x5d0e31a3;
  const field=new SimplexNoise({random:()=>((seed=Math.imul(1664525,seed)+1013904223)>>>0)/4294967296});
  for (let i=0;i<data.length;i++) {
    const x=Math.floor(i/(width*4))+(i%2)*height;
    const y=Math.floor(i/4)%width+((i>>1)&1)*width;
    data[i]=(field.noise(x,y)*.5+.5)*255;
  }
  map.needsUpdate=true;
}

export function createEffects(renderer, scene, camera, region) {
  const streets = createStreetLights(scene,region);
  const strength = uniform(0.88), saturation = uniform(1.1);
  const reflectionGain = uniform(1);
  let maxRadius = 48;
  const post = new PostProcessing(renderer);
  // Single-sample depth for GTAO. Use an edge-aware filter at the same
  // metric scale as the actor to avoid stippled halos behind the limbs.
  const scenePass = pass(scene, camera, {samples: 0});
  // r181's GLSL backend cannot lower explicit LOD depth reads in the
  // reflection loop. Keep the single-attachment GTAO path on WebGL2.
  const surface = renderer.backend?.isWebGPUBackend ? captureSurfaces(scenePass) : null;
  const color = scenePass.getTextureNode('output');
  const depth = scenePass.getTextureNode('depth');
  const reflection = surface && reflectFacades(camera,color,depth,surface);
  const ambient = ao(depth,surface,camera);
  ambient.resolutionScale = 0.5;
  ambient.radius.value = 1.4;
  ambient.distanceExponent.value = 1.5;
  ambient.thickness.value = 0.8;
  ambient.scale.value = 1.15;
  const contact = denoise(ambient.getTextureNode(),depth,surface,camera);
  stableRotation(contact.noiseNode.value);
  contact.radius.value = 3.5;
  contact.depthPhi.value = 0.45;
  const z = scenePass.getViewZNode().negate();
  const solid = surface ? surface.a.add(1).saturate() : float(1);
  const weight = strength.mul(smoothstep(900,2450,z).oneMinus()).mul(solid);
  const antialiased=fxaa(color).rgb;
  const base = reflection ? mix(antialiased,reflection.rgb,reflection.a.mul(reflectionGain)) : antialiased;
  const shaded = base.mul(mix(float(1),contact.r,weight));
  const graded = mix(luminance(shaded),shaded,saturation).max(0);
  const glow = bloom(color,0.25,0.3,1.1);
  post.outputNode = vec4(graded.add(glow.rgb),color.a);
  return {
    theme(value,active,natural) {
      streets.theme(value,active);
      [strength.value,glow.strength.value,glow.radius.value,glow.threshold.value,saturation.value] = presets[value] ?? presets.dusk;
      reflectionGain.value=natural ? 0.80 : 1;
      maxRadius=natural ? 16 : 48;
      if (natural) {
        // Limit double shading on surfaces already carrying baked occlusion.
        strength.value*=0.69;
        glow.strength.value*=0.72;
        saturation.value=1+(saturation.value-1)*0.65;
      }
    },
    render(distance,controller,version) {
      streets.update(controller,version);
      ambient.radius.value=Math.max(1.25,Math.min(maxRadius,distance*0.038));
      ambient.thickness.value=ambient.radius.value*0.61;
      contact.depthPhi.value=ambient.radius.value*0.34;
      post.render();
    },
    dispose() {
      streets.dispose();
      glow.dispose();
      contact.noiseNode.value.dispose();
      ambient.dispose();
      scenePass.dispose();
      post.dispose();
    },
  };
}
