const RAD = Math.PI / 180;
const titleCase = (slug) => slug.split('-').map((word) => word.charAt(0).toUpperCase() + word.slice(1)).join(' ');

export function globeVector(lon, lat) {
  const longitude = lon * RAD;
  const latitude = lat * RAD;
  const cosLat = Math.cos(latitude);
  return [cosLat * Math.sin(longitude), Math.sin(latitude), cosLat * Math.cos(longitude)];
}

// Older cities have no metro tile grid. The offline entry view and the
// live camera must select the same district, including in sparse checkouts.
export function entryRegions(catalog, id) {
  const preferred = {
    'asia/china/zhejiang/hangzhou': 'xiaoshan',
    'asia/china/jiangsu/suzhou': 'sip',
    'asia/china/guangdong/shenzhen': 'futian',
    'asia/china/shaanxi/xian': 'lianhu',
    'asia/china/hong-kong/hong-kong': 'central-and-western',
    'asia/china/guangdong/guangzhou': 'tianhe',
    'asia/china/macau/macau': 'se',
    'asia/china/guangdong/zhuhai': 'xiangzhou',
  }[id];
  return (catalog?.regions || []).filter(r=>r.status==='ready' && r.id.startsWith(id+'/'))
    .sort((a,b)=>Number(b.district===preferred)-Number(a.district===preferred) ||
      (preferred==='xiaoshan' ? 0 : (b.stats?.landmarksCount || 0) - (a.stats?.landmarksCount || 0)));
}

// The catalog is the source of truth for both coverage and playable destinations.
// Group by the full administrative city path so cities with the same name remain distinct.
export function buildCityCatalog(catalog, legacyMetroIds = []) {
  const groups = new Map();
  for (const region of catalog?.regions || []) {
    const id = region.id.split('/').slice(0, 4).join('/');
    if (!groups.has(id)) groups.set(id, []);
    groups.get(id).push(region);
  }
  const cities = [];
  for (const [id, allRegions] of groups) {
    const ready = allRegions.filter(region => region.status === 'ready');
    const regions = ready.length ? ready : allRegions;
    const metro = catalog.metros?.find(entry => entry.id === id);
    const representative = regions.find(region => region.id === catalog.defaultRegion) ||
      [...regions].sort((a, b) => (b.stats?.landmarksCount || 0) - (a.stats?.landmarksCount || 0))[0];
    const [continent, country, , slug] = id.split('/');
    const names = {
      hangzhou: '杭州',
      chongqing: '重庆',
      shanghai: '上海',
      'san-francisco': '旧金山',
      sydney: '悉尼',
      suzhou: '苏州',
      shenzhen: '深圳',
      xian: '西安',
      'hong-kong': '香港',
      guangzhou: '广州',
      macau: '澳门',
      zhuhai: '珠海',
      wuhan: '武汉',
    };
    const enNames = { xian: "Xi'an", 'hong-kong': 'Hong Kong', macau: 'Macau' };
    const nameEn = enNames[slug] || titleCase(slug);
    const localName = (metro?.name || representative.name || nameEn).split(/[·（—]/)[0].trim();
    const nameZh = names[slug] || (localName.match(/^.+?市/u)?.[0] || localName).replace(/市$/, '');
    const sum = regions.reduce((total, region) => {
      if (!Number.isFinite(region.origin?.lon) || !Number.isFinite(region.origin?.lat)) return total;
      return globeVector(region.origin.lon, region.origin.lat).map((value, index) => total[index] + value);
    }, [0, 0, 0]);
    const lon = metro?.origin?.lon ?? Math.atan2(sum[0], sum[2]) / RAD;
    const lat = metro?.origin?.lat ?? Math.atan2(sum[1], Math.hypot(sum[0], sum[2])) / RAD;
    const useMetro = Boolean(metro || legacyMetroIds.includes(id) || ready.length > 1);
    const lod = useMetro ? 'high' : ['high','mid','low'].find(level => representative.lods?.includes(level)) || 'high';
    const priority = [
      'hangzhou', 'hong-kong', 'shenzhen', 'guangzhou', 'suzhou', 'xian', 'macau', 'zhuhai',
      'chongqing', 'shanghai', 'san-francisco', 'sydney', 'wuhan',
    ].indexOf(slug);
    cities.push({ id, slug, continent, country, nameZh, nameEn, lon, lat, vector: globeVector(lon, lat),
      count: ready.length, ready: ready.length > 0, regions: ready, representative, metro,
      target: id, lod, repo: catalog.submodules?.[id]?.repo,
      priority: Number.isFinite(metro?.priority) ? metro.priority : priority < 0 ? 99 : priority });
  }
  return cities.sort((a,b) => Number(b.ready)-Number(a.ready) || a.priority-b.priority || a.id.localeCompare(b.id));
}

export function buildGlobeCities(catalog, legacyMetroIds = []) {
  return buildCityCatalog(catalog, legacyMetroIds).filter(city => city.ready);
}

export function cityViewerUrl(city, lang, extra = {}) {
  const url = new URL('./viewer.html', location.href);
  url.search = new URLSearchParams({region:city.target, lod:city.lod, mode:'map', theme:'dusk', lang, ...extra});
  const source = new URLSearchParams(location.search).get('source');
  if (source) url.searchParams.set('source', source);
  return url.href;
}
