const copy={
  zh:{
    title:'街区防守',pause:'暂停',resume:'继续',locate:'返回布防视角',collapse:'收起面板',expand:'展开面板',
    choose:'选择炮台，再点地面、屋顶或墙面放置。点已有炮台可升级。',
    place:'点地面、屋顶或墙面放置',picker:'选择炮台',upgrade:'升级',max:'已满级',remove:'拆除炮台',
    gun:'机枪',arrow:'箭塔',cannon:'炮塔',arc:'电塔',ice:'冰塔',fire:'火塔',
    gunTip:'快速连射',arrowTip:'远程穿透',cannonTip:'范围爆炸',arcTip:'连锁闪电',iceTip:'群体减速',fireTip:'持续灼烧',
    alive:'僵尸',kills:'击退',turned:'转化',clear:'清空尸群',spawn:'生成',count:'每批数量，1 至 100',variant:'僵尸类型',
    turnTip:'被僵尸击倒的行人会变成奔袭型。场上满员时，等有空位再转化。',
    waiting:n=>'尸群已满，'+n+' 名行人正在等待转化。',
    mixed:'混合尸群',runner:'奔袭型',brute:'重甲型',spitter:'喷吐型',climber:'攀墙型',
    ground:'地面',wall:'墙面',roof:'屋顶',power:'伤害',range:'射程',pan:'平移',in:'放大',out:'缩小',
    noSurface:'请选择地面、屋顶或外墙，水面无法放置。',tooClose:'炮台之间至少留出 2.5 米。',
    noStreet:'这里没有可用的街道，请移到陆地再试。',towerLimit:'已放置 36 座炮台，请先拆除一座。',
    partialWave:'空间或名额有限，仅生成了部分僵尸。',crowdLimit:'场上已有 200 只僵尸。',
    addTurrets:'＋ 启用炮台布防',addHorde:'＋ 启用僵尸围城',
  },
  en:{
    title:'Street defense',pause:'Pause',resume:'Resume',locate:'Focus on the action',collapse:'Collapse panel',expand:'Expand panel',
    choose:'Pick a tower, then tap a street, roof or wall. Tap a tower to upgrade it.',
    place:'Tap a street, roof or wall',picker:'Choose a tower',upgrade:'Upgrade',max:'Max level',remove:'Remove tower',
    gun:'Gun',arrow:'Bow',cannon:'Cannon',arc:'Arc',ice:'Frost',fire:'Fire',
    gunTip:'Rapid fire',arrowTip:'Piercing bolts',cannonTip:'Splash damage',arcTip:'Chain lightning',iceTip:'Slowing field',fireTip:'Burn damage',
    alive:'Alive',kills:'Kills',turned:'Turned',clear:'Clear wave',spawn:'Spawn',count:'Wave size, 1 to 100',variant:'Zombie type',
    turnTip:'People killed by zombies rise as runners. At capacity they wait for a free slot.',
    waiting:n=>'Horde full. '+n+(n===1?' person is':' people are')+' waiting to turn.',
    mixed:'Mixed wave',runner:'Runner',brute:'Brute',spitter:'Spitter',climber:'Climber',
    ground:'Street',wall:'Wall',roof:'Roof',power:'DMG',range:'Range',pan:'Pan',in:'Zoom in',out:'Zoom out',
    noSurface:'Choose dry ground, a roof or an exterior wall.',tooClose:'Leave 2.5 m between towers.',
    noStreet:'No usable street nearby. Move to dry land.',towerLimit:'Remove a tower to build more. Limit 36.',
    partialWave:'Only part of the wave fit here.',crowdLimit:'The 200 zombie limit has been reached.',
    addTurrets:'+ Enable turrets',addHorde:'+ Enable zombie horde',
  },
};
const $=id=>document.getElementById(id);
const set=(id,value)=>{
  const el=$(id);
  if(el.textContent!==String(value)) el.textContent=value;
};
function tip(el,text) {
  el.title=text;
  el.setAttribute('aria-label',text);
}
export function createStreetPanel(icon,enable) {
  let api,words=copy.zh,compact=false;
  const small=matchMedia('(max-width:875px)');
  const panel=$('street-panel'),body=$('street-body'),picker=$('turret-picker');
  const colors={gun:'#ffcf64',arrow:'#94ed99',cannon:'#ff9361',arc:'#cf9cff',ice:'#70dfff',fire:'#ff675a'};
  for (const [type,color] of Object.entries(colors)) {
    const b=document.createElement('button');
    b.dataset.tower=type;
    b.style.setProperty('--tone',color);
    const label=document.createElement('span');
    label.dataset.street=type;
    b.append(icon(type),label);
    b.onclick=()=>api.choose(type);
    picker.append(b);
  }
  function fold(value) {
    body.hidden=value;
    $('street-fold').setAttribute('aria-expanded',String(!value));
    tip($('street-fold'),value?words.expand:words.collapse);
    if (value && api?.tool) api.choose(null);
  }
  $('street-fold').onclick=()=>fold(!body.hidden);
  $('street-pause').onclick=()=>api.pause();
  $('street-locate').onclick=()=>api.locate();
  $('street-pan').onclick=()=>api.pan();
  $('street-in').onclick=()=>api.zoom(-1);
  $('street-out').onclick=()=>api.zoom(1);
  $('street-clear').onclick=()=>api.clear();
  $('turret-upgrade').onclick=()=>api.upgrade();
  $('turret-remove').onclick=()=>api.remove();
  $('street-pair').onclick=()=>enable(api.enabled.horde?'turrets':'horde');
  $('horde-spawn').onsubmit=e=>{
    e.preventDefault();
    api.spawn($('horde-count').valueAsNumber,$('horde-type').value);
  };
  function update(street) {
    const nextCompact=!!street && !street.isMap && small.matches;
    if (street && (!api || nextCompact!==compact)) fold(nextCompact);
    compact=nextCompact;
    api=street;
    panel.hidden=!api;
    $('street-map').hidden=!api?.isMap;
    if (!api) return;
    const {enabled,sim,tool,selected,notice}=api;
    panel.classList.toggle('placing',!!tool);
    $('street-pan').setAttribute('aria-pressed',String(api.panning));
    $('street-pause').setAttribute('aria-pressed',String(sim.paused));
    set('street-pause',sim.paused?words.resume:words.pause);
    $('turret-tools').hidden=!enabled.turrets;
    $('horde-tools').hidden=!enabled.horde;
    $('street-pair').hidden=enabled.horde && enabled.turrets;
    set('street-pair',enabled.horde?words.addTurrets:words.addHorde);
    for (const b of picker.children) b.setAttribute('aria-pressed',String(b.dataset.tower===tool));
    $('turret-detail').hidden=!selected;
    $('turret-hint').hidden=!!selected;
    set('turret-hint',tool ? words[tool+'Tip']+' · '+words.place : words.choose);
    if (selected) {
      const {hp,maxHp,type,level,surface,range,power}=selected;
      set('turret-name',words[type]+'  Lv.'+level+' · '+words[surface]);
      set('turret-health',Math.ceil(hp)+' / '+maxHp+' HP');
      $('tower-meter').value=hp/maxHp;
      $('tower-meter').setAttribute('aria-label',$('turret-health').textContent);
      set('turret-stats',words.power+' '+power+' · '+words.range+' '+range+' m');
      $('turret-upgrade').disabled=level>=3;
      set('turret-upgrade',level>=3?words.max:words.upgrade);
    }
    set('street-alive',sim.zombies.length);
    set('street-kills',sim.stats.kills);
    set('street-turned',sim.stats.turned);
    $('street-clear').disabled=!sim.zombies.length && !sim.stats.waves;
    const waiting=sim.pendingTurns.length;
    $('street-notice').hidden=!notice && !waiting;
    set('street-notice',words[notice]||(waiting?words.waiting(waiting):''));
  }
  function translate(lang) {
    words=copy[lang];
    for (const controls of [panel,$('street-map')]) {
      for (const el of controls.querySelectorAll('[data-street]')) el.textContent=words[el.dataset.street];
      for (const el of controls.querySelectorAll('[data-tip]')) tip(el,words[el.dataset.tip]);
    }
    for (const b of picker.children) {
      const key=b.dataset.tower;
      tip(b,words[key]+' · '+words[key+'Tip']);
    }
    picker.setAttribute('aria-label',words.picker);
    fold(body.hidden);
    update(api);
  }
  return {update,translate,get current(){return api;}};
}
