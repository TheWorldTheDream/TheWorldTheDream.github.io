/**
 * TheWorld Flagship Portal & 3D Sandbox Controller (`assets/app.js` v3)
 *
 * Implements:
 *  - Full Bilingual i18n (`zh` <-> `en`) across UI, 3D HUD, landmarks, materials, provenance & telemetry
 *  - 4 Night Lighting Modes (`asian_games`, `daily`, `golden_gala`, `cyber_pulse`) + Day/Dusk/Night time-of-day
 *  - Accessible Composite 3D Toolbar (`role="toolbar" focusgroup="toolbar wrap"` + roving-tabindex fallback)
 *  - Semantic Clickable Landmark Cards (`<article>` + stretched `<button class="card-action-link">` + elevated `/building` provenance links)
 *  - Compliant Two-State Dark Mode Toggle (`<meta name="color-scheme">` + system revert)
 *  - Responsive Single-Tree Popover Navbar (`ResizeObserver` + conditional polyfill)
 *  - Accessible Multi-Engine Code Tabs (`focusgroup="tablist nomemory"` + `hidden="until-found"` + `beforematch`)
 *  - Invoker Commands Copy Button (`command="--copy"` + VoiceOver `\u00A0` dedupe)
 */

import { DICT, detectInitialLang, saveLang } from './i18n.js?v=13';
import { mountCityGlobe, buildCityCatalog, cityViewerUrl } from './city-globe.js?v=10';

const HANGZHOU_METRO='asia/china/zhejiang/hangzhou';
const SHANGHAI_METRO='asia/china/shanghai/shanghai';
const CHONGQING_METRO='asia/china/chongqing/chongqing';
const LEGACY_METROS=[HANGZHOU_METRO,SHANGHAI_METRO,CHONGQING_METRO];

if (!Object.hasOwn(HTMLElement.prototype, 'popover')) {
  import('https://unpkg.com/@oddbird/popover-polyfill@latest/dist/popover.min.js').catch(() => {});
}

let currentLang = detectInitialLang();
let activeCatalog = null;
let activeMaterialsCatalog = null;
let activeContributorLedger = null;
let activeRegion = null;
let activeDemo = null;
let lastTelemetry = null;
let cityGlobe = null;

const t = (key) => DICT[currentLang]?.[key] ?? DICT.zh[key] ?? key;

/* ==================== 1. Bilingual i18n Engine ==================== */
function applyTranslations() {
  document.documentElement.lang = currentLang === 'zh' ? 'zh-CN' : 'en';
  document.title = document.body.classList.contains('viewer-page') ? t('viewerTitle') : t('pageTitle');

  for (const el of document.querySelectorAll('[data-i18n]')) {
    const key = el.dataset.i18n;
    const val = t(key);
    if (val) el.textContent = val;
  }
  for (const el of document.querySelectorAll('[data-i18n-aria]')) {
    const key = el.dataset.i18nAria;
    const val = t(key);
    if (val) el.setAttribute('aria-label', val);
  }

  const langBtn = document.getElementById('lang-toggle');
  if (langBtn) {
    langBtn.textContent = currentLang === 'zh' ? 'EN' : '中文';
    langBtn.title = currentLang === 'zh' ? 'Switch to English' : '切换为中文';
  }

  populateRegionSelect(activeCatalog);
  cityGlobe?.setLanguage(currentLang);
  renderRegionCatalogCards(activeCatalog);
  renderMaterialsSwatchGrid(activeMaterialsCatalog);
  renderLandmarkChipsAndGallery(activeRegion, true);
  renderAirfieldSummary();
  if (lastTelemetry) renderTelemetryHud(lastTelemetry);
}

function initLangToggle() {
  const btn = document.getElementById('lang-toggle');
  if (!btn) return;
  btn.addEventListener('click', () => {
    currentLang = currentLang === 'zh' ? 'en' : 'zh';
    saveLang(currentLang);
    applyTranslations();
  });
}

/* ==================== 2. Compliant Two-State Dark Mode Toggle ==================== */
function initColorSchemeToggle() {
  const meta = document.querySelector('meta[name="color-scheme"]');
  const btn = document.getElementById('theme-toggle');
  if (!meta || !btn) return;

  const sysDark = () => window.matchMedia?.('(prefers-color-scheme: dark)')?.matches ?? true;
  const currentRenderedDark = () => {
    const c = meta.content.trim();
    if (c === 'dark') return true;
    if (c === 'light') return false;
    return sysDark();
  };

  const syncIcon = () => {
    const dark = currentRenderedDark();
    btn.innerHTML = dark
      ? '<span aria-hidden="true">☀</span>'
      : '<span aria-hidden="true">☾</span>';
  };

  btn.addEventListener('click', () => {
    const nextScheme = currentRenderedDark() ? 'light' : 'dark';
    const sysScheme = sysDark() ? 'dark' : 'light';
    try {
      if (nextScheme === sysScheme) {
        localStorage.removeItem('color-scheme');
        meta.content = 'light dark';
      } else {
        localStorage.setItem('color-scheme', nextScheme);
        meta.content = nextScheme;
      }
    } catch {
      meta.content = nextScheme;
    }
    syncIcon();
  });

  window.matchMedia?.('(prefers-color-scheme: dark)')?.addEventListener('change', syncIcon);
  window.addEventListener('storage', (e) => {
    if (e.key === 'color-scheme') {
      meta.content = e.newValue ?? 'light dark';
      syncIcon();
    }
  });
  syncIcon();
}

