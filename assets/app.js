// TheWorld homepage. The standalone Viewer boots from viewer.js.
import { DICT, detectInitialLang, saveLang } from './i18n.js?v=16';
import { mountCityGlobe, buildCityCatalog, cityViewerUrl } from './city-globe.js?v=15';

const HANGZHOU_METRO='asia/china/zhejiang/hangzhou';
const SHANGHAI_METRO='asia/china/shanghai/shanghai';
const CHONGQING_METRO='asia/china/chongqing/chongqing';
const LEGACY_METROS=[HANGZHOU_METRO,SHANGHAI_METRO,CHONGQING_METRO];

if (!Object.hasOwn(HTMLElement.prototype, 'popover')) {
  import('https://unpkg.com/@oddbird/popover-polyfill@latest/dist/popover.min.js').catch(() => {});
}

let currentLang = detectInitialLang();
let activeCatalog = null;
let activeContributorLedger = null;
let cityGlobe = null;

const t = (key) => DICT[currentLang]?.[key] ?? DICT.zh[key] ?? key;

/* ==================== 1. Bilingual i18n Engine ==================== */
function applyTranslations() {
  document.documentElement.lang = currentLang === 'zh' ? 'zh-CN' : 'en';
  document.title = t('pageTitle');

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

  const pluginLink = document.getElementById('plugin-try');
  const url = new URL(pluginLink.href);
  url.searchParams.set('lang', currentLang);
  pluginLink.href = url.href;
  cityGlobe?.setLanguage(currentLang);
  renderRegionCatalogCards(activeCatalog);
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
    updatePluginPreview(dark);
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

const geographyZh = {asia:'亚洲',europe:'欧洲',africa:'非洲','north-america':'北美洲','south-america':'南美洲',oceania:'大洋洲',antarctica:'南极洲',china:'中国','united-states':'美国',australia:'澳大利亚',japan:'日本','united-kingdom':'英国',france:'法国',germany:'德国',canada:'加拿大'};
const geographicName = slug => currentLang === 'zh' && geographyZh[slug] || slug.split('-').map(v=>v[0].toUpperCase()+v.slice(1)).join(' ');
const cityLabel = city => currentLang === 'zh' ? city.nameZh : city.nameEn;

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

// Only the selected example loads a preview. These are captures from
// the actual Viewer. External manifests never auto-run from a shared link.
const pluginExamples = {
  promptFlight: { example:'flight' }, promptWing: { example:'wingman' }, promptLibrary: { example:'hangar' },
  promptDrive: { source:'drive', preview:'drive', mode:'drive' },
  promptGame: { source:'swing', preview:'swing', mode:'swing' },
  promptWeather: { source:'weather', preview:'snow', mode:'walk', weather:'snow' },
};
let darkPreview = false;
function updatePluginPreview(dark = darkPreview) {
  darkPreview = dark;
  const target = document.getElementById('plugin-try');
  const key = document.querySelector('[data-prompt][aria-pressed=true]').dataset.prompt;
  const { source, example, preview, mode, weather } = pluginExamples[key];
  const sample = document.getElementById('plugin-sample');
  const label = (el, id) => {
    el.dataset.i18n = id;
    el.textContent = t(id);
  };
  label(document.getElementById('plugin-prompt'),key);
  label(sample,source ? 'pluginSource' : 'pluginSample');
  sample.href = source ? './plugins/builtin/' + source + '.js' : './plugins/examples/' + example + '/plugin.json';
  label(target.querySelector('.plugin-preview-caption span'), (preview || 'plugin') + 'Caption');
  label(target.querySelector('strong'), (preview || 'plugin') + 'Try');
  const src = './assets/media/' + (preview || 'flight-over') + '-hangzhou' + (dark ? '-night' : '') + '.jpg';
  const image = target.querySelector('img');
  if (image.getAttribute('src') !== src) image.src = src;
  const query = new URLSearchParams({ region:'asia/china/zhejiang/hangzhou', theme:dark ? 'night' : 'dusk', lang:currentLang });
  if (mode) {
    query.set('mode',mode);
    query.set('fx','ultra');
  } else query.set('panel','plugins');
  if (weather) query.set('weather',weather);
  target.href = './viewer.html?' + query;
}

function initPluginPrompts() {
  const buttons = document.querySelectorAll('[data-prompt]');
  for (const button of buttons) {
    button.addEventListener('click', () => {
      for (const other of buttons) other.setAttribute('aria-pressed', String(other === button));
      updatePluginPreview();
    });
  }
}

export async function initWorldExperience() {
  // Async city cards above the guide can displace the browser's first
  // fragment jump. Restore it once unless the reader has navigated away.
  const anchor = location.hash;
  const navigation = new AbortController();
  for (const event of ['wheel', 'keydown', 'pointerdown', 'touchstart']) {
    window.addEventListener(event, () => navigation.abort(), {signal:navigation.signal, passive:true});
  }
  const alignFragment = () => {
    if (navigation.signal.aborted || !anchor || location.hash !== anchor) return;
    document.getElementById(anchor.slice(1))?.scrollIntoView({behavior:'instant'});
  };
  initColorSchemeToggle();
  initLangToggle();
  initResponsiveNavbar();
  initCopyButtons();
  initPluginPrompts();
  applyTranslations();
  document.getElementById('city-sort').addEventListener('change', () => renderRegionCatalogCards(activeCatalog));
  const json = async (url) => {
    const response = await fetch(url, {cache: 'no-cache'});
    if (!response.ok) throw Error('HTTP ' + response.status + ' ' + url);
    return response.json();
  };
  // Attribution can arrive later without holding up the globe or plugin guide.
  json('./COMMERCIAL_CONTRIBUTORS.json').then(ledger => {
    activeContributorLedger = ledger;
    if (activeCatalog) {
      renderRegionCatalogCards(activeCatalog);
      alignFragment();
    }
  }).catch(error => console.warn('Contributors unavailable', error));
  try {
    activeCatalog = await json('./catalog.json?v=14');
  } catch (error) {
    console.warn('City catalog unavailable', error);
  }
  renderRegionCatalogCards(activeCatalog);
  cityGlobe = mountCityGlobe(document.getElementById('city-globe'), activeCatalog, currentLang, LEGACY_METROS);
  alignFragment();
}

// Warm the HTTP cache without executing Three.js, starting a second renderer
// or downloading a city on behalf of someone just reading the homepage.
let warming = false;
function warmViewer() {
  const network = navigator.connection;
  if (warming || document.visibilityState !== 'visible' || network?.saveData ||
      ['slow-2g','2g','3g'].includes(network?.effectiveType)) return;
  const entry = document.querySelector('script[data-viewer]')?.dataset.viewer;
  if (!entry) return;
  warming = true;
  const scripts = [entry,'./vendor/three/three.core.js','./vendor/three/three.webgpu.js','./vendor/three/three.tsl.js'];
  for (const href of scripts) {
    const hint = document.createElement('link');
    hint.rel = 'prefetch';
    hint.as = 'script';
    hint.fetchPriority = 'low';
    hint.href = href;
    document.head.append(hint);
  }
}
// A city link may be ready before the globe and gallery images finish.
function warmOnIntent(event) {
  if (event.target.closest?.('a[href*="viewer.html"]')) warmViewer();
}
for (const event of ['pointerover','focusin','pointerdown']) document.addEventListener(event,warmOnIntent);
window.addEventListener('load',()=>{
  if (window.requestIdleCallback) window.requestIdleCallback(warmViewer);
  else setTimeout(warmViewer,600);
},{once:true});

initWorldExperience();
