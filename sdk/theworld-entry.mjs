import {readEntryStream} from './theworld-view.mjs?v=15';

// The transport has no texture dependencies. Display each complete GLB
// immediately, then reuse the same sheets as the full city when available.
export async function loadEntryView(client,item,layerGroups,detail,onChange) {
  const {THREE,loader,materialAtlas} = client;
  const abort = new AbortController();
  const {signal} = abort;
  const visible = Object.create(layerGroups);
  const scene = new THREE.Group();
  const dispose = group => {
    group.removeFromParent();
    group.traverse(mesh=>{
      mesh.geometry?.dispose();
      if (mesh.material?.name === 'mat_asphalt_road_lanes') mesh.material.map?.dispose();
      mesh.material?.dispose();
    });
  };
  function release() {
    abort.abort();
    dispose(scene);
  }
  function append(group,keys) {
    group.traverse(mesh=>{
      if (!mesh.isMesh) return;
      if (!mesh.geometry.attributes.normal) mesh.geometry.computeVertexNormals();
      mesh.castShadow = mesh.material.name === 'buildings_lod1_massing';
      mesh.receiveShadow = true;
    });
    for (const node of group.children) {
      if (!keys.includes(node.name)) continue;
      if (layerGroups[node.name]?.visible) node.visible = false;
      else visible[node.name] = node;
    }
    scene.add(group);
  }

  async function paintFacades() {
    const original = visible.buildingsLow;
    if (!materialAtlas || !detail || !original?.isMesh || !original.geometry.attributes.uv) return;
    // Never replace an index on a live GPU buffer. Finish preparing the copy
    // off-scene and swap the whole mesh only if this entry is still active.
    const next = original.clone();
    next.geometry = original.geometry.clone();
    const fallback = next.material = original.material.clone();
    try {
      await detail.prepareLow(next,true);
      if (next.material !== fallback) fallback.dispose();
      if (signal.aborted || next.material === fallback) return dispose(next);
      if (client.natural) next.traverse(mesh=>{
        const family=client.natural.classify(mesh,'buildings');
        if (family) mesh.material=client.natural.bind(mesh.material,family);
      });
      original.parent.add(next);
      visible.buildingsLow = next;
      dispose(original);
    } catch {
      dispose(next);
    }
  }
  async function paintRoads() {
    if (!materialAtlas || !visible.roads) return;
    const list = [];
    visible.roads.traverse(mesh=>{
      if (mesh.material?.name==='mat_asphalt_road_lanes' && mesh.geometry.attributes.uv) list.push(mesh);
    });
    if (!list.length) return;
    const address = new URL('materials/mat_asphalt_road_lanes/albedo.png',new URL(client.baseUrl,globalThis.location.href));
    const map = await materialAtlas.loadAsync(address.href);
    if (signal.aborted) return map.dispose();
    map.wrapS = map.wrapT = THREE.RepeatWrapping;
    map.colorSpace = THREE.SRGBColorSpace;
    map.flipY = false;
    map.needsUpdate = true;
    map.anisotropy = Math.min(4,client.maxAnisotropy);
    map.name = 'mat_asphalt_road_lanes_albedo';
    for (const mesh of list) {
      const {material}=mesh;
      material.map = map;
      material.color.setRGB(1,0.97,0.92);
      material.needsUpdate = true;
      const family=client.natural?.classify(mesh,'roads');
      if (family) mesh.material=client.natural.bind(material,family);
    }
  }

  const parse = async bytes => (await loader.parseAsync(bytes,new URL('.',item.url).href)).scene;
  let sections;
  try {
    const response = await fetch(item.url,{signal,priority:'high'});
    if (!response.ok || !response.body) throw Error('Entry HTTP ' + response.status);
    sections = readEntryStream(response.body,item.parts);
    append(await parse((await sections.next()).value),['terrainLow','buildingsLow']);
    if (!visible.terrainLow || !visible.buildingsLow) throw Error('Incomplete entry scene');
    visible.terrainLow.userData.entryView = true;
  } catch (error) {
    release();
    await sections?.return();
    throw error;
  }
  void paintFacades();
  async function finish() {
    for await (const bytes of sections) {
      if (signal.aborted) return;
      const roads = await parse(bytes);
      if (signal.aborted) return dispose(roads);
      append(roads,['water','roads']);
      onChange?.();
      void paintRoads().catch(()=>{}); // Original flat material remains usable.
    }
  }
  finish().catch(error=>{
    if (!signal.aborted) console.warn('Using full city surfaces',error);
  });
  return {scene,visible,release};
}
