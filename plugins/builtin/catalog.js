// Trusted, source-controlled modules. Network plugins use the separate WASM ABI.
import { tours } from './tours.js';
import * as map from './map.js';

export const builtins = [
  { id: 'map', label: 'modeMap', load: () => map },
  { id: 'walk', label: 'modeWalk', load: () => import('./walk.js') },
  { id: 'cruise', label: 'modeCruise', load: () => import('./cruise.js'),
    available: region => !!(tours[region.id]?.cruise || region.manifest.spawnPoints?.cruise || region.manifest.spawnPoints?.rafting) },
  { id: 'drone', label: 'modeDrone', load: () => import('./drone.js') },
  { id: 'drive', label: 'modeDrive', load: () => import('./drive.js') },
  { id:'swing', label:'swing', category:'game', load: () => import('./swing.js') },
  { id:'rings', label:'rings', category:'game', load: () => import('./rings.js') },
  { id:'turrets', label:'turrets', category:'game', kind:'overlay', load: async () => (await import('./street.js')).turrets },
  { id:'horde', label:'horde', category:'game', kind:'overlay', load: async () => (await import('./street.js')).horde },
  { id:'snow', label:'snow', category:'environment', kind:'overlay', load: async () => (await import('./weather.js')).snow },
  { id:'rain', label:'rain', category:'environment', kind:'overlay', load: async () => (await import('./weather.js')).rain },
].map(item => ({ category:'simulation', kind:'controller', ...item, builtin:true }));

export function builtinId(id) {
  if (id === 'rafting') return 'cruise';
  return builtins.find(p => p.id === id && p.kind === 'controller')?.id || 'map';
}
