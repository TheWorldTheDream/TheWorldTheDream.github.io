// Use the normal attachment both for occlusion denoising and for tracing
// the visible neighbours of glossy windows. Off-screen reflections retain
// the existing prefiltered environment. No second city render is required.
import { Fn, If, Loop, Break, uniform, float, vec4, mrt, output, normalView,
  roughness, dot, reflect, smoothstep, min, max, mix, uv, getScreenPosition,
  getViewPosition, perspectiveDepthToViewZ } from '../vendor/three/three.tsl.js';

export function captureSurfaces(scenePass) {
  const surface=Fn(builder=>{
    const mat=builder.material;
    // Negative alpha reserves the water surface for its own sun, Fresnel
    // and shadow model. Flat proxy normals otherwise create GTAO bands.
    if (mat.isTheWorldWater) return vec4(normalView,-1);
    if (!mat.isMeshStandardMaterial && !mat.isMeshStandardNodeMaterial) return vec4(0,0,1,0);
    const polished=mat.isMeshPhysicalMaterial || mat.isMeshPhysicalNodeMaterial ||
      mat.name?.startsWith('mat_glass_');
    const amount=polished ? smoothstep(0.12,0.46,roughness).oneMinus() : float(0);
    return vec4(normalView,amount);
  })();
  scenePass.setMRT(mrt({output,surface}));
  return scenePass.getTextureNode('surface');
}

export function reflectFacades(camera,color,depth,surface) {
  const projection=uniform(camera.projectionMatrix);
  const inverse=uniform(camera.projectionMatrixInverse);
  const near=uniform(camera.near).onRenderUpdate(()=>camera.near);
  const far=uniform(camera.far).onRenderUpdate(()=>camera.far);
  const at=pos=>getScreenPosition(pos,projection);
  const delta=(p,st)=>perspectiveDepthToViewZ(depth.sample(st).level(0).r,near,far).sub(p.z);
  return Fn(()=>{
    const position=getViewPosition(uv(),depth.r,inverse).toVar();
    const result=vec4(0).toVar();
    If(surface.a.greaterThan(0.02).and(position.z.greaterThan(-470)),()=>{
      const n=surface.rgb.normalize().toVar();
      const view=position.normalize().toVar();
      const ray=reflect(view,n).toVar();
      const stride=position.z.negate().mul(0.018).clamp(0.12,3.5).toVar();
      const dist=stride.toVar();
      const origin=position.add(n.mul(stride.mul(0.18))).toVar();
      Loop(13,()=>{
        const p=origin.add(ray.mul(dist)).toVar();
        const st=at(p).toVar();
        const edge=min(st,st.oneMinus()).toVar();
        If(min(edge.x,edge.y).lessThan(0.002).or(p.z.greaterThan(-0.2)),()=>{Break();});
        const dz=delta(p,st).toVar();
        If(dz.greaterThan(0).and(dz.lessThan(stride.mul(1.4).add(0.24))),()=>{
          const lo=dist.sub(stride).toVar(), hi=dist.toVar();
          Loop(3,()=>{
            const mid=lo.add(hi).mul(0.5).toVar();
            const probe=origin.add(ray.mul(mid)).toVar();
            If(delta(probe,at(probe)).greaterThan(0),()=>{hi.assign(mid);}).Else(()=>{lo.assign(mid);});
          });
          const hit=origin.add(ray.mul(hi)).toVar();
          const coord=at(hit).toVar();
          const falloff=smoothstep(0.006,0.095,min(edge.x,edge.y));
          const error=smoothstep(0.12,max(0.44,stride.mul(0.22)),delta(hit,coord)).oneMinus();
          const facing=dot(view.negate(),n).clamp(0,1);
          const weight=surface.a.mul(falloff).mul(error).mul(smoothstep(120,470,position.z.negate()).oneMinus())
            .mul(mix(0.13,0.46,facing.oneMinus().pow(3)));
          result.assign(vec4(color.sample(coord).level(0).rgb,weight));
          Break();
        });
        stride.mulAssign(1.32);
        dist.addAssign(stride);
      });
    });
    return result;
  })();
}
