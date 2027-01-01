import { DICT, detectInitialLang, saveLang } from './i18n.js?v=16';
import { buildCityCatalog } from './city-catalog.js?v=15';
import { preparePreviews } from '../sdk/theworld-view.mjs?v=15';
import { builtins, builtinId } from '../plugins/builtin/catalog.js';
import { createPluginLoads, fileSize } from './plugin-loads.js';
import { createStreetPanel } from './street-panel.js';
import { LandmarkIndex, distanceMeters, loadSpatialKernel } from '../sdk/theworld-spatial.mjs';

const $ = id => document.getElementById(id);
const all = selector => document.querySelectorAll(selector);
const params = new URLSearchParams(location.search);
const words = {
  zh: {
    sortLandmarks:'地标排序',hideLandmarks:'收起地标',showLandmarks:'展开地标',cityViews:'城市视角',
    category:'插件分类', simulation:'模拟', game:'游戏', environment:'环境', snow:'下雪', rain:'下雨',
    reelIn:'收绳',reelOut:'放绳',boost:'加速',slow:'减速',
    hold:'按住挂索', connected:'松手飞出', pause:'暂停', resume:'继续', retry:'重来', left:'向左', right:'向右',
    paused:'已暂停', finish:'挑战完成', best:'最佳', miss:'错过光环', fallen:'未能挂住', impact:'撞到建筑',
    swing:'凌空摆荡', rings:'计时穿环', turrets:'炮台布防', horde:'僵尸围城',
    challenge:'炮台布防和僵尸围城可以同时开启。选择炮台放在街道、屋顶或墙面，设定尸群数量后点击生成。',
    population:'地面对象',populationHelp:'在附近生成行人、车辆和植物，也控制城市原有的车流与树木。',people:'行人',cars:'车辆',plants:'植物',
    hintSwing:'按住空格挂索，松开飞出 · Q 起跳 · A / D 转向 · W / S 收放绳',
    hintRings:'长按挂索穿过 6 环 · W 加速 · A / D 转向 · R 重来',
    grounded:'步行 · W / S 前后 · A / D 转向 · 按住空格挂索起飞', rolling:'翻滚缓冲',
    wall:'贴墙 · WASD 移动 · 空格挂索 · Q 蹬墙跳开', jump:'起跳', kick:'蹬墙',
    stepForward:'前进',stepBack:'后退',climbUp:'上爬',climbDown:'下移',launch:'按住起飞',
    noRoof:'附近暂无合适的屋顶，请移到楼群附近再试', noHook:'附近无挂点', aboveGround:'离地',
    collision:'建筑碰撞', collisionHelp:'手动移动时避开已加载的墙面和屋顶，自动观光不受影响。', precipitation:'雨雪强度',
    plugins:'插件', pluginHub:'体验插件', controllers:'控制模式', display:'场景设置', close:'关闭',
    composition:'选择一种模式控制镜头，再按需叠加其他插件。', examples:'试用 Rust / WASM 示例',
    flight:'云端飞行', wingman:'编队伴飞', external:'添加插件清单或 WASM 地址', wasmKind:'WASM 插件类型',
    controller:'控制器', overlay:'叠加层', library:'素材库', inspect:'读取插件', trust:'仅启用可信来源的插件。插件可读取场景位置和操作按键，仅本次有效。WASM 最大 4 MiB，单个模型最大 16 MiB。',
    load_manifest:'读取插件清单', load_module:'载入插件', load_wasm:'下载 WASM', load_model:'下载模型',
    load_worker:'启动工作线程', load_compile:'编译 WASM', load_initialize:'初始化插件', load_decode:'解析模型',
    load_water:'等待水面数据', waitingResponse:'等待响应',
    fileLimit:'超过大小上限', manifestFile:'插件清单', modelFile:'模型',
    noResponse:'未收到响应', interrupted:'下载中断，已收到',
    developerLink:'插件开发规范与提示词 ↗', run:'启用', stop:'停用', remove:'移除', cancel:'取消', loading:'加载中',
    readyToRun:'已读取，请确认类型和来源后启用。', pluginError:'插件加载失败', notSupported:'当前城市没有可用路线',
    look:'画面风格', original:'原始', natural:'自然写实',
    detail:'模型精度', low:'远景', mid:'街区', high:'精模', time:'时段', day:'白天', dusk:'暮色', night:'夜晚',
    lighting:'夜间灯光', effects:'增强光影', effectsHint:'大气、接触阴影、反射和局部灯光', performance:'运行状态',
    base:'正在加载基础场景', water:'水面', interactive:'可操作', ready:'已就绪', partial:'部分资源不可用', error:'加载失败',
    buildings:'城市细节', landmarks:'地标精模', index:'正在读取地标…', complete:'当前视野已加载完毕', rendered:'基础场景已显示，可以随时移动和切换模式。',
    failed:'项资源未加载，已保留可用画面。', engine:'渲染器', accel:'空间计算', position:'经纬度', quality:'当前精度',
    hintView:'右键环视 · 滚轮变焦 · 双击复位', hintWalk:'WASD 行走 · Shift 加速 · 空格跳跃', hintDrive:'WASD 驾驶 · Q / E 变道 · 空格刹车',
    hintCruise:'WASD 操舵', hintDrone:'WASD 飞行 · Q 降低 · E 升高',
    hintPlane:'W / S 调速 · A / D 转向 · Q / E 俯仰', hintPlugin:'当前控制器', unknownLandmark:'未找到指定地标',
    nearest:'附近地标', height:'最高地标', name:'地标名称', loadingCity:'打开', cityError:'城市目录无法读取',
    exitFullscreen:'退出全屏', importHint:'已添加', speed:'速度', loadingDetail:'正在补充当前视野的细节。',
  },
  en: {
    sortLandmarks:'Sort landmarks',hideLandmarks:'Collapse landmarks',showLandmarks:'Show landmarks',cityViews:'City views',
    category:'Plugin category', simulation:'Simulation', game:'Games', environment:'Weather', snow:'Snow', rain:'Rain',
    reelIn:'Reel in',reelOut:'Let out',boost:'Boost',slow:'Slow',
    hold:'Hold to hook', connected:'Release to glide', pause:'Pause', resume:'Resume', retry:'Retry', left:'Left', right:'Right',
    paused:'Paused', finish:'Course complete', best:'Best', miss:'Missed a ring', fallen:'Lost altitude', impact:'Hit a building',
    swing:'Skyline Swing', rings:'Ring Trial', turrets:'Turrets', horde:'Zombie Horde',
    challenge:'Combine Turrets and Zombie Horde. Place towers on streets, roofs or walls, then choose a wave size and tap Spawn.',
    population:'Street life',populationHelp:'Generate people, cars and plants nearby. Also controls existing traffic and trees.',people:'People',cars:'Cars',plants:'Plants',
    hintSwing:'Hold Space to hook · Release to launch · Q jump · A / D steer · W / S reel',
    hintRings:'Hold to hook through six rings · W accelerate · A / D steer · R retry',
    grounded:'Walk with W / S · Turn with A / D · Hold Space to launch', rolling:'Landing roll',
    wall:'Wall grip · WASD move · Space hook · Q kick off', jump:'Jump', kick:'Kick off',
    stepForward:'Walk',stepBack:'Back',climbUp:'Up',climbDown:'Down',launch:'Hold to fly',
    noRoof:'No suitable roof here. Move closer to taller buildings.', noHook:'No hook in range', aboveGround:'AGL',
    collision:'Building collisions', collisionHelp:'Avoid loaded walls and roofs in manual control. Auto tours follow their route.', precipitation:'Intensity',
    plugins:'Plugins', pluginHub:'Experience plugins', controllers:'Controls', display:'Scene settings', close:'Close',
    composition:'Pick one camera controller and combine it with overlays.', examples:'Try Rust / WASM examples',
    flight:'Sky Tour', wingman:'Wingman', external:'Add a plugin manifest or WASM URL', wasmKind:'WASM plugin type',
    controller:'Controller', overlay:'Overlay', library:'Asset library', inspect:'Inspect plugin',
    trust:'Only enable trusted sources. Plugins receive scene position and movement keys for this session. Up to 4 MiB per WASM and 16 MiB per model.',
    load_manifest:'Reading manifest', load_module:'Loading plugin', load_wasm:'WASM download', load_model:'Models',
    load_worker:'Starting worker', load_compile:'Compiling WASM', load_initialize:'Starting plugin', load_decode:'Decoding models',
    load_water:'Waiting for water data', waitingResponse:'Waiting for response',
    fileLimit:'exceeds the size limit of', manifestFile:'Manifest', modelFile:'Model',
    noResponse:'No response received', interrupted:'Download interrupted after',
    developerLink:'Plugin guide & prompts ↗', run:'Enable', stop:'Disable', remove:'Remove', cancel:'Cancel', loading:'Loading',
    readyToRun:'Review the type and sources before enabling.', pluginError:'Plugin failed', notSupported:'No route in this city',
    look:'Appearance', original:'Original', natural:'Natural',
    detail:'Model detail', low:'Overview', mid:'Streets', high:'Detailed', time:'Time of day', day:'Day', dusk:'Dusk', night:'Night',
    lighting:'Night lighting', effects:'Enhanced lighting', effectsHint:'Atmosphere, contact shadows, reflections and local lights',
    performance:'Performance', base:'Loading the city', water:'Water', interactive:'Interactive', ready:'Ready', partial:'Some assets unavailable',
    error:'Load failed', buildings:'City details', landmarks:'Landmarks', index:'Finding landmarks…', complete:'Current view loaded',
    rendered:'The base scene is interactive. Move around or switch modes at any time.', failed:'assets unavailable. Keeping the current scene.',
    engine:'Renderer', accel:'Spatial queries', position:'Coordinates', quality:'Current detail',
    hintView:'Right-drag to look · Scroll to zoom · Double-click to reset', hintWalk:'WASD to walk · Shift to run · Space to jump', hintDrive:'WASD to drive · Q / E to change lanes · Space to brake',
    hintCruise:'WASD to steer', hintDrone:'WASD to fly · Q descend · E climb',
    hintPlane:'W / S speed · A / D turn · Q / E pitch', hintPlugin:'Controller', unknownLandmark:'Landmark not found',
    nearest:'Nearby', height:'Tallest', name:'By name', loadingCity:'Opening', cityError:'City catalog unavailable',
    exitFullscreen:'Exit fullscreen', importHint:'Added', speed:'Speed', loadingDetail:'Adding detail to your view.',
  },
};
const valid = (key, values, fallback) => values.includes(params.get(key)) ? params.get(key) : fallback;
// Only allow explicitly listed built-in overlays in links.
// Importing an external plugin still needs a deliberate user action.
const initialWeather = ['rain','snow'].filter(id => params.get('weather')?.split(',').includes(id));
const initialGames = ['turrets','horde'].filter(id => params.get('games')?.split(',').includes(id));
const population={enabled:true,people:true,cars:true,plants:true};
try {
  const saved=JSON.parse(localStorage.getItem('theworld.population'));
  for (const key of Object.keys(population)) if (typeof saved?.[key]==='boolean') population[key]=saved[key];
} catch {}
let collisions = true;
try { collisions = localStorage.getItem('theworld.collisions') !== '0'; } catch {}
const settings = {
  look:valid('look',['original','natural'],'original'),
  lod: valid('lod', ['low','mid','high'], 'high'), theme:valid('theme',['day','dusk','night'],'dusk'),
  light:valid('light',['asian_games','daily','golden_gala','cyber_pulse'],'asian_games'),
  fx: valid('fx',['fast','ultra'],'fast'), mode:builtinId(params.get('mode')),
};
let lang = detectInitialLang(), demo, region, cities = [], currentCity, lastTelemetry, kernel;
let plugins = builtins, activePanel, alertTimer, index, indexList, lastRecommendation, signature, loadError;
let indexReady = false, firstFrame = false, stream = {stage:'loading'}, pendingId = params.get('landmark');
let lensTimer, auto = false, tour = false, inspection, category = initialGames.length || ['swing','rings'].includes(settings.mode) ? 'game' : initialWeather.length ? 'environment' : 'simulation';
const t = key => words[lang][key] || DICT[lang][key] || key;
const nameOf = spec => spec.label ? t(spec.label) : spec.name;
const pluginLoads = createPluginLoads($('plugin-loads'),t,nameOf);
const iconPath = key => './assets/viewer-icons.svg#' + key;
function icon(key) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  const use = document.createElementNS(svg.namespaceURI,'use');
  use.setAttribute('href', iconPath(key));
  svg.append(use);
  svg.classList.add('icon');
  svg.setAttribute('aria-hidden','true');
  return svg;
}
const streetPanel=createStreetPanel(icon,enable);
function button(label, onClick, symbol) {
  const el = document.createElement('button');
  el.type = 'button';
  el.setAttribute('aria-label', label);
  el.title = label;
  if (symbol) el.append(icon(symbol));
  const span = document.createElement('span');
  span.textContent = label;
  el.append(span);
  el.addEventListener('click',onClick);
  return el;
}
function setParam(key,value) {
  const url = new URL(location.href);
  if (value) url.searchParams.set(key,value);
  else url.searchParams.delete(key);
  history.replaceState(null,'',url);
}
function closePanel(restore = false) {
  if (!activePanel) return;
  const {trigger,panel} = activePanel;
  trigger.setAttribute('aria-expanded','false');
  if (panel.id==='plugin-panel') $('plugin-dock').append($('plugin-loads'));
  panel.hidden = true;
  activePanel = null;
  if (restore) trigger.focus({preventScroll:true});
}
function openPanel(trigger) {
  if (activePanel?.trigger === trigger) return closePanel(true);
  closePanel();
  const panel = $(trigger.getAttribute('aria-controls'));
  activePanel = {panel,trigger};
  trigger.setAttribute('aria-expanded','true');
  if (panel.id==='plugin-panel') panel.querySelector('.intro').after($('plugin-loads'));
  panel.hidden = false;
  const choice = panel.querySelector('button[data-look][aria-pressed=true]:enabled');
  (choice || panel.querySelector('button:not([disabled]),select,input'))?.focus({preventScroll:true});
}
for (const trigger of all('button[aria-controls$="-panel"]')) {
  const panel = $(trigger.getAttribute('aria-controls'));
  const close = button('', () => closePanel(true), 'exit');
  close.className = 'close';
  close.dataset.label = 'close';
  panel.append(close);
  trigger.addEventListener('click', () => openPanel(trigger));
}
document.addEventListener('keydown', e => {
  if (!activePanel && e.key === 'Escape') closeAirfieldSummary();
  if (!activePanel) return;
  if (e.key === 'Escape') closePanel(true);
  if (e.key === 'Tab') {
    const items = [...activePanel.panel.querySelectorAll('button:enabled,select,input,a')].filter(el=>el.getClientRects().length);
    if (e.shiftKey && document.activeElement === items[0]) { e.preventDefault(); items.at(-1).focus(); }
    else if (!e.shiftKey && document.activeElement === items.at(-1)) { e.preventDefault(); items[0].focus(); }
  }
});
document.addEventListener('pointerdown', e => {
  if (activePanel && !activePanel.panel.contains(e.target) && !activePanel.trigger.contains(e.target)) closePanel();
});
function updateSettings() {
  $('collision-toggle').setAttribute('aria-pressed',String(collisions));
  for (const key of ['look','theme','lod','light']) {
    for (const el of all('[data-' + key + ']')) el.setAttribute('aria-pressed', String(el.dataset[key] === settings[key]));
  }
  $('time-summary').textContent = t(settings.theme);
  $('display-trigger').querySelector('use').setAttribute('href',iconPath(settings.theme));
  $('btn-fx-toggle').setAttribute('aria-pressed',String(settings.fx === 'ultra'));
  for (const control of all('#display-panel button:not(.close),#btn-reset-view,#plugin-form button,[data-example]')) {
    control.disabled = !demo;
  }
  for (const control of all('[data-population]')) {
    const key=control.dataset.population;
    control.setAttribute('aria-pressed',String(population[key]));
    if (key!=='enabled') control.disabled=!demo || !population.enabled;
  }
}
function setLod(value) {
  settings.lod = value;
  setParam('lod',value);
  updateSettings();
  demo?.setLod(value).catch(error => showMessage(error.message));
}
for (const key of ['look','theme','lod','light']) {
  for (const el of all('[data-' + key + ']')) el.addEventListener('click', () => {
    if (!demo) return;
    const value = el.dataset[key];
    if (key === 'lod') return setLod(value);
    settings[key] = value;
    setParam(key,value);
    if (key === 'look') demo.setLook(value);
    else if (key === 'theme') demo.setTheme(value);
    else demo.setLightMode(value);
    updateSettings();
  });
}
$('btn-fx-toggle').onclick = () => {
  settings.fx = settings.fx === 'fast' ? 'ultra' : 'fast';
  demo.setFxMode(settings.fx);
  setParam('fx',settings.fx);
  updateSettings();
};
function resetGoal() {
  closeAirfieldSummary();
  pendingId = null;
  setParam('landmark',null);
}
$('btn-reset-view').onclick = () => { resetGoal(); demo?.resetView(); };
$('btn-autotour').onclick = () => demo?.setAutoTour(!auto);
$('hide-hint').onclick = () => { $('control-hint').hidden = true; };
function toggleFullscreen() {
  const fs = document.fullscreenElement || document.webkitFullscreenElement;
  const action = fs ? (document.exitFullscreen || document.webkitExitFullscreen)?.bind(document)
    : ($('stage').requestFullscreen || $('stage').webkitRequestFullscreen)?.bind($('stage'));
  if (action) Promise.resolve(action()).catch(error => showMessage(error.message));
}
function syncFullscreen() {
  const active = !!(document.fullscreenElement || document.webkitFullscreenElement);
  const b = $('btn-fullscreen');
  b.hidden = !($('stage').requestFullscreen || $('stage').webkitRequestFullscreen);
  b.setAttribute('aria-pressed', String(active));
  b.setAttribute('aria-label', b.title = t(active ? 'exitFullscreen' : 'fullscreenBtn'));
  b.querySelector('use').setAttribute('href',iconPath(active ? 'collapse':'expand'));
}
$('btn-fullscreen').onclick = toggleFullscreen;
for (const evt of ['fullscreenchange','webkitfullscreenchange']) document.addEventListener(evt,syncFullscreen);

