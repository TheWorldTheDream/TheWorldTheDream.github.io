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

import { DICT, detectInitialLang, saveLang } from './i18n.js';
import { mountWorldDemo, HANGZHOU_METRO, SHANGHAI_METRO, CHONGQING_METRO } from './world-demo.js';

if (!Object.hasOwn(HTMLElement.prototype, 'popover')) {
  import('https://unpkg.com/@oddbird/popover-polyfill@latest/dist/popover.min.js').catch(() => {});
}

let currentLang = detectInitialLang();
let activeCatalog = null;
let activeMaterialsCatalog = null;
let activeBuildingIndex = null;
let activeRegion = null;
let activeDemo = null;
let lastTelemetry = null;
let representativeCityLandmarks = null;

const CITY_REPRESENTATIVE_TARGETS = {
  hangzhou: {
    cityName: '杭州市',
    cityNameEn: 'Hangzhou',
    picks: [
      { regionId: 'asia/china/zhejiang/hangzhou/xiaoshan', landmarkId: 'hangzhou-gate' },
      { regionId: 'asia/china/zhejiang/hangzhou/xihu', landmarkId: 'leifeng-pagoda' },
    ],
  },
  shanghai: {
    cityName: '上海市',
    cityNameEn: 'Shanghai',
    picks: [
      { regionId: 'asia/china/shanghai/shanghai/pudong', landmarkId: 'shanghai-tower' },
      { regionId: 'asia/china/shanghai/shanghai/huangpu', landmarkId: 'customs-house' },
    ],
  },
  chongqing: {
    cityName: '重庆市',
    cityNameEn: 'Chongqing',
    picks: [
      { regionId: 'asia/china/chongqing/chongqing/yuzhong', landmarkId: 'raffles-city' },
      { regionId: 'asia/china/chongqing/chongqing/yuzhong', landmarkId: 'hongyadong' },
    ],
  },
  'san-francisco': {
    cityName: '旧金山市',
    cityNameEn: 'San Francisco',
    picks: [
      { regionId: 'north-america/united-states/california/san-francisco/golden-gate-south', landmarkId: 'golden-gate-bridge' },
      { regionId: 'north-america/united-states/california/san-francisco/salesforce-transbay', landmarkId: 'salesforce-tower' },
    ],
  },
  sydney: {
    cityName: '悉尼',
    cityNameEn: 'Sydney',
    picks: [
      { regionId: 'oceania/australia/new-south-wales/sydney/circular-quay-east', landmarkId: 'sydney-opera-house' },
      { regionId: 'oceania/australia/new-south-wales/sydney/milsons-point', landmarkId: 'sydney-harbour-bridge' },
    ],
  },
};

function shouldUseRawSubmodules() {
  const srcParam = new URLSearchParams(location.search).get('source');
  if (srcParam === 'raw') return true;
  if (srcParam === 'local') return false;
  return !/^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname || '');
}

function regionAssetBase(region) {
  const rawOrFed = shouldUseRawSubmodules() ? region.baseUrl || region.rawBaseUrl : region.baseUrl;
  return (rawOrFed || `./${region.path || region.id}`).replace(/\/$/, '');
}

