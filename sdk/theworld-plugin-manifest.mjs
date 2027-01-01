// Declarative model imports resolve relative to the provider, never the
// consumer. Importing assets does not fetch or execute the provider's code.
const NAME = /^[a-z][a-z0-9._-]{0,63}$/;
const dict = v => !!v && typeof v === 'object' && !Array.isArray(v);
const local = url => /^(localhost|127\.0\.0\.1|\[::1\])$/.test(url.hostname);
export const PLUGIN_ABI = 'theworld.plugin/v1';

export function pluginUrl(value, base = globalThis.location?.href) {
  if (typeof value !== 'string' || !value.trim() || value.length > 2048) throw Error('Invalid plugin URL');
  const url = new URL(value, base);
  const dev = globalThis.location && local(new URL(globalThis.location.href));
  if (url.username || url.password || (url.protocol !== 'https:' && !(dev && local(url) && url.protocol === 'http:')) ||
      (!dev && local(url))) throw Error('Use HTTPS or a local development server');
  url.hash = '';
  return url.href;
}

export async function fetchBytes(url, limit, signal, onProgress) {
  onProgress?.({loaded:0, total:null});
  let size = 0;
  const transferError = (cause,status) => {
    signal?.throwIfAborted();
    if (cause?.name === 'AbortError') throw cause;
    const host = new URL(url).host;
    return Object.assign(Error((status ? 'HTTP '+status : 'Download failed')+' · '+host,{cause}),
      {code:'plugin-transfer',host,limit,status,loaded:size});
  };
  let res;
  try {
    res = await fetch(url, {mode: 'cors', credentials: 'omit', referrerPolicy: 'no-referrer',
      redirect: 'error', priority:'high', signal});
  } catch (err) { throw transferError(err); }
  if (!res.ok || !res.body) throw transferError(null,res.status);
  const reader = res.body.getReader();
  const chunks = [];
  const checkSize = size => {
    if (size > limit) throw Object.assign(Error('File too large'), {code:'plugin-size',limit});
  };
  try {
    const length = Number(res.headers.get('content-length'));
    checkSize(length);
    // Fetch exposes decoded bytes. Content-Length describes the wire format,
    // and Content-Encoding may be hidden behind a third-party CORS policy.
    const encoding = res.headers.get('content-encoding');
    let total = Number.isSafeInteger(length) && length > 0 && (!encoding || encoding === 'identity') ? length : null;
    if (total) onProgress?.({loaded:0,total});
    for (;;) {
      const {value, done} = await reader.read().catch(err=>{throw transferError(err);});
      if (done) break;
      size += value.byteLength;
      checkSize(size);
      chunks.push(value);
      if (total && size > total) total = null;
      onProgress?.({loaded:size,total});
    }
  } catch (err) {
    await reader.cancel().catch(() => {});
    throw err;
  } finally { reader.releaseLock(); }
  signal?.throwIfAborted();
  const out = new Uint8Array(size);
  let offset = 0;
  for (const part of chunks) { out.set(part, offset); offset += part.byteLength; }
  return out.buffer;
}

const readManifest = async (url, signal, progress) =>
  JSON.parse(new TextDecoder().decode(await fetchBytes(url, 65536, signal, progress)));

export async function resolvePlugin(input, {signal, read = readManifest, kind = 'controller', onProgress} = {}) {
  const url = pluginUrl(input);
  const seen = new Map();
  const origins = new Set();
  const record = address => { origins.add(new URL(address).origin); return address; };
  async function visit(href, parents = []) {
    if (parents.includes(href)) throw Error('Circular plugin import');
    if (seen.has(href)) return seen.get(href);
    if (parents.length > 4 || seen.size >= 12) throw Error('Too many plugin imports');
    const pending = (async () => {
      record(href);
      const index = seen.size + 1;
      const data = await read(href, signal, bytes => onProgress?.({stage:'manifest', index, ...bytes}));
      if (data?.schemaVersion !== PLUGIN_ABI || typeof data.id !== 'string' || !NAME.test(data.id) ||
          !['overlay','controller','library'].includes(data.kind)) throw Error('Expected ' + PLUGIN_ABI);
      if (data.category !== undefined && !['simulation','game','environment'].includes(data.category)) throw Error('Invalid category');
      if (data.frame !== undefined && (data.kind !== 'overlay' || !['world','leader'].includes(data.frame))) throw Error('Invalid overlay frame');
      if (data.cameraControls !== undefined && (data.kind !== 'controller' || data.cameraControls !== 'follow')) throw Error('Invalid camera controls');
      if (data.name !== undefined && (typeof data.name !== 'string' || data.name.length > 64)) throw Error('Invalid plugin name');
      if (data.imports !== undefined && (!dict(data.imports) || Object.keys(data.imports).length > 11)) throw Error('Invalid imports');
      if (data.assets !== undefined && !dict(data.assets)) throw Error('Invalid assets');
      if (data.kind === 'library' && ('wasm' in data || 'models' in data)) throw Error('Libraries only export assets');
      const assets = new Map();
      const imports = new Map();
      for (const [alias, source] of Object.entries(data.imports || {})) {
        if (!NAME.test(alias)) throw Error('Invalid import name');
        const lib = await visit(pluginUrl(source, href), [...parents, href]);
        imports.set(alias, lib.assets);
      }
      const reference = name => {
        if (typeof name !== 'string') throw Error('Invalid model reference');
        const [alias, id, extra] = name.split('/');
        const model = id === undefined ? assets.get(alias) : imports.get(alias)?.get(id);
        if (!model || extra !== undefined) throw Error('Unknown model ' + name.slice(0, 70));
        return model;
      };
      for (const [id, value] of Object.entries(data.assets || {})) {
        if (!NAME.test(id) || assets.size >= 32) throw Error('Invalid asset name or count');
        if (typeof value !== 'string' && (!dict(value) || ('ref' in value) === ('url' in value))) throw Error('Expected URL or ref');
        const source = typeof value === 'string' ? value : value?.url;
        if (typeof value?.ref === 'string') assets.set(id, reference(value.ref));
        else if (/^builtin:(walk|cruise|drone|drive)$/.test(source)) assets.set(id, source);
        else assets.set(id, record(pluginUrl(source, href)));
      }
      const models = data.models === undefined ? [] : data.models;
      if (!Array.isArray(models) || models.length > 16) throw Error('Too many model slots');
      const name = typeof data.name === 'string' ? data.name.trim().slice(0, 64) : '';
      return { id: data.id, name: name || data.id, kind: data.kind, url: href,
        category: data.category || 'simulation', frame:data.frame || 'world', cameraControls:data.cameraControls,
        wasm: data.kind === 'library' ? null : pluginUrl(data.wasm, href),
        assets, models: models.map(reference) };
    })();
    seen.set(href, pending);
    return pending;
  }
  let spec;
  const file = new URL(url).pathname.split('/').at(-1);
  if (/\.wasm$/i.test(file)) {
    if (!['controller','overlay'].includes(kind)) throw Error('Unknown plugin type');
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(url)));
    const id = 'wasm-' + Array.from(hash.slice(0, 8), b => b.toString(16).padStart(2,'0')).join('');
    spec = {id, category:'simulation', frame:'world', name: file.slice(0, 64), kind, url, wasm: url, models: [], assets: new Map()};
  } else spec = await visit(url);
  if (spec.wasm) record(spec.wasm);
  return {...spec, origins: Array.from(origins)};
}