/* ==================== 3. Responsive Single-Tree Popover Navbar ==================== */
function initResponsiveNavbar() {
  const header = document.querySelector('.site-header');
  const inner = header?.querySelector('.header-inner');
  const menu = document.getElementById('site-menu');
  if (!header || !inner || !menu) return;

  let lastHeaderWidth = 0;

  function syncNavLayout() {
    const wasWide = header.classList.contains('is-wide');
    const wasOpen = !wasWide && menu.matches(':popover-open');
    if (!wasWide && inner.clientWidth <= lastHeaderWidth && lastHeaderWidth > 0) return;

    header.classList.add('is-measuring');
    header.classList.add('is-wide');
    menu.removeAttribute('popover');

    const fits = inner.scrollWidth <= inner.clientWidth + 1;
    if (!fits) {
      header.classList.remove('is-wide');
      menu.setAttribute('popover', 'auto');
      if (wasOpen) {
        try {
          menu.showPopover();
        } catch {}
      }
    }
    lastHeaderWidth = inner.clientWidth;
    requestAnimationFrame(() => header.classList.remove('is-measuring'));
  }

  const ro = new ResizeObserver(syncNavLayout);
  ro.observe(inner);
  ro.observe(menu);
  syncNavLayout();
}

/* ==================== 4. Accessible Composite Toolbar (`toolbar` guide) ==================== */
function initToolbarRovingFallback() {
  if ('focusGroup' in HTMLElement.prototype) return;

  for (const bar of document.querySelectorAll('[role="toolbar"][focusgroup^="toolbar"]')) {
    const getItems = () =>
      [...bar.querySelectorAll('button, a[href], select')].filter(
        (el) => !el.hidden && el.getAttribute('aria-disabled') !== 'true',
      );

    const initStops = () => {
      const items = getItems();
      if (!items.length) return;
      const hasZero = items.some((b) => b.tabIndex === 0);
      if (!hasZero) items.forEach((b, i) => (b.tabIndex = i === 0 ? 0 : -1));
    };
    initStops();

    bar.addEventListener('focusin', ({ target }) => {
      const items = getItems();
      if (items.includes(target)) {
        items.forEach((b) => {
          b.tabIndex = b === target ? 0 : -1;
        });
      }
    });

    bar.addEventListener('keydown', (e) => {
      // Let native <select> handle up/down/home/end when focused
      if (e.target.tagName === 'SELECT' && (e.key === 'Home' || e.key === 'End')) return;
      const items = getItems();
      const idx = items.indexOf(e.target);
      if (idx === -1 || !items.length) return;

      const vertical = bar.getAttribute('aria-orientation') === 'vertical';
      const rtl = getComputedStyle(bar).direction === 'rtl';
      const steps = vertical
        ? { ArrowDown: 1, ArrowUp: -1 }
        : { ArrowRight: rtl ? -1 : 1, ArrowLeft: rtl ? 1 : -1 };

      let nextIdx = -1;
      if (e.key in steps) {
        nextIdx = (idx + steps[e.key] + items.length) % items.length;
      } else if (e.key === 'Home') {
        nextIdx = 0;
      } else if (e.key === 'End') {
        nextIdx = items.length - 1;
      }
      if (nextIdx >= 0) {
        e.preventDefault();
        items[nextIdx].focus();
      }
    });
  }
}