async function loadRepresentativeCityLandmarks(catalog) {
  if (!catalog?.regions?.length || !document.getElementById('landmarks-gallery')) return [];
  const readyById = new Map();
  const byCity = new Map();
  for (const r of catalog.regions) {
    if (r.status !== 'ready') continue;
    readyById.set(r.id, r);
    const cityKey = r.city || r.province || r.id.split('/').slice(-2, -1)[0] || r.id;
    if (!byCity.has(cityKey)) byCity.set(cityKey, []);
    byCity.get(cityKey).push(r);
  }

  // Prefer featured order: hangzhou, shanghai, chongqing, then any additional ready cities
  const orderedCities = [
    ...['hangzhou', 'shanghai', 'chongqing'].filter((c) => byCity.has(c)),
    ...[...byCity.keys()].filter((c) => !['hangzhou', 'shanghai', 'chongqing'].includes(c)),
  ];

  const regCache = new Map();
  const fetchRegistry = async (region) => {
    if (regCache.has(region.id)) return regCache.get(region.id);
    const p = fetch(`${regionAssetBase(region)}/landmarks/registry.json?v=5`)
      .then((res) => (res.ok ? res.json() : null))
      .catch(() => null);
    regCache.set(region.id, p);
    return p;
  };

  const curated = [];
  for (const cityKey of orderedCities) {
    const cityRegions = byCity.get(cityKey) || [];
    const preset = CITY_REPRESENTATIVE_TARGETS[cityKey];
    const cityZh =
      preset?.cityName ||
      (cityRegions[0]?.name?.match(/^.+?市/)?.[0] ?? cityRegions[0]?.name?.split('（')[0] ?? cityKey);
    const cityEn =
      preset?.cityNameEn ||
      cityKey.charAt(0).toUpperCase() + cityKey.slice(1);
    const cityItems = [];

    if (preset?.picks?.length) {
      for (const pick of preset.picks) {
        const regMeta = readyById.get(pick.regionId);
        if (!regMeta) continue;
        const regData = await fetchRegistry(regMeta);
        const hit = regData?.landmarks?.find((lm) => lm.id === pick.landmarkId);
        if (hit) {
          cityItems.push({
            ...hit,
            regionId: regMeta.id,
            cityName: cityZh,
            cityNameEn: cityEn,
            districtName: regMeta.name.split('（')[0],
            districtNameEn: (regMeta.nameEn || regMeta.name).split(' (')[0],
          });
        }
      }
    }

    if (cityItems.length < 2) {
      const sortedRegs = [...cityRegions].sort(
        (a, b) => (b.stats?.maxBuildingHeightM || 0) - (a.stats?.maxBuildingHeightM || 0),
      );
      for (const regMeta of sortedRegs.slice(0, 2)) {
        if (cityItems.length >= 2) break;
        const regData = await fetchRegistry(regMeta);
        for (const lm of regData?.landmarks || []) {
          if (cityItems.length >= 2) break;
          if (cityItems.some((x) => x.id === lm.id)) continue;
          cityItems.push({
            ...lm,
            regionId: regMeta.id,
            cityName: cityZh,
            cityNameEn: cityEn,
            districtName: regMeta.name.split('（')[0],
            districtNameEn: (regMeta.nameEn || regMeta.name).split(' (')[0],
          });
        }
      }
    }
    curated.push(...cityItems.slice(0, 2));
  }
  return curated;
}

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
  renderRegionCatalogCards(activeCatalog);
  renderMaterialsSwatchGrid(activeMaterialsCatalog);
  renderLandmarkChipsAndGallery(activeRegion);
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
function attachHorizontalFadeFallback(scroller) {
  if (!scroller || CSS.supports('animation-timeline', 'scroll()')) return;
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
}

function populateRegionSelect(catalog) {
  const regionSelect = document.getElementById('region-select');
  if (!catalog || !regionSelect) return;
  const prev = regionSelect.value;
  regionSelect.replaceChildren();

  const hzReady = (catalog.regions || []).filter((r) => r.city === 'hangzhou' && r.status === 'ready');
  if (hzReady.length >= 2) {
    const metroOpt = document.createElement('option');
    metroOpt.value = HANGZHOU_METRO;
    const totalBlds = hzReady.reduce((s, r) => s + (r.stats?.buildingsCount || 0), 0);
    const totalLms = hzReady.reduce((s, r) => s + (r.stats?.landmarksCount || 0), 0);
    metroOpt.textContent =
      currentLang === 'zh'
        ? `★ 杭州市四区全域联载 (${totalLms} 地标 / ${totalBlds.toLocaleString()} 建筑)`
        : `★ Hangzhou 4-District Metro (${totalLms} Landmarks / ${totalBlds.toLocaleString()} Blds)`;
    if (prev === HANGZHOU_METRO) metroOpt.selected = true;
    regionSelect.append(metroOpt);
  }
  for (const [id, label] of [[SHANGHAI_METRO, 'shanghaiMetro'], [CHONGQING_METRO, 'chongqingMetro']]) {
    const ready = (catalog.regions || []).filter((r) => r.id.startsWith(id + '/') && r.status === 'ready');
    if (ready.length < 2) continue;
    const metroOpt = document.createElement('option');
    metroOpt.value = id;
    const totalLms = ready.reduce((sum, r) => sum + (r.stats?.landmarksCount || 0), 0);
    metroOpt.textContent = t(label)
      .replace('{districts}', String(ready.length))
      .replace('{landmarks}', String(totalLms));
    metroOpt.selected = prev === id;
    regionSelect.append(metroOpt);
  }
  for (const metro of catalog.metros || []) {
    if ([HANGZHOU_METRO, SHANGHAI_METRO, CHONGQING_METRO].includes(metro.id)) continue;
    const ready = catalog.regions.filter(r => r.status === 'ready' && r.id.startsWith(metro.id + '/'));
    if (ready.length < 2) continue;
    const option = document.createElement('option');
    option.value = metro.id;
    const title = currentLang === 'zh' ? metro.name : metro.nameEn;
    const totalLms = metro.stats?.landmarksCount ?? ready.reduce((n, r) => n + (r.stats?.landmarksCount || 0), 0);
    option.textContent = currentLang === 'zh' ? `★ ${title} · ${ready.length} 区连片 · ${totalLms} 座地标`
      : `★ ${title} · ${ready.length} connected blocks · ${totalLms} landmarks`;
    option.selected = prev === metro.id;
    regionSelect.append(option);
  }

  for (const r of catalog.regions || []) {
    const opt = document.createElement('option');
    opt.value = r.id;
    const title = currentLang === 'zh' ? r.name.split('（')[0] : (r.nameEn || r.name).split(' (')[0];
    const lmSuffix = r.status === 'ready' && r.stats?.landmarksCount ? ` · ${r.stats.landmarksCount} LoD3` : '';
    opt.textContent =
      r.status === 'ready'
        ? `${title} (${r.adcode || r.district}${lmSuffix})`
        : `${title} · ${currentLang === 'zh' ? '待认领' : 'Bounty'}`;
    opt.disabled = r.status !== 'ready';
    if (r.id === prev) opt.selected = true;
    regionSelect.append(opt);
  }
}

