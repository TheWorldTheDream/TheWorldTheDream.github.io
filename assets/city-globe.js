import { DICT } from './i18n.js';
import { createGlobeSurface } from './globe-surface.js';

const RAD = Math.PI / 180;
const TAU = Math.PI * 2;
const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
const wrap = (degrees) => ((degrees + 180) % 360 + 360) % 360 - 180;
const titleCase = (slug) => slug.split('-').map((word) => word.charAt(0).toUpperCase() + word.slice(1)).join(' ');

function globeVector(lon, lat) {
  const longitude = lon * RAD;
  const latitude = lat * RAD;
  const cosLat = Math.cos(latitude);
  return [cosLat * Math.sin(longitude), Math.sin(latitude), cosLat * Math.cos(longitude)];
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

// Natural Earth 1:110m land polygons v4.1.0, public domain. The local 1440x720
// equirectangular mask was rasterized from ne_110m_land.shp (white land, black ocean).
// https://naturalearth.s3.amazonaws.com/110m_physical/ne_110m_land.zip
// https://www.naturalearthdata.com/about/terms-of-use/
async function loadLandPoints() {
  const image = new Image();
  image.src = new URL('./media/globe-land-mask.png', import.meta.url).href;
  await image.decode();
  const mask = document.createElement('canvas');
  mask.width = image.naturalWidth;
  mask.height = image.naturalHeight;
  const context = mask.getContext('2d', { willReadFrequently: true });
  context.drawImage(image, 0, 0);
  const { data } = context.getImageData(0, 0, mask.width, mask.height);
  const points = [];
  const step = 1.3;
  for (let lat = -89; lat < 90; lat += step) {
    const count = Math.max(1, Math.round(360 * Math.cos(lat * RAD) / step));
    const row = Math.floor((90 - lat) / 180 * mask.height);
    for (let i = 0; i < count; i++) {
      const lon = -180 + (i + 0.5) / count * 360;
      const column = Math.floor((lon + 180) / 360 * mask.width);
      if (data[(row * mask.width + column) * 4] > 127) points.push(globeVector(lon, lat));
    }
  }
  return points;
}

function createGraticule() {
  const lines = [];
  for (let latitude = -60; latitude <= 60; latitude += 30) {
    const line = [];
    for (let lon = -180; lon <= 180; lon += 3) line.push(globeVector(lon, latitude));
    lines.push(line);
  }
  for (let longitude = -180; longitude < 180; longitude += 30) {
    const line = [];
    for (let lat = -90; lat <= 90; lat += 3) line.push(globeVector(longitude, lat));
    lines.push(line);
  }
  return lines;
}

export function mountCityGlobe(root, catalog, initialLang, legacyMetroIds) {
  if (!root) return null;
  const canvas = root.querySelector('#globe-canvas');
  const ctx = canvas.getContext('2d');
  const stage = root.querySelector('.globe-stage');
  const markerHost = root.querySelector('#globe-markers');
  const cityHost = root.querySelector('#globe-cities');
  const rotationButton = root.querySelector('#globe-rotation');
  const coverage = root.querySelector('#globe-count');
  const status = root.querySelector('#globe-flight-status');
  const hint = root.querySelector('#globe-hint');
  const cities = buildGlobeCities(catalog, legacyMetroIds);
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const startCity = cities[0];
  const graticule = createGraticule();
  let lang = initialLang;
  let centerLon = (startCity?.lon ?? 100) - 22;
  let centerLat = (startCity?.lat ?? 25) - 12;
  let flightProgress = 0;
  let landPoints = [];
  let surface = null;
  const scheme = document.querySelector('meta[name="color-scheme"]');
  const systemDark = matchMedia('(prefers-color-scheme: dark)');
  const isDark = () => scheme?.content === 'dark' || (scheme?.content !== 'light' && systemDark.matches);
  let width = 0;
  let height = 0;
  let rotating = !reducedMotion.matches;
  let visible = true;
  let hover = false;
  let drag = null;
  let flight = null;
  let frame = 0;
  let lastTime = 0;
  let lastDraw = 0;
  let pauseUntil = performance.now() + 1800;
  let visibleMarkers = [];
  const t = (key) => DICT[lang]?.[key] ?? DICT.zh[key];
  const cityName = (city) => lang === 'zh' ? city.nameZh : city.nameEn;

  function viewerUrl(city) {
    return cityViewerUrl(city, lang);
  }

  function selectCity(city) {
    if (flight) return;
    if (reducedMotion.matches || !ctx || !visible) {
      location.assign(viewerUrl(city));
      return;
    }
    flight = { city, start: performance.now(), fromLon: centerLon, fromLat: centerLat,
      deltaLon: wrap(city.lon - centerLon), url: viewerUrl(city) };
    stage.classList.add('is-flying');
    status.textContent = t('globeFlying').replace('{name}', cityName(city));
    hint.hidden = true;
    status.hidden = false;
    requestDraw();
  }

  function cityLink(city, className) {
    const link = document.createElement('a');
    link.className = className;
    link.dataset.city = city.id;
    link.addEventListener('click', (event) => {
      if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      selectCity(city);
    });
    return link;
  }

  for (const city of cities) {
    city.marker = cityLink(city, 'globe-marker');
    city.marker.hidden = true;
    city.link = cityLink(city, 'globe-city');
    markerHost.append(city.marker);
    cityHost.append(city.link);
  }

  function syncRotation() {
    rotationButton.setAttribute('aria-pressed', String(rotating));
    rotationButton.textContent = t(rotating ? 'globePause' : 'globeResume');
  }

  function setLanguage(nextLang) {
    lang = nextLang;
    coverage.textContent = cities.length
      ? t('globeCount').replace('{cities}', cities.length)
      : t('globeUnavailable');
    for (const city of cities) {
      const name = cityName(city);
      city.marker.textContent = name;
      city.marker.href = city.link.href = viewerUrl(city);
      const dot = document.createElement('span');
      dot.className = 'pulse-dot';
      dot.setAttribute('aria-hidden', 'true');
      const count = document.createElement('small');
      count.textContent = t('cityReady');
      city.link.replaceChildren(dot, document.createTextNode(name), count);
      city.marker.setAttribute('aria-label', `${name} · ${count.textContent}`);
    }
    syncRotation();
    requestDraw();
  }

  function draw() {
    if (!ctx || !width || !height) return;
    const cx = width / 2;
    const cy = height / 2;
    // Reserve space for both the spherical silhouette and its atmospheric glow.
    // Use the shorter canvas edge so the complete globe fits at every flight step.
    const canvasRadius = Math.min(width, height) / 2;
    const radius = canvasRadius * (0.85 + 0.07 * flightProgress);
    const haloRadius = Math.min(radius * 1.15, canvasRadius * 0.99);
    const cosLon = Math.cos(centerLon * RAD);
    const sinLon = Math.sin(centerLon * RAD);
    const cosLat = Math.cos(centerLat * RAD);
    const sinLat = Math.sin(centerLat * RAD);
    const project = ([x, y, z]) => {
      const east = x * cosLon - z * sinLon;
      const forward = x * sinLon + z * cosLon;
      const north = y * cosLat - forward * sinLat;
      const depth = y * sinLat + forward * cosLat;
      return [cx + radius * east, cy - radius * north, depth];
    };

    ctx.clearRect(0, 0, width, height);
    const dark = isDark();
    const halo = ctx.createRadialGradient(cx, cy, radius * 0.87, cx, cy, haloRadius);
    halo.addColorStop(0, 'rgba(56,189,248,0)');
    halo.addColorStop(0.48, dark ? 'rgba(56,189,248,0.25)' : 'rgba(43,115,151,0.13)');
    halo.addColorStop(1, 'rgba(56,189,248,0)');
    ctx.fillStyle = halo;
    ctx.fillRect(0, 0, width, height);
    if (!surface?.draw(ctx,width,height,radius,centerLon,centerLat,dark)) {
    const ocean = ctx.createRadialGradient(cx - radius * 0.32, cy - radius * 0.43, 0, cx, cy, radius * 1.09);
    ocean.addColorStop(0, dark ? '#13364d' : '#9dcee1');
    ocean.addColorStop(0.65, dark ? '#0a2438' : '#64aabd');
    ocean.addColorStop(1, dark ? '#040e20' : '#407f9c');
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, TAU);
    ctx.fillStyle = ocean;
    ctx.fill();
    ctx.strokeStyle = 'rgba(80,202,240,0.64)';
    ctx.lineWidth = 1;
    ctx.stroke();

    ctx.save();
    ctx.clip();
    ctx.strokeStyle = 'rgba(95,176,214,0.16)';
    ctx.lineWidth = 0.8;
    ctx.beginPath();
    for (const line of graticule) {
      let previousVisible = false;
      for (const point of line) {
        const [x, y, depth] = project(point);
        if (depth >= 0) {
          if (previousVisible) ctx.lineTo(x, y);
          else ctx.moveTo(x, y);
        }
        previousVisible = depth >= 0;
      }
    }
    ctx.stroke();

    // Light the projected land dots by surface angle for a genuinely spherical appearance.
    const buckets = [[], [], [], []];
    for (const point of landPoints) {
      const [x, y, depth] = project(point);
      if (depth <= 0 || x < -8 || x > width + 8 || y < -8 || y > height + 8) continue;
      const brightness = clamp(depth * 0.78 + (cx - x + cy - y) / radius * 0.19, 0, 0.999);
      buckets[Math.floor(brightness * 4)].push([x, y, depth]);
    }
    const dotColors = dark ? ['#285270', '#377b94', '#489fb6', '#78cbd0'] : ['#709687','#93ab8e','#abc5a1','#d4d3b4'];
    const dotRadius = radius * 0.0062;
    buckets.forEach((bucket, index) => {
      ctx.fillStyle = dotColors[index];
      ctx.beginPath();
      for (const [x, y, depth] of bucket) {
        const size = Math.max(0.45, dotRadius * (0.45 + 0.55 * depth));
        ctx.moveTo(x + size, y);
        ctx.arc(x, y, size, 0, TAU);
      }
      ctx.fill();
    });
    ctx.restore();
    }

    visibleMarkers = [];
    for (const city of cities) {
      const [x, y, depth] = project(city.vector);
      const visible = depth > 0.06 && x > 0 && x < width && y > 0 && y < height && (!flight || flight.city === city);
      if (!visible) {
        city.marker.hidden = true;
        continue;
      }
      const glow = ctx.createRadialGradient(x, y, 0, x, y, 15);
      glow.addColorStop(0, 'rgba(94,234,212,0.55)');
      glow.addColorStop(1, 'rgba(94,234,212,0)');
      ctx.fillStyle = glow;
      ctx.fillRect(x - 15, y - 15, 30, 30);
      ctx.beginPath();
      ctx.arc(x, y, 7, 0, TAU);
      ctx.strokeStyle = 'rgba(94,234,212,0.8)';
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(x, y, 3.5, 0, TAU);
      ctx.fillStyle = '#81ffad';
      ctx.fill();
      visibleMarkers.push({ city, x, y });
    }

    // Labels remain independently clickable even when two cities are very close on the globe.
    const occupied = [];
    visibleMarkers.sort((a, b) => a.y - b.y);
    for (const { city, x, y } of visibleMarkers) {
      const label = city.marker;
      label.hidden = false;
      const labelWidth = label.offsetWidth;
      const labelHeight = label.offsetHeight;
      const preferredRight = x + 18 + labelWidth < width - 4;
      let placement = null;
      for (const offset of [0, -30, 30, -60, 60, -90, 90]) {
        for (const right of [preferredRight, !preferredRight]) {
          const left = clamp(right ? x + 18 : x - labelWidth - 18, 4, width - labelWidth - 4);
          const top = clamp(y - labelHeight / 2 + offset, 4, height - labelHeight - 36);
          if (occupied.some((box) => left < box.right + 4 && left + labelWidth > box.left - 4 &&
            top < box.bottom + 4 && top + labelHeight > box.top - 4)) continue;
          placement = { left, top, right: left + labelWidth, bottom: top + labelHeight, side: right };
          break;
        }
        if (placement) break;
      }
      if (!placement) {
        label.hidden = true;
        continue;
      }
      occupied.push(placement);
      label.style.transform = `translate(${placement.left}px, ${placement.top}px)`;
      label.classList.toggle('is-flying', Boolean(flight));
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(placement.side ? placement.left : placement.right, placement.top + labelHeight / 2);
      ctx.strokeStyle = 'rgba(94,234,212,0.67)';
      ctx.lineWidth = 1;
      ctx.stroke();
    }
  }

  function requestDraw() {
    if (!frame && visible && !document.hidden && ctx) frame = requestAnimationFrame(tick);
  }

  function tick(now) {
    frame = 0;
    if (!visible || document.hidden) return;
    const elapsed = Math.min(now - (lastTime || now), 64);
    lastTime = now;
    if (flight) {
      const progress = clamp((now - flight.start) / 1250, 0, 1);
      const ease = progress * progress * (3 - 2 * progress);
      centerLon = flight.fromLon + flight.deltaLon * ease;
      centerLat = flight.fromLat + (flight.city.lat - flight.fromLat) * ease;
      flightProgress = ease;
      if (progress >= 1) {
        draw();
        location.assign(flight.url);
        return;
      }
    } else if (rotating && !hover && !drag && now > pauseUntil) {
      centerLon = wrap(centerLon + elapsed * 0.005);
    }
    if (now - lastDraw >= 30 || drag || (!flight && (!rotating || hover))) {
      draw();
      lastDraw = now;
    }
    if (flight || (rotating && !hover && !drag)) requestDraw();
  }

  function resize() {
    if (!ctx) return;
    const bounds = stage.getBoundingClientRect();
    const dpr = Math.min(devicePixelRatio || 1, 2);
    width = bounds.width;
    height = bounds.height;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    draw();
  }

  setLanguage(initialLang);
  if (!ctx) {
    stage.hidden = true;
    return { setLanguage };
  }
  resize();
  new ResizeObserver(resize).observe(stage);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (visible) requestDraw();
  }).observe(stage);
  createGlobeSurface().then((result) => { surface=result; draw(); }).catch(() => {});
  if (scheme) new MutationObserver(draw).observe(scheme, {attributes:true,attributeFilter:['content']});
  systemDark.addEventListener('change', draw);
  loadLandPoints().then((points) => {
    landPoints = points;
    draw();
  }).catch(() => {});

  rotationButton.addEventListener('click', () => {
    rotating = !rotating;
    pauseUntil = 0;
    syncRotation();
    requestDraw();
  });
  reducedMotion.addEventListener('change', (event) => {
    rotating = !event.matches;
    syncRotation();
    requestDraw();
  });
  stage.addEventListener('mouseenter', () => { hover = true; });
  stage.addEventListener('mouseleave', () => { hover = false; requestDraw(); });
  stage.addEventListener('focusin', () => { hover = true; });
  stage.addEventListener('focusout', (event) => {
    if (!stage.contains(event.relatedTarget)) { hover = false; requestDraw(); }
  });
  canvas.addEventListener('pointerdown', (event) => {
    if (flight || !event.isPrimary || event.button !== 0) return;
    drag = { id: event.pointerId, x: event.clientX, y: event.clientY, lon: centerLon, lat: centerLat, moved: false };
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener('pointermove', (event) => {
    if (!drag || drag.id !== event.pointerId) return;
    const dx = event.clientX - drag.x;
    const dy = event.clientY - drag.y;
    if (Math.hypot(dx, dy) > 5) drag.moved = true;
    if (!drag.moved) return;
    const speed = 140 / Math.max(1, Math.min(width, height));
    centerLon = wrap(drag.lon - dx * speed);
    centerLat = clamp(drag.lat + dy * speed, -80, 80);
    requestDraw();
  });
  function finishDrag(event) {
    if (!drag || drag.id !== event.pointerId) return;
    if (event.type === 'pointerup' && !drag.moved) {
      const bounds = canvas.getBoundingClientRect();
      const x = event.clientX - bounds.left;
      const y = event.clientY - bounds.top;
      const nearest = visibleMarkers.map((marker) => ({ ...marker, distance: Math.hypot(marker.x - x, marker.y - y) }))
        .sort((a, b) => a.distance - b.distance)[0];
      if (nearest?.distance < 15) selectCity(nearest.city);
    }
    drag = null;
    pauseUntil = performance.now() + 3500;
    requestDraw();
  }
  canvas.addEventListener('pointerup', finishDrag);
  canvas.addEventListener('pointercancel', finishDrag);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) requestDraw(); });
  // History navigation can restore the homepage from the back/forward cache.
  window.addEventListener('pageshow', (event) => {
    if (!event.persisted || !flight) return;
    flight = null;
    flightProgress = 0;
    stage.classList.remove('is-flying');
    status.hidden = true;
    hint.hidden = false;
    pauseUntil = performance.now() + 1800;
    requestDraw();
  });
  return { setLanguage };
}
