// Only loaded when enhanced lighting is selected.
import { PostProcessing } from '../vendor/three/three.webgpu.js';
import { uniform, pass, vec4, mix, float, smoothstep, luminance } from '../vendor/three/three.tsl.js';
import { bloom } from '../vendor/three/addons/tsl/display/BloomNode.js';
import { ao } from '../vendor/three/addons/tsl/display/GTAONode.js';
import { denoise } from '../vendor/three/addons/tsl/display/DenoiseNode.js';
import { fxaa } from '../vendor/three/addons/tsl/display/FXAANode.js';
import { captureSurfaces, reflectFacades } from './viewer-reflections.js';
import { createStreetLights } from './viewer-street-lights.js';
import { createAtmosphere } from './viewer-atmosphere.js';

const presets = {
  night: [0.87, 0.43, 0.41, 0.53, 1.08],
  dusk: [0.90, 0.18, 0.31, 1.17, 1.14],
  day: [0.95, 0.09, 0.23, 1.78, 1.09],
};

export function createEffects(renderer, scene, camera, sunDirection, region) {
  const streets = createStreetLights(scene,region);
  const sky = createAtmosphere(scene,sunDirection);
  const strength = uniform(0.88), saturation = uniform(1.1);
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
  contact.radius.value = 3.5;
  contact.depthPhi.value = 0.45;
  const z = scenePass.getViewZNode().negate();
  const weight = strength.mul(smoothstep(900,2450,z).oneMinus());
  const antialiased=fxaa(color).rgb;
  const base = reflection ? mix(antialiased,reflection.rgb,reflection.a) : antialiased;
  const shaded = base.mul(mix(float(1),contact.r,weight));
  const graded = mix(luminance(shaded),shaded,saturation).max(0);
  const glow = bloom(color,0.25,0.3,1.1);
  post.outputNode = vec4(graded.add(glow.rgb),color.a);
  return {
    theme(value,active) {
      sky.set(value,active);
      streets.theme(value,active);
      [strength.value,glow.strength.value,glow.radius.value,glow.threshold.value,saturation.value] = presets[value] ?? presets.dusk;
    },
    render(distance,controller,version) {
      streets.update(controller,version);
      sky.update(camera);
      ambient.radius.value=Math.max(1.25,Math.min(48,distance*0.038));
      ambient.thickness.value=ambient.radius.value*0.61;
      contact.depthPhi.value=ambient.radius.value*0.34;
      post.render();
    },
    dispose() {
      streets.dispose();
      sky.dispose();
      glow.dispose();
      ambient.dispose();
      scenePass.dispose();
      post.dispose();
    },
  };
}