function resolveProvenanceRecordPath(landmarkId, regionId) {
  const regPath = regionId || 'asia/china/zhejiang/hangzhou/xiaoshan';
  const regEntry = activeCatalog?.regions?.find((r) => r.id === regPath || r.path === regPath);
  const base = regEntry ? regionAssetBase(regEntry) : `./${regPath}`;
  const hit = activeBuildingIndex?.landmarks?.find((entry) => entry.slug === landmarkId);
  if (hit?.recordFile) return `${base}/${hit.recordFile}`;
  return `${base}/building/${landmarkId}.json`;
}

function renderLandmarkChipsAndGallery(region) {
  const landmarkBar = document.getElementById('landmark-bar');
  const gallery = document.getElementById('landmarks-gallery');
  const list = region?.landmarks || [];
  const focusLandmark = async (lm) => {
    const inLoadedRegion =
      activeRegion &&
      (activeRegion.landmarks || []).some(
        (item) => item.id === lm.id && (!lm.regionId || !item.regionId || item.regionId === lm.regionId),
      );
    if (activeDemo && inLoadedRegion) {
      if (activeRegion.beginStreaming && activeRegion.lod !== 'high') {
        activeDemo.flyToLandmark(lm.id, lm.regionId);
        activeDemo.setLod('high').catch(err => console.warn('Unable to load landmark detail:', err));
      } else {
        if (activeRegion.lod !== 'high') await activeDemo.setLod('high');
        activeDemo.flyToLandmark(lm.id, lm.regionId);
      }
      document.getElementById('world-viewport')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      return;
    }
    if (lm.regionId) {
      const url = new URL(location.href);
      url.searchParams.set('region', lm.regionId);
      url.searchParams.set('lod', 'high');
      url.searchParams.set('mode', 'map');
      url.searchParams.set('landmark', lm.id);
      url.searchParams.set('lang', currentLang);
      url.hash = 'world-viewport';
      location.assign(url);
    }
  };

  if (landmarkBar && region) {
    landmarkBar.replaceChildren();
    for (const lm of list) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'landmark-chip';
      const label = currentLang === 'zh' ? lm.name : lm.nameEn || lm.name;
      b.innerHTML = `<span>${label}</span><span class="chip-h">${lm.heightM ?? 30}m</span>`;
      b.addEventListener('click', () => focusLandmark(lm));
      landmarkBar.append(b);
    }
    attachHorizontalFadeFallback(landmarkBar);
  }

  if (gallery) {
    const galleryItems =
      representativeCityLandmarks?.length
        ? representativeCityLandmarks
        : list.slice(0, 2);
    if (!galleryItems.length) return;
    gallery.replaceChildren();
    document.getElementById('landmarks-more-disclosure')?.remove();

    const buildLandmarkCard = (lm) => {
      // Follows `card` guide: <article> root, stretched native <button> inside <h3> for primary card action,
      // and elevated independent native <a> in <footer> for /building provenance dossier navigation.
      const card = document.createElement('article');
      card.className = 'card';

      const top = document.createElement('header');
      top.className = 'card-top';

      const badge = document.createElement('span');
      badge.className = 'badge gold';
      const cityOrDistrict =
        currentLang === 'zh'
          ? lm.cityName || lm.districtName
          : lm.cityNameEn || lm.districtNameEn || lm.cityName || lm.districtName;
      const locPrefix = cityOrDistrict ? `${cityOrDistrict} · ` : '';
      badge.textContent = `${locPrefix}LoD3 · ${String(lm.category || 'landmark').toUpperCase()}`;

      const hTag = document.createElement('span');
      hTag.className = 'meta-row';
      const tris = lm.stats?.triangles ? `${(lm.stats.triangles / 1000).toFixed(1)}k tris` : '';
      const prims = lm.stats?.primitives ? ` · ${lm.stats.primitives} PBR mats` : '';
      hTag.textContent = `${lm.heightM ?? 0}m${tris ? ` · ${tris}` : ''}${prims}`;
      top.append(badge, hTag);

      const h3 = document.createElement('h3');
      const actionBtn = document.createElement('button');
      actionBtn.type = 'button';
      actionBtn.className = 'card-action-link';
      actionBtn.textContent = currentLang === 'zh' ? lm.name : lm.nameEn || lm.name;
      actionBtn.addEventListener('click', () => focusLandmark(lm));
      h3.append(actionBtn);

      const body = document.createElement('div');
      body.className = 'card-content-group';

      const p = document.createElement('p');
      p.textContent =
        currentLang === 'zh'
          ? lm.description || ''
          : lm.descriptionEn || lm.description || '';

      const coords = document.createElement('div');
      coords.className = 'meta-row';
      coords.textContent = `WGS84 ${Number(lm.lon).toFixed(4)}°E, ${Number(lm.lat).toFixed(4)}°N`;
      body.append(p, coords);

      const footer = document.createElement('footer');
      footer.className = 'card-footer';

      const cta = document.createElement('span');
      cta.className = 'card-cta';
      cta.textContent = t('flyHere');

      const provLink = document.createElement('a');
      provLink.className = 'prov-pill';
      const ownerRegionId = lm.regionId || region?.manifest?.id;
      provLink.href = resolveProvenanceRecordPath(lm.id, ownerRegionId);
      provLink.textContent = t('provenanceLink');

      footer.append(cta, provLink);
      card.append(top, h3, body, footer);
      return card;
    };

    for (const lm of galleryItems) {
      gallery.append(buildLandmarkCard(lm));
    }
  }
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