const geoZh = {asia:'亚洲',europe:'欧洲',africa:'非洲','north-america':'北美洲','south-america':'南美洲',
  oceania:'大洋洲',antarctica:'南极洲',china:'中国','united-states':'美国',australia:'澳大利亚',
  japan:'日本','united-kingdom':'英国',france:'法国',germany:'德国',canada:'加拿大'};
const geographicName = value => lang === 'zh' && geoZh[value] || value.split('-').map(v => v[0].toUpperCase()+v.slice(1)).join(' ');
const cityName = city => lang === 'zh' ? city.nameZh : city.nameEn;
function cityOptions(reset) {
  if (!currentCity) return;
  const continent = $('continent-select'), country = $('country-select'), city = $('region-select');
  const fill = (select, choices, current) => {
    select.replaceChildren(...choices.map(([value,name]) => new Option(name,value)));
    select.value = current;
    if (select.selectedIndex < 0) select.selectedIndex = 0;
  };
  const unique = values => [...new Set(values)].map(v => [v,geographicName(v)]);
  fill(continent,unique(cities.map(c=>c.continent)),continent.value || currentCity.continent);
  const within = cities.filter(c=>c.continent===continent.value);
  fill(country,unique(within.map(c=>c.country)),reset === 'continent' ? '' : country.value || currentCity.country);
  fill(city,[['',t('cityPicker')],...within.filter(c=>c.country===country.value).map(c=>[c.id,cityName(c)])],
    reset ? '' : city.value || currentCity.id);
  $('current-city').textContent = cityName(currentCity);
  $('city-trigger').setAttribute('aria-label',t('cityPicker') + ' · ' + cityName(currentCity));
  updateCityViews();
}
$('continent-select').onchange = () => cityOptions('continent');
$('country-select').onchange = () => cityOptions('country');
$('region-select').onchange = e => {
  if (!e.target.value) return;
  const url = new URL(location.href);
  url.searchParams.delete('landmark');
  url.searchParams.delete('panel');
  url.searchParams.set('region',e.target.value);
  url.searchParams.set('lang',lang);
  for (const key of ['lod','fx','theme','light','look']) url.searchParams.set(key,settings[key]);
  url.searchParams.set('mode',builtinId(settings.mode));
  location.assign(url);
};

