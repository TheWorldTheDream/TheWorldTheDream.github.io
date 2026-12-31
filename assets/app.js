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
import { mountWorldDemo } from './world-demo.js';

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
function populateRegionSelect(catalog) {
  const regionSelect = document.getElementById('region-select');
  if (!catalog || !regionSelect) return;
  const prev = regionSelect.value;
  regionSelect.replaceChildren();
  for (const r of catalog.regions || []) {
    const opt = document.createElement('option');
    opt.value = r.id;
    const title = currentLang === 'zh' ? r.name : r.nameEn || r.name;
    opt.textContent =
      r.status === 'ready'
        ? `${title} (${r.adcode || r.district})`
        : `${title} · ${currentLang === 'zh' ? '待认领' : 'Bounty'}`;
    opt.disabled = r.status !== 'ready';
    if (r.id === prev) opt.selected = true;
    regionSelect.append(opt);
  }
}

function resolveProvenanceRecordPath(landmarkId, regionId) {
  const regPath = regionId || 'asia/china/zhejiang/hangzhou/xiaoshan';
  const hit = activeBuildingIndex?.landmarks?.find((entry) => entry.slug === landmarkId);
  if (hit?.recordFile) return `./${regPath}/${hit.recordFile}`;
  return `./${regPath}/building/${landmarkId}.json`;
}

function renderLandmarkChipsAndGallery(region) {
  if (!region) return;
  const landmarkBar = document.getElementById('landmark-bar');
  const gallery = document.getElementById('landmarks-gallery');
  const list = region.landmarks || [];

  if (landmarkBar) {
    landmarkBar.replaceChildren();
    for (const lm of list) {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'landmark-chip';
      const label = currentLang === 'zh' ? lm.name : lm.nameEn || lm.name;
      b.innerHTML = `<span>${label}</span><span class="chip-h">${Math.round(lm.heightM || 30)}m</span>`;
      b.addEventListener('click', () => activeDemo?.flyToLandmark(lm.id));
      landmarkBar.append(b);
    }
  }

  if (gallery) {
    gallery.replaceChildren();
    for (const lm of list) {
      // Follows `card` guide: <article> root, stretched native <button> inside <h3> for primary card action,
      // and elevated independent native <a> in <footer> for /building provenance dossier navigation.
      const card = document.createElement('article');
      card.className = 'card';

      const top = document.createElement('header');
      top.className = 'card-top';

      const badge = document.createElement('span');
      badge.className = 'badge gold';
      badge.textContent = `LoD3 · ${String(lm.category || 'landmark').toUpperCase()}`;

      const hTag = document.createElement('span');
      hTag.className = 'meta-row';
      const tris = lm.stats?.triangles ? `${(lm.stats.triangles / 1000).toFixed(1)}k tris` : '';
      const prims = lm.stats?.primitives ? ` · ${lm.stats.primitives} PBR mats` : '';
      hTag.textContent = `${Math.round(lm.heightM || 0)}m · ${tris}${prims}`;
      top.append(badge, hTag);

      const h3 = document.createElement('h3');
      const actionBtn = document.createElement('button');
      actionBtn.type = 'button';
      actionBtn.className = 'card-action-link';
      actionBtn.textContent = currentLang === 'zh' ? lm.name : lm.nameEn || lm.name;
      actionBtn.addEventListener('click', () => {
        activeDemo?.flyToLandmark(lm.id);
        document.getElementById('world-viewport')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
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
      provLink.href = resolveProvenanceRecordPath(lm.id, region.manifest?.id);
      provLink.textContent = t('provenanceLink');

      footer.append(cta, provLink);
      card.append(top, h3, body, footer);
      gallery.append(card);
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

    const bCount = (r.stats?.buildingsCount || 2096).toLocaleString();
    const lmCount = r.stats?.landmarksCount || 7;
    const body = document.createElement('div');
    body.className = 'card-content-group';

    const meta = document.createElement('div');
    meta.className = 'meta-row';
    meta.textContent = `${r.id}${r.adcode ? ` · ${r.adcode}` : ''}`;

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
      tilesBtn.href = `./${r.path}/tileset.json`;
      tilesBtn.textContent = '3D Tiles';

      const engBtn = document.createElement('a');
      engBtn.className = 'btn';
      engBtn.href = `./${r.path}/engine-manifest.json`;
      engBtn.textContent = 'UE5 / Unity JSON';

      const provBtn = document.createElement('a');
      provBtn.className = 'btn';
      provBtn.href = `./${r.path}/building/index.json`;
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

  await Promise.all([
    fetch('./catalog.json?v=5')
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d) activeCatalog = d;
      })
      .catch(() => {}),
    fetch('./materials/catalog.json?v=5')
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d) activeMaterialsCatalog = d;
      })
      .catch(() => {}),
    fetch(`./${initialRegion}/building/index.json?v=5`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d) activeBuildingIndex = d;
      })
      .catch(() => {}),
  ]);

  applyTranslations();

  if (!viewport) return;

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
          renderLandmarkChipsAndGallery(region);
          const badge = document.getElementById('gpu-pipeline-badge');
          if (badge && gpuInfo?.backend) {
            badge.textContent = `${gpuInfo.backend} BUNDLE + INSTANCING · 3/4 GOLDEN SKY · GTAO · HDR BLOOM · PLANAR REFLECTION`;
          }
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