function renderRegionCatalogCards(catalog) {
  const host = document.getElementById('region-catalog-grid');
  if (!host || !catalog?.regions?.length) return;
  host.replaceChildren();

  for (const r of catalog.regions) {
    const card = document.createElement('article');
    card.className = 'card';

    const badge = document.createElement('span');
    badge.className = r.status === 'ready' ? 'badge ok' : 'badge bounty';
    badge.textContent =
      r.status === 'ready'
        ? `${t('statusReady')} · ${r.mount === 'submodule' ? 'Submodule' : r.mount === 'federated' ? 'Federated' : 'Inline'}`
        : t('statusBounty');

    const h3 = document.createElement('h3');
    h3.textContent = currentLang === 'zh' ? r.name : r.nameEn || r.name;

    const bCountNum = r.stats?.buildingsCount || 2096;
    const bCount = bCountNum.toLocaleString();
    const lmCount = r.stats?.landmarksCount || 7;
    const lmPct = (((r.stats?.landmarkBuildingsCount ?? lmCount) / Math.max(1, bCountNum)) * 100).toFixed(2);
    const body = document.createElement('div');
    body.className = 'card-content-group';

    const meta = document.createElement('div');
    meta.className = 'meta-row';
    meta.textContent =
      r.status === 'ready'
        ? `${r.id}${r.adcode ? ` · ${r.adcode}` : ''} · LoD3 ${lmPct}%`
        : `${r.id}${r.adcode ? ` · ${r.adcode}` : ''}`;

    const desc = document.createElement('p');
    desc.textContent =
      r.status === 'ready'
        ? t('regionReadyDesc').replace('{buildings}', bCount).replace('{landmarks}', String(lmCount))
        : t('regionBountyDesc');
    body.append(meta, desc);

    const actions = document.createElement('footer');
    actions.className = 'hero-actions card-footer';

    if (r.status === 'ready') {
      const openBtn = document.createElement('a');
      openBtn.className = 'btn btn-primary';
      openBtn.href = `./viewer.html?region=${encodeURIComponent(r.id)}&lod=high&theme=night&light=asian_games&lang=${currentLang}`;
      openBtn.textContent = t('openSandbox');

      const tilesBtn = document.createElement('a');
      tilesBtn.className = 'btn';
      tilesBtn.href = `${regionAssetBase(r)}/tileset.json`;
      tilesBtn.textContent = '3D Tiles';

      const engBtn = document.createElement('a');
      engBtn.className = 'btn';
      engBtn.href = `${regionAssetBase(r)}/engine-manifest.json`;
      engBtn.textContent = 'UE5 / Unity JSON';

      const provBtn = document.createElement('a');
      provBtn.className = 'btn';
      provBtn.href = `${regionAssetBase(r)}/building/index.json`;
      provBtn.textContent = 'building/';

      actions.append(openBtn, tilesBtn, engBtn, provBtn);
    } else {
      // 1-Click Copy Tailored AI Agent Claim Mission for this specific Open Bounty District!
      const promptId = `bounty-prompt-${r.id.replace(/[^a-z0-9]/gi, '-')}`;
      const promptCode = document.createElement('code');
      promptCode.id = promptId;
      promptCode.hidden = true;
      const rTitle = `${r.name} (${r.nameEn || r.id}${r.adcode ? `, adcode ${r.adcode}` : ''})`;
      promptCode.textContent =
        `Read AGENTS.md, .agent/skills/create-region-block/SKILL.md, and .agent/skills/scout-building-references/SKILL.md. ` +
        `Claim and build ${r.id} — ${rTitle}: scout open street/photo architectural styles, compile 3D terrain, water, roads, and 9-archetype diverse LoD2 buildings, sculpt 3 photo-verified LoD3 landmarks with night LEDs, generate ${r.id}/building/ SHA-256 provenance dossiers, export UE5/Unity manifests, and pass \`npm run validate\`.`;

      const copyWrap = document.createElement('span');
      copyWrap.className = 'copy';

      const claimBtn = document.createElement('button');
      claimBtn.type = 'button';
      claimBtn.className = 'btn btn-gold copy-button';
      claimBtn.setAttribute('command', '--copy');
      claimBtn.setAttribute('commandfor', promptId);
      claimBtn.textContent = t('copyClaimPrompt');

      const tip = document.createElement('span');
      tip.className = 'tip';
      tip.setAttribute('role', 'status');

      copyWrap.append(claimBtn, tip);
      actions.append(promptCode, copyWrap);
    }

    card.append(badge, h3, body, actions);
    host.append(card);
  }
}