function pluginError(error) {
  const type = error.limit === 65536 ? t('manifestFile') : error.limit === 4194304 ? 'WASM' : t('modelFile');
  if (error.code === 'plugin-size') return type+' '+t('fileLimit')+' '+fileSize(error.limit);
  if (error.code === 'plugin-transfer') {
    const detail = error.status ? 'HTTP '+error.status : error.loaded
      ? t('interrupted')+' '+fileSize(error.loaded) : t('noResponse');
    return [type,detail,error.host].join(' · ');
  }
  return error.message;
}
function showMessage(message, error = true) {
  const inPanel = !$('plugin-panel').hidden;
  const el = $(inPanel ? 'plugin-message' : 'plugin-alert');
  el.hidden = !message;
  el.textContent = message;
  if (inPanel && message) el.scrollIntoView({block:'nearest'});
  if (!inPanel && error) {
    clearTimeout(alertTimer);
    alertTimer = setTimeout(() => { el.hidden = true; }, 6000);
  }
}
function showControls() {
  const spec = plugins.find(p=>p.active && p.kind === 'controller');
  if (!spec) return;
  const hints = {swing:'hintSwing',walk:'hintWalk',drive:'hintDrive',cruise:'hintCruise',drone:'hintDrone','sky-tour':'hintPlane'};
  const camera = (spec.builtin && ['walk','drive','cruise','drone'].includes(spec.id)) || spec.cameraControls === 'follow';
  $('controls-text').textContent = (hints[spec.id] ? t(hints[spec.id]) : nameOf(spec)) +
    (camera && matchMedia('(pointer:fine)').matches ? ' · ' + t('hintView') : '');
  $('btn-autotour').hidden = !tour;
  $('btn-autotour').setAttribute('aria-pressed',String(auto));
}
async function enable(id) {
  if (!demo) return;
  $('plugin-message').hidden = true;
  if (await demo.plugins.enable(id)) {
    if (id==='turrets' || id==='horde') {
      closePanel();
    } else if (plugins.find(p=>p.id===id)?.kind === 'controller') {
      if (id === 'map') setParam('mode',id);
      resetGoal();
      closePanel();
      $('world-viewport').querySelector('canvas')?.focus({preventScroll:true});
    }
  }
}
for (const tab of all('[data-category]')) tab.onclick = () => {
  category = tab.dataset.category;
  pluginButtons();
};
$('collision-toggle').onclick = () => {
  if (!demo) return;
  collisions = !collisions;
  demo.plugins.collision.enabled = collisions;
  try { localStorage.setItem('theworld.collisions',collisions ? '1' : '0'); } catch {}
  updateSettings();
};
for (const control of all('[data-population]')) control.onclick=()=>{
  const key=control.dataset.population;
  population[key]=!population[key];
  try {localStorage.setItem('theworld.population',JSON.stringify(population));} catch {}
  updateSettings();
};
$('weather-level').oninput = event => {
  const value = event.target.valueAsNumber;
  document.querySelector('.weather-amount output').value = value + '%';
  demo?.plugins.setWeatherIntensity(value / 100);
};
function pluginButtons() {
  const focused = document.activeElement;
  const parentId = focused?.parentElement?.id;
  const rowId = focused?.closest('.plugin-row')?.dataset.plugin;
  const shortcuts = $('controller-shortcuts'), list = $('plugin-list'), installed = $('installed-list');
  for (const tab of all('[data-category]')) tab.setAttribute('aria-pressed',String(tab.dataset.category === category));
  $('example-title').hidden = document.querySelector('.examples').hidden = category !== 'simulation';
  $('game-description').hidden = category !== 'game';
  document.querySelector('.weather-amount').hidden = category !== 'environment';
  for (const example of all('[data-example]')) {
    const id = example.dataset.example === 'flight' ? 'sky-tour' : 'wingman';
    const spec = plugins.find(p => p.id === id && p.url === new URL('./plugins/examples/'+example.dataset.example+'/plugin.json',location.href).href);
    example.setAttribute('aria-pressed',String(!!spec?.active));
    example.disabled = !demo || !!example.dataset.inspecting || !!spec?.pending;
  }
  list.dataset.group = category;
  shortcuts.replaceChildren();
  list.replaceChildren();
  installed.replaceChildren();
  const count = plugins.filter(p=>p.active && p.kind === 'overlay').length;
  $('overlay-count').hidden = !count;
  $('overlay-count').textContent = count;
  for (const spec of plugins) {
    if (spec.builtin) {
      const parents = [];
      if (spec.category === category) parents.push(list);
      if (spec.kind === 'controller' && (spec.category === 'simulation' || spec.active)) parents.push(shortcuts);
      for (const parent of parents) {
        const b = button(nameOf(spec), () => {
          if (parent === shortcuts && spec.active && matchMedia('(max-width:875px)').matches) {
            return openPanel($('plugin-trigger'));
          }
          if (spec.kind === 'overlay' && spec.active) demo.plugins.disable(spec.id);
          else enable(spec.id);
        }, spec.id);
        if (parent === shortcuts && spec.category === 'game') b.className = 'external-active';
        b.dataset.mode = spec.id;
        if (spec.pending) b.setAttribute('aria-busy','true');
        b.setAttribute('aria-pressed', String(spec.active ?? (spec.id === settings.mode)));
        b.disabled = !demo || spec.available === false || !!spec.pending;
        if (!spec.available && demo) b.title = t('notSupported');
        parent.append(b);
        if (parentId===parent.id && focused.dataset.mode===spec.id) b.focus({preventScroll:true});
      }
      continue;
    }
    if (spec.kind === 'controller' && spec.active) {
      const label = spec.id === 'sky-tour' ? t('flight') : spec.name;
      const active = button(label, () => openPanel($('plugin-trigger')), spec.id === 'sky-tour' ? 'plane' : 'plugins');
      active.className = 'external-active';
      active.setAttribute('aria-pressed','true');
      shortcuts.prepend(active);
    }
    const row = document.createElement('div');
    row.className = 'plugin-row';
    row.dataset.plugin = spec.id;
    const info = document.createElement('div');
    info.className = 'plugin-info';
    info.textContent = spec.name;
    const sources = document.createElement('small');
    sources.textContent = t(spec.category) + ' · ' + t(spec.kind) + ' · ' + spec.origins.map(o=>new URL(o).host).join(' · ');
    sources.title = spec.url;
    info.append(sources);
    if (spec.wasmBytes) {
      const size = document.createElement('small');
      size.textContent = 'WASM · ' + fileSize(spec.wasmBytes);
      info.append(size);
    }
    row.append(info);
    if (spec.kind !== 'library') {
      const action = button(t(spec.pending ? 'cancel' : spec.active ? 'stop' : 'run'),
        () => spec.active || spec.pending ? demo.plugins.disable(spec.id) : enable(spec.id));
      action.setAttribute('aria-pressed',String(spec.active));
      row.append(action);
    }
    const remove = button(t('remove'),()=>demo.plugins.remove(spec.id),'exit');
    remove.querySelector('span').hidden = true;
    remove.className = 'remove';
    row.append(remove);
    installed.append(row);
    if (rowId === spec.id) {
      row.querySelector(focused.classList.contains('remove') ? '.remove' : '[aria-pressed]')?.focus({preventScroll:true});
    }
  }
  showControls();
}
$('plugin-url').oninput = e => { $('plugin-kind').hidden = !/\.wasm(?:[?#]|$)/i.test(e.target.value); };
$('plugin-form').onsubmit = async e => {
  e.preventDefault();
  const submit = e.submitter || $('plugin-form').querySelector('button');
  if (!demo || submit.disabled) return;
  if (inspection) { inspection.abort(); return; }
  inspection = new AbortController();
  submit.dataset.t = 'cancel';
  submit.textContent = t('cancel');
  $('plugin-url').readOnly = true;
  try {
    showMessage('',false);
    await demo.plugins.install($('plugin-url').value.trim(),$('plugin-kind').value,inspection.signal);
    $('plugin-url').value = '';
    $('plugin-kind').hidden = true;
    showMessage(t('readyToRun'),false);
  } catch (error) {
    if (inspection.signal.aborted || error.name==='AbortError') showMessage('',false);
    else showMessage(t('pluginError') + ' · ' + pluginError(error));
  } finally {
    inspection = null;
    submit.dataset.t = 'inspect';
    submit.textContent = t('inspect');
    $('plugin-url').readOnly = false;
  }
};
for (const el of all('[data-example]')) el.onclick = async () => {
  if (!demo || el.dataset.inspecting) return;
  el.dataset.inspecting = '1';
  el.disabled = true;
  try {
    const path = './plugins/examples/' + el.dataset.example + '/plugin.json';
    const spec = plugins.find(p=>p.url===new URL(path,location.href).href) || await demo.plugins.install(path);
    if (spec.kind === 'overlay' && plugins.find(p=>p.id === spec.id)?.active) await demo.plugins.disable(spec.id);
    else await enable(spec.id);
  } catch (error) {
    if (error.name!=='AbortError') showMessage(t('pluginError') + ' · ' + pluginError(error));
  } finally {
    delete el.dataset.inspecting;
    el.disabled = false;
  }
};

function status(p) {
  stream = p;
  const {stage, done, total, failed} = p;
  const starting = firstFrame && plugins.find(spec=>spec.pending && spec.kind==='controller');
  const finished = !starting && (stage === 'ready' || stage === 'partial');
  const state = !firstFrame ? 'loading' : finished ? (failed ? 'partial' : 'ready') : 'interactive';
  $('stream-status').dataset.state = state;
  const label = t(state === 'loading' ? 'base' : state === 'partial' ? 'interactive' : state);
  if ($('availability').textContent !== label) $('availability').textContent = label;
  $('stream-detail').textContent = starting ? nameOf(starting)+'…' : state === 'partial' ? t('partial') :
    finished ? t(p.lod || settings.lod) :
      firstFrame ? t(stage === 'landmarks' || stage === 'water' ? stage : 'buildings') + (total ? ' ' + done + '/' + total : '…') : '';
  $('stream-meter').style.width = starting || finished || !total ? '0' : Math.min(100,done/total*100) + '%';
  $('status-description').textContent = failed ? failed + ' ' + t('failed') :
    finished ? t('complete') : firstFrame ? t('rendered') : t('base');
}
function telemetry(tm) {
  lastTelemetry = tm;
  const values = [
    [t('engine'),tm.backend], [t('accel'), kernel ? 'Rust / WASM' : 'JavaScript'],
    ['FPS', tm.fps ?? '–'], [t('quality'),t(tm.lod)],
    [t('teleTris'),(tm.triangles / 1000).toFixed(1)+'k'],[t('teleDraws'),String(tm.drawCalls)],
    [t('teleAlt'),tm.altM + ' m'], [t('speed'),tm.speedKmh+' km/h'],
    [t('position'),tm.lon.toFixed(4)+'°, '+tm.lat.toFixed(4)+'°'], ['FOV',Math.round(tm.fov)+'°'],
  ];
  const dl = $('telemetry-pill');
  values.forEach(([key,value],i) => {
    if (!dl.children[i*2]) dl.append(document.createElement('dt'),document.createElement('dd'));
    if (dl.children[i*2].textContent!==key) dl.children[i*2].textContent=key;
    if (dl.children[i*2+1].textContent!==String(value)) dl.children[i*2+1].textContent=value;
  });
  if (!collapsed && !game) recommendations();
}
const landmarkToggle = $('landmark-toggle');
let collapsed = false;
try { collapsed = localStorage.getItem('theworld.landmarksCollapsed') === '1'; } catch {}
function updateLandmarkToggle() {
  $('recommendations').classList.toggle('collapsed',collapsed);
  landmarkToggle.setAttribute('aria-expanded',String(!collapsed));
  landmarkToggle.title = t(collapsed ? 'showLandmarks' : 'hideLandmarks');
  $('sort-label').textContent = t($('landmark-sort').value);
}
landmarkToggle.onclick = () => {
  collapsed = !collapsed;
  try { localStorage.setItem('theworld.landmarksCollapsed',collapsed ? '1' : '0'); } catch {}
  updateLandmarkToggle();
  if (!collapsed) {
    $('landmark-bar').scrollLeft = 0;
    recommendations(true);
  }
};
// A panorama is a city-wide camera preset, not a ranked landmark. Keep it
// available even when the landmark strip is collapsed or the index is empty.
function updateCityViews() {
  const airports = (region?.subRegions ?? [region]).filter(r => r?.airfieldViewId);
  $('city-views').hidden = !airports.length || $('region-select').value !== currentCity?.id;
  $('airfield-views').replaceChildren(...airports.map(runwayButton));
}
let selectedAirfield = null;
function closeAirfieldSummary() {
  selectedAirfield = null;
  document.getElementById('airfield-summary')?.remove();
}

function renderAirfieldSummary() {
  const graph = selectedAirfield?.graph;
  const container = document.querySelector('.stage-hud-bottom');
  if (!container || !graph?.runways?.length) return;
  const zh = lang === 'zh';
  const card = document.createElement('div');
  card.id = 'airfield-summary';
  card.className = 'surface';
  const summary = document.createElement('span');
  summary.setAttribute('role', 'status');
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
  const dismiss = button(zh ? '关闭跑道信息' : 'Close runway details',closeAirfieldSummary,'exit');
  card.append(summary, dismiss);
  $('airfield-summary')?.remove();
  container.prepend(card);
}

function openAirfield(airport) {
  if (!demo) return;
  pendingId = null;
  closeAirfieldSummary();
  setParam('landmark', airport.airfieldViewId);
  demo.flyToLandmark(airport.airfieldViewId,airport.id);
  const request = selectedAirfield = {};
  airport.loadAirfieldNetwork().then(graph => {
    if (selectedAirfield !== request) return;
    request.graph = graph;
    renderAirfieldSummary();
  }).catch(err => { if (selectedAirfield === request) showMessage(err.message); });
}

function runwayButton(airport) {
  const labels = { 'xiaoshan-airfield':['萧山','Xiaoshan'], 'hongqiao-airfield':['虹桥','Hongqiao'] };
  const label = labels[airport.airfieldViewId];
  const name = lang==='zh' ? (label?.[0] || '机场')+'跑道全景' : (label?.[1] || 'Airport')+' runways';
  const chip = button(name, () => {
    closePanel(true);
    openAirfield(airport);
  }, 'plane');
  chip.dataset.airfield = airport.airfieldViewId;
  return chip;
}

function recommendations(force = false) {
  if (collapsed || game || ['swing','rings'].includes(settings.mode)) return;
  if (streetPanel.current && matchMedia('(max-width:875px)').matches) return;
  const bar = $('landmark-bar'), sort = $('landmark-sort').value;
  const list = region?.landmarks;
  if (!list?.length) {
    if (force || !bar.childElementCount) {
      const message = document.createElement('span');
      message.textContent = t(indexReady ? 'landmarkNone' : 'index');
      bar.replaceChildren(message);
    }
    return;
  }
  if (!force && (bar.matches(':hover') || bar.contains(document.activeElement))) return;
  const position = {lon:lastTelemetry?.focusLon ?? region.manifest.origin.lon, lat:lastTelemetry?.focusLat ?? region.manifest.origin.lat};
  if (indexList !== list || !index) {
    indexList = list;
    const named = list.filter(lm => !/(?:建筑|building)\s*\(\d+\)$/i.test(lm.name || ''));
    index = new LandmarkIndex(named.length ? named : list, kernel);
  } else if (!force && lastRecommendation && distanceMeters(position,lastRecommendation) < 5) return;
  lastRecommendation = position;
  const distance = m => m<1000 ? Math.round(m/10)*10+' m' : (m/1000).toFixed(1)+' km';
  const visible = index.select(position,sort,lang).map(lm=>({
    lm, text:sort==='height' ? Math.round(lm.heightM || 0)+' m' : distance(distanceMeters(lm,position)),
  }));
  const key = visible.map(({lm,text})=>lm.regionId+'/'+lm.id+'/'+text).join('|');
  if (!force && signature===key) return;
  signature = key;
  bar.replaceChildren(...visible.map(({lm,text})=>{
    const b = button(lang==='zh' ? lm.name : lm.nameEn || lm.name, ()=>{
      if (!demo) return;
      pendingId = null;
      closeAirfieldSummary();
      setParam('landmark',lm.id);
      demo.flyToLandmark(lm.id,lm.regionId);
      if (settings.lod !== 'high') setLod('high');
      for (const chip of bar.children) chip.removeAttribute('aria-current');
      b.setAttribute('aria-current','true');
    });
    b.className = 'landmark-chip';
    const value = document.createElement('small');
    value.className = 'chip-h';
    value.textContent = text;
    b.append(value);
    return b;
  }));
}
$('landmark-sort').onchange = () => {
  updateLandmarkToggle();
  $('landmark-bar').scrollLeft = 0;
  recommendations(true);
};
$('landmark-bar').addEventListener('wheel',e=>{
  if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) {
    $('landmark-bar').scrollLeft += e.deltaY;
    e.preventDefault();
  }
},{passive:false});
let game;
function gameHud(state) {
  game=state;
  $('game-hud').hidden=!state;
  if (!state) return;
  const {mode,phase,score,total,time,attached,best}=state;
  const free=mode==='swing';
  $('game-hud').setAttribute('aria-label',t(mode));
  $('game-title').textContent=t(mode);
  $('game-score').textContent=free ? (state.speed*3.6).toFixed(0)+' km/h' : score+' / '+total;
  $('game-clock').textContent=free ? t('aboveGround')+' '+state.height.toFixed(0)+' m' : time.toFixed(phase==='finish'?2:1)+' s';
  const walk=free && (phase==='grounded' || phase==='rolling'), wall=free && phase==='wall';
  document.querySelector('.game-controls').hidden=!(walk || wall || ['start','running','rolling'].includes(phase));
  $('game-power').textContent=t(walk?'stepForward':wall?'climbUp':free?'reelIn':'boost');
  $('game-brake').textContent=t(walk?'stepBack':wall?'climbDown':free?'reelOut':'slow');
  $('game-jump').hidden=!free || !(walk || wall || phase==='start');
  $('game-jump').textContent=t(wall?'kick':'jump');
  $('game-pause').textContent=t(phase==='paused'?'resume':'pause');
  $('game-pause').disabled=!(walk || wall || ['running','paused','rolling'].includes(phase));
  $('game-hook').setAttribute('aria-pressed',String(attached));
  $('game-hook').textContent=t(attached?'connected':phase==='rolling'?'launch':free&&!state.canHook?'noHook':walk||wall?'launch':'hold');
  $('game-result').hidden=phase==='running';
  const text=phase==='start'?t(free?'hintSwing':'hintRings'):phase==='finish'?t('finish')+' · '+t('best')+' '+best.toFixed(2)+' s':t(phase);
  if ($('game-result').textContent!==text) $('game-result').textContent=text;
}
const controller=()=>demo?.plugins.active;
$('game-pause').onclick=()=>{ controller()?.key?.('KeyP'); $('world-viewport').querySelector('canvas')?.focus(); };
$('game-restart').onclick=()=>{ controller()?.reset?.(); $('world-viewport').querySelector('canvas')?.focus(); };
$('game-jump').onclick=()=>{ controller()?.key?.('KeyQ'); $('world-viewport').querySelector('canvas')?.focus(); };
for (const [id,action,value] of [
  ['steer-left','steer',-1],['steer-right','steer',1],['game-hook','pointer',true],
  ['game-power','reel',1],['game-brake','reel',-1],
]) {
  const b=$(id);
  const apply=down => {
    if (!controller()?.fixedStep) return;
    controller()[action](down ? value : 0);
    if (action!=='pointer') b.setAttribute('aria-pressed',String(down));
  };
  b.onpointerdown=e=>{ e.preventDefault(); b.setPointerCapture(e.pointerId); apply(true); };
  b.onpointerup=b.onpointercancel=b.onlostpointercapture=()=>apply(false);
  b.onkeydown=e=>{ if (e.code==='Space'||e.code==='Enter') { e.preventDefault(); apply(true); } };
  b.onkeyup=b.onblur=()=>apply(false);
}
window.render_game_to_text = () => JSON.stringify({
  ...(controller()?.state?.() || {mode:settings.mode,position:controller()?.focus?.toArray()}),
  street:streetPanel.current?.snapshot(),
});
window.advanceTime = ms => {
  if (!Number.isFinite(ms)) return;
  controller()?.advanceTime?.(ms);
  streetPanel.current?.advanceTime(ms);
};
function translate() {
  document.documentElement.lang = lang === 'zh' ? 'zh-CN':'en';
  document.title = t('viewerTitle');
  for (const el of all('[data-t]')) el.textContent = t(el.dataset.t);
  for (const el of all('[data-label]')) el.setAttribute('aria-label',el.title=t(el.dataset.label));
  $('lang-toggle').textContent = lang==='zh'?'EN':'中文';
  $('lang-toggle').setAttribute('aria-label',lang==='zh'?'Switch to English':'切换中文');
  $('home').href = './index.html?lang=' + lang;
  document.querySelector('#plugin-panel .docs').href = './index.html?lang=' + lang + '#plugins';
  $('loader-text').textContent = loadError ? t('error')+' · '+loadError.message : t('base')+'…';
  cityOptions();
  gameHud(game);
  streetPanel.translate(lang);
  updateSettings();
  syncFullscreen();
  pluginButtons();
  pluginLoads.refresh();
  updateLandmarkToggle();
  recommendations(true);
  renderAirfieldSummary();
  if (loadError) $('availability').textContent=t('error');
  else status(stream);
  if (lastTelemetry) telemetry(lastTelemetry);
}
$('lang-toggle').onclick = () => {
  lang=lang==='zh'?'en':'zh';
  setParam('lang',lang);
  saveLang(lang);
  translate();
};

const load = async () => {
  const engine = import('./world-demo.js?v=19');
  const indexes = typeof __THEWORLD_INDEXES__ !== 'undefined' ? __THEWORLD_INDEXES__ : {};
  const previewDirectory = params.get('geometry') === 'off' ? null :
    preparePreviews(new URL('./geometry/index.json',import.meta.url),indexes.geometry);
  // Load only the small toolbar controllers before the large GLBs queue up
  // on Pages. Models, games and environment plugins stay on demand.
  void Promise.allSettled(builtins.filter(p=>p.category==='simulation').map(p=>p.load()));
  const spatial = loadSpatialKernel().then(value => {
    kernel = value;
    index = null;
    return value;
  });
  translate();
  const res = await fetch('./catalog.json?v=14');
  if (!res.ok) throw Error(t('cityError'));
  const catalog = await res.json();
  cities = buildCityCatalog(catalog).filter(c=>c.ready);
  const id = params.get('region') || 'asia/china/zhejiang/hangzhou';
  currentCity = cities.find(c => id===c.id || id.startsWith(c.id+'/')) || cities[0];
  if (!currentCity) throw Error(t('cityError'));
  if (currentCity.id !== id) setParam('region',currentCity.id);
  cityOptions();
  $('loader-text').textContent = t('loadingCity')+' '+cityName(currentCity)+'…';
  const {mountWorldDemo} = await engine;
  demo = await mountWorldDemo($('world-viewport'),{
    regionId:currentCity.id, catalog, spatial, previewDirectory, atlasIndex:indexes.atlases,
    ...settings, population, lightMode:settings.light, landmark:pendingId,
    forceWebGL:params.get('backend') === 'webgl2',
    hooks:{
      onProgress(p) { if (!firstFrame) $('loader-bar-fill').style.width = p.percent+'%'; },
      onRegionReady(value) { region=value; },
      onFirstFrame({lod}) {
        firstFrame = true;
        $('stage-loader').hidden = true;
        status({stage:region.beginStreaming?'buildings':'ready',lod});
        if (params.get('panel')==='plugins' && !activePanel) openPanel($('plugin-trigger'));
      },
      onStream(p) {
        status(p);
        if (p.stage === 'ready') performance.mark('theworld:view-ready');
      },
      onLandmarkIndex(sr) {
        if (!sr) indexReady = true;
        if (pendingId && sr?.airfieldViewId === pendingId) openAirfield(sr);
        if (pendingId && sr?.landmarks.some(l=>l.id===pendingId)) {
          const id = pendingId;
          pendingId = null;
          demo.flyToLandmark(id,sr.id);
          if (settings.lod !== 'high') setLod('high');
        }
        if (indexReady && pendingId) {
          showMessage(t('unknownLandmark'));
          pendingId = null;
        }
        if (sr?.airfieldViewId || indexReady) updateCityViews();
        if (indexReady || !index) recommendations(true);
      },
      onGame:gameHud,
      onStreetChange:streetPanel.update,
      onPluginProgress:pluginLoads.update,
      onTelemetry:telemetry,
      onEffectsError(error) {
        settings.fx = 'fast';
        setParam('fx','fast');
        updateSettings();
        showMessage(t('effects')+' · '+error.message);
      },
      onThemeAutoSwitch(next) { settings.theme=next; setParam('theme',next); updateSettings(); },
      onPluginsChanged(state) {
        plugins=state;
        pluginButtons();
        if (firstFrame) status(stream);
        if (!demo || state.some(p=>p.builtin && p.kind==='overlay' && p.pending)) return;
        for (const [key,category] of [['weather','environment'],['games','game']]) {
          const value=state.filter(p=>p.builtin && p.kind==='overlay' && p.category===category && p.active).map(p=>p.id).join(',');
          if ((new URL(location.href).searchParams.get(key)||'')!==value) setParam(key,value);
        }
      },
      onViewChange(fov) {
        const lens = $('lens-readout');
        lens.hidden = false;
        lens.textContent = 'FOV ' + fov + '°';
        clearTimeout(lensTimer);
        lensTimer = setTimeout(() => { lens.hidden = true; }, 1300);
      },
      onModeChange(mode) {
        if (mode !== 'map') closeAirfieldSummary();
        $('lens-readout').hidden = true;
        const wasGame=['swing','rings'].includes(settings.mode);
        settings.mode=mode;
        if (wasGame && !['swing','rings'].includes(mode)) recommendations(true);
        $('control-hint').hidden=['map','swing','rings'].includes(mode);
        if (demo) setParam('mode',builtinId(mode));
      },
      onAutoTourChange(value,available) { auto=value; tour=available; showControls(); },
      onPluginError(spec,err) { showMessage(nameOf(spec)+' · '+t('pluginError')+' · '+pluginError(err)); },
    },
  });
  demo.plugins.collision.enabled = collisions;
  for (const id of [...initialWeather,...initialGames]) demo.plugins.enable(id);
  updateSettings();
  pluginButtons();
};
load().catch(error => {
  console.error(error);
  loadError = error;
  $('loader-text').textContent = t('error')+' · '+error.message;
  $('stream-status').dataset.state = 'error';
  $('availability').textContent=t('error');
  $('status-description').textContent = error.message;
});
window.addEventListener('pagehide', event => { if (!event.persisted) demo?.destroy(); });