/* ==================== 5. Accessible Multi-Engine Tabs ==================== */
function initTabs() {
  for (const container of document.querySelectorAll('.tabs')) {
    const tablist = container.querySelector('[focusgroup^="tablist"]');
    const tabs = [...container.querySelectorAll('[focusgroup^="tablist"] > button')];
    const panels = [...container.querySelectorAll('[role="tabpanel"]')];
    if (!tablist || !tabs.length || !panels.length) continue;

    if (!tablist.hasAttribute('role')) tablist.setAttribute('role', 'tablist');
    for (const tab of tabs) {
      if (!tab.hasAttribute('role')) tab.setAttribute('role', 'tab');
      if (!('focusGroup' in HTMLElement.prototype)) {
        tab.tabIndex = tab.getAttribute('aria-selected') === 'true' ? 0 : -1;
      }
    }

    const selectTab = (selected) => {
      for (const tab of tabs) {
        const isSel = tab === selected;
        tab.setAttribute('aria-selected', String(isSel));
        tab.toggleAttribute('focusgroupstart', isSel);
        if (!('focusGroup' in HTMLElement.prototype)) {
          tab.tabIndex = isSel ? 0 : -1;
        }
      }
      for (const panel of panels) {
        const isMatch = panel.getAttribute('aria-labelledby') === selected.id;
        if (isMatch) {
          panel.hidden = false;
        } else {
          panel.setAttribute('hidden', 'until-found');
        }
      }
      selected.scrollIntoView?.({ block: 'nearest', inline: 'nearest', container: 'nearest' });
    };

    for (const tab of tabs) {
      tab.addEventListener('click', () => selectTab(tab));
      tab.addEventListener('keydown', (e) => {
        if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
        e.preventDefault();
        const idx = tabs.indexOf(tab);
        const next = tabs[(idx + (e.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length];
        next.focus();
        selectTab(next);
      });
    }

    for (const panel of panels) {
      panel.addEventListener('beforematch', () => {
        const owner = tabs.find((tb) => tb.id === panel.getAttribute('aria-labelledby'));
        if (owner) selectTab(owner);
      });
    }
  }
}

/* ==================== 6. Invoker Commands Copy Button ==================== */
const copyTimers = new WeakMap();
let lastCopyMessage = '';

function reportCopy(button, ok) {
  const tip = button.nextElementSibling;
  clearTimeout(copyTimers.get(button));
  button.removeAttribute('data-copied');
  button.removeAttribute('data-failed');

  let message = ok ? t('copiedMsg') : t('copyFailMsg');
  if (message === lastCopyMessage) message += '\u00A0';
  lastCopyMessage = message;

  if (tip) tip.textContent = '';
  void button.offsetWidth;
  button.setAttribute(ok ? 'data-copied' : 'data-failed', '');
  requestAnimationFrame(() => {
    if (tip) tip.textContent = message;
  });

  copyTimers.set(
    button,
    setTimeout(() => {
      button.removeAttribute('data-copied');
      button.removeAttribute('data-failed');
      if (tip) tip.textContent = '';
    }, 2000),
  );
}

async function copyElementText(button, target) {
  if (!target) return;
  const text = target.matches('input, textarea') ? target.value : target.innerText.trim();
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    reportCopy(button, true);
  } catch {
    reportCopy(button, false);
  }
}

function initCopyButtons() {
  if ('CommandEvent' in window) {
    document.addEventListener(
      'command',
      (event) => {
        if (event.command === '--copy') copyElementText(event.source, event.target);
      },
      true,
    );
  } else {
    document.addEventListener('click', (event) => {
      if (event.defaultPrevented) return;
      const button = event.target.closest('button[command="--copy"]');
      if (!button) return;
      const target = document.getElementById(button.getAttribute('commandfor') || '');
      if (target) copyElementText(button, target);
    });
  }
}

/* ==================== 7. Dynamic Landmarks, Materials, Provenance & 3D Viewport ==================== */
const fadeObservers = new WeakMap();
function attachHorizontalFadeFallback(scroller) {
  if (!scroller || CSS.supports('animation-timeline', 'scroll()')) return;
  fadeObservers.get(scroller)?.disconnect();
  const start = document.createElement('span');
  const end = document.createElement('span');
  for (const sentinel of [start, end]) {
    sentinel.setAttribute('aria-hidden', 'true');
    sentinel.style.cssText = 'flex: 0 0 1px; min-inline-size: 1px; min-block-size: 1px; pointer-events: none;';
  }
  scroller.prepend(start);
  scroller.append(end);
  const observer = new IntersectionObserver(
    (entries) => {
      for (const { target, isIntersecting } of entries) {
        scroller.classList.toggle(target === start ? 'more-start' : 'more-end', !isIntersecting);
      }
    },
    { root: scroller, rootMargin: '1px' },
  );
  observer.observe(start);
  observer.observe(end);
  fadeObservers.set(scroller, observer);
}

const geographyZh = {asia:'亚洲',europe:'欧洲',africa:'非洲','north-america':'北美洲','south-america':'南美洲',oceania:'大洋洲',antarctica:'南极洲',china:'中国','united-states':'美国',australia:'澳大利亚',japan:'日本','united-kingdom':'英国',france:'法国',germany:'德国',canada:'加拿大'};
const geographicName = slug => currentLang === 'zh' && geographyZh[slug] || slug.split('-').map(v=>v[0].toUpperCase()+v.slice(1)).join(' ');
const cityLabel = city => currentLang === 'zh' ? city.nameZh : city.nameEn;
let citySelectionInitialized = false;
let recommendationSignature = '';

function districtLabel(region) {
  const raw = currentLang === 'zh' ? region.name : region.nameEn || region.name;
  const short = raw.split(/[（(·—]/)[0].trim();
  return currentLang === 'zh'
    ? short.replace(/^.+?(?:市|特别行政区)/u, '') || short
    : short.split(',')[0].trim();
}

function populateRegionSelect(catalog, reset = '') {
  const continentSelect = document.getElementById('continent-select');
  const countrySelect = document.getElementById('country-select');
  const citySelect = document.getElementById('region-select');
  const districtSelect = document.getElementById('district-select');
  if (!catalog || !continentSelect || !countrySelect || !citySelect) return;
  const cities = buildCityCatalog(catalog, LEGACY_METROS).filter(city=>city.ready);
  const requested = new URLSearchParams(location.search).get('region') || HANGZHOU_METRO;
  const active = cities.find(city=>city.target===requested || city.id===requested || requested.startsWith(city.id+'/')) || cities[0];
  if (!active) return;
  const previous = citySelectionInitialized ? citySelect.value : active.target;
  const previousContinent = citySelectionInitialized ? continentSelect.value : active.continent;
  const previousCountry = citySelectionInitialized ? countrySelect.value : active.country;
  const fill = (select, values, label, selected, placeholder) => {
    select.replaceChildren();
    if (placeholder) select.append(new Option(placeholder,''));
    for (const item of values) select.append(new Option(label(item),typeof item==='string'?item:item.target));
    select.value=selected;
    if (select.selectedIndex<0) select.selectedIndex=0;
  };
  fill(continentSelect,[...new Set(cities.map(city=>city.continent))],geographicName,previousContinent);
  const continentCities=cities.filter(city=>city.continent===continentSelect.value);
  fill(countrySelect,[...new Set(continentCities.map(city=>city.country))],geographicName,reset==='continent'?'':previousCountry);
  fill(citySelect,continentCities.filter(city=>city.country===countrySelect.value),cityLabel,reset?'':previous,t('cityPicker'));

  if (districtSelect) {
    const pickedCity = cities.find(city => city.target === citySelect.value) || active;
    districtSelect.replaceChildren();
    const readyDistricts = pickedCity?.regions || [];
    districtSelect.append(
      new Option(t('allDistrictsOpt').replace('{count}', String(readyDistricts.length || 1)), pickedCity.target),
    );
    for (const reg of readyDistricts) {
      districtSelect.append(new Option(districtLabel(reg), reg.id));
    }
    const exactDistrict = readyDistricts.find(reg => reg.id === requested);
    districtSelect.value = (!reset && exactDistrict) ? exactDistrict.id : pickedCity.target;
    if (districtSelect.selectedIndex < 0) districtSelect.selectedIndex = 0;
  }
  citySelectionInitialized=true;
}

function landmarkDistance(lm, position) {
  const rad=Math.PI/180;
  const a=(lm.lat-position.lat)*rad,b=(lm.lon-position.lon)*rad;
  const h=Math.sin(a/2)**2+Math.cos(position.lat*rad)*Math.cos(lm.lat*rad)*Math.sin(b/2)**2;
  return 12742000*Math.asin(Math.sqrt(Math.min(1,Math.max(0,h))));
}

// Airport views are independent of the landmark ledger and never force high LOD.
const airfieldsIn = region => (region?.subRegions || (region ? [region] : [])).filter(r => r.airfieldViewId);
let selectedAirfield = null;
function closeAirfieldSummary() {
  selectedAirfield = null;
  document.getElementById('airfield-summary')?.remove();
}

function renderAirfieldSummary() {
  const graph = selectedAirfield?.graph;
  const container = document.querySelector('.landmark-recommendations');
  if (!container || !graph?.runways?.length) return;
  const zh = currentLang === 'zh';
  const card = document.createElement('div');
  card.id = 'airfield-summary';
  card.className = 'telemetry-pill';
  card.style.cssText = 'position:absolute;inset-inline-end:0;inset-block-end:calc(100% + .35rem);max-inline-size:min(46rem,100%);flex-wrap:nowrap;gap:.4rem;font-family:inherit';
  const summary = document.createElement('span');
  summary.setAttribute('role', 'status');
  summary.style.cssText = 'display:flex;flex:1 1 auto;flex-wrap:wrap;gap:.25rem .8rem';
  const append = (text, tag='span') => {
    const node = document.createElement(tag);
    node.textContent = text;
    summary.append(node);
  };
  for (const {ref, lengthM, widthM} of graph.runways) {
    append(`${ref}   ${lengthM} × ${widthM} m`, 'strong');
  }
  for (const item of graph.future || []) {
    const works = item.status === 'under-construction';
    const taxiway = /taxiway|滑行道/i.test(item.ref || item.name || '');
    const label = zh ? item.name || (taxiway ? '滑行道' : '跑道')
      : item.nameEn || (taxiway ? 'Taxiway' : item.name?.includes('第三跑道') ? 'Third runway' : 'Runway');
    const status = works ? (zh ? '施工中' : 'under construction')
      : (item.status === 'planned' ? (zh ? '规划中' : 'planned') : item.status);
    append(`${label}${item.lengthM ? ' ' + item.lengthM + ' m' : ''} · ${status}`);
  }
  append(zh ? '仅供模拟，不能用于导航' : 'Simulation only · Not for navigation');
  const dismiss = document.createElement('button');
  dismiss.className = 'hud-btn';
  dismiss.type = 'button';
  dismiss.textContent = '×';
  dismiss.setAttribute('aria-label', zh ? '关闭跑道信息' : 'Close runway details');
  dismiss.addEventListener('click', closeAirfieldSummary);
  card.append(summary, dismiss);
  document.getElementById(card.id)?.remove();
  container.prepend(card);
}

function openAirfield(airport) {
  closeAirfieldSummary();
  activeDemo?.flyToLandmark(airport.airfieldViewId, airport.id);
  const request = selectedAirfield = {};
  airport.loadAirfieldNetwork().then(graph => {
    if (selectedAirfield !== request) return;
    request.graph = graph;
    renderAirfieldSummary();
  }).catch(err => console.warn('Runway details unavailable', err));
}

function renderLandmarkChipsAndGallery(region, force = false) {
  const bar=document.getElementById('landmark-bar');
  if (!bar || !region) return;
  const list=region.landmarks || [];
  const sort=document.getElementById('landmark-sort')?.value||'nearest';
  const position={lon:lastTelemetry?.focusLon??lastTelemetry?.lon??region.manifest?.origin?.lon??0,
                  lat:lastTelemetry?.focusLat??lastTelemetry?.lat??region.manifest?.origin?.lat??0};
  const recommended=list.filter(lm=>Number.isFinite(lm.lon)&&Number.isFinite(lm.lat)).map(lm=>({lm,distance:landmarkDistance(lm,position)}));
  recommended.sort((a,b)=>sort==='height'?(b.lm.heightM||0)-(a.lm.heightM||0)||a.distance-b.distance:
    sort==='name'?(currentLang==='zh'?a.lm.name:a.lm.nameEn||a.lm.name).localeCompare(currentLang==='zh'?b.lm.name:b.lm.nameEn||b.lm.name,currentLang):a.distance-b.distance);
  const visible=recommended.slice(0,24);
  const distanceLabel=meters=>meters<1000?`${Math.round(meters/10)*10} m`:`${(meters/1000).toFixed(1)} km`;
  const airports = airfieldsIn(region);
  const signature=airports.map(a=>a.id).join('|')+';'+visible.map(({lm,distance})=>`${lm.regionId}/${lm.id}:${sort==='height'?lm.heightM:distanceLabel(distance)}`).join('|');
  if (!force && signature===recommendationSignature) return;
  recommendationSignature=signature;
  // Don't reorder a control while someone is pointing at it or navigating it with the keyboard.
  if (!force && (bar.matches(':hover')||bar.contains(document.activeElement))) {recommendationSignature='';return;}
  bar.replaceChildren();
  for (const airport of airports) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'landmark-chip';
    button.dataset.airfield = airport.airfieldViewId;
    const labels = { 'xiaoshan-airfield': ['萧山', 'Xiaoshan'], 'hongqiao-airfield': ['虹桥', 'Hongqiao'] };
    const label = labels[airport.airfieldViewId];
    button.textContent = currentLang === 'zh' ? (label?.[0] || '机场') + '跑道全景' : (label?.[1] || 'Airport') + ' runways';
    button.addEventListener('click', () => {
      openAirfield(airport);
      // The refreshed nearest list must be available after the camera arrives.
      if (document.activeElement === button) document.getElementById('landmark-sort')?.focus({ preventScroll: true });
    });
    bar.append(button);
  }
  if (!visible.length && !airports.length) {bar.textContent=t('landmarkNone');return;}
  for (const {lm,distance} of visible) {
    const button=document.createElement('button');button.className='landmark-chip';button.type='button';
    const name=document.createElement('span');name.textContent=currentLang==='zh'?lm.name:lm.nameEn||lm.name;
    const detail=document.createElement('span');detail.className='chip-h';detail.textContent=sort==='height'?`${lm.heightM??0} m`:distanceLabel(distance);
    button.append(name,detail);button.addEventListener('click',async()=>{
      if(!activeDemo)return;
      closeAirfieldSummary();
      if(activeRegion.beginStreaming && activeRegion.lod!=='high') {
        activeDemo.flyToLandmark(lm.id,lm.regionId);
        activeDemo.setLod('high').catch(err=>console.warn('Unable to load landmark detail:',err));
        return;
      }
      if(activeRegion.lod!=='high') await activeDemo.setLod('high');
      activeDemo.flyToLandmark(lm.id,lm.regionId);
    });bar.append(button);
  }
  attachHorizontalFadeFallback(bar);
}

function renderMaterialsSwatchGrid(matCatalog) {
  const host = document.getElementById('materials-swatch-grid');
  if (!host || !matCatalog?.materials?.length) return;
  host.replaceChildren();

  // Showcase 12 diverse PBR material sets directly from /materials/<id>/albedo.png
  const featuredIds = [
    'mat_glass_curtain_sky',
    'mat_glass_curtain_gold',
    'mat_glass_curtain_charcoal',
    'mat_facade_office_stone',
    'mat_facade_residential_balcony',
    'mat_facade_residential_modern',
    'mat_facade_brick_academic',
    'mat_facade_industrial_metal',
    'mat_facade_jiangnan_whitewall',
    'mat_facade_retail_podium',
    'mat_shell_ptfe_perforated',
    'mat_roof_clay_tile_jiangnan',
  ];
  const items = featuredIds
    .map((id) => matCatalog.materials.find((m) => m.id === id))
    .filter(Boolean);

  for (const m of items) {
    const card = document.createElement('article');
    card.className = 'card swatch-card';

    const img = document.createElement('img');
    img.src = `./${m.files.albedo}`;
    img.alt = currentLang === 'zh' ? m.name : m.nameEn || m.name;
    img.loading = 'lazy';
    img.width = 256;
    img.height = 160;

    const h3 = document.createElement('h3');
    h3.textContent = currentLang === 'zh' ? m.name : m.nameEn || m.name;

    const meta = document.createElement('div');
    meta.className = 'meta-row';
    const hasEmissive = Boolean(m.files.emissive);
    const chLabel = hasEmissive ? 'Albedo·Normal·ORM·Emissive' : 'Albedo·Normal·ORM';
    meta.innerHTML = `<code>${m.id}</code><span>${m.uvScaleMeters[0]}m×${m.uvScaleMeters[1]}m · ${chLabel}</span>`;

    card.append(img, h3, meta);
    host.append(card);
  }
}

const CITY_PREVIEWS = {
  hangzhou: 'hangzhou-city.webp',
  'hong-kong': 'hong-kong-city.webp',
  shenzhen: 'shenzhen-city.webp',
  guangzhou: 'guangzhou-city.webp',
  suzhou: 'suzhou-city.webp',
  xian: 'xian-city.webp',
  macau: 'macau-city.webp',
  zhuhai: 'zhuhai-city.webp',
  chongqing: 'chongqing-city.webp',
  shanghai: 'shanghai-city.webp',
  'san-francisco': 'san-francisco-city.webp',
  sydney: 'sydney-city.webp',
};
const FEATURED_LANDMARKS = [
  {city:'hangzhou',id:'hangzhou-gate',zh:'杭州之门',en:'Hangzhou Gate',image:'hangzhou-gate.webp'},
  {city:'hong-kong',id:'bank-of-china-tower',zh:'香港中银大厦',en:'Bank of China Tower',image:'hong-kong-boc.webp'},
  {city:'shenzhen',id:'ping-an-finance-centre',zh:'深圳平安金融中心',en:'Ping An Finance Centre',image:'shenzhen-pafc.webp'},
  {city:'guangzhou',id:'canton-tower',zh:'广州塔（小蛮腰）',en:'Canton Tower',image:'guangzhou-canton-tower.webp'},
  {city:'suzhou',id:'gate-of-the-orient',zh:'苏州东方之门',en:'Gate of the Orient',image:'suzhou-orient-gate.webp'},
  {city:'xian',id:'xian-bell-tower',zh:'西安钟楼',en:"Xi'an Bell Tower",image:'xian-bell-tower.webp'},
  {city:'macau',id:'grand-lisboa',zh:'澳门新葡京酒店',en:'Grand Lisboa Macau',image:'macau-grand-lisboa.webp'},
  {city:'zhuhai',id:'zhuhai-opera-house-shells',zh:'珠海大剧院（日月贝）',en:'Zhuhai Opera House',image:'zhuhai-opera-shells.webp'},
  {city:'chongqing',id:'raffles-city',zh:'重庆来福士',en:'Raffles City Chongqing',image:'chongqing-raffles.webp'},
  {city:'shanghai',id:'shanghai-tower',zh:'上海中心大厦',en:'Shanghai Tower',image:'shanghai-tower.webp'},
  {city:'san-francisco',id:'golden-gate-bridge',zh:'金门大桥',en:'Golden Gate Bridge',image:'san-francisco-bridge.webp'},
  {city:'sydney',id:'sydney-opera-house',zh:'悉尼歌剧院',en:'Sydney Opera House',image:'sydney-opera.webp'},
];
function previewImage(file,alt) {
  if(!file)return document.createDocumentFragment();
  const img=document.createElement('img');img.src=`./assets/media/cities/${file}`;img.alt=alt;img.loading='lazy';img.decoding='async';
  img.addEventListener('error',()=>img.remove(),{once:true});return img;
}
function renderRegionCatalogCards(catalog) {
  const host=document.getElementById('region-catalog-grid');
  if (!host || !catalog) return;
  const cities=buildCityCatalog(catalog,LEGACY_METROS);
  const ready=cities.filter(city=>city.ready);
  const sort=document.getElementById('city-sort')?.value||'priority';
  const landmarks=city=>city.metro?.stats?.landmarksCount??city.regions.reduce((n,r)=>n+(r.stats?.landmarksCount||0),0);
  const verified=city=>city.regions.reduce((n,r)=>n+(r.stats?.recentPhotoVerifiedLandmarksCount||0),0);
  if(sort==='name')ready.sort((a,b)=>cityLabel(a).localeCompare(cityLabel(b),currentLang));
  if(sort==='landmarks')ready.sort((a,b)=>verified(b)-verified(a)||a.priority-b.priority);
  host.replaceChildren();
  for(const city of ready){
    const card=document.createElement('article');card.className='portal-city-card';
    const imageLink=document.createElement('a');imageLink.className='portal-city-image';imageLink.href=cityViewerUrl(city,currentLang);imageLink.setAttribute('aria-label',cityLabel(city));
    const placeholder=document.createElement('span');placeholder.className='city-image-name';placeholder.textContent=cityLabel(city);imageLink.append(placeholder);
    if(CITY_PREVIEWS[city.slug])imageLink.append(previewImage(CITY_PREVIEWS[city.slug],cityLabel(city)));
    const top=document.createElement('div');top.className='portal-card-head';const h=document.createElement('h3');h.textContent=cityLabel(city);
    const visit=document.createElement('a');visit.href=imageLink.href;visit.textContent=t('cityVisit');top.append(h,visit);
    const meta=document.createElement('div');meta.className='portal-card-meta';const live=document.createElement('span');live.className='portal-card-status';const dot=document.createElement('span');dot.className='pulse-dot';dot.setAttribute('aria-hidden','true');live.append(dot,t('cityReady'));
    const country=document.createElement('span');country.textContent=geographicName(city.country);
    const contributor=document.createElement('a');contributor.href=`https://github.com/${city.repo||'TheWorldTheDream/TheWorldTheDream.github.io'}/graphs/contributors`;contributor.target='_blank';contributor.rel='noopener';contributor.textContent=t('cityContributors');
    meta.append(live,country);
    if(city.regions.some(region=>region.stats?.recentPhotoVerifiedLandmarksCount!==undefined)) {
      const quality=document.createElement('span');
      quality.textContent=currentLang==='zh'?`近照核验 ${verified(city)} / 登记 ${landmarks(city)}`:`Recent photo audit ${verified(city)} / ${landmarks(city)} registered`;
      meta.append(quality);
    }
    const cityAudit=activeContributorLedger?.cityCompletionAudits?.find(entry=>entry.cityId===city.id);
    const handles=[...new Set((cityAudit?.contributors||[]).map(entry=>entry.contributor).filter(name=>/^@[A-Za-z0-9-]+$/.test(name)))];
    for(const handle of handles){const author=document.createElement('a');author.href=`https://github.com/${handle.slice(1)}`;author.target='_blank';author.rel='noopener';author.textContent=handle;meta.append(author);}
    meta.append(contributor);card.append(imageLink,top,meta);host.append(card);
  }
  const bountyHost=document.getElementById('city-bounty-list');const bountyPanel=document.getElementById('city-bounties');
  if(bountyHost&&bountyPanel){
    bountyHost.replaceChildren();const unclaimed=cities.filter(city=>!city.ready);bountyPanel.hidden=!unclaimed.length;
    for(const city of unclaimed){
      const card=document.createElement('div');card.className='bounty-city';const name=document.createElement('strong');name.textContent=cityLabel(city);
      const locationLabel=document.createElement('small');locationLabel.textContent=geographicName(city.country);
      const prompt=document.createElement('code');prompt.hidden=true;prompt.id=`claim-${city.slug}`;prompt.textContent=`Read AGENTS.md and .agent/skills/create-region-block/SKILL.md. Claim and build ${city.id} (${city.nameZh} / ${city.nameEn}), collect open architecture references, compile a continuous 3D city, refine documented tall buildings and landmarks, and pass npm run validate.`;
      const button=document.createElement('button');button.type='button';button.setAttribute('command','--copy');button.setAttribute('commandfor',prompt.id);button.textContent=t('cityClaim');
      const wrap=document.createElement('span');wrap.className='copy';const tip=document.createElement('span');tip.className='tip';tip.setAttribute('role','status');wrap.append(button,tip);card.append(name,locationLabel,prompt,wrap);bountyHost.append(card);
    }
  }
  const gallery=document.getElementById('landmarks-gallery');if(!gallery)return;gallery.replaceChildren();
  for(const item of FEATURED_LANDMARKS){const city=cities.find(c=>c.ready&&c.slug===item.city);if(!city)continue;
    const link=document.createElement('a');link.className='portal-landmark';link.href=cityViewerUrl(city,currentLang,{landmark:item.id});
    const image=document.createElement('span');image.className='landmark-image';image.append(previewImage(item.image,currentLang==='zh'?item.zh:item.en));
    const body=document.createElement('span');body.className='portal-landmark-body';const text=document.createElement('span');const title=document.createElement('strong');title.textContent=currentLang==='zh'?item.zh:item.en;const place=document.createElement('small');place.textContent=cityLabel(city);text.append(title,place);const arrow=document.createElement('span');arrow.textContent='↗';body.append(text,arrow);link.append(image,body);gallery.append(link);
  }
}

function renderTelemetryHud(tm) {
  lastTelemetry = tm;
  if (activeRegion) renderLandmarkChipsAndGallery(activeRegion);
  const el = document.getElementById('telemetry-pill');
  if (!el) return;
  const speedPart =
    tm.mode === 'map' ? '' : `<span>${t('teleSpeed')} <strong>${tm.speedKmh} km/h</strong></span>`;
  const gpuTag = tm.backend ? `<span><strong>${tm.backend}</strong>${tm.fxMode === 'ultra' ? '·GTAO·BLOOM' : ''}</span>` : '';
  el.innerHTML =
    gpuTag +
    `<span>LOD <strong>${tm.lod.toUpperCase()}</strong></span>` +
    (tm.pendingLod ? `<span>${currentLang === 'zh' ? '加载' : 'Loading'} ${tm.pendingLod.toUpperCase()}</span>` : '') +
    `<span><strong>${tm.fps}</strong> ${t('teleFps')}</span>` +
    `<span>${t('teleTris')} <strong>${(tm.triangles / 1000).toFixed(1)}k</strong></span>` +
    `<span>${t('teleDraws')} <strong>${tm.drawCalls}</strong></span>` +
    `<span>${t('teleAlt')} <strong>${tm.altM}m</strong></span>` +
    speedPart +
    `<span>${tm.lon.toFixed(4)}°E, ${tm.lat.toFixed(4)}°N</span>`;
}

export async function initWorldExperience(options = {}) {
  initColorSchemeToggle();
  initLangToggle();
  initResponsiveNavbar();
  initToolbarRovingFallback();
  initTabs();
  initCopyButtons();

  const viewport = document.getElementById('world-viewport');
  const loaderEl = document.getElementById('stage-loader');
  const loaderText = document.getElementById('loader-text');
  const loaderBar = document.getElementById('loader-bar-fill');
  const autoTourBtn = document.getElementById('btn-autotour');

  const params = new URLSearchParams(location.search);
  let initialRegion = params.get('region') || options.defaultRegion || HANGZHOU_METRO;
  const initialLod = ['low', 'mid', 'high'].includes(params.get('lod')) ? params.get('lod') : 'high';
  const rawMode = params.get('mode') === 'rafting' ? 'cruise' : params.get('mode');
  const initialMode = ['map', 'walk', 'cruise', 'drone', 'drive'].includes(rawMode)
    ? rawMode
    : 'map';
  const initialTheme = ['day', 'dusk', 'night'].includes(params.get('theme')) ? params.get('theme') : 'dusk';
  const initialLightMode = ['asian_games', 'daily', 'golden_gala', 'cyber_pulse'].includes(params.get('light'))
    ? params.get('light')
    : 'asian_games';
  const initialFx = params.get('fx') === 'fast' ? 'fast' : 'ultra';
  let pendingLandmarkId = params.get('landmark') || '';
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && selectedAirfield) closeAirfieldSummary();
  });

  const fullscreenBtn = document.getElementById('btn-fullscreen');
  if (fullscreenBtn && viewport) {
    const stageShell = viewport.closest('.stage-shell') || viewport;
    const canFs = Boolean(
      document.fullscreenEnabled ||
        document.webkitFullscreenEnabled ||
        stageShell.requestFullscreen ||
        stageShell.webkitRequestFullscreen,
    );
    if (!canFs) {
      fullscreenBtn.setAttribute('aria-disabled', 'true');
    }
    const syncFullscreenPressed = () => {
      const isFs = Boolean(document.fullscreenElement || document.webkitFullscreenElement);
      fullscreenBtn.setAttribute('aria-pressed', String(isFs));
    };
    document.addEventListener('fullscreenchange', syncFullscreenPressed);
    document.addEventListener('webkitfullscreenchange', syncFullscreenPressed);
    fullscreenBtn.addEventListener('click', async () => {
      if (fullscreenBtn.getAttribute('aria-disabled') === 'true') return;
      try {
        const fsEl = document.fullscreenElement || document.webkitFullscreenElement;
        if (fsEl) {
          if (document.exitFullscreen) await document.exitFullscreen();
          else if (document.webkitExitFullscreen) document.webkitExitFullscreen();
        } else if (stageShell.requestFullscreen) {
          await stageShell.requestFullscreen();
        } else if (stageShell.webkitRequestFullscreen) {
          stageShell.webkitRequestFullscreen();
        }
      } catch {}
    });
  }

  await Promise.all([
    fetch('./catalog.json?v=13', { cache: 'no-cache' })
      .then((r) => (r?.ok ? r.json() : null))
      .then((d) => {
        if (d) {
          activeCatalog = d;
        }
      })
      .catch(() => {}),
    Promise.resolve(document.getElementById('materials-swatch-grid') ? fetch('./materials/catalog.json?v=5') : null)
      .then((r) => (r?.ok ? r.json() : null))
      .then((d) => {
        if (d) activeMaterialsCatalog = d;
      })
      .catch(() => {}),
    Promise.resolve(document.getElementById('region-catalog-grid') ? fetch('./COMMERCIAL_CONTRIBUTORS.json') : null)
      .then(response=>response?.ok?response.json():null)
      .then(data=>{activeContributorLedger=data;})
      .catch(()=>{}),
  ]);

  if (viewport && activeCatalog) {
    const exactReadyRegion = (activeCatalog.regions || []).some(r => r.status === 'ready' && r.id === initialRegion);
    if (!exactReadyRegion) {
      const requestedCity = buildCityCatalog(activeCatalog, LEGACY_METROS).find(city => city.ready &&
        (initialRegion === city.id || initialRegion.startsWith(city.id + '/')));
      if (requestedCity && initialRegion !== requestedCity.id) {
        initialRegion = requestedCity.id;
        const url = new URL(location.href);
        url.searchParams.set('region', initialRegion);
        history.replaceState(null, '', url);
      }
    }
  }
  cityGlobe = mountCityGlobe(document.getElementById('city-globe'), activeCatalog, currentLang, LEGACY_METROS);
  applyTranslations();
  document.getElementById('city-sort')?.addEventListener('change', () => renderRegionCatalogCards(activeCatalog));
  if (!viewport) return;
  const { mountWorldDemo } = await import('./world-demo.js?v=13');
  document.getElementById('continent-select')?.addEventListener('change', () => populateRegionSelect(activeCatalog, 'continent'));
  document.getElementById('country-select')?.addEventListener('change', () => populateRegionSelect(activeCatalog, 'country'));
  document.getElementById('landmark-sort')?.addEventListener('change', () => renderLandmarkChipsAndGallery(activeRegion, true));

  const navigateToRegion = (nextRegionId) => {
    if (!nextRegionId) return;
    const url = new URL(location.href);
    url.searchParams.delete('landmark');
    url.searchParams.set('region', nextRegionId);
    url.searchParams.set('lang', currentLang);
    const fxButton = document.getElementById('btn-fx-toggle');
    if (fxButton) url.searchParams.set('fx', fxButton.getAttribute('aria-pressed') === 'true' ? 'ultra' : 'fast');
    for (const attr of ['mode', 'lod', 'theme', 'light']) {
      const selected = document.querySelector(`[data-${attr}][aria-pressed="true"]`);
      if (selected) url.searchParams.set(attr, selected.dataset[attr]);
    }
    location.assign(url);
  };

  const regionSelect = document.getElementById('region-select');
  if (regionSelect) {
    regionSelect.addEventListener('change', () => navigateToRegion(regionSelect.value));
  }
  const districtSelect = document.getElementById('district-select');
  if (districtSelect) {
    districtSelect.addEventListener('change', () => navigateToRegion(districtSelect.value));
  }

  const setPressedGroup = (attr, value) => {
    for (const btn of document.querySelectorAll(`[data-${attr}]`)) {
      btn.setAttribute('aria-pressed', String(btn.dataset[attr] === value));
    }
  };
  setPressedGroup('mode', initialMode);
  setPressedGroup('lod', initialLod);
  setPressedGroup('theme', initialTheme);
  setPressedGroup('light', initialLightMode);

  try {
    activeDemo = await mountWorldDemo(viewport, {
      baseUrl: './',
      regionId: initialRegion,
      lod: initialLod,
      mode: initialMode,
      theme: initialTheme,
      lightMode: initialLightMode,
      fx: initialFx,
      hooks: {
        onProgress(p) {
          if (loaderText) loaderText.textContent = `${t('loadingStage')} (${p.percent}%)`;
          if (loaderBar) loaderBar.style.inlineSize = `${p.percent}%`;
          if (p.percent >= 100 && loaderEl) loaderEl.hidden = true;
        },
        onRegionReady(region, gpuInfo) {
          activeRegion = region;
          const spawns = region.manifest?.spawnPoints || {};
          const canCruise = !!(spawns.cruise || spawns.rafting || region.isMetroCluster);
          for (const button of document.querySelectorAll('button[data-mode="cruise"], button[data-scenario-demo="cruise"], button[data-scenario-jump="cruise"]')) {
            button.disabled = !canCruise;
          }
          renderLandmarkChipsAndGallery(region);
          const badge = document.getElementById('gpu-pipeline-badge');
          if (badge && gpuInfo?.backend) {
            badge.textContent = `${gpuInfo.backend} BUNDLE + INSTANCING · 3/4 GOLDEN SKY · GTAO · HDR BLOOM · PLANAR REFLECTION`;
          }
          if (pendingLandmarkId) {
            const targetId = pendingLandmarkId;
            pendingLandmarkId = '';
            setTimeout(() => {
              const airport = airfieldsIn(region).find(r => r.airfieldViewId === targetId);
              if (airport) openAirfield(airport);
              else activeDemo?.flyToLandmark(targetId, initialRegion);
            }, 120);
          }
        },
        onLodChange(lod) {
          setPressedGroup('lod', lod);
          // The SDK lazily loads the registry on the first transition to High.
          if (lod === 'high') renderLandmarkChipsAndGallery(activeRegion);
        },
        onModeChange(mode) {
          if (mode !== 'map') closeAirfieldSummary();
          setPressedGroup('mode', mode);
          setPressedGroup('scenario-demo', mode);
          if (autoTourBtn) autoTourBtn.hidden = mode === 'map';
        },
        onAutoTourChange(auto) {
          if (autoTourBtn) {
            autoTourBtn.setAttribute('aria-pressed', String(auto));
          }
        },
        onThemeAutoSwitch(nextTheme) {
          setPressedGroup('theme', nextTheme);
        },
        onTelemetry: renderTelemetryHud,
      },
    });

    for (const btn of document.querySelectorAll('[data-mode]')) {
      btn.addEventListener('click', () => activeDemo.setMode(btn.dataset.mode));
    }
    const activateScenarioPreset = (mode, targetTheme, targetLight) => {
      if (targetTheme) {
        setPressedGroup('theme', targetTheme);
        activeDemo.setTheme(targetTheme);
      }
      if (targetLight) {
        setPressedGroup('light', targetLight);
        activeDemo.setLightMode(targetLight);
      }
      activeDemo.setMode(mode);
      viewport.scrollIntoView({ behavior: 'smooth', block: 'center' });
    };
    for (const card of document.querySelectorAll('[data-scenario-demo]')) {
      card.addEventListener('click', () => {
        activateScenarioPreset(card.dataset.scenarioDemo, card.dataset.demoTheme, card.dataset.demoLight);
      });
    }
    for (const btn of document.querySelectorAll('[data-scenario-jump]')) {
      btn.addEventListener('click', () => {
        const m = btn.dataset.scenarioJump;
        activateScenarioPreset(m, m === 'cruise' ? 'night' : 'dusk', m === 'cruise' ? 'asian_games' : undefined);
      });
    }
    for (const btn of document.querySelectorAll('[data-lod]')) {
      btn.addEventListener('click', async () => {
        setPressedGroup('lod', btn.dataset.lod);
        await activeDemo.setLod(btn.dataset.lod);
      });
    }
    for (const btn of document.querySelectorAll('[data-lod-jump]')) {
      btn.addEventListener('click', async () => {
        const targetLod = btn.dataset.lodJump;
        setPressedGroup('lod', targetLod);
        await activeDemo.setLod(targetLod);
        viewport.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    }
    for (const btn of document.querySelectorAll('[data-theme]')) {
      btn.addEventListener('click', () => {
        setPressedGroup('theme', btn.dataset.theme);
        activeDemo.setTheme(btn.dataset.theme);
      });
    }
    for (const btn of document.querySelectorAll('[data-light]')) {
      btn.addEventListener('click', () => {
        setPressedGroup('light', btn.dataset.light);
        activeDemo.setLightMode(btn.dataset.light);
      });
    }
    if (autoTourBtn) {
      autoTourBtn.hidden = initialMode === 'map';
      autoTourBtn.addEventListener('click', () => {
        activeDemo.setAutoTour(autoTourBtn.getAttribute('aria-pressed') !== 'true');
      });
    }
    const fxBtn = document.getElementById('btn-fx-toggle');
    if (fxBtn) {
      fxBtn.setAttribute('aria-pressed', String(initialFx === 'ultra'));
      fxBtn.addEventListener('click', () => {
        const nextUltra = fxBtn.getAttribute('aria-pressed') !== 'true';
        fxBtn.setAttribute('aria-pressed', String(nextUltra));
        activeDemo.setFxMode(nextUltra ? 'ultra' : 'fast');
      });
    }
    document.getElementById('btn-reset-view')?.addEventListener('click', () => {
      closeAirfieldSummary();
      activeDemo.resetView();
    });
  } catch (err) {
    if (loaderText) loaderText.textContent = `3D Load Error: ${err.message}`;
  }
}

initWorldExperience();