function renderTelemetryHud(tm) {
  lastTelemetry = tm;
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
  const initialRegion = params.get('region') || options.defaultRegion || 'asia/china/zhejiang/hangzhou/xiaoshan';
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
    fetch('./catalog.json?v=5')
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d) {
          activeCatalog = d;
          if (document.getElementById('landmarks-gallery')) {
            const selected = d.regions?.find((r) => r.id === initialRegion && r.status === 'ready');
            Promise.all([
              loadRepresentativeCityLandmarks(d),
              selected
                ? fetch(`${regionAssetBase(selected)}/building/index.json?v=5`)
                    .then((r) => (r.ok ? r.json() : null))
                    .catch(() => null)
                : Promise.resolve(null),
            ])
              .then(([representatives, buildingIndex]) => {
                representativeCityLandmarks = representatives;
                activeBuildingIndex = buildingIndex;
                renderLandmarkChipsAndGallery(activeRegion);
              })
              .catch(() => {});
          }
        }
      })
      .catch(() => {}),
    fetch('./materials/catalog.json?v=5')
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d) activeMaterialsCatalog = d;
      })
      .catch(() => {}),
  ]);

  applyTranslations();

  if (!viewport) return;

  const regionSelect = document.getElementById('region-select');
  if (regionSelect) {
    regionSelect.value = initialRegion;
    regionSelect.addEventListener('change', () => {
      const url = new URL(location.href);
      url.searchParams.set('region', regionSelect.value);
      url.searchParams.set('lang', currentLang);
      const fxButton = document.getElementById('btn-fx-toggle');
      if (fxButton) url.searchParams.set('fx', fxButton.getAttribute('aria-pressed') === 'true' ? 'ultra' : 'fast');
      for (const attr of ['mode', 'lod', 'theme', 'light']) {
        const selected = document.querySelector(`[data-${attr}][aria-pressed="true"]`);
        if (selected) url.searchParams.set(attr, selected.dataset[attr]);
      }
      location.assign(url);
    });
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
              activeDemo?.flyToLandmark(targetId, initialRegion);
            }, 120);
          }
        },
        onLodChange(lod) {
          setPressedGroup('lod', lod);
          // The SDK lazily loads the registry on the first transition to High.
          if (lod === 'high') renderLandmarkChipsAndGallery(activeRegion);
        },
        onModeChange(mode) {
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
    document.getElementById('btn-reset-view')?.addEventListener('click', () => activeDemo.resetView());
  } catch (err) {
    if (loaderText) loaderText.textContent = `3D Load Error: ${err.message}`;
  }
}

initWorldExperience();
